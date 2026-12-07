[![A diver’s wrist displays a stratagem code beside a Stream Deck filled with stratagem icons](store/thumbnail.png)](docs/branding/header.png)

# HELLDIVERS 2 Automatic Stratagems

Turn your loadout or expanded mission HUD into a Stream Deck page with one button.

1. Install and enable the [original HELLDIVERS 2 plugin](https://github.com/jslay88/streamcontroller_helldivers_2) and this companion in StreamController. The original plugin supplies stratagems, icons, names and keyboard settings.
2. Select an empty key, choose **Add Action**, then choose **Automatic Stratagem**.
3. Open the loadout selection screen or expand the stratagem menu in-game, then tap the key. Tap an assigned stratagem to call it or **Back** to return. The next tap on the original key reopens that page. Hold it to scan a fresh page.

## Build a fixed layout

Add **Automatic Stratagem - Scanner** and at least one **Automatic Stratagem - Placeholder** to the same page and group. Tap the scanner to fill the placeholders. Tap a filled placeholder to call its stratagem.

| Action | Tap | Hold |
| --- | --- | --- |
| Automatic Stratagem | Scan and open a page, or reopen its saved page | Generate a fresh page |
| Automatic Stratagem - Placeholder | Call its assigned stratagem, or scan if empty | Rescan the group |
| Automatic Stratagem - Scanner | Fill this page's placeholders in the same group | Clear the group's assignments |

Choose Automatic, Gamescope or Screenshot capture in the scanner or page action settings. Configure the screenshot key or script, folder, cleanup and worker count in plugin settings. Each placeholder supports automatic or fixed positions and optional color filters.

## Test inside the original plugin

The embedded build copies the shared feature and its adapter into a pinned copy of the original HELLDIVERS 2 plugin. Enable **automatic stratagems** in that plugin's settings to show the actions. The companion exposes the same actions as a separate plugin. [Build and try either mode in an isolated StreamController instance](docs/embedded.md).

Both distributions retain their existing action IDs and saved pages. The companion also accepts the legacy **Scan saved HUD** action ID. Its starter page pairs the page button with the upstream Hero toggle.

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
