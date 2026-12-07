# HELLDIVERS 2 automatic stratagems

Scan the loadout screen or expanded mission HUD to assign stratagems to Stream Deck buttons.

The companion requires the [original HELLDIVERS 2 StreamController plugin](https://github.com/jslay88/streamcontroller_helldivers_2) to be installed and enabled. That plugin supplies the catalog, icons, names and keyboard settings, and executes each stratagem.

To test the feature inside HELLDIVERS 2 itself, use the embedded build. The build script copies `automatic_stratagems/` and its embedded adapter into a pinned copy of the original plugin and patches its entry point to register the actions and settings. StreamController loads the result as one plugin.

| Distribution | Plugin settings | Catalog and input |
| --- | --- | --- |
| Companion | Capture and scanner controls are always visible | Uses the active HELLDIVERS 2 plugin |
| Embedded | Turn on **Enable automatic stratagems** in HELLDIVERS 2 | Uses the included pinned upstream plugin |

[Build and try each distribution in an isolated StreamController instance](docs/embedded.md).

## Configure actions

| Action | Tap | Hold |
| --- | --- | --- |
| Automatic Stratagem Scanner | Scan into the current group | Clear the group |
| Automatic Stratagem | Execute its assignment or scan an empty slot | Rescan the group |
| Automatic Stratagem Page | Create or reopen its cached page | Regenerate the page |
| Temporary Scan Back | Return to the source page | |

- choose Automatic, Gamescope or Screenshot capture in scanner or page action settings
- configure the screenshot key or script, folder, cleanup and worker count in plugin settings
- assign fixed slots, automatic positions, groups and color filters in action settings
- open the game's selection screen or expanded mission HUD before scanning
- use Back on generated pages to return to the original page

Both distributions retain their existing action IDs and saved pages. The companion also accepts the legacy **Scan saved HUD** action ID. The companion starter page pairs a live page button with the upstream Hero toggle.

## Recover setup

The companion checks for HELLDIVERS 2 after plugin discovery and can install it through the Store. **Retry upstream check** rechecks the active plugin after a repair or restart. If installation fails, the dependency row shows the reason and links to the upstream project. Existing disabled or incompatible installations require repair or enablement in the Store.

**Scanner setup** shows the scanner runtime's status. Select **Run setup** to repair it. Store installation prepares the companion scanner even when upgraded settings contain an old disabled flag. Embedded setup runs when enabled.

## Execute assignments

The registered upstream action handles direction keys, modifier, delay, labels and Hero mode. A completed callback confirms dispatch. Upstream can handle an input error internally, and game acceptance remains unknown.

Each integration coordinates its own scans and slot presses. Ordinary upstream buttons and the other distribution can run during a scan. A resource replacement invalidates pending results. Reload the page or rescan after changing upstream labels. Restart StreamController after an upstream update that changes registered actions.

## Existing installations

A companion repository URL change keeps its owner ID, pages and settings. Migration applies only when moving *embedded* assignments into the companion. Stop StreamController, preview the changes, then apply if desired.

```sh
python tools/migrate-feature.py --data /path/to/StreamController/data
python tools/migrate-feature.py --data /path/to/StreamController/data --apply
```

The migration backs up changed files and retains ordinary upstream actions and existing companion preferences.

[Source provenance](docs/provenance.md) · [Verification report](VERIFICATION.md)
