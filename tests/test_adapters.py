import importlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from automatic_stratagems.tests.package_loader import plugin_module

host = importlib.import_module(plugin_module('automatic_stratagems.host'))
companion = importlib.import_module(plugin_module('plugin_adapters.companion'))
embedded = importlib.import_module(plugin_module('plugin_adapters.embedded'))


class AdapterTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        upstream = Path(os.environ['HD2_UPSTREAM'])
        for name in ('assets', 'locales'):
            shutil.copytree(upstream / name, self.root / name)
        shutil.copy(upstream / 'manifest.json', self.root)
        self.keys = json.loads((self.root / 'assets/data/stratagems.json').read_text())
        self.callback = Mock()
        self.plugin = SimpleNamespace(PATH=self.root, lm={'actions.Reinforce.name': 'Reinforce'},
                                      registered=True, executing=False, ui=object(), stratagems=self.keys,
                                      get_show_labels=lambda: False, action_holders={
            'net_jslay_helldivers_2::' + key: SimpleNamespace(action_core=SimpleNamespace(
                on_key_down=self.callback)) for key in self.keys})
        self.manager = Mock()
        self.manager.get_plugin_by_id.return_value = self.plugin
        self.disabled = {}
        self.adapter = companion.CompanionHost(Mock(), self.manager, self.disabled)

    def test_both_hosts_dispatch_current_sequence_to_actual_owner(self):
        for adapter in (self.adapter, embedded.EmbeddedHost(self.plugin, Mock())):
            view = adapter.refresh_resources()
            self.assertEqual(view.root, self.root)
            self.assertFalse(view.show_labels)
            self.assertTrue(adapter.dispatch('Reinforce', view.stratagems['Reinforce']))
            self.assertIs(self.callback.call_args.args[0].plugin_base, self.plugin)
            self.assertFalse(adapter.dispatch('Missing', ['UP']))
            self.assertFalse(adapter.dispatch('Reinforce', ['UP']))

    def test_disabled_missing_and_incompatible_recover(self):
        self.manager.get_plugin_by_id.return_value = None
        with self.assertRaisesRegex(host.FeatureUnavailable, 'required'):
            self.adapter.refresh_resources()
        self.manager.get_plugin_by_id.assert_called_with('net_jslay_helldivers_2', include_disabled=False)
        self.disabled['net_jslay_helldivers_2'] = {}
        with self.assertRaisesRegex(host.FeatureUnavailable, 'disabled'):
            self.adapter.refresh_resources()
        self.disabled.clear()
        self.manager.get_plugin_by_id.return_value = self.plugin
        key, holder = self.plugin.action_holders.popitem()
        with self.assertRaisesRegex(host.FeatureUnavailable, 'Restart'):
            self.adapter.refresh_resources()
        self.plugin.action_holders[key] = holder
        self.adapter.refresh_resources()

    def test_replacement_rejects_stale_binding_and_changes_generation(self):
        view = self.adapter.refresh_resources()
        self.manager.get_plugin_by_id.return_value = SimpleNamespace(**vars(self.plugin))
        self.assertFalse(self.adapter.dispatch('Reinforce', self.keys['Reinforce']))
        self.assertNotEqual(self.adapter.refresh_resources().generation, view.generation)
        self.assertTrue(self.adapter.dispatch('Reinforce', self.keys['Reinforce']))

    def test_locale_icons_and_sequences_change_generation(self):
        view = self.adapter.refresh_resources()
        self.assertEqual(self.adapter.refresh_resources().generation, view.generation)
        for path in ('locales/en_US.json', 'assets/icons/Reinforce.png', 'assets/data/stratagems.json'):
            with (self.root / path).open('ab') as output:
                output.write(b' ')
            fresh = self.adapter.refresh_resources()
            self.assertNotEqual(view.generation, fresh.generation)
            view = fresh

    def test_refresh_hashes_the_same_catalog_bytes_it_returns(self):
        from unittest.mock import patch
        path = self.root / 'assets/data/stratagems.json'
        replacement = dict(self.keys, Reinforce=['UP'])
        def change_after_read(opened):
            value = read_bytes(opened)
            if opened == path:
                path.write_text(json.dumps(replacement))
            return value
        read_bytes = Path.read_bytes
        def read_text(opened, *args, **kwargs):
            return change_after_read(opened).decode()
        with patch.object(Path, 'read_bytes', change_after_read), patch.object(Path, 'read_text', read_text):
            first = self.adapter.refresh_resources()
        self.assertEqual(first.stratagems['Reinforce'], tuple(self.keys['Reinforce']))
        self.plugin.stratagems = replacement
        fresh = self.adapter.refresh_resources()
        self.assertNotEqual(first.generation, fresh.generation)

    def test_registry_exception_becomes_recoverable_unavailability(self):
        self.manager.get_plugin_by_id.side_effect = RuntimeError('registry is reloading')
        with self.assertRaisesRegex(host.FeatureUnavailable, 'registry is reloading'):
            self.adapter.refresh_resources()

    def test_replacement_while_reading_is_reported_before_publishing(self):
        replacement = SimpleNamespace(**vars(self.plugin))
        self.manager.get_plugin_by_id.side_effect = [self.plugin, replacement]
        with self.assertRaisesRegex(host.FeatureUnavailable, 'changed'):
            self.adapter.refresh_resources()

    def test_another_thread_cannot_rebind_a_slot_to_a_replacement(self):
        from concurrent.futures import ThreadPoolExecutor
        view = self.adapter.refresh_resources()
        replacement = SimpleNamespace(**vars(self.plugin))
        self.manager.get_plugin_by_id.return_value = replacement
        with ThreadPoolExecutor(max_workers=1) as pool:
            new_view = pool.submit(self.adapter.refresh_resources).result()
            self.assertFalse(self.adapter.dispatch('Reinforce', view.stratagems['Reinforce']))
            self.assertTrue(pool.submit(self.adapter.dispatch, 'Reinforce',
                                        new_view.stratagems['Reinforce']).result())
        self.assertIs(self.callback.call_args.args[0].plugin_base, replacement)
