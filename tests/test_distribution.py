import io
import json
from pathlib import Path
import subprocess
import tarfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
OWNER = "net_ty_helldivers_2_companion"


class DistributionTests(unittest.TestCase):
    def test_install_identity_and_relocation(self):
        manifest = json.loads((ROOT / 'manifest.json').read_text())
        self.assertEqual(manifest['id'], OWNER)
        self.assertGreater(tuple(map(int, manifest['version'].split('.'))), (0, 2, 1))
        self.assertEqual(manifest['github'], 'https://github.com/tyvsmith/streamcontroller-helldivers-2-automatic-strategem')
        with ZipFile(ROOT / 'starter.scpage') as bundle:
            self.assertIn(OWNER + '::AutoStratagems', bundle.read('page.json').decode())

    def test_store_archive_has_runtime_and_no_test_payload(self):
        raw = subprocess.check_output(['git', 'archive', '--worktree-attributes', 'HEAD'], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            names = set(archive.getnames())
        for name in ('store/thumbnail.png', 'starter.scpage', 'scan.py', 'scanner-requirements.txt',
                     '__install__.py', 'automatic_stratagems/scan_runner.py'):
            self.assertIn(name, names)
        for dirname in ('fixtures/', 'tests/', 'automatic_stratagems/tests/', 'assets/icons/', 'assets/data/'):
            self.assertFalse(any(name.startswith(dirname) for name in names), dirname)
