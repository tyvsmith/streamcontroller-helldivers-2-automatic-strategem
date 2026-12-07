"""Explicit child resources for plugin-launched and standalone scanner runs."""

import os
from pathlib import Path

from ..shared.identity import installed_owner, validate_owner


def catalog_root():
    path = os.environ.get('HD2_UPSTREAM')
    if not path:
        raise ValueError('Set HD2_UPSTREAM to the HELLDIVERS 2 catalog directory.')
    return Path(path)


def scanner_owner():
    owner_id = os.environ.get('HD2_OWNER_ID')
    return installed_owner() if owner_id is None else validate_owner(owner_id)


def scanner_cache_root():
    configured = os.environ.get('HD2_CACHE_ROOT')
    if configured:
        root = Path(configured)
        if not root.is_absolute():
            raise ValueError('HD2_CACHE_ROOT must be an absolute path.')
        return root
    home = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
    if not home.is_absolute():
        home = Path.home() / '.cache'
    return home / scanner_owner()
