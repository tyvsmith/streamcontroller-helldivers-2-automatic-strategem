import json
import os
import importlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
import zipfile

from core import (UPSTREAM_ID, PLUGIN_ID, CompatibilityError, read_catalog,
                            make_page, write_page, write_starter)

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = Path(os.environ['HD2_UPSTREAM']).resolve()


class CompanionTests(unittest.TestCase):
    def test_upstream_contract_and_names(self):
        entries = read_catalog(UPSTREAM)
        self.assertEqual(entries['Reinforce']['name'], 'Reinforce')
        self.assertTrue(Path(entries['Reinforce']['icon']).is_file())

    def test_missing_disabled_and_recovery(self):
        class Manager:
            plugin = None
            def get_plugin_by_id(self, plugin_id, include_disabled=True):
                self.include_disabled = include_disabled
                return self.plugin
        from automatic_stratagems.tests.package_loader import plugin_module
        module = importlib.import_module(plugin_module('plugin_adapters.companion'))
        manager = Manager()
        adapter = module.CompanionHost(None, manager, {})
        with self.assertRaisesRegex(module.FeatureUnavailable, 'required'):
            adapter.refresh_resources()
        self.assertFalse(manager.include_disabled)
        entries = read_catalog(UPSTREAM)
        manager.plugin = SimpleNamespace(PATH=UPSTREAM, registered=True, lm={}, get_show_labels=lambda: True,
            stratagems={key: e['sequence'] for key, e in entries.items()},
            action_holders={f'{UPSTREAM_ID}::{key}': SimpleNamespace(
                action_core=SimpleNamespace(on_key_down=lambda action: None)) for key in entries})
        self.assertEqual(set(adapter.refresh_resources().stratagems), set(entries))
        manager.plugin.action_holders.clear()
        with self.assertRaisesRegex(module.FeatureUnavailable, 'Restart'):
            adapter.refresh_resources()

    def test_runtime_catalog_change_and_incompatible_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(UPSTREAM / 'assets', root / 'assets')
            shutil.copytree(UPSTREAM / 'locales', root / 'locales')
            shutil.copyfile(UPSTREAM / 'manifest.json', root / 'manifest.json')
            before = read_catalog(root)
            catalog_path = root / 'assets/data/stratagems.json'
            names_path = root / 'locales/en_US.json'
            catalog = json.loads(catalog_path.read_text())
            names = json.loads(names_path.read_text())
            catalog['ExperimentNew'] = ['UP', 'DOWN']
            names['actions.ExperimentNew.name'] = 'Runtime addition'
            names['actions.Reinforce.name'] = 'Runtime name'
            shutil.copyfile(root / 'assets/icons/Reinforce.png', root / 'assets/icons/ExperimentNew.png')
            catalog_path.write_text(json.dumps(catalog))
            names_path.write_text(json.dumps(names))
            after = read_catalog(root)
            self.assertEqual(len(after), len(before) + 1)
            self.assertEqual(after['Reinforce']['name'], 'Runtime name')
            page = make_page(['ExperimentNew'], after)
            self.assertEqual(page['keys']['0x0']['states']['0']['actions'][0]['id'], f'{UPSTREAM_ID}::ExperimentNew')
            catalog['ExperimentNew'] = ['INVALID']
            catalog_path.write_text(json.dumps(catalog))
            with self.assertRaises(CompatibilityError):
                read_catalog(root)

    def test_incompatible_manifest_is_recoverable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for manifest in ([], None, {}, {'id': 'wrong'}):
                (root / 'manifest.json').write_text(json.dumps(manifest))
                with self.assertRaisesRegex(CompatibilityError, 'Install or update'):
                    read_catalog(root)

    def test_page_safety_and_starter(self):
        entries = read_catalog(UPSTREAM)
        with self.assertRaises(CompatibilityError):
            make_page([], entries)
        with self.assertRaises(CompatibilityError):
            make_page(['Unknown'], entries)
        with self.assertRaises(CompatibilityError):
            make_page(list(entries)[:16], entries)
        page = make_page(['Reinforce', 'Reinforce'], entries)
        self.assertEqual(len(page['keys']), 1)
        self.assertNotIn('media', json.dumps(page))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'page.json'
            write_page(path, page)
            with self.assertRaises(FileExistsError):
                write_page(path, page)
            bundle = Path(directory) / 'starter.scpage'
            write_starter(bundle)
            with zipfile.ZipFile(bundle) as archive:
                manifest = json.loads(archive.read('manifest.json'))
                self.assertEqual(set(manifest['plugins']), {UPSTREAM_ID, PLUGIN_ID})

    def test_saved_hud_against_unmodified_upstream(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'page.json'
            result = subprocess.run([sys.executable, str(ROOT / 'scan.py'), '--upstream', str(UPSTREAM),
                                     '--capture', str(ROOT / 'fixtures/hud.jpg'), '--output', str(output)],
                                    text=True, capture_output=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            expected = ['Reinforce', 'SOSBeacon', 'Resupply', 'EagleNapalmAirstrike', 'Autocannon', 'EMSMortarSentry']
            self.assertEqual(report['ids'], expected)
            self.assertEqual(report['unknown_rows'], 1)
            page = json.loads(output.read_text())
            self.assertEqual([value['states']['0']['actions'][0]['id'] for value in page['keys'].values()],
                             [f'{UPSTREAM_ID}::{key}' for key in expected])


if __name__ == '__main__':
    unittest.main()
