#!/usr/bin/env python3
"""arm64/update_pins.py — refresh the arm64 download pins from upstream's x86_64 ones.

Upstream pins every download it bundles or fetches for x86_64 (the store
CLIs and butler in ``build-plugin.sh``, the browser in ``chrome_installer``).
Each of them publishes an arm64 build of the very same release, so the arm64
pin is derived from the x86_64 one by a fixed name substitution and hashed
here. The result lives in ``py_modules/unifideck/utils/arm64_pins.py``, read
both by the plugin at runtime (``utils/host_arch.py``) and by
``arm64/build-overrides.sh`` at build time.

After merging upstream, run this and commit the pins file if it changed:

    python3 arm64/update_pins.py            # refresh stale pins (network)
    python3 arm64/update_pins.py --check    # exit 1 if any pin is stale (offline)
    python3 arm64/update_pins.py --force    # re-hash everything

A pin is stale when the x86_64 URL or browser version it was derived from is
no longer the one upstream uses. Hashes come from GitHub's own asset digest
when it publishes one, otherwise from downloading the file. Stdlib only.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import runpy
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = REPO / "build-plugin.sh"
CHROME_INSTALLER = REPO / "py_modules/unifideck/auth/edge_browser/chrome_installer.py"
PINS_FILE = REPO / "py_modules/unifideck/utils/arm64_pins.py"

#: tool -> (build-plugin.sh variable, [(x86_64 spelling, arm64 spelling)]).
DERIVED_BINARIES: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "legendary": ("LEGENDARY_URL", [("legendary_linux_x86_64", "legendary_linux_arm64")]),
    "gogdl": ("GOGDL_URL", [("gogdl_linux_x86_64", "gogdl_linux_arm64")]),
    "nile": ("NILE_URL", [("nile_linux_x86_64", "nile_linux_arm64")]),
    "comet": ("COMET_URL", [("comet-x86_64-unknown-linux-gnu", "comet-aarch64-unknown-linux-gnu")]),
    "butler": ("BUTLER_URL", [("/linux-amd64/", "/linux-arm64/")]),
}
#: Archives whose shipped executable is pinned separately (``binary_sha256``).
ARCHIVE_MEMBER = {"butler": "butler"}

CHROMIUM_REPO = "ungoogled-software/ungoogled-chromium-portablelinux"

#: Entries this script never derives; kept verbatim from the current pins.
STATIC_DEFAULTS: dict[str, Any] = {
    "updater_repo": "LukeMech/unifideck-arm64",
    "cabextract": {
        # Built from source on the arm64 runner (bundled libmspack, static),
        # so the executable has no fixed hash and is not runtime-pinned.
        "source_url": "https://www.cabextract.org.uk/cabextract-1.11.tar.gz",
        "source_sha256": "b5546db1155e4c718ff3d4b278573604f30dd64c3c5bfd4657cd089b823a3ac6",
        "binary_sha256": "",
    },
}

HEADER = '''"""utils/arm64_pins.py — pinned arm64 downloads (GENERATED, do not edit by hand).

py_modules/unifideck/utils/arm64_pins.py

Written by ``arm64/update_pins.py`` from upstream's x86_64 pins. Read at
runtime through ``utils/host_arch.py`` and at build time by
``arm64/build-overrides.sh``. Plain literals only, so it loads without
importing the ``unifideck`` package.
"""

# entry-point: loaded by path (runpy) from host_arch.py and the build scripts

'''


class PinError(RuntimeError):
    """Upstream changed something this script cannot derive from."""


def _shell_var(text: str, name: str) -> str:
    match = re.search(rf'^{name}="([^"]+)"', text, re.MULTILINE)
    if not match:
        raise PinError(f"{name} not found in build-plugin.sh")
    return match.group(1)


def _substitute(url: str, pairs: list[tuple[str, str]], tool: str) -> str:
    for old, new in pairs:
        if old not in url:
            raise PinError(
                f"{tool}: {url!r} no longer contains {old!r}; update arm64/update_pins.py"
            )
        url = url.replace(old, new)
    return url


def upstream_sources() -> dict[str, Any]:
    """The x86_64 URLs / browser version upstream uses right now, and their arm64 twins."""
    build = BUILD_SCRIPT.read_text(encoding="utf-8")
    binaries = {}
    for tool, (var, pairs) in DERIVED_BINARIES.items():
        x86_url = _shell_var(build, var)
        binaries[tool] = {"from_url": x86_url, "url": _substitute(x86_url, pairs, tool)}

    chrome = CHROME_INSTALLER.read_text(encoding="utf-8")
    version = re.search(r'^CHROME_VERSION = "([^"]+)"', chrome, re.MULTILINE)
    release = re.search(r'^_RELEASE = f"\{CHROME_VERSION\}(-[^"]*)"', chrome, re.MULTILINE)
    archive = re.search(
        r'^_ARCHIVE_DIR = f"ungoogled-chromium-\{_RELEASE\}-x86_64_linux"', chrome, re.MULTILINE
    )
    if not (version and release and archive and CHROMIUM_REPO in chrome):
        raise PinError(
            "chrome_installer.py no longer matches the expected layout; update arm64/update_pins.py"
        )
    tag = f"{version.group(1)}{release.group(1)}"
    archive_dir = f"ungoogled-chromium-{tag}-arm64_linux"
    chromium = {
        "version": version.group(1),
        "archive_dir": archive_dir,
        "url": f"https://github.com/{CHROMIUM_REPO}/releases/download/{tag}/{archive_dir}.tar.xz",
    }
    return {"binaries": binaries, "chromium": chromium}


def load_pins() -> dict[str, Any]:
    if not PINS_FILE.is_file():
        return {}
    pins = runpy.run_path(str(PINS_FILE)).get("PINS")
    return pins if isinstance(pins, dict) else {}


def stale_entries(pins: dict[str, Any], sources: dict[str, Any]) -> list[str]:
    """Names of pins that no longer match upstream (or are incomplete)."""
    stale = []
    for tool, src in sources["binaries"].items():
        have = pins.get("binaries", {}).get(tool, {})
        if (
            have.get("from_url") != src["from_url"]
            or not have.get("sha256")
            or not have.get("binary_sha256")
        ):
            stale.append(tool)
    have = pins.get("chromium", {})
    if have.get("version") != sources["chromium"]["version"] or not have.get("sha256"):
        stale.append("chromium")
    return stale


# ── hashing ────────────────────────────────────────────────────────────


def _request(url: str, accept: str | None = None) -> urllib.request.Request:
    headers = {"User-Agent": "unifideck-arm64-pins"}
    if accept:
        headers["Accept"] = accept
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    return urllib.request.Request(url, headers=headers)


def github_digest(url: str) -> str | None:
    """GitHub's own sha256 for a release asset URL, if it publishes one."""
    match = re.match(r"https://github\.com/([^/]+/[^/]+)/releases/download/([^/]+)/([^/]+)$", url)
    if not match:
        return None
    repo, tag, name = match.groups()
    api = f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
    try:
        with urllib.request.urlopen(
            _request(api, "application/vnd.github+json"), timeout=60
        ) as resp:
            release = json.load(resp)
    except (urllib.error.URLError, OSError, ValueError) as e:
        # Rate limit or API hiccup: hashing the download gives the same answer.
        print(f"    GitHub API unavailable ({e}); hashing the download instead")
        return None
    for asset in release.get("assets", []):
        digest = asset.get("digest") or ""
        if asset.get("name") == name and digest.startswith("sha256:"):
            return digest.split(":", 1)[1]
    return None


