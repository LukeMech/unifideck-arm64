"""arm64 port (Armada OS): host detection, GE/Proton arch, pins, updater.

Every test forces the host arch through ``UNIFIDECK_HOST_ARCH``, so the
suite gives the same answers on an x86_64 CI runner and on an aarch64 one.
The x86_64 cases pin the port's promise: nothing changes off arm64.
"""

from __future__ import annotations

import importlib
import importlib.util
import stat
import struct
from pathlib import Path

import pytest

from unifideck.core.binaries import binary_signatures
from unifideck.launcher.proton.infrastructure import ge_installer
from unifideck.services.updater import service as updater
from unifideck.utils import host_arch, vulkan

_UPSTREAM_API = "https://api.github.com/repos/mubaraknumann/unifideck/releases"

# The real GE-Proton11-19 asset list.
_GE_ASSETS = [
    {"name": f"GE-Proton11-19-{arch}.{ext}", "browser_download_url": f"http://x/{arch}.{ext}"}
    for arch in ("aarch64", "x86_64")
    for ext in ("sha512sum", "tar.gz")
]

_MANIFEST = '"manifest"\n{\n  "commandline" "/proton run"\n}\n'


@pytest.fixture
def arm64(monkeypatch):
    monkeypatch.setenv(host_arch.OVERRIDE_ENV, "aarch64")


@pytest.fixture
def x86_64(monkeypatch):
    monkeypatch.setenv(host_arch.OVERRIDE_ENV, "x86_64")


def _elf(path: Path, e_machine: int) -> Path:
    """Write a minimal little-endian ELF64 header for ``e_machine``."""
    header = b"\x7fELF\x02\x01\x01" + b"\x00" * 9 + struct.pack("<HH", 2, e_machine)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + b"\x00" * 44)
    return path


def _proton_tree(root: Path, e_machine: int | None) -> Path:
    """A complete Proton tool dir whose files/bin/wine is built for ``e_machine``."""
    root.mkdir(parents=True)
    proton = root / "proton"
    proton.write_text("#!/usr/bin/env python3\n")
    proton.chmod(proton.stat().st_mode | stat.S_IXUSR)
    wine = root / "files" / "bin" / "wine"
    if e_machine is None:
        wine.parent.mkdir(parents=True)
        wine.write_text("#!/bin/sh\n")
    else:
        _elf(wine, e_machine)
    (root / "version").write_text("1 GE-Proton11-19\n")
    (root / "toolmanifest.vdf").write_text(_MANIFEST)
    return proton


# ── host detection ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("aarch64", "aarch64"),
        ("arm64", "aarch64"),
        ("ARM64", "aarch64"),
        ("x86_64", "x86_64"),
        ("amd64", "x86_64"),
    ],
)
def test_machine_normalizes_spellings(monkeypatch, raw, want):
    monkeypatch.setenv(host_arch.OVERRIDE_ENV, raw)
    assert host_arch.machine() == want
    assert host_arch.is_arm64() is (want == "aarch64")


@pytest.mark.parametrize(("code", "want"), [(0xB7, "aarch64"), (0x3E, "x86_64"), (0x03, "i386")])
def test_elf_machine_reads_the_header(tmp_path, code, want):
    assert host_arch.elf_machine(_elf(tmp_path / "bin", code)) == want


def test_elf_machine_ignores_non_elf_and_missing_files(tmp_path):
    script = tmp_path / "wine"
    script.write_text("#!/bin/sh\n")
    assert host_arch.elf_machine(script) is None
    assert host_arch.elf_machine(tmp_path / "absent") is None


def test_foreign_binary_is_only_a_problem_on_arm64(tmp_path, monkeypatch):
    x86_bin = _elf(tmp_path / "x86", 0x3E)
    arm_bin = _elf(tmp_path / "arm", 0xB7)
    monkeypatch.setenv(host_arch.OVERRIDE_ENV, "x86_64")
    assert host_arch.foreign_binary_problem(x86_bin) is None
    assert host_arch.foreign_binary_problem(arm_bin) is None
    monkeypatch.setenv(host_arch.OVERRIDE_ENV, "aarch64")
    assert "x86_64" in host_arch.foreign_binary_problem(x86_bin)
    assert host_arch.foreign_binary_problem(arm_bin) is None


# ── GE-Proton asset and Proton tree ────────────────────────────────────


def test_select_tarball_picks_aarch64_on_arm64(arm64):
    assert ge_installer._select_tarball(_GE_ASSETS, "GE-Proton11-19") == "http://x/aarch64.tar.gz"
    assert ge_installer._select_tarball(_GE_ASSETS) == "http://x/aarch64.tar.gz"


def test_select_tarball_never_falls_back_to_x86_64_on_arm64(arm64):
    x86_only = [a for a in _GE_ASSETS if "x86_64" in a["name"]]
    assert ge_installer._select_tarball(x86_only, "GE-Proton11-19") is None


def test_select_tarball_unchanged_on_x86_64(x86_64):
    assert ge_installer._select_tarball(_GE_ASSETS, "GE-Proton11-19") == "http://x/x86_64.tar.gz"


def test_arm64_rejects_an_x86_64_proton(tmp_path, arm64):
    proton = _proton_tree(tmp_path / "GE-Proton11-19", 0x3E)
    problem = ge_installer.proton_install_problem(proton)
    assert problem and "x86_64" in problem
    assert ge_installer.is_proton_install_complete(proton) is False


