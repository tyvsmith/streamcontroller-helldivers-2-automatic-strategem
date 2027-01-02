> Historical documentation for the Python scanner. See the repository README for the standalone Go build.

# StreamController verification, 2026-12-06

- tested both local ZIPs built from `7200b6a0fe7689c5b35137596ab5f61f5d43a508` against upstream `e9eaa2e25ae8298342ca2c5adb94c87022c9244e`
- used the installed x86_64 StreamController 1.5.0-beta.16 Flatpak, commit `af353a16cc986ae1dab8d1c7038b52b490dbb381e03eb7f7d3d78d5eb73f735d`, GNOME 50 and Python 3.13.18
- used disposable data directories, disabled hardware discovery and removed device access with `--nodevice=all`
- launched GTK with the installed application's initialization and main loop on a private D-Bus session

## Delivered archives

The [release verification report](../VERIFICATION.md) identifies the delivered
ZIP hashes. The final private-bus GUI, restart, registration, label, Back,
cleanup and seven-ID fixture checks ran again from those ZIPs. Their plugin
runtime files match the earlier host-tested package. The later archive changes
cover documentation, repository metadata and developer verification tools.

## Earlier host-tested ZIPs

| Archive | Files | Bytes | SHA-256 |
| --- | ---: | ---: | --- |
| net_ty_helldivers_2_companion.zip | 129 | 1,379,127 | `644c3a708f55405372d5f7b7bbf8621684c2f3d3b7d1a53af54972ea41dec8f9` |
| net_jslay_helldivers_2.zip | 261 | 2,191,795 | `601d055d39937e28eab57bfbfd382289bee5a0a3a7218c806371a4e0bd71c371` |

Two builds in separate directories produced identical ZIPs. All 107 shared feature files had matching bytes. Both ZIPs passed CRC verification.

## Real application and GTK

- loaded companion-only, embedded-only, both together and companion with upstream absent through the installed PluginManager
- resolved every automatic action through the host index, including the companion's legacy alias, and loaded the starter with PageBundle
- launched the GTK window with the built-in virtual Stream Deck and both plugins, then restarted on the same data
- verified fresh embedded disabled, enabled from the real switch, collapsed the expanded section when disabled and completed scanner setup when enabled
- verified companion settings always visible, including after loading 0.2.1, saving a page with legacy and automatic-slot actions, retaining the false enable flag, then replacing the plugin files
- started and cancelled scans from each plugin's actual page action on the virtual deck
- loaded generated pages, checked slot ownership, exercised the Back action and removed the generated page file
- assigned a fixture result to a real slot, toggled the upstream Show Labels setting and reloaded the slot through `on_update`. The real action's bottom label switched between an empty string and “Reinforce” in both modes
- exercised missing, disabled and incompatible dependency status and Retry against the real plugin registry. Restored edited catalog and icon files inside the disposable installation
- changed the upstream English display name and icon on disk. Resource refresh detected them. An added catalog entry resolved to a registered ordinary action after host restart using the same companion package
- verified a damaged scanner installation reported an error while the dependency still reported ready. Restored the missing profile and pressed **Run setup** in GTK. The scanner returned to ready

The virtual-deck run logged unavailable UInput, desktop integration notices on the private bus and a host sidebar warning on the first virtual deck. Both plugins completed the page, label and shutdown checks.

## Fixture and transport

- ran both install hooks with the Flatpak interpreter. Companion prepared the scanner with its saved enable flag false. Embedded recorded disabled until enabled
- launched each unpacked plugin's production scanner against `fixtures/hud.jpg`. Both returned Reinforce, SOS Beacon, Resupply, Eagle Napalm Airstrike, Autocannon, Guard Dog and EMS Mortar Sentry in order
- passed four opt-in Flatpak lifecycle cases for each mode using each archive plus its matching test harness. These used real scanner/host processes, fixture capture and deck/page doubles. The cases covered scan-to-page/state, cancellation, transport failure and host child cleanup
- passed the real opt-in `flatpak enter` transport test for success, overflow, timeout, cancellation and wrapper termination
- tested Store progress, duplicate-click prevention, success and unavailable-Store fallback through actual GTK controls and a controlled Store implementation

Physical Stream Deck rendering, live game capture, OS keyboard emission and game acceptance remain untested. Tests only established registered callback dispatch. No production Store installation or release occurred.

## Repeat the host checks

Follow [the local launch commands](embedded.md) to prepare the workspace, then choose a fresh data path.

```sh
data="$work/verify-both"
python tools/prepare-sandbox.py --upstream "$work/upstream" --artifacts "$artifacts" --mode both --data "$data"
flatpak run --nodevice=all --filesystem="$work" --filesystem="$PWD:ro" \
  --env=XDG_CACHE_HOME="$data/cache" --command=python3 com.core447.StreamController \
  "$data/plugins/net_ty_helldivers_2_companion/__install__.py"
flatpak run --nodevice=all --filesystem="$work" --filesystem="$PWD:ro" \
  --env=XDG_CACHE_HOME="$data/cache" --env=XDG_CONFIG_HOME="$data/config" \
  --env=XDG_DATA_HOME="$data/xdg-data" --env=HD2_SMOKE_PRIVATE_BUS=1 \
  --command=dbus-run-session com.core447.StreamController -- \
  python3 "$PWD/tools/ui-smoke.py" -b --devel --skip-load-hardware-decks --data "$data"
flatpak run --nodevice=all --filesystem="$work" --filesystem="$PWD:ro" \
  --env=XDG_CACHE_HOME="$data/cache" --command=python3 com.core447.StreamController \
  "$PWD/tools/fixture-smoke.py" --devel --skip-load-hardware-decks --data "$data"
```

The GUI check enables the embedded scanner. Run it a second time with the same data to exercise restart. `tools/install-smoke.py` takes the same Flatpak arguments as `fixture-smoke.py` and requires a disposable companion-plus-upstream installation.
