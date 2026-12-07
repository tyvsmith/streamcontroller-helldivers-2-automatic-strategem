"""Portable saved-HUD and starter page export."""
import json
from pathlib import Path
import zipfile

if __package__:
    from .plugin_adapters.catalog import CompatibilityError, read_catalog, UPSTREAM_ID
else:
    from plugin_adapters.catalog import CompatibilityError, read_catalog, UPSTREAM_ID

PLUGIN_ID = 'net_ty_helldivers_2_companion'


def button(action_id):
    return {'states': {'0': {'actions': [{'id': action_id, 'settings': {}}],
                            'image-control-action': 0, 'label-control-actions': [0, 0, 0],
                            'background-control-action': 0}}}


def make_page(ids, entries):
    ids = list(dict.fromkeys(ids))
    if not ids:
        raise CompatibilityError('No confident stratagem matches. Choose a capture with an open mission HUD and retry.')
    if len(ids) > 15:
        raise CompatibilityError('More than 15 matches; this prototype supports one 5×3 page.')
    if any(key not in entries for key in ids):
        raise CompatibilityError('The catalog changed during scanning. Retry the scan.')
    return {'keys': {f'{i % 5}x{i // 5}': button(f'{UPSTREAM_ID}::{key}') for i, key in enumerate(ids)}}


def write_page(path, page):
    """Never overwrite an existing page."""
    with Path(path).open('x') as output:
        json.dump(page, output, indent=2)
        output.write('\n')


def write_starter(path):
    page = {'keys': {'0x0': button(f'{PLUGIN_ID}::AutoStratagems'),
                     '1x0': button(f'{UPSTREAM_ID}::StratagemHeroToggle')}}
    plugin_name = json.loads(Path(__file__).with_name('manifest.json').read_text())['name']
    manifest = {'format': 'streamcontroller-page', 'version': 1,
                'pages': ['HD2 Companion Starter'], 'assets': {},
                'plugins': {PLUGIN_ID: {'name': plugin_name},
                            UPSTREAM_ID: {'name': 'HELLDIVERS 2'}}}
    with zipfile.ZipFile(path, 'x', zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr('manifest.json', json.dumps(manifest))
        bundle.writestr('page.json', json.dumps(page))
