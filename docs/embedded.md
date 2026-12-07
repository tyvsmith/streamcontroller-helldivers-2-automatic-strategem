# Try the local builds

Use a clean checkout of upstream revision `e9eaa2e25ae8298342ca2c5adb94c87022c9244e`. Start in the independent source repository.

```sh
work=$(mktemp -d)
git clone https://github.com/jslay88/streamcontroller_helldivers_2 "$work/upstream"
git -C "$work/upstream" checkout --detach e9eaa2e25ae8298342ca2c5adb94c87022c9244e
python tools/build-embedded.py --upstream "$work/upstream" --output "$work/embedded"
python tools/build-artifacts.py --upstream "$work/upstream" --output "$work/artifacts"
```

Each ZIP contains a plugin directory named for its action owner. The companion requires the original HELLDIVERS 2 plugin. The embedded ZIP includes HELLDIVERS 2 and uses its original plugin ID.

## Start an isolated instance

Close any running StreamController GUI before starting a second interactive instance. Set `mode=companion` for a companion with upstream, `mode=embedded` for embedded, or `mode=both` for coexistence. Run once per new directory.

```sh
mode=companion
data="$work/data-$mode"
python tools/prepare-sandbox.py --upstream "$work/upstream" --data "$data" --mode "$mode"
flatpak run --nodevice=all --filesystem="$work" com.core447.StreamController \
  --devel --skip-load-hardware-decks --data "$data"
```

Open plugin settings. Companion controls appear immediately. Embedded settings contain the enable switch. Use **Scanner setup** to prepare the runtime when trying a local unpacked build.

## Rebase the embedded patch

Update `packaging/embedded/base.json` and regenerate `integration.patch` against the selected upstream revision. Keep changes to the root registration, lifecycle and settings wiring. Run both suites, compare the shared feature files and load each distribution in StreamController before accepting a new pin.
