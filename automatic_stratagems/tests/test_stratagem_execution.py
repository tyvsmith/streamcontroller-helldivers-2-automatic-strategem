"""The coordinator guards an assignment before delegating its current sequence."""
import unittest

from .action_test_support import ActionTestHarness


class ExecutionTests(ActionTestHarness, unittest.TestCase):
    def test_guards_assignment_under_lock_before_delegation(self):
        view = self.host.refresh_resources()
        self.assertTrue(self.coordinator.dispatch('A', view, self.coordinator.operation_lock.locked))
        self.host.dispatch.assert_called_once_with('A', ['UP'])
        self.assertFalse(self.coordinator.dispatch('A', view, lambda: False))
        self.host.dispatch.assert_called_once()

    def test_preserves_runtime_rejection_and_releases_lock(self):
        self.host.dispatch.return_value = False
        self.assertFalse(self.coordinator.dispatch('A', self.host.refresh_resources(), lambda: True))
        self.assertFalse(self.coordinator.operation_lock.locked())
        self.host.dispatch.assert_called_once_with('A', ['UP'])


class KeyboardTests(unittest.TestCase):
    def test_modifier_hero_and_interrupted_input(self):
        from importlib import import_module
        from pathlib import Path
        from unittest.mock import Mock, patch
        from .package_loader import plugin_module

        adapter = import_module(plugin_module('plugin_adapters.companion'))
        key = adapter.ecodes
        host = adapter.CompanionHost(Mock(state_root=Path('unused')), Mock())
        host.plugin.get_settings.return_value = {'direction_key_layout': 'wasd'}
        host.refresh_resources = Mock(return_value=Mock(stratagems={'A': ('UP',)}))
        events = []

        def record(kind, code, down):
            events.append((code, down))
            if len(events) == 2 and down:
                raise OSError('Device disconnected')

        host.keyboard = first = Mock()
        host.keyboard.write.side_effect = record
        with patch.object(adapter, 'sleep'):
            host.hero = True
            self.assertTrue(host.dispatch('A', ['UP']))
            self.assertEqual(events, [(key.KEY_W, 1), (key.KEY_W, 0)])
            events.clear()
            host.hero = False
            with self.assertLogs(level='ERROR'):
                self.assertFalse(host.dispatch('A', ['UP']))
            self.assertEqual(events, [(key.KEY_LEFTCTRL, 1), (key.KEY_W, 1),
                                      (key.KEY_W, 0), (key.KEY_LEFTCTRL, 0)])
            first.close.assert_called_once()
            self.assertIsNone(host.keyboard)
            with patch.object(adapter, 'UInput', side_effect=adapter.UInputError('denied')), self.assertLogs(level='ERROR'):
                self.assertFalse(host.dispatch('A', ['UP']))

            host.plugin.get_settings.return_value = {}
            host.refresh_resources.return_value.stratagems['A'] = ('UP', 'LEFT')
            arrows = [(key.KEY_UP, 1), (key.KEY_UP, 0), (key.KEY_LEFT, 1), (key.KEY_LEFT, 0)]
            ctrl = [(key.KEY_LEFTCTRL, 1), (key.KEY_LEFTCTRL, 0)]
            with patch.object(adapter, 'UInput') as create:
                create.return_value.write.side_effect = lambda kind, code, down: events.append((code, down))
                events.clear()
                self.assertTrue(host.dispatch('A', ['UP', 'LEFT']))
                self.assertEqual(events, ctrl[:1] + arrows + ctrl[1:])
                host.plugin.get_settings.return_value = {'hold_modifier': False}
                events.clear()
                self.assertTrue(host.dispatch('A', ['UP', 'LEFT']))
                self.assertEqual(events, ctrl + arrows)
