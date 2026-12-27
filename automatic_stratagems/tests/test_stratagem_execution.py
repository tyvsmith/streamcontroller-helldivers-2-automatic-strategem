"""The coordinator guards an assignment before delegating its current sequence."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from unittest.mock import Mock, patch

from .action_test_support import ActionTestHarness


class ExecutionTests(ActionTestHarness, unittest.TestCase):
    def test_guards_assignment_under_lock_before_delegation(self):
        view = self.host.refresh_resources()
        self.assertTrue(self.coordinator.dispatch('A', view, self.coordinator.operation_lock.locked))
        self.host.dispatch.assert_called_once_with('A', ['UP'])
        self.assertFalse(self.coordinator.dispatch('A', view, lambda: False))
        self.host.dispatch.assert_called_once()

        live = self.plugin.live = self.rendering_action(self.live_module.LiveHUD)
        live.visible = lambda: True
        live.process = Mock()
        live.process.poll.return_value = None
        live.block_until = 0
        with patch.object(self.live_module, 'time', return_value=1000):
            live.frame_ms = 998000
            self.assertFalse(live.menu_open())
            for expected in (True, False):
                live.frame_ms = 999950
                self.assertTrue(self.coordinator.dispatch('A', view, lambda: True, self.page))
                self.host.dispatch.assert_called_with('A', ['UP'], menu_open=expected)

    def test_hidden_cooldown_runs_until_expiry_or_visible_arrows(self):
        live = self.plugin.live = self.rendering_action(self.live_module.LiveHUD)
        live.visible = lambda: True
        live.process = Mock()
        live.cooldowns = self.live_module.Cooldowns()
        live.arrivals, live.levels, live.sequence = {}, {}, None
        root = Path(self.enterContext(TemporaryDirectory()))
        path = root / 'icons' / 'A.png'
        path.parent.mkdir()
        source = Image.new('RGBA', (16, 16))
        source.paste('red', (4, 0, 12, 16))
        source.save(path)
        self.plugin.upstream_path = root
        self.coordinator.replace_resources(self.host.refresh_resources(), None)
        button = self.rendering_action(self.mod.AutomaticStratagem)
        button.deck_controller = Mock()
        button.deck_controller.get_key_image_size.return_value = (8, 8)
        self.coordinator.actions.add(button)
        session = self.coordinator.session(button)
        session.finish(session.begin([1]), {'status': 'matched', 'rows': [{'id': 'A'}]},
                       self.plugin.stratagems)

        def check_fill(rows):
            icon = button.set_media.call_args.kwargs['image']
            self.assertEqual(icon.size, (8, 8))
            for y in range(icon.height):
                if not rows or y != rows:
                    self.assertNotEqual(icon.getpixel((0, y)), icon.getpixel((4, y)))
                for x in range(icon.width):
                    r, g, b, a = icon.getpixel((x, y))
                    self.assertEqual(a, 255)
                    if rows and y == rows:
                        self.assertEqual((r, g, b), (255, 255, 255))
                    elif y < rows:
                        self.assertGreater(max(r, g, b) - min(r, g, b), 0)
                    else:
                        self.assertEqual(r, g)
                        self.assertEqual(g, b)
                        self.assertLess(r, 255)

        timer = dict(id='A', state='cooldown', remaining_seconds=30, progress=.25)
        with patch.object(self.live_module, 'time', return_value=1000), patch.object(
                self.live_module, 'monotonic', return_value=100) as clock:
            def frame(seq, tiles):
                live.update_hud(live.process, dict(layout='mission' if tiles else 'none',
                                                   frame_ms=1000000, sequence=seq, tiles=tiles))
            clock.return_value = 87
            inbound = dict(id='A', state='inbound', remaining_seconds=9)
            frame(0, [inbound])
            button.set_center_label.assert_called_with('IN 9s')
            self.assertEqual(live.frame_ms, 0)
            check_fill(0)
            clock.return_value = 92
            frame(0, [inbound])
            button.set_center_label.assert_called_with('IN 4s')
            clock.return_value = 97
            live.check_page(live.process)
            button.set_center_label.assert_called_with('')
            check_fill(0)
            clock.return_value = 100
            live.check_page(live.process)
            button.set_media.assert_called_with(media_path=str(path))
            frame(1, [timer])
            button.set_center_label.assert_called_with('')
            check_fill(2)
            clock.return_value = 110
            frame(1, [timer])
            frame(2, [dict(timer, remaining_seconds=20, progress=.5)])
            frame(3, [dict(timer, remaining_seconds=509)])
            frame(4, [])
            self.assertEqual(live.levels, {'A': 50})
            clock.return_value = 128
            live.check_page(live.process)
            self.assertEqual(live.levels, {'A': 95})
            clock.return_value = 130
            live.check_page(live.process)
            self.assertEqual(live.levels, {})
            frame(5, [dict(id='A', state='cooldown', progress=.5)])
            clock.return_value = 140
            live.check_page(live.process)
            check_fill(6)
            frame(6, [dict(id='A', state='arrows')])
            button.set_media.assert_called_with(media_path=str(path))
            for change in button.set_background_color.call_args_list:
                self.assertEqual(change.args, ([0, 0, 0, 255],))
            self.assertEqual(live.levels, {})

    def test_estimate_requires_cooldown_evidence(self):
        timers = self.live_module.Cooldowns()
        timers.observe([dict(id='A', state='overlay', progress=.2)], 0)
        self.assertEqual(timers.levels(0), {})
        timers.observe([dict(id='A', state='cooldown', progress=.2)], 0)
        timers.observe([dict(id='A', state='cooldown', progress=.3)], 10)
        timers.observe([dict(id='A', state='cooldown', progress=.6)], 20)
        self.assertEqual(timers.levels(30), {'A': 80})
        timers.observe([dict(id='B', state='cooldown', progress=.2)], 50)
        timers.observe([dict(id='C', state='cooldown', progress=.25)], 50)
        timers.observe([dict(id='C', state='cooldown', progress=.5)], 90)
        timers.observe([dict(id='C', state='cooldown', progress=.75)], 130)
        self.assertEqual(timers.levels(170), {'B': 20})

    def test_preserves_runtime_rejection_and_releases_lock(self):
        self.host.dispatch.return_value = False
        self.assertFalse(self.coordinator.dispatch('A', self.host.refresh_resources(), lambda: True))
        self.assertFalse(self.coordinator.operation_lock.locked())
        self.host.dispatch.assert_called_once_with('A', ['UP'])


class KeyboardTests(unittest.TestCase):
    def test_modifier_hero_and_interrupted_input(self):
        from importlib import import_module
        from pathlib import Path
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
                events.clear()
                self.assertTrue(host.dispatch('A', ['UP', 'LEFT'], menu_open=True))
                self.assertEqual(events, arrows)
