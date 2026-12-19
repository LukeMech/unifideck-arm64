"""utils/arm64_pins.py — pinned arm64 downloads (GENERATED, do not edit by hand).

py_modules/unifideck/utils/arm64_pins.py

Written by ``arm64/update_pins.py`` from upstream's x86_64 pins. Read at
runtime through ``utils/host_arch.py`` and at build time by
``arm64/build-overrides.sh``. Plain literals only, so it loads without
importing the ``unifideck`` package.
"""

# entry-point: loaded by path (runpy) from host_arch.py and the build scripts

PINS = {
    "binaries": {
        "butler": {
            "binary_sha256": "b00251879cd88c0ab0c81b30688c909ec429da08999ec8901a3c30117570fe0c",
            "from_url": "https://broth.itch.zone/butler/linux-amd64/15.31.0/archive/default",
            "sha256": "2ffd4071dfa715024eedd2b4ac7406c1c7802452214d89a48496adb9c171b737",
            "url": "https://broth.itch.zone/butler/linux-arm64/15.31.0/archive/default",
        },
        "cabextract": {
            "binary_sha256": "",
            "source_sha256": "b5546db1155e4c718ff3d4b278573604f30dd64c3c5bfd4657cd089b823a3ac6",
            "source_url": "https://www.cabextract.org.uk/cabextract-1.11.tar.gz",
        },
        "comet": {
            "binary_sha256": "33c52a7f4747e4e3340b1de955683679e33d01ba1a4fd2f9d79d7eb4dc229fc8",
            "from_url": "https://github.com/imLinguin/comet/releases/download/v0.4.1/comet-x86_64-unknown-linux-gnu",
            "sha256": "33c52a7f4747e4e3340b1de955683679e33d01ba1a4fd2f9d79d7eb4dc229fc8",
            "url": "https://github.com/imLinguin/comet/releases/download/v0.4.1/comet-aarch64-unknown-linux-gnu",
        },
        "gogdl": {
            "binary_sha256": "c49e1519146523ec94f33e2d21eedcc9a167004d7da218621e6d5fb84a7a0f4c",
            "from_url": "https://github.com/Heroic-Games-Launcher/heroic-gogdl/releases/download/v1.3.0/gogdl_linux_x86_64",
            "sha256": "c49e1519146523ec94f33e2d21eedcc9a167004d7da218621e6d5fb84a7a0f4c",
            "url": "https://github.com/Heroic-Games-Launcher/heroic-gogdl/releases/download/v1.3.0/gogdl_linux_arm64",
        },
        "legendary": {
            "binary_sha256": "e28d4bed5d7635e22093d62ed4686a4d66e9c1d8bc4f1b731f834cd16d43c86a",
            "from_url": "https://github.com/Heroic-Games-Launcher/legendary/releases/download/0.20.43/legendary_linux_x86_64",
            "sha256": "e28d4bed5d7635e22093d62ed4686a4d66e9c1d8bc4f1b731f834cd16d43c86a",
            "url": "https://github.com/Heroic-Games-Launcher/legendary/releases/download/0.20.43/legendary_linux_arm64",
        },
        "nile": {
            "binary_sha256": "f5ba63cfeb415ec1f07a980d6a2bbcdf8fc11411e5fa224f838a88fe78ad0008",
            "from_url": "https://github.com/imLinguin/nile/releases/download/v1.1.2/nile_linux_x86_64",
            "sha256": "f5ba63cfeb415ec1f07a980d6a2bbcdf8fc11411e5fa224f838a88fe78ad0008",
            "url": "https://github.com/imLinguin/nile/releases/download/v1.1.2/nile_linux_arm64",
        },
    },
    "chromium": {
        "archive_dir": "ungoogled-chromium-156.0.8078.79-1-arm64_linux",
        "sha256": "f759d37ae119dd984ecc9398c4445ef8766476602e78c95628fe5cdc91b5a26e",
        "url": "https://github.com/ungoogled-software/ungoogled-chromium-portablelinux/releases/download/156.0.8078.79-1/ungoogled-chromium-156.0.8078.79-1-arm64_linux.tar.xz",
        "version": "156.0.8078.79",
    },
    "updater_repo": "LukeMech/unifideck-arm64",
}
