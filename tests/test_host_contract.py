from dataclasses import FrozenInstanceError
from pathlib import Path
import subprocess
import sys
import unittest

from automatic_stratagems.host import FeatureConfig, ResourceView, feature_enabled


class HostContractTests(unittest.TestCase):
    def config(self, mode):
        owner = 'net_ty_helldivers_2_companion' if mode == 'companion' else 'net_jslay_helldivers_2'
        return FeatureConfig.for_plugin(owner, Path('/plugins') / owner, Path('/data'), mode)

    def test_always_on_companion_and_optional_embedded(self):
        for saved in ({}, {'automatic_stratagems_enabled': False},
                      {'automatic_stratagems_enabled': 'true'}):
            self.assertTrue(feature_enabled(self.config('companion'), saved))
            self.assertFalse(feature_enabled(self.config('embedded'), saved))
        self.assertTrue(feature_enabled(self.config('embedded'), {'automatic_stratagems_enabled': True}))

    def test_separate_identity_and_resources(self):
        companion = self.config('companion')
        embedded = self.config('embedded')
        resources = ResourceView(object(), embedded.plugin_root, {}, None, True)
        self.assertNotEqual(resources.root, companion.plugin_root)
        for config in (companion, embedded):
            self.assertEqual(config.state_root, Path('/data') / config.owner_id / 'scan-state')
            self.assertEqual(config.cache_root.parts[-2:], (config.owner_id, 'recognition'))
        with self.assertRaises(FrozenInstanceError):
            companion.mode = 'embedded'

    def test_stdlib_only(self):
        subprocess.run([sys.executable, '-S', '-c', 'import automatic_stratagems.host'], check=True)
