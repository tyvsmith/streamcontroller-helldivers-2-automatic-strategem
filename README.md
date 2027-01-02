# HELLDIVERS 2 automatic stratagems

Standalone StreamController plugin for Linux. The companion captures a Gamescope frame or screenshot. [hd2-stratagem-util](https://github.com/tyvsmith/hd2-stratagem-util) builds a catalog from the Steam installation and scans the image locally. The original HELLDIVERS 2 plugin is optional and can coexist.

## Install

1. Run `tools/build-standalone` with the Go repo next to this checkout, or set `HD2_CLI` to an existing Linux executable. Keep its matching `LICENSE`, `NOTICE` and `THIRD_PARTY_NOTICES.txt` beside it or point `HD2_GO_SOURCE` at their directory.
2. Quit StreamController. Back up the existing companion outside the plugins directory. Copy `dist/net_ty_helldivers_2_companion` into StreamController’s data/plugins folder.
3. Restart StreamController. Open **HELLDIVERS 2 Companion** settings and check **Scanner setup**.

The companion checks for game and community catalog updates in the background at startup and every three hours. The CLI checks the feed once a day, after game updates or on retry. **Scanner setup** lists missing icons or codes and shows source warnings. **Refresh catalog** forces a community check. Scans use the local catalog.

The Flatpak uses `flatpak-spawn --host` to run the packaged CLI for Steam access. Image matching runs inside the sandbox against the private catalog. StreamController supplies Pillow and evdev. Keyboard input requires writable /dev/uinput.

## Use

- Tap **Automatic Stratagem Scanner** to scan the current group. Hold to clear.
- Tap **Automatic Stratagem** to execute its assignment or scan an empty slot. Hold to rescan. Configure groups, positions and color filters in action settings.
- Tap **Automatic Stratagem Page** to create or reopen a cached page. Hold to regenerate. Use **Back** to return.
- Use **Stratagem Hero** to toggle modifier-free input. The companion has its own direction, modifier, delay and label settings.
- Choose Automatic, Gamescope or Screenshot in action settings. Configure the screenshot key or script, folder, cleanup and worker count in plugin settings.

Use a centered, full game frame with the loadout or expanded mission HUD open. Only the primary player is scanned. Entries without icons or directions stay unassigned. Existing companion action IDs and pages remain valid. Rescan after upgrading if an old catalog ID has changed. Replace any original Hero toggle with the companion toggle.

### Live HUD (experimental)

Add **Live HUD** beside assigned **Automatic Stratagem** buttons. Tap it and select the game window in the desktop sharing dialog. The bundled Go watcher uses PipeWire and GStreamer inside the Flatpak. Tap again or leave the page to stop. Live HUD loads newly learned codes without restarting StreamController or contacting the community source again. Carry Data and FRV Flamethrower variants switch in the same automatic slot once the current press or scan finishes and the watcher confirms the variant again.

The deck screensaver also stops tracking. Tap Live HUD again after waking the deck.

On this page, Scan can reuse a confirmed loadout or expanded menu from the last second. This skips the screenshot hotkey. If the reading is stale, jammed or has fewer than two matches, Scan uses the configured capture backend. Script captures and new pages always use their configured backend.

An icon shared by multiple actions can leave an unknown slot. Open the stratagem menu so Live HUD can match the arrows to a single candidate. Returning to the ship clears timers once the watcher recognizes the ship name and Acquisitions prompt twice.

During an ion storm or jammer, assigned keys show animated static and **JAMMED**. Aircraft with a visible English anti-air warning keep their colors and show a red **AA** banner. Both are advisory. Buttons still send their sequences, and cooldowns keep counting. A normal icon does not guarantee availability.

Opening the menu leaves ready buttons unchanged. An inbound delivery shows a gray icon with a countdown such as **IN 9s**. The separate cooldown starts when the watcher sees the recharge notification. Both English timers can appear with the menu closed at 1080p or higher. If the inbound digits are unreadable, the key stays gray without a count for up to 15 seconds.

During cooldown the whole key starts gray. A one-pixel white line moves down the key, restoring the icon, background and border in the stratagem’s category color. Both saved and automatic buttons use the catalog artwork. The Go catalog provides framed color and gray PNGs. StreamController scales them to the key and combines them at the reported percentage. Older offline catalogs fall back to the transparent icon. The normal artwork returns when the timer ends. The countdown continues when you close the menu. The Go watcher owns the timers. StreamController renders each JSON snapshot. The watcher uses the visible minutes and seconds, estimating total duration from the fill line when available. Without a line or a previous duration, the first reading starts at zero fill. If digits are unreadable, the watcher can estimate from a learned duration or successive fill positions. Only English cooldown text starts tracking, even when the digits are unreadable. Leaving the page clears timers. With only one fill measurement and no known duration, the icon holds its last fill until more evidence arrives. Visible arrows clear the estimate.

With Hold Modifier off, pressing an assigned button skips the opening tap when the watcher recently read arrows on this page. Tracking means the watcher sees the HUD but cannot confirm the menu is open. Wait for Live ON before pressing. A fast open or close can race the next frame. Live HUD never sends keys by itself.

A scan with a callable Eagle or Buzzard attack adds its Rearm shortcut if a compatible slot is free. Live HUD can fill empty slots with mission actions such as SEAF Artillery and Hellbomb when their visible arrows match the catalog. Two strong Reinforce matches with a count can restore its button even when the code is hidden. Reinforce survives missed scans. When space is tight, equipment comes first, then Reinforce and Resupply, visible rearm actions, objectives and SOS. Live HUD preserves occupied slots. Mission shortcuts survive a hidden HUD. A confirmed return to the loadout screen during tracking clears old mission shortcuts and keeps equipment and rearm buttons. Hold an automatic stratagem key to replace the group with a fresh scan each mission. Clearing a group suspends additions until you scan again. Eagle Rearm uses yellow slots and Buzzard Rearm uses red slots. Both fit unrestricted slots.

A number at the upper left shows a visible charge or reinforcement count at 1080p or higher. The last visible count stays for up to 30 seconds or until two visible readings lack a badge. An absent number gives no information about shared supplies or availability.

### Record HUD examples

Select the **game window** when starting Live HUD. After sharing starts, hold the Live HUD key until **REC** appears. Hold again to stop recording and keep tracking. A tap stops both. Recording starts off every time. While Live HUD runs, it buffers up to ten seconds of recent crops in memory at one sample per second (64 MiB compressed). Starting a recording also saves those earlier samples.

Each session saves two PNG crops per frame and a `frames.jsonl` log plus automatic slot changes in `assignments.jsonl` (about 1 MiB maximum) in the plugin’s data folder under `net_ty_helldivers_2_companion/recordings/`. The upper left includes the stratagem list and the upper right includes the mission clock. Anything visible there can be saved, including other apps if you share a monitor. Files stay local until you delete or share them.

Capture short examples before, during and after a change. Open the menu for a few seconds at each stage. Recording stops at 512 MiB or 10 minutes per session, whichever comes first. A busy 4K scene can hit the size limit in about two minutes.

To export a fixed page, run `python scan.py --capture hud.jpg --output page.json` from the built plugin. Import the JSON into StreamController.

## Verify

Build or copy the CLI into the repository root, set `HD2_CATALOG` to a generated catalog directory, then run `python -m unittest discover` and `python tools/fixture-smoke.py` with Pillow, evdev and loguru installed. The fixture checks calibration on one saved HUD. Game assets and the executable stay out of Git.

For upgrades, `python tools/migrate-feature.py --data /path/to/data` previews copying input preferences and moving embedded automatic actions. Quit StreamController and add `--apply` to back up and apply those changes. Ordinary and custom buttons owned by the original plugin still need their owner. Store updates from main replace a local build.
