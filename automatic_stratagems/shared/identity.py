"""Owner names used in feature paths, page IDs and host transport records."""

import json
from pathlib import Path
import re


def validate_owner(owner_id):
    if not isinstance(owner_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', owner_id):
        raise ValueError('Invalid automatic stratagem owner ID')
    return owner_id


def installed_owner():
    """Identify the packaged feature for standalone scanner commands."""
    root = Path(__file__).resolve().parents[2]
    return validate_owner(json.loads((root / 'manifest.json').read_text())['id'])
