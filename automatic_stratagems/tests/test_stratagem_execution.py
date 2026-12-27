"""The coordinator guards an assignment before delegating its current sequence."""
import unittest
from dataclasses import replace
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

    def test_live_timer_frames_render_over_the_whole_key(self):
        live = self.plugin.live = self.rendering_action(self.live_module.LiveHUD)
        live.visible = lambda: True
        live.process = Mock()
        live.arrivals, live.levels = {}, {}
        root = Path(self.enterContext(TemporaryDirectory()))
        path = root / 'masks' / 'A.png'
        path.parent.mkdir()
        source = Image.new('RGBA', (16, 16))
        source.paste((160, 60, 0, 255), (4, 0, 12, 16))
        source.save(path)
        self.plugin.upstream_path = root
        self.coordinator.replace_resources(replace(self.host.refresh_resources(), artwork={'A': ('offensive', 'A.png')}), None)
        button = self.rendering_action(self.mod.AutomaticStratagem)
        button.deck_controller = Mock()
        button.deck_controller.get_key_image_size.return_value = (16, 16)
        self.plugin.saved_actions = set()
        self.plugin.host = self.host
        self.host.refresh_resources = Mock(return_value=self.coordinator.resources)
        saved = self.rendering_action(self.live_module.SavedStratagem, {'stratagem': 'A'})
        saved.deck_controller = button.deck_controller
        saved.on_ready()
        self.coordinator.actions.add(button)
        session = self.coordinator.session(button)
        session.finish(session.begin([1]), {'status': 'matched', 'rows': [{'id': 'A'}]},
                       self.plugin.stratagems)

        def check_fill(rows):
            icon = button.set_media.call_args.kwargs['image']
            self.assertEqual(icon, saved.set_media.call_args.kwargs['image'])
            self.assertEqual(icon.size, (16, 16))
            for y in range(icon.height):
                if 0 < y < 15 and y != rows:
                    self.assertNotEqual(icon.getpixel((2, y)), icon.getpixel((8, y)))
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

        def frame(timers):
            live.update_hud(live.process, dict(layout='none', frame_ms=1000000,
                                               tiles=[], timers=timers))

        frame({'A': dict(state='inbound', remaining_seconds=9, percent=0)})
        button.set_center_label.assert_called_with('IN 9s')
        self.assertEqual(live.frame_ms, 0)
        check_fill(0)
        for percent, rows in ((25, 4), (75, 12)):
            frame({'A': dict(state='cooldown', percent=percent)})
            button.set_center_label.assert_called_with('')
            check_fill(rows)
        frame({})
        ready = button.set_media.call_args.kwargs['image']
        border, panel, art = (ready.getpixel((x, 8)) for x in (0, 2, 8))
        self.assertEqual(len({border, panel, art}), 3)
        for r, g, b, _ in (border, panel):
            self.assertGreater(r, max(g, b))
        self.host.refresh_resources.assert_called_once()
        self.assertEqual(live.levels, {})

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
