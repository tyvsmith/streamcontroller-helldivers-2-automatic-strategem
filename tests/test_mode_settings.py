import importlib
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock

from automatic_stratagems.host import FeatureConfig
from automatic_stratagems.provision.runtime_install import ensure_scanner_runtime


class ModeSettingsTests(unittest.TestCase):
    def test_install_hook_policy_preserves_legacy_false(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for mode, expected in [('companion', 'ready'), ('embedded', 'disabled')]:
                config = FeatureConfig.for_plugin('owner', root, root, mode)
                check = Mock()
                status = ensure_scanner_runtime(root, {'automatic_stratagems_enabled': False},
                                                config=config, flatpak=False, check=check)
                self.assertEqual(status['state'], expected)
                self.assertEqual(check.called, mode == 'companion')

    def test_feature_owned_back_artwork(self):
        root = Path(__file__).resolve().parents[1]
        self.assertTrue((root / 'automatic_stratagems/assets/icons/_stepbakcward.png').is_file())
