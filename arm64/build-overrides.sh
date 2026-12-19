# shellcheck shell=bash
# arm64/build-overrides.sh — arm64 (aarch64) build of the plugin.
#
# Sourced by build-plugin.sh right before `main` runs, so every variable and
# function defined above that line can be replaced here without touching the
# upstream script beyond its one-line hook. That keeps upstream merges clean.
#
# The target is UNIFIDECK_TARGET_ARCH, defaulting to this machine's arch, so a
# build on an aarch64 host (the GitHub ubuntu-24.04-arm runner, or Armada OS
# itself) is an arm64 build and a build on x86_64 is untouched upstream. It
# must run ON aarch64: the build validates each downloaded tool by executing it.
#
# What changes for arm64:
#   * the store CLIs, comet and butler come from the same upstream releases'
#     arm64 assets, pinned in py_modules/unifideck/utils/arm64_pins.py
#     (refreshed by arm64/update_pins.py) and checked here by sha256;
#   * cabextract is built from its pinned source (no permanent arm64 binary
#     exists that needs only libc);
#   * Python wheels are vendored for manylinux2014_aarch64;
#   * the staged package.json's remote_binary entries name the arm64 assets;
#   * the Decky CLI's builder image is amd64-only, so the local
#     (container-less) build path is used;
#   * the zip is named unifideck-arm64.<mode>.<version>.zip.

_ARM64_PINS="$SCRIPT_DIR/py_modules/unifideck/utils/arm64_pins.py"

UNIFIDECK_TARGET_ARCH="${UNIFIDECK_TARGET_ARCH:-$(uname -m)}"
case "$UNIFIDECK_TARGET_ARCH" in
    aarch64|arm64) UNIFIDECK_TARGET_ARCH=aarch64 ;;
    x86_64|amd64) UNIFIDECK_TARGET_ARCH=x86_64 ;;
    *)
        log_error "Unsupported UNIFIDECK_TARGET_ARCH: $UNIFIDECK_TARGET_ARCH"
        exit 1
        ;;
esac

if [ "$UNIFIDECK_TARGET_ARCH" = aarch64 ] && [ "$(uname -m)" != aarch64 ]; then
    log_error "An arm64 build must run on an aarch64 host (it executes each"
    log_error "  downloaded tool to validate it). Use the arm64 GitHub workflow"
    log_error "  (.github/workflows/arm64-release.yml) or build on the device."
    exit 1
fi

