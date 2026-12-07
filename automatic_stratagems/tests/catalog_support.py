"""Expected fixture IDs for the two pinned external test catalogs."""

import os
from pathlib import Path

from automatic_stratagems.scanner.resources import catalog_root


EXTENDED_KEYS = {'Apex', 'Nova', 'Maelstrom', 'EagleGasAirstrike'}


def extended_catalog_selected():
    path = os.environ.get('HD2_EXTENDED_UPSTREAM')
    return path is not None and catalog_root().resolve() == Path(path).resolve()


def expected_id(identifier):
    if identifier in EXTENDED_KEYS and not extended_catalog_selected():
        return None
    return identifier
