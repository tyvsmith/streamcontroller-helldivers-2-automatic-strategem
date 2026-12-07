#!/usr/bin/env python3
"""Prepare the scanner on Store installation according to the distribution policy."""

import os
from pathlib import Path
import sys

# Normalized without resolving symlinks: a symlinked plugin directory keeps the
# installed layout that holds this plugin's settings.
ROOT = Path(os.path.abspath(__file__)).parent
sys.path.insert(0, str(ROOT))


MODE = "companion"


def main(mode=MODE) -> int:
    try:
        from automatic_stratagems.host import FeatureConfig
        from automatic_stratagems.provision.runtime_install import (
            PluginSettingsError, ensure_scanner_runtime,
            installed_plugin_settings, record_settings_error,
        )
        try:
            settings = installed_plugin_settings(ROOT)
        except PluginSettingsError as error:
            status = record_settings_error(ROOT, error)
        else:
            config = FeatureConfig.for_plugin(ROOT.name, ROOT, ROOT.parent.parent, mode)
            status = ensure_scanner_runtime(ROOT, settings, config=config)
    except Exception as error:  # noqa: BLE001 - never fail the installation
        print(f"automatic stratagems: setup skipped: {error}", file=sys.stderr)
        return 0
    detail = f": {status['error']}" if status.get("error") else ""
    print(f"automatic stratagems: scanner runtime {status['state']}{detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
