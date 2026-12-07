# Try the local builds

Start in the independent repository. Set `artifacts` to the directory containing the two install ZIPs. Use a clean upstream checkout at the pinned revision.

```sh
work=$(mktemp -d)
git clone https://github.com/jslay88/streamcontroller_helldivers_2 "$work/upstream"
git -C "$work/upstream" checkout --detach e9eaa2e25ae8298342ca2c5adb94c87022c9244e
artifacts="$PWD/dist"
```

## Launch a mode

```sh
tools/try-local companion "$work/upstream" "$artifacts"
tools/try-local embedded "$work/upstream" "$artifacts"
```

Close the first test window to start the second. Each instance uses a private D-Bus session, a virtual Stream Deck, its own settings and unpacked plugin files. Use `tools/try-local both "$work/upstream" "$artifacts"` to load both distributions together. These launch commands exercise settings and pages. Host screenshot commands need the Flatpak session bus. The fixture and transport checks use it in separate test processes.

For prebuilt ZIPs in `dist/`, omit the artifact directory argument. An existing checkout containing the pinned upstream commit also works for trying the archives.

Open **Settings → Plugins**. Companion controls appear immediately. Embedded settings include the enable switch. Use **Scanner setup** to prepare the runtime after unpacking a local build.

## Rebase the embedded patch

```sh
python tools/build-artifacts.py --upstream "$work/upstream" --output "$work/rebuilt-zips"
python tools/build-embedded.py --upstream "$work/upstream" --output "$work/embedded"
```

Update `packaging/embedded/base.json` and regenerate `integration.patch` against the selected upstream revision. Keep changes to root registration, lifecycle and settings wiring. Run both suites, compare the shared feature files and load each distribution in StreamController before accepting a new pin.