def download(url: str) -> bytes:
    with urllib.request.urlopen(_request(url), timeout=600) as resp:
        return resp.read()


def hash_binary(tool: str, url: str) -> tuple[str, str]:
    """(sha256 of the download, sha256 of the executable that ships)."""
    member = ARCHIVE_MEMBER.get(tool)
    if member is None:
        digest = github_digest(url) or hashlib.sha256(download(url)).hexdigest()
        return digest, digest
    blob = download(url)
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        inner = zf.read(member)
    return hashlib.sha256(blob).hexdigest(), hashlib.sha256(inner).hexdigest()


def hash_chromium(url: str) -> str:
    return github_digest(url) or hashlib.sha256(download(url)).hexdigest()


# ── output ─────────────────────────────────────────────────────────────


def _literal(value: Any, indent: int = 0) -> str:
    """``value`` as a Python literal laid out the way ``ruff format`` would."""
    if isinstance(value, str):
        return json.dumps(value)
    if not isinstance(value, dict):
        raise PinError("pins must hold only strings and dicts")
    pad = " " * (indent + 4)
    items = "".join(
        f"{pad}{json.dumps(key)}: {_literal(value[key], indent + 4)},\n" for key in sorted(value)
    )
    return "{\n" + items + " " * indent + "}"


def write_pins(pins: dict[str, Any]) -> None:
    PINS_FILE.write_text(f"{HEADER}PINS = {_literal(pins)}\n", encoding="utf-8", newline="\n")


def refresh(pins: dict[str, Any], sources: dict[str, Any], targets: list[str]) -> dict[str, Any]:
    binaries = dict(pins.get("binaries", {}))
    for tool, src in sources["binaries"].items():
        if tool not in targets:
            continue
        print(f"  hashing {tool}: {src['url']}")
        sha256, binary_sha256 = hash_binary(tool, src["url"])
        binaries[tool] = {**src, "sha256": sha256, "binary_sha256": binary_sha256}
    binaries["cabextract"] = binaries.get("cabextract") or STATIC_DEFAULTS["cabextract"]

    chromium = pins.get("chromium", {})
    if "chromium" in targets:
        src = sources["chromium"]
        print(f"  hashing chromium: {src['url']}")
        chromium = {**src, "sha256": hash_chromium(src["url"])}

    return {
        "updater_repo": pins.get("updater_repo") or STATIC_DEFAULTS["updater_repo"],
        "binaries": binaries,
        "chromium": chromium,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only report stale pins (exit 1)")
    parser.add_argument("--force", action="store_true", help="re-hash every pin")
    args = parser.parse_args(argv)

    try:
        sources = upstream_sources()
    except PinError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    pins = load_pins()
    stale = stale_entries(pins, sources)
    if args.check:
        if stale:
            print("stale arm64 pins: " + ", ".join(stale) + " (run arm64/update_pins.py)")
            return 1
        print("arm64 pins are up to date")
        return 0

    targets = [*sources["binaries"], "chromium"] if args.force else stale
    if not targets:
        print("arm64 pins are up to date")
        return 0
    print("refreshing arm64 pins: " + ", ".join(targets))
    write_pins(refresh(pins, sources, targets))
    print(f"wrote {PINS_FILE.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
