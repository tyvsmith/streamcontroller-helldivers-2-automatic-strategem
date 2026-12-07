# Try the local builds

Start in the independent repository. Set `artifacts` to the directory containing the two install ZIPs. Use a clean upstream checkout at the pinned revision.

```sh
work=$(mktemp -d)
git clone https://github.com/jslay88/streamcontroller_helldivers_2 "$work/upstream"
git -C "$work/upstream" checkout --detach e9eaa2e25ae8298342ca2c5adb94c87022c9244e
artifacts="$work/artifacts"
python tools/build-artifacts.py --upstream "$work/upstream" --output "$artifacts"
```

## Launch a mode

```sh
try_hd2() {
  mode=$1
  data="$work/data-$mode"
  python tools/prepare-sandbox.py --upstream "$work/upstream" --artifacts "$artifacts" \
    --data "$data" --mode "$mode" || return
  flatpak run --nodevice=all --filesystem="$work" --filesystem="$PWD:ro" \
    --env=XDG_CACHE_HOME="$data/cache" --env=XDG_CONFIG_HOME="$data/config" \
    --env=XDG_DATA_HOME="$data/xdg-data" \
    --env=HD2_SMOKE_PRIVATE_BUS=1 --env=HD2_TRY_INTERACTIVE=1 \
    --command=dbus-run-session com.core447.StreamController -- \
    python3 "$PWD/tools/ui-smoke.py" --devel --skip-load-hardware-decks --data "$data"
}
try_hd2 companion
try_hd2 embedded
```

Close the first test window to start the second. Each instance uses a private D-Bus session, a virtual Stream Deck, its own settings and unpacked plugin files. Use `try_hd2 both` to load both distributions together. These launch commands exercise settings and pages. Host screenshot commands need the Flatpak session bus. The fixture and transport checks use it in separate test processes.

Open **Settings → Plugins**. Companion controls appear immediately. Embedded settings include the enable switch. Use **Scanner setup** to prepare the runtime after unpacking a local build.

## Rebase the embedded patch

```sh
python tools/build-embedded.py --upstream "$work/upstream" --output "$work/embedded"
```

Update `packaging/embedded/base.json` and regenerate `integration.patch` against the selected upstream revision. Keep changes to root registration, lifecycle and settings wiring. Run both suites, compare the shared feature files and load each distribution in StreamController before accepting a new pin.
