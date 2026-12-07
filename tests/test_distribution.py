import io
import json
from pathlib import Path
import runpy
import os
import subprocess
import sys
import tempfile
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
            starter = json.loads(bundle.read('manifest.json'))
            self.assertEqual(starter['plugins'][OWNER]['name'], manifest['name'])
            self.assertIn(OWNER + '::AutoStratagems', bundle.read('page.json').decode())

    def test_embedded_archive_omits_upstream_development_tests(self):
        archive = runpy.run_path(str(ROOT / 'tools/build-artifacts.py'))['archive']
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            source = output / 'upstream'
            source.mkdir()
            (source / 'manifest.json').write_text('{"id": "net_jslay_helldivers_2"}')
            for path in ('test_stratagems.py', 'test_key_mapping.py', 'key_mapping.py'):
                (source / path).touch()
            archive(source, output)
            with ZipFile(output / 'net_jslay_helldivers_2.zip') as bundle:
                self.assertEqual(set(bundle.namelist()), {
                    'net_jslay_helldivers_2/manifest.json', 'net_jslay_helldivers_2/key_mapping.py'})

    def test_preparing_a_sandbox_retains_zip_executable_bits(self):
        archive = runpy.run_path(str(ROOT / 'tools/build-artifacts.py'))['archive']
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            source = work / 'source'
            source.mkdir()
            (source / 'manifest.json').write_text(json.dumps({'id': OWNER}))
            tool = source / 'setup-runtime'
            tool.touch(mode=0o755)
            archive(source, work)
            data = work / 'data'
            subprocess.run([sys.executable, ROOT / 'tools/prepare-sandbox.py', '--upstream', ROOT,
                            '--mode', 'missing', '--artifacts', work, '--data', data],
                           check=True, capture_output=True)
            self.assertTrue(os.access(data / 'plugins' / OWNER / 'setup-runtime', os.X_OK))

    def test_store_archive_has_runtime_and_no_test_payload(self):
        raw = subprocess.check_output(['git', 'archive', '--worktree-attributes', 'HEAD'], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            names = set(archive.getnames())
        for name in ('store/thumbnail.png', 'store/avatar.png', 'starter.scpage', 'scan.py',
                     'scanner-requirements.txt', '__install__.py', 'automatic_stratagems/scan_runner.py'):
            self.assertIn(name, names)
        for dirname in ('fixtures/', 'tests/', 'docs/branding/', 'automatic_stratagems/tests/',
                        'assets/icons/', 'assets/data/'):
            self.assertFalse(any(name.startswith(dirname) for name in names), dirname)