# Native modules vendored for one arch must not survive into a build for the
# other: pip only replaces the packages it reinstalls, and the cffi backend
# step keeps any _cffi_backend.*.so it already finds. Runs for both targets.
_arm64_reset_vendored_natives() {
    local stamp="$SCRIPT_DIR/.cache/target-arch" previous
    previous=$(cat "$stamp" 2>/dev/null || true)
    if [ -n "$previous" ] && [ "$previous" != "$UNIFIDECK_TARGET_ARCH" ]; then
        log_warn "Target arch changed ($previous -> $UNIFIDECK_TARGET_ARCH): dropping vendored native modules"
        find "$SCRIPT_DIR/py_modules" -name '*.so' -type f \
            -not -path "$SCRIPT_DIR/py_modules/unifideck/*" -delete
        rm -f "$SCRIPT_DIR/.cache/cffi-backend-version"
        rm -rf "$SCRIPT_DIR/bin/butler" "$SCRIPT_DIR/bin/cabextract"
        rm -f "$SCRIPT_DIR"/bin/*.url
    fi
    mkdir -p "$SCRIPT_DIR/.cache"
    printf '%s\n' "$UNIFIDECK_TARGET_ARCH" > "$stamp"
}
[ "$INSTALL_AFTER" = "quick-install" ] || _arm64_reset_vendored_natives

if [ "$UNIFIDECK_TARGET_ARCH" != aarch64 ]; then
    return 0
fi

if [ "$PUSH_DEV_RELEASE" = "1" ]; then
    log_error "'push' publishes to upstream's dev release flow; arm64 builds are"
    log_error "  published by .github/workflows/arm64-release.yml instead."
    exit 1
fi

# _arm64_pin binaries legendary url  ->  prints PINS["binaries"]["legendary"]["url"]
_arm64_pin() {
    python3 -I - "$_ARM64_PINS" "$@" <<'PY'
import runpy, sys
value = runpy.run_path(sys.argv[1])["PINS"]
for key in sys.argv[2:]:
    value = value[key]
print(value)
PY
}

if ! python3 -I "$SCRIPT_DIR/arm64/update_pins.py" --check; then
    log_error "arm64 pins are stale against upstream's x86_64 pins."
    log_error "  Run: python3 arm64/update_pins.py   (then commit the pins file)"
    exit 1
fi

LEGENDARY_URL=$(_arm64_pin binaries legendary url)
GOGDL_URL=$(_arm64_pin binaries gogdl url)
NILE_URL=$(_arm64_pin binaries nile url)
COMET_URL=$(_arm64_pin binaries comet url)
BUTLER_URL=$(_arm64_pin binaries butler url)
BUTLER_SHA256=$(_arm64_pin binaries butler sha256)
CABEXTRACT_SRC_URL=$(_arm64_pin binaries cabextract source_url)
CABEXTRACT_SRC_SHA256=$(_arm64_pin binaries cabextract source_sha256)
CABEXTRACT_URL="$CABEXTRACT_SRC_URL#aarch64-static"   # build stamp, not a download

DECK_PLATFORM_TAG="manylinux2014_aarch64"

ZIP_NAME="${ZIP_NAME/#unifideck./unifideck-arm64.}"
OUTPUT_FILE="$OUTPUT_DIR/$ZIP_NAME"

log_info "arm64 build: aarch64 tools, $DECK_PLATFORM_TAG wheels -> $ZIP_NAME"

# Rename an already-defined function so a replacement can call the original.
_arm64_wrap() {
    eval "$(declare -f "$1" | sed "1s/^$1 /_upstream_$1 /")"
}

# prebuild_binaries never checks the store CLIs' hashes itself (upstream
# relies on the Decky CLI doing it), and the arm64 build skips that CLI.
_arm64_wrap prebuild_binaries
prebuild_binaries() {
    _upstream_prebuild_binaries "$@"
    local tool want have failed=0
    for tool in legendary gogdl nile comet; do
        want=$(_arm64_pin binaries "$tool" sha256)
        have=$(sha256sum "$SCRIPT_DIR/bin/$tool" 2>/dev/null | cut -d' ' -f1)
        if [ "$want" != "$have" ]; then
            log_error "$tool: sha256 ${have:-missing} != pinned arm64 $want"
            failed=1
        fi
    done
    [ "$failed" = 0 ] || exit 1
    log_success "arm64 tools verified against arm64_pins.py"
}

# cabextract from pinned source with its bundled libmspack, linked statically
# so it needs nothing from the host. Same destination and stamp convention as
# upstream's _prebuild_cabextract.
_prebuild_cabextract() {
    local dest="$SCRIPT_DIR/bin/cabextract" stamp="$SCRIPT_DIR/bin/cabextract.url"
    log_info "Checking cabextract (arm64, from source)..."
    if [ -x "$dest/cabextract" ] && [ "$(cat "$stamp" 2>/dev/null)" = "$CABEXTRACT_URL" ]; then
        log_success "cabextract up to date (cached)"
        return 0
    fi
    local tmp; tmp=$(mktemp -d)
    if ! curl -fsSL "$CABEXTRACT_SRC_URL" -o "$tmp/src.tar.gz"; then
        log_error "cabextract: source download failed"
        rm -rf "$tmp"; exit 1
    fi
    if [ "$(sha256sum "$tmp/src.tar.gz" | cut -d' ' -f1)" != "$CABEXTRACT_SRC_SHA256" ]; then
        log_error "cabextract: source checksum mismatch"
        rm -rf "$tmp"; exit 1
    fi
    tar -xzf "$tmp/src.tar.gz" -C "$tmp"
    local src; src=$(find "$tmp" -mindepth 1 -maxdepth 1 -type d -name 'cabextract-*' | head -1)
    if ! (cd "$src" && ./configure --quiet LDFLAGS=-static >/dev/null \
            && make -s -j"$(nproc)" >/dev/null && strip cabextract); then
        log_error "cabextract: build failed"
        rm -rf "$tmp"; exit 1
    fi
    if ! "$src/cabextract" --version > /dev/null 2>&1; then
        log_error "cabextract: built binary failed validation"
        rm -rf "$tmp"; exit 1
    fi
    rm -rf "$dest"
    mkdir -p "$dest"
    mv "$src/cabextract" "$dest/cabextract"
    printf '%s\n' "$CABEXTRACT_URL" > "$stamp"
    rm -rf "$tmp"
    log_success "cabextract built from source (static aarch64)"
}

# The shipped package.json names the binaries actually bundled.
_arm64_wrap _stage_plugin_files
_stage_plugin_files() {
    _upstream__stage_plugin_files "$@"
    python3 -I - "$1/package.json" "$_ARM64_PINS" <<'PY'
import json, runpy, sys
pkg_path, pins_path = sys.argv[1], sys.argv[2]
binaries = runpy.run_path(pins_path)["PINS"]["binaries"]
with open(pkg_path) as fh:
    pkg = json.load(fh)
for entry in pkg.get("remote_binary") or []:
    pin = binaries.get(entry["name"])
    if pin and pin.get("url") and pin.get("sha256"):
        entry["url"], entry["sha256hash"] = pin["url"], pin["sha256"]
with open(pkg_path, "w") as fh:
    json.dump(pkg, fh, indent=2)
    fh.write("\n")
PY
}

# The Decky CLI builder image (ghcr.io/steamdeckhomebrew/builder) is amd64
# only; build_local does the same packaging without a container.
check_container_engine() { return 1; }
