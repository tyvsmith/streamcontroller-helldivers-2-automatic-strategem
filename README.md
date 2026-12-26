# HELLDIVERS 2 automatic stratagems

Standalone StreamController plugin for Linux. The companion captures a Gamescope frame or screenshot. [hd2-stratagem-util](https://github.com/tyvsmith/hd2-stratagem-util) builds a catalog from the Steam installation and scans the image locally. The original HELLDIVERS 2 plugin is optional and can coexist.

## Install

1. Run `tools/build-standalone` with the Go repo next to this checkout, or set `HD2_CLI` to an existing Linux executable.
2. Quit StreamController. Back up the existing companion outside the plugins directory. Copy `dist/net_ty_helldivers_2_companion` into StreamController’s data/plugins folder.
3. Restart StreamController. Open **HELLDIVERS 2 Companion** settings and check **Scanner setup**. Use **Refresh catalog** after a game update.

The Flatpak uses `flatpak-spawn --host` to run the packaged CLI for Steam access. Image matching runs inside the sandbox against the private catalog. StreamController supplies Pillow and evdev. Keyboard input requires writable /dev/uinput.

## Use

- Tap **Automatic Stratagem Scanner** to scan the current group. Hold to clear.
- Tap **Automatic Stratagem** to execute its assignment or scan an empty slot. Hold to rescan. Configure groups, positions and color filters in action settings.
- Tap **Automatic Stratagem Page** to create or reopen a cached page. Hold to regenerate. Use **Back** to return.
- Use **Stratagem Hero** to toggle modifier-free input. The companion has its own direction, modifier, delay and label settings.
- Choose Automatic, Gamescope or Screenshot in action settings. Configure the screenshot key or script, folder, cleanup and worker count in plugin settings.

Use a centered, full game frame with the loadout or expanded mission HUD open. Only the primary player is scanned. Entries without icons or directions stay unassigned. Existing companion action IDs and pages remain valid. Rescan after upgrading if an old catalog ID has changed. Replace any original Hero toggle with the companion toggle.

To export a fixed page, run `python scan.py --capture hud.jpg --output page.json` from the built plugin. Import the JSON into StreamController.

## Verify

Build or copy the CLI into the repository root, set `HD2_CATALOG` to a generated catalog directory, then run `python -m unittest discover` and `python tools/fixture-smoke.py` with Pillow, evdev and loguru installed. The fixture checks calibration on one saved HUD. Game assets and the executable stay out of Git.

For upgrades, `python tools/migrate-feature.py --data /path/to/data` previews copying input preferences and moving embedded automatic actions. Quit StreamController and add `--apply` to back up and apply those changes. Ordinary and custom buttons owned by the original plugin still need their owner. Store updates from main replace a local build.
