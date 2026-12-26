"""Replay the tracked HUD through the same worker as a real deck press."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from automatic_stratagems.scan_runner import run_scan
from automatic_stratagems.go_cli import refresh
from automatic_stratagems.scanner.resources import catalog_root, scanner_owner

with TemporaryDirectory() as cache:
    if Path('/.flatpak-info').exists():
        # The app's working directory doesn't exist on the host.
        os.chdir('/app/bin/StreamController')
        with TemporaryDirectory(dir=Path(os.environ['XDG_CACHE_HOME'])) as shared:
            refresh(Path(shared) / 'catalog')
    result = run_scan(root, backend='screenshot', owner_id=scanner_owner(),
                      upstream_path=catalog_root(), cache_root=cache, image_source={
                          'kind': 'file', 'path': str(root / 'fixtures/hud.jpg'),
                          'trigger': 'none', 'delete_after_scan': False})
expected = json.loads((root / 'fixtures/manifest.json').read_text())['expected']
assert result['mode'] == expected['mode']
assert [row['id'] for row in result['rows']] == expected['ids'], result
print('PASS production scanner, seven fixture IDs in HUD order')
