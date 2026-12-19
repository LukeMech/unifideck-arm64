"""utils/host_arch.py — which CPU this host has, and what that changes.

py_modules/unifideck/utils/host_arch.py

Part of the arm64 port (Armada OS on Snapdragon handhelds, and any other
aarch64 Linux running Decky natively). On arm64 the plugin backend, the
system ``python3`` that runs the launcher, umu-run and the Proton it starts
are all native aarch64, so three things must follow the host instead of
assuming x86_64:

* which GE-Proton build is downloaded (GE publishes ``<tag>-aarch64.tar.gz``
  next to ``<tag>-x86_64.tar.gz``);
* which Proton trees are usable at all: umu-launcher picks the Steam Runtime
  from the tool's own ``toolmanifest.vdf``, and on arm64 it can only run a
  tool built for arm64 (``steamrt4-arm64``), never an x86_64 one;
* which SHA-256 a bundled binary or the downloaded browser must have
  (:mod:`unifideck.utils.arm64_pins`).

Every helper here is a no-op on x86_64, so behaviour on SteamOS, Bazzite and
CachyOS is exactly what it was before the port. Stdlib only and never raises:
imported by the Decky backend and by the out-of-process launcher under the
system Python.
"""

from __future__ import annotations

import functools
import logging
import os
import platform
import runpy
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

X86_64 = "x86_64"
AARCH64 = "aarch64"

#: Debug / test override for the detected machine (``aarch64`` or ``x86_64``).
OVERRIDE_ENV = "UNIFIDECK_HOST_ARCH"

_ALIASES = {"amd64": X86_64, "x64": X86_64, "arm64": AARCH64}

# ELF e_machine values for the architectures a Proton tree can be built for.
_ELF_MAGIC = b"\x7fELF"
_E_MACHINE = {0x03: "i386", 0x28: "arm", 0x3E: X86_64, 0xB7: AARCH64}

_PINS_FILE = Path(__file__).with_name("arm64_pins.py")


def normalize(name: str) -> str:
    """Canonical spelling of an architecture name (``arm64`` -> ``aarch64``)."""
    lowered = (name or "").strip().lower()
    return _ALIASES.get(lowered, lowered)


def machine() -> str:
    """The host CPU architecture, canonicalised (``x86_64`` / ``aarch64``)."""
    return normalize(os.environ.get(OVERRIDE_ENV) or platform.machine())


def is_arm64() -> bool:
    """True on an aarch64 host."""
    return machine() == AARCH64


def elf_machine(path: Path | str) -> str | None:
    """The architecture an ELF file was built for, or None if not readable ELF."""
    try:
        with Path(path).open("rb") as f:
            header = f.read(20)
    except OSError:
        return None
    if len(header) < 20 or not header.startswith(_ELF_MAGIC):
        return None
    code = int.from_bytes(header[18:20], "little" if header[5] == 1 else "big")
    return _E_MACHINE.get(code, f"elf-machine-{code:#x}")


def foreign_binary_problem(path: Path | str) -> str | None:
    """Why ``path`` cannot run natively on this arm64 host, or None.

    Only an arm64 host ever gets an answer: x86_64 hosts keep their old
    behaviour (and legitimately run i386 loaders of older Protons). A file
    that is not readable ELF (a script, a missing file) is never a problem
    here; the caller's own checks own those cases.
    """
    if not is_arm64():
        return None
    arch = elf_machine(path)
    if arch is None or arch == AARCH64:
        return None
    return f"built for {arch}, but this host is {AARCH64}"


def arm64_ge_tarball(urls: dict[str, Any], tag: str | None = None) -> str | None:
    """The GE-Proton aarch64 tarball URL among a release's assets, or None.

    ``urls`` maps asset name -> download URL. The exact ``<tag>-aarch64``
    name wins; any other aarch64/arm64 ``.tar.gz`` is the fallback. An
    x86_64 or unsuffixed build is never returned: umu cannot run it here.
    """
    if tag:
        for expected in (f"{tag}-aarch64.tar.gz", f"{tag}-arm64.tar.gz"):
            if urls.get(expected):
                return str(urls[expected])
    for name, url in sorted(urls.items()):
        if url and name.endswith(("-aarch64.tar.gz", "-arm64.tar.gz")):
            return str(url)
    return None


@functools.cache
def arm64_pins() -> dict[str, Any]:
    """The arm64 pins (``arm64_pins.PINS``), or ``{}`` if they cannot be read.

    Loaded with ``runpy`` from the file beside this one, so the build script
    can read the very same file without importing the ``unifideck`` package.
    """
    try:
        pins = runpy.run_path(str(_PINS_FILE)).get("PINS")
    except Exception:
        logger.warning("[host_arch] arm64 pins unreadable at %s", _PINS_FILE, exc_info=True)
        return {}
    return pins if isinstance(pins, dict) else {}


def bundled_binary_sha256(tool: str, x86_64_hash: str) -> str:
    """The SHA-256 the bundled ``bin/<tool>`` must have on this host.

    ``x86_64_hash`` on x86_64. On arm64 the pinned arm64 hash, or ``""``
    (no reference, so the caller skips the check) for a tool with no pin,
    rather than an x86_64 hash that could never match.
    """
    if not is_arm64():
        return x86_64_hash
    entry = arm64_pins().get("binaries", {}).get(tool, {})
    return str(entry.get("binary_sha256") or "")


def updater_api_url(default: str) -> str:
    """The GitHub releases API the in-app updater polls on this host.

    ``default`` (upstream) on x86_64. On arm64 the fork that publishes the
    arm64 builds, so "update" never installs an x86_64 zip over this one.
    """
    repo = arm64_pins().get("updater_repo") if is_arm64() else None
    return f"https://api.github.com/repos/{repo}/releases" if repo else default


def arm64_chromium(version: str) -> dict[str, str] | None:
    """The pinned arm64 browser build for ``version``: url, sha256, archive_dir.

    None when no pin matches ``version`` (an upstream browser bump that the
    pins were not refreshed for): the caller then keeps the x86_64 build,
    which still runs through FEX, and the error below says how to fix it.
    """
    entry = arm64_pins().get("chromium", {})
    if entry.get("version") != version:
        logger.error(
            "[host_arch] no arm64 browser pin for %s (pinned: %s); run arm64/update_pins.py",
            version,
            entry.get("version") or "none",
        )
        return None
    keys = ("url", "sha256", "archive_dir")
    if not all(entry.get(key) for key in keys):
        return None
    return {key: str(entry[key]) for key in keys}
