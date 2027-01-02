"""The coordinator guards an assignment before delegating its current sequence."""
import unittest
import json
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

    def test_live_adoption_preserves_press_then_switches_full_slot(self):
        from importlib import import_module
        from .package_loader import plugin_module

        adapter = import_module(plugin_module('plugin_adapters.companion'))
        state = Path(self.enterContext(TemporaryDirectory()))
        host = adapter.CompanionHost(Mock(state_root=state / 'scan-state'), self.plugin)
        host.root.mkdir()
        default, alternate = 'CarryData', 'CyborgCarryData'
        items = [dict(id=key, category='mission', icon={'file': f'icons/{key}.png'})
                 for key in (default, alternate)]
        items[0]['directions'] = ['UP']

        def write_catalog():
            (host.root / 'catalog.json').write_text(json.dumps(dict(schema_version=1, stratagems=items)))

        write_catalog()
        cli = import_module(plugin_module('automatic_stratagems.go_cli'))
        with patch.object(cli.subprocess, 'run') as command:
            command.return_value = Mock(returncode=0, stderr=b'', stdout=(host.root / 'catalog.json').read_bytes())
            cli.refresh(host.root, force=True)
            self.assertIn('--refresh-community', command.call_args.args[0])
        self.coordinator.replace_resources(host.refresh_resources(), None)
        self.assertEqual(host.view.incomplete, (alternate,))
        self.host.refresh_resources = host.refresh_resources
        integration = self.plugin._automatic_integration
        integration.resources_changed.side_effect = lambda: self.coordinator.replace_resources(
            host.refresh_resources(), None)
        integration.prepare_runtime = Mock()
        integration.refresh_setup_row = Mock()
        live = self.plugin.live = self.rendering_action(self.live_module.LiveHUD)
        live.process = Mock()
        live.process.poll.return_value = None
        live.visible = lambda: True
        live.levels, live.arrivals, live.block_until = {}, {}, 0
        button = self.rendering_action(self.mod.AutomaticStratagem)
        button.on_ready_called = True
        button.assignment_icon = Mock()
        self.coordinator.actions.add(button)
        session = self.coordinator.session(button)
        session.finish(session.begin([1]), {'status': 'matched', 'rows': [{'id': default}]},
                       host.view.stratagems)
        button.render()
        button.on_key_down()
        items[1]['directions'] = ['DOWN']
        write_catalog()
        tile = dict(id=alternate, variant_default=default, state='arrows', directions=['DOWN'])
        frame = dict(layout='mission', frame_ms=1000000, tiles=[tile], charges={default: 2},
                     timers={default: dict(state='cooldown', percent=42)})
        with patch.object(self.live_module, 'time', return_value=1000):
            live.update_hud(live.process, dict(frame, catalog_changed=True))
            integration.prepare_runtime.assert_not_called()
            self.assertEqual(host.view.incomplete, ())
            self.assertEqual(session.snapshot().assignments[1], default)
            button.on_key_short_up()
            self.host.dispatch.assert_called_once_with(default, ('UP',), menu_open=True)
            live.block_until = 0
            live.update_hud(live.process, dict(frame, tiles=[dict(tile, directions=['LEFT'])]))
            self.assertEqual(session.snapshot().assignments, {1: default})
            live.update_hud(live.process, frame)
            self.assertEqual(session.snapshot().assignments, {1: alternate})
            button.assignment_icon.assert_called_with(alternate, False, 42, 2, None)
            live.update_hud(live.process, dict(frame, layout='none', tiles=[],
                                               timers={default: dict(state='cooldown', percent=54)}))
            button.assignment_icon.assert_called_with(alternate, False, 54, 2, None)
            # A restarted watcher can only guess the default until it sees arrows.
            bare = dict(id=default, variant_default=default, state='identified')
            live.update_hud(live.process, dict(frame, tiles=[bare]))
            self.assertEqual(session.snapshot().assignments, {1: alternate})
            tile.update(id=default, directions=['UP'])
            live.update_hud(live.process, frame)
            self.assertEqual(session.snapshot().assignments, {1: default})

    def test_live_timer_frames_render_over_the_whole_key(self):
        live = self.plugin.live = self.rendering_action(self.live_module.LiveHUD)
        live.visible = lambda: True
        live.process = Mock()
        live.arrivals, live.levels = {}, {}
        from importlib import import_module
        from .package_loader import plugin_module

        adapter = import_module(plugin_module('plugin_adapters.companion'))
        state = Path(self.enterContext(TemporaryDirectory()))
        host = adapter.CompanionHost(Mock(state_root=state / 'scan-state'), Mock())
        host.plugin.get_settings.return_value = {'show_labels': False}
        root = host.root
        (root / 'hud').mkdir(parents=True)
        (root / 'disabled').mkdir()
        icon = {'file': 'icons/A.png', 'hud': 'hud/A.png', 'disabled': 'disabled/A.png'}
        item = {'id': 'A', 'category': 'offensive', 'directions': ['UP'], 'icon': icon}
        (root / 'catalog.json').write_text(json.dumps({'schema_version': 1, 'stratagems': [item]}))
        source = Image.new('RGBA', (16, 16), '#803030')
        source.paste('red', (4, 0, 12, 16))
        source.save(root / icon['hud'])
        dim = Image.new('RGBA', (16, 16), '#202020')
        dim.paste('#707070', (4, 0, 12, 16))
        dim.save(root / icon['disabled'])
        self.coordinator.replace_resources(host.refresh_resources(), None)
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
                for x in range(icon.width):
                    layer = source if y < rows else dim
                    expected = (255, 255, 255, 255) if rows and y == rows else layer.getpixel((x, y))
                    self.assertEqual(icon.getpixel((x, y)), expected)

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
        self.assertEqual(ready, source)
        self.host.refresh_resources.assert_called_once()
        self.assertEqual(live.levels, {})

        for restriction, label in (({'global': 'jammed'}, 'JAMMED'),
                                   ({'stratagems': {'A': 'anti_air'}}, 'AA'),
                                   ({'stratagems': {'B': 'anti_air'}}, '')):
            live.update_hud(live.process, dict(layout='none', frame_ms=1000000, tiles=[],
                                               timers={'A': dict(state='cooldown', percent=25)}
                                               if label == 'AA' else {}, restrictions=restriction))
            for key in (button, saved):
                self.assertEqual(key.set_center_label.call_args.args[0], label)
                icon = key.set_media.call_args.kwargs['image']
                if label == 'AA':
                    self.assertEqual(icon.getpixel((8, 14)), source.getpixel((8, 14)))
                    red, green, blue, _ = icon.getpixel((0, 8))
                    self.assertGreater(red, source.getpixel((0, 8))[0])
                    self.assertGreater(red, 2 * max(green, blue))
                elif not label:
                    self.assertEqual(icon, source)
            if label == 'JAMMED':
                # The same noise must still reveal differences in the underlying icon.
                alternate = replace(self.coordinator.resources, artwork={'A': ('hud/A.png', None)})
                other = self.mod.hud_icon(alternate, 'A', (16, 16), effect=live.noise_frame)
                self.assertNotEqual(icon, other)
                live.tick(live.process)
                for key in (button, saved):
                    self.assertNotEqual(key.set_media.call_args.kwargs['image'], icon)
            self.host.dispatch.reset_mock()
            saved.on_key_down()
            button.on_key_down()
            button.on_key_short_up()
            self.assertEqual(self.host.dispatch.call_count, 2)

        live.on_key_down({})
        live.on_key_up({})
        live.on_key_hold_stop({})
        live.toggle_recording(live.process)
        live.process.stdin.write.assert_called_once_with(b'start\n')
        self.assertFalse(live.recording)
        live.block_until = 0
        live.process.poll.return_value = None
        self.coordinator.resources = replace(self.coordinator.resources, mission=frozenset({'A'}))
        tile = dict(id='A', state='arrows', directions=['DOWN'], charges=2)
        self.host.root = root
        recording = state / 'recordings' / '20261227T211030Z-123'
        recording.mkdir(parents=True)
        live.group_ids = {}
        snapshot = dict(layout='mission', frame_ms=1000000, tiles=[tile], timers={}, recording=True,
                        recording_session=recording.name)
        with patch.object(self.live_module, 'time', return_value=1000), \
                patch.object(self.coordinator, 'observe_mission') as observe:
            live.update_hud(live.process, snapshot)
            observe.assert_called_with(self.page, [])
            self.assertEqual(json.loads((recording / 'assignments.jsonl').read_text())['slots'], [[1, 1, 'A']])
            self.assertNotEqual(button.set_media.call_args.kwargs['image'], source)
            tile['directions'] = ['UP']
            live.update_hud(live.process, snapshot)
            observe.assert_called_with(self.page, ['A'])
            with patch.object(self.coordinator, 'reset_mission', return_value=True) as reset:
                loadout = dict(snapshot, layout='loadout', tiles=[])
                live.update_hud(live.process, loadout)
                reset.assert_not_called()
                for _ in range(2):
                    live.update_hud(live.process, dict(loadout, loadout_confirmed=True))
                reset.assert_called_once_with(self.page)
        self.assertTrue(live.recording)
        live.toggle_recording(live.process)
        live.process.stdin.write.assert_called_with(b'stop\n')
        frame({})
        live.update_hud(Mock(), snapshot)
        self.assertFalse(live.recording)
        self.assertEqual(button.set_media.call_args.kwargs['image'], source)

    def test_scan_reuses_only_fresh_complete_live_evidence(self):
        live = self.plugin.live = self.rendering_action(self.live_module.LiveHUD)
        live.visible = lambda: True
        live.process = Mock()
        live.process.poll.return_value = None
        live.block_until = 0
        live.arrivals, live.levels = {}, {}
        tile = dict(id='A', state='arrows', directions=['UP'])
        snapshot = dict(layout='mission', frame_ms=1000000, tiles=[tile], timers={})
        loadout = dict(snapshot, layout='loadout', tiles=[])
        with patch.object(self.live_module, 'time', return_value=1000), \
                patch.object(self.coordinator, 'observe_mission') as observe:
            view = replace(self.coordinator.resources, mission=frozenset(), stratagems={'A': ('UP',), 'B': ('DOWN',)})
            lobby = dict(loadout, loadout_confirmed=True, tiles=[dict(id=k, state='identified') for k in ('B', 'A')])
            live.update_hud(live.process, lobby)
            self.assertEqual([r['id'] for r in live.scan_report(view)['rows']], ['B', 'A'])
            self.coordinator.resources = view
            mission = dict(snapshot, tiles=[tile, dict(id='B', state='arrows', directions=['DOWN']),
                                            dict(state='unknown', candidates=['X', 'Y'])])
            live.update_hud(live.process, mission)
            observe.assert_called_with(self.page, ['A', 'B'])
            self.assertEqual(live.scan_report(view)['rows'][2]['candidates'], ['X', 'Y'])
            live.block_until = mission['frame_ms']
            self.assertIsNone(live.scan_report(view))
            live.block_until = 0
            for rejected in (dict(lobby, loadout_confirmed=False),
                             dict(lobby, restrictions={'global': 'jammed'}),
                             dict(mission, tiles=[tile]), dict(mission, tiles=lobby['tiles']),
                             dict(mission, tiles=mission['tiles'][:2] + [dict(state='unknown')])):
                live.update_hud(live.process, rejected)
                self.assertIsNone(live.scan_report(view))
            live.update_hud(live.process, lobby)
            with patch.object(self.live_module, 'time', return_value=1002):
                self.assertIsNone(live.scan_report(view))

    def test_preserves_runtime_rejection_and_releases_lock(self):
        self.host.dispatch.return_value = False
        self.assertFalse(self.coordinator.dispatch('A', self.host.refresh_resources(), lambda: True))
        self.assertFalse(self.coordinator.operation_lock.locked())
        self.host.dispatch.assert_called_once_with('A', ['UP'])


class KeyboardTests(unittest.TestCase):
    def test_modifier_hero_and_interrupted_input(self):
        from importlib import import_module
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
