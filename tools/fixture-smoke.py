"""Recognize the saved HUD with each installed plugin's production scanner."""
import importlib
import json
from pathlib import Path
import os
import runpy

os.environ['HD2_SMOKE_KEEP_LOADED'] = '1'
host = runpy.run_path(str(Path(__file__).with_name('full-smoke.py')))
fixture = Path(__file__).resolve().parents[1] / 'fixtures/hud.jpg'
expected = json.loads((fixture.parent / 'manifest.json').read_text())['expected']['ids']
for plugin in (host['upstream'], host['companion']):
    if not hasattr(plugin, '_automatic_integration'):
        continue
    integration = plugin._automatic_integration
    config = integration.host.config
    package = plugin.__module__.rsplit('.', 1)[0]
    scanner = importlib.import_module(package + '.automatic_stratagems.scan_runner')
    view = integration.host.refresh_resources()
    result = scanner.run_scan(config.plugin_root, backend='screenshot', owner_id=config.owner_id,
                              upstream_path=view.root, cache_root=config.cache_root, image_source={
                                  'kind': 'file', 'path': str(fixture),
                                  'trigger': 'none', 'delete_after_scan': False})
    assert [row['id'] for row in result['rows']] == expected, result
    print('PASS production scanner, seven fixture IDs', config.owner_id)
    integration.shutdown()
