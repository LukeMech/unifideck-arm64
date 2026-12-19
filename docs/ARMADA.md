# Unifideck on Armada OS (arm64)

This fork builds Unifideck natively for **arm64 (aarch64)**. It targets
[Armada OS](https://armadaos.dev/) on Snapdragon handhelds (Retroid Pocket 6
and similar) and any other arm64 Linux that runs Decky Loader natively. Each
build is the upstream plugin with a thin arm64 layer on top, so syncing with
upstream stays a plain merge.

## Install

**From a custom Decky store** built with
[decky-plugin-store](https://github.com/LukeMech/decky-plugin-store). Add this
to its `plugins_config.toml`:

```toml
[[github]]
repo = "LukeMech/unifideck-arm64"
```

Each upstream version is published once, as a normal release tagged
`arm64-v<version>` (for example `arm64-v0.8.1`). The store lists it under
the same version number as upstream.

**From a zip.** Download `Unifideck-arm64-v<version>.zip` from this
repository's Releases, then in Decky go to Settings > Developer > Install
Plugin from ZIP.

Do not install upstream's zip on arm64. Its bundled tools and compiled
Python modules are x86_64, so the backend's dependencies fail to import
under arm64 Decky and the stores do not work. The in-app "update" button is
fine: on arm64 it checks this fork's releases, not upstream's.

## What is different on arm64

| Area | Upstream (x86_64) | This build (arm64) |
| --- | --- | --- |
| Plugin backend modules (aiohttp, cryptography, ...) | `manylinux2014_x86_64` wheels | `manylinux2014_aarch64` wheels for Decky's Python 3.11 and 3.14 |
| legendary, gogdl, nile, comet, butler | x86_64 release assets | arm64 assets of the same versions, sha256-pinned |
| cabextract (for winetricks) | Arch x86_64 package | built from pinned source, static aarch64 |
| Default Proton | latest GE-Proton x86_64 | latest GE-Proton **aarch64** (`<tag>-aarch64.tar.gz`) |
| umu runtime | sniper / steamrt4 | `steamrt4-arm64`, chosen by umu from the Proton's manifest |
| Sign-in browser | ungoogled-chromium x86_64 | ungoogled-chromium arm64, same release |
| In-app updater | upstream releases | this fork's releases |

Nothing changes on x86_64. Every arm64 code path is gated on the host CPU,
so this fork still behaves exactly like upstream on a Steam Deck.

## Proton on Armada

Unifideck picks a game's Proton in the same order as upstream: the game's
Steam setting, then its saved choice, then the Unifideck default, then
Steam's global default. If none is set, it uses the latest GE-Proton.
On arm64 it only accepts arm64 Proton builds, because umu-launcher cannot
run an x86_64 Proton there. Builds that work:

- **GE-Proton aarch64.** The default; downloaded automatically.
- **Proton 11.0 CachyOS (ARM64)** (`proton-cachyos-11.0-arm64`). Ships with
  Armada in `/usr/share/steam/compatibilitytools.d`.
- **Armada Proton** (`armada-proton`). From Armada Store.
- **Proton Experimental** or another Valve Proton, when Armada's arm64 Steam
  client installed its arm64 build. Its `files/bin` links to `bin-arm64`.

If you pick an x86_64 Proton (for example a GE-Proton x86_64 build from
ProtonUp-Qt), the launch stops with "chosen Proton … is incomplete". The log
says why, e.g. `built for x86_64, but this host is aarch64`. Switch the game
to one of the builds above.

Windows games themselves are x86 and run through FEX inside the arm64
Proton (arm64ec / wow64). You do not need to configure FEX for Unifideck.

## Armada integration

- **Launch options.** Armada Control prefixes every shortcut's launch
  options with `/usr/libexec/armada/armada-game-launch %command%`. Unifideck
  finds its shortcuts by the `store:id` token and keeps everything around
  it, so this works as-is. Per-game FEX, Turnip and performance settings
  from Armada Control apply to Unifideck games too.
- **Native Linux games.** x86_64 Linux games (some GOG and itch.io titles)
  run through Armada's system-wide FEX (binfmt), like any other x86 binary.

## Known limitations

- **Xbox PC games** (the xodus backend) are x86_64-only upstream and stay
  unavailable. Xbox Cloud Gaming (xCloud) works.
- **EA games** need `maxima-cli`. Upstream builds it outside this repository
  and no arm64 build exists, so EA is unavailable.
- **Easy Anti-Cheat / BattlEye** have no arm64 runtime. Games that require
  them online will not start; Armada Proton lets some run offline.
- **Battle.net** skips the 32-bit Vulkan driver warning on arm64. arm64
  Proton runs 32-bit code through wow64 on the 64-bit driver, so the warning
  would be wrong there.
- **Performance.** x86 Windows games are translated by FEX. Expect lower
  performance than native x86 hardware, and compare Proton builds per game.

## Maintaining the fork

The arm64 layer is kept separate from upstream code:

- New files: `arm64/` (build overrides and the pin generator),
  `py_modules/unifideck/utils/host_arch.py`,
  `py_modules/unifideck/utils/arm64_pins.py` (generated),
  `tests/unit/test_arm64_port.py`, `.github/workflows/arm64-release.yml`,
  and this page.
- Upstream files touched: about one marked line each, all tagged
  `# arm64 port`. One hook in `build-plugin.sh`, plus small edits to
  `ge_installer.py`, `binary_signatures.py`, `chrome_installer.py`,
  `vulkan.py` and `updater/service.py`.

To take an upstream update:

1. Sync or merge upstream into `staging`.
2. Run `python3 arm64/update_pins.py`. If upstream bumped a bundled tool or
   the browser, this re-derives and re-hashes the arm64 pins. Commit
   `py_modules/unifideck/utils/arm64_pins.py` if it changed.
3. Push. The **arm64 build (Armada OS)** workflow builds on a native arm64
   runner and checks the package. If upstream's version is new, it
   publishes the `arm64-v<version>` release that your store picks up.
   If that version is already released, the push only builds and tests.

An arm64-only fix on an unchanged upstream version reaches the store only
with the next upstream version, because the store keys builds by version
number. To replace a broken build of the current version, run the workflow
manually with **replace** ticked. That fixes zip downloads, but a store
that has already picked up the version keeps its copy.

If you skip step 2 after a tool bump, the workflow fails at
"Check arm64 pins against upstream" and tells you to run it. It never ships
stale or mismatched binaries.

To build on the device itself (arm64 Linux with node, pnpm, gcc, make, zip
and Python 3 with pip), run `./build-plugin.sh prod`. On an aarch64 host the
arm64 overrides apply automatically; on x86_64 they do nothing.