def test_arm64_accepts_an_arm64_proton(tmp_path, arm64):
    assert ge_installer.proton_install_problem(_proton_tree(tmp_path / "p", 0xB7)) is None


def test_unreadable_wine_never_fails_the_arch_check(tmp_path, arm64):
    assert ge_installer.proton_install_problem(_proton_tree(tmp_path / "p", None)) is None


def test_x86_64_host_keeps_accepting_x86_and_i386_loaders(tmp_path, x86_64):
    for name, code in (("x86", 0x3E), ("i386", 0x03)):
        assert ge_installer.proton_install_problem(_proton_tree(tmp_path / name, code)) is None


def test_installed_x86_ge_is_not_installed_on_arm64(tmp_path, monkeypatch, arm64):
    """A same-tag x86_64 tree must trigger the aarch64 download, not be used."""
    _proton_tree(tmp_path / "GE-Proton11-19", 0x3E)
    monkeypatch.setattr(ge_installer, "_SCAN_ROOTS", (str(tmp_path),))
    assert ge_installer.installed_ge_proton_path("GE-Proton11-19") is None


# ── pins ────────────────────────────────────────────────────────────────


def test_pins_cover_every_bundled_tool():
    binaries = host_arch.arm64_pins()["binaries"]
    for tool in ("legendary", "gogdl", "nile", "comet", "butler"):
        pin = binaries[tool]
        assert pin["url"].startswith("https://")
        assert len(pin["sha256"]) == 64
        assert len(pin["binary_sha256"]) == 64
    assert len(binaries["cabextract"]["source_sha256"]) == 64


def test_pins_match_upstream_x86_64_pins():
    """Fails after an upstream bump until arm64/update_pins.py is rerun."""
    script = Path(__file__).resolve().parents[2] / "arm64" / "update_pins.py"
    spec = importlib.util.spec_from_file_location("arm64_update_pins", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main(["--check"]) == 0


def test_bundled_binary_hash_follows_the_host(monkeypatch):
    x86 = binary_signatures._KNOWN_HASHES["legendary"]
    monkeypatch.setenv(host_arch.OVERRIDE_ENV, "x86_64")
    assert host_arch.bundled_binary_sha256("legendary", x86) == x86
    monkeypatch.setenv(host_arch.OVERRIDE_ENV, "aarch64")
    arm = host_arch.bundled_binary_sha256("legendary", x86)
    assert arm == host_arch.arm64_pins()["binaries"]["legendary"]["binary_sha256"] != x86
    # No pin: no reference at all rather than an x86_64 hash that cannot match.
    assert host_arch.bundled_binary_sha256("maxima-cli", "abc") == ""


def test_verify_bundled_binary_uses_the_arm64_hash(tmp_path, arm64):
    tool = tmp_path / "legendary"
    tool.write_bytes(b"not the pinned arm64 legendary")
    assert binary_signatures.verify_bundled_binary("legendary", str(tool)) is False


def test_chromium_pin_must_match_the_version():
    pinned = host_arch.arm64_pins()["chromium"]["version"]
    assert host_arch.arm64_chromium(pinned)["archive_dir"].endswith("-arm64_linux")
    assert host_arch.arm64_chromium("1.2.3.4") is None


def test_chrome_installer_downloads_the_arm64_build_on_arm64(monkeypatch):
    from unifideck.auth.edge_browser import chrome_installer

    try:
        monkeypatch.setenv(host_arch.OVERRIDE_ENV, "aarch64")
        importlib.reload(chrome_installer)
        assert chrome_installer.CHROME_URL.endswith("-arm64_linux.tar.xz")
        assert chrome_installer._ARCHIVE_DIR.endswith("-arm64_linux")
        assert host_arch.arm64_pins()["chromium"]["sha256"] == chrome_installer.CHROME_SHA256
        monkeypatch.setenv(host_arch.OVERRIDE_ENV, "x86_64")
        importlib.reload(chrome_installer)
        assert chrome_installer.CHROME_URL.endswith("-x86_64_linux.tar.xz")
    finally:
        monkeypatch.undo()
        importlib.reload(chrome_installer)


# ── updater and Vulkan ─────────────────────────────────────────────────


def test_updater_polls_the_fork_on_arm64(monkeypatch):
    monkeypatch.setenv(host_arch.OVERRIDE_ENV, "aarch64")
    assert host_arch.updater_api_url(_UPSTREAM_API).endswith("/LukeMech/unifideck-arm64/releases")
    monkeypatch.setenv(host_arch.OVERRIDE_ENV, "x86_64")
    assert host_arch.updater_api_url(_UPSTREAM_API) == _UPSTREAM_API


def test_arm64_release_tag_parses_as_its_version():
    assert updater._parse_version_from_tag("arm64-v0.8.1") == "0.8.1"
    assert updater._version_tuple(updater._parse_version_from_tag("arm64-v0.8.1")) == (0, 8, 1)


def test_no_32bit_vulkan_is_not_absent_on_arm64(monkeypatch, arm64):
    only_64 = vulkan.IcdRecord(manifest="freedreno_icd.aarch64.json", elf_class=2)
    monkeypatch.setattr(vulkan, "scan_icds", lambda: [only_64])
    assert vulkan.detect_32bit_vulkan().verdict is vulkan.Vulkan32.UNKNOWN
    monkeypatch.setenv(host_arch.OVERRIDE_ENV, "x86_64")
    assert vulkan.detect_32bit_vulkan().verdict is vulkan.Vulkan32.ABSENT
