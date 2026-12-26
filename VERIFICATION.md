> Historical documentation for the Python scanner. See the repository README for the standalone Go build.

# Common-core release verification

## Source and scope

The independent repository starts with the 414 tracked files under
`companion/` at `f2de0ccfd2a15d5a906d49cfcc95fa09fdff6d87`. The
import and original subtree have Git tree ID
`0b932f7a49245385c315ff060a0168051479778d`. The experiment checkout
had untracked `docs/superpowers/`. The original feature checkout at
`fc36210e8780cdc24fb15a5fe1ae58dbcd6f2b87` had untracked `.omc/`.
The destination was absent before extraction.

The implementation keeps the companion owner and legacy action alias,
uses upstream resources and callbacks, and coordinates scans with slots
inside each integration. Both builds use the same feature source.
The embedded overlay preserves upstream 2.4.0 at
`e9eaa2e25ae8298342ca2c5adb94c87022c9244e`. The companion version is
0.3.0. Publication, production settings and independent improvements to
upstream input handling were outside this work.

## Pre-change baseline

The original snapshot ran in a temporary directory. Both catalog checkouts
were clean at their pinned revisions. The original root tests read their
parent's catalog and executor directly. Those files matched pinned upstream.

| Suite | Catalog | Result |
| --- | --- | --- |
| Companion contracts | upstream 2.4.0 | 27 passed |
| Shared feature | 111 entries, upstream 2.4.0 | 1,130 run, two failures, one class setup error, five opt-in skips |
| Shared feature | 115 entries, original feature revision | 1,134 run, five opt-in skips, all executed cases passed |

The smaller catalog lacks Apex, Nova, Maelstrom and Eagle Gas Airstrike.
The original live-tile and mission-panel tests expected Eagle Gas Airstrike.
The HDR fixture class also required it at setup. Both catalog profiles now
check their actual expected IDs, including unknown rows for missing entries.
The source fixture manifests retain the extended labels.

## Candidate results

The frozen implementation was `ea4aa01b8c13d4bf1253ea981dba6c85fc36a620`.
Native verification used Python 3.14.10, OpenCV 5.0.0, NumPy 2.5.3 and Pillow
12.3.0.

| Check | Result |
| --- | --- |
| Distribution, native callback, host and migration suite | 62 passed |
| Shared feature, pinned 111-entry catalog | 1,146 run, 1,141 passed, five opt-in skips |
| Shared feature, extended 115-entry catalog | 1,146 run, 1,141 passed, five opt-in skips |
| Shared source suite in the actual Flatpak runtime, 111-entry catalog | 1,146 run, 1,133 passed, 13 skipped |
| Stdlib import boundaries | 18 files passed |
| Shifted mission panels, pinned catalog | 140/140 matched, 28 fixtures at five horizontal offsets |
| Opt-in Flatpak lifecycle | Four passed per distribution |
| Opt-in Flatpak namespace transport | Passed in disposable Flatpak instances |

The five opt-in skips are the four lifecycle cases and the namespace transport
case exercised explicitly outside the native suite. The Flatpak run also
skipped five tests requiring host Git and three native host-guard tests.
Those eight ran on the host.

## Repeat source checks

Use the project test interpreter with the scanner dependencies, Git, and
the two external checkouts. Run the distribution suite with the pinned
111-entry catalog because its embedded build test verifies the upstream SHA.

```sh
export HD2_UPSTREAM=/absolute/path/to/upstream-e9eaa2e
export HD2_EXTENDED_UPSTREAM=/absolute/path/to/feature-fc36210
python -m unittest discover -s tests -v
python automatic_stratagems/tools/check-imports
python automatic_stratagems/tools/check
HD2_UPSTREAM="$HD2_EXTENDED_UPSTREAM" python automatic_stratagems/tools/check
```

## Review findings resolved

- fingerprint the catalog and localized names from the bytes used for the resource view
- reject an upstream instance replacement during refresh or between a caller's refresh and dispatch
- recheck generation during scan admission and before applying queued results
- isolate action redraw failures and coalesce resource refreshes on page reload
- preserve foreign or unverifiable job intents, registry records and capture markers during cleanup
- keep dependency Retry operational after a feature initialization failure and show scanner setup failures independently
- collapse disabled embedded controls, preserve ZIP executable modes and omit test payloads

Raw logs from the baselines, native suites, Flatpak suite, GUI, recognition and transport runs accompany the local ZIPs in `dist/verification/`.

[Real StreamController, GTK, virtual deck, fixture and transport evidence](docs/host-verification.md) · [Local build and launch commands](docs/embedded.md)

## Local artifacts

Two builds in separate directories produced byte-identical ZIPs. Both passed
CRC validation. All 107 archived shared feature files matched in content and
mode. The original plugin ID identifies the embedded build. Both archives
exclude test fixtures. The embedded ZIP also omits upstream's two root test
programs. The full embedded overlay preserves upstream sources.

| Archive in `dist/` | Bytes | SHA-256 |
| --- | ---: | --- |
| `net_ty_helldivers_2_companion.zip` | 1,379,867 | `50d219027e1cdafd79d7f855411d696b99070186684eb8fa209658898a0d9b2d` |
| `net_jslay_helldivers_2.zip` | 2,192,517 | `abe83923b5a7046bebb000d50e3a3dd773ec9acc77bfc3eae8d9f86818bea7af` |

A fresh private-bus GUI loaded both delivered archives, initialized the
virtual deck, cancelled scans, reloaded assigned labels, used Back, cleaned up
and repeated those checks after restart. Each production scanner returned the
seven expected HUD stratagems. Dependency installation progress and failure
used a controlled Store response. With the scanner import deliberately failed in another disposable GTK run, Retry
reported the active dependency, its removal, and its restoration while the
scanner error stayed visible. The native callback used a recorded device
in the unit suite. Physical Stream Deck rendering, live capture, OS keyboard
emission and game acceptance remain untested.

## Scanner tooling

The standalone Flatpak harness staged the external catalog and exercised both
the companion and the pinned embedded overlay. Per mode it observed eight host
commands, two scanner children and four packaged Tesseract invocations. Its
audit found every observed host process dead and the job directory empty.
The companion benchmark compared cold and warm results for one and two workers.

Run the lifecycle harness from a clean source checkout with offline scanner
artifacts and a calibrated PNG manifest.

```sh
python automatic_stratagems/tools/check-sandbox \
  --upstream "$HD2_UPSTREAM" --artifact-dir "$scanner_downloads" \
  --fixture-manifest "$fixture_manifest" --fixture-case "$fixture_name" \
  --work-dir "$temporary_validation_dir"
```

Add `--embedded` for the pinned overlay, or `--benchmark` for cold/warm OCR.
`--full-suite` runs the shared unit suite from the staged source snapshot.
The real lifecycle checks load the selected distribution.
