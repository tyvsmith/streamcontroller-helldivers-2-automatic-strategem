from dataclasses import replace
import json
from pathlib import Path
import sys
import threading
import time
import types
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import ANY, Mock, patch

from .action_test_support import ActionTestHarness


class ActionLifecycleTests(ActionTestHarness, unittest.TestCase):
    def test_disabled_buttons_preserve_assignments_and_block_execution_and_clear(self):
        action = self.rendering_action(self.mod.AutomaticStratagem)
        session = self.coordinator.session(action)
        token = session.begin([1])
        session.finish(token, {'status': 'matched', 'rows': [{'id': 'A'}]}, self.plugin.stratagems)
        action.displayed = (session.snapshot().revision, 1, 'A')
        action.on_key_down()
        self.coordinator.disable_compatibility('unsupported')
        with patch.object(self.host, 'dispatch') as execute:
            action.on_key_short_up()
            execute.assert_not_called()
        self.coordinator.clear(action)
        self.assertEqual(session.snapshot().assignments[1], 'A')
        for cls in (self.mod.AutomaticStratagem, self.mod.AutomaticStratagemScanner):
            button = self.rendering_action(cls)
            button.render()
            button.set_bottom_label.assert_called_with('Disabled')
        self.assertEqual(session.snapshot().assignments[1], 'A')

    def test_disabling_scan_rejects_pending_result_and_worker_releases_lock(self):
        action = self.rendering_action(self.mod.AutomaticStratagem)
        self.coordinator.actions.add(action)
        action.on_ready_called = True
        session = self.coordinator.session(action)
        with patch.object(self.mod.scan_lifecycle, 'Thread') as thread, \
             patch.object(self.mod.scan_lifecycle, 'run_scan', return_value={'status':'matched', 'rows':[{'id':'A'}]}), \
             patch.object(self.mod.scan_lifecycle.GLib, 'idle_add', side_effect=lambda f,*args:f(*args)):
            self.coordinator.start(action, replace=True)
            worker = thread.call_args.kwargs['target']
            self.assertTrue(self.coordinator.operation_lock.locked())
            self.coordinator.disable_compatibility('unsupported')
            self.assertTrue(self.coordinator.operation_lock.locked())
            worker()
        self.assertFalse(self.coordinator.operation_lock.locked())
        self.assertNotIn('A', session.snapshot().assignments.values())

    def test_sessions_are_scoped_to_deck_page_and_group(self):
        a=self.action(); s=self.coordinator.session(a)
        self.assertIs(self.coordinator.session(a),s)
        a.get_settings.return_value={'group':'other'}
        self.assertIsNot(self.coordinator.session(a),s)

    def test_late_result_after_page_change_is_rejected(self):
        a=self.action(); s=self.coordinator.session(a); token=s.begin([1])
        self.coordinator.page_changed(self.deck,'/tmp/HD2.json','/tmp/Else.json')
        self.assertFalse(s.finish(token,{'status':'matched','rows':[{'id':'A'}]},self.plugin.stratagems))

    def test_busy_input_does_not_launch_scanner(self):
        a, other = self.action(), self.action()
        session = self.coordinator.session(a)
        before = session.snapshot()
        self.coordinator.operation_lock.acquire()
        with patch.object(self.mod.scan_lifecycle,'Thread') as thread:
            self.coordinator.start(a)
            thread.assert_not_called()
        a.show_error.assert_called_once_with(duration=3)
        other.show_error.assert_not_called()
        self.coordinator.operation_lock.release()
        self.assertEqual(session.snapshot(), before)

    def test_active_session_rejection_marks_only_initiator_busy(self):
        action = self.action()
        other = self.action()
        session = self.coordinator.session(action)
        session.begin({1: 'any'})

        with patch.object(self.mod.scan_lifecycle, 'Thread') as thread:
            self.coordinator.start(action)

        thread.assert_not_called()
        action.show_error.assert_called_once_with(duration=3)
        other.show_error.assert_not_called()
        self.assertFalse(self.coordinator.operation_lock.locked())

    def test_setup_failures_release_input_and_allow_a_later_scan(self):
        action = self.action()
        slot = self.rendering_action(self.mod.AutomaticStratagem)
        self.coordinator.actions.add(slot)
        action.get_settings.side_effect = ValueError('invalid action settings')
        self.coordinator.start(action)
        self.assertFalse(self.coordinator.operation_lock.locked())

        action.get_settings.side_effect = None
        action.get_settings.return_value = {'slot': 1}
        with patch.object(self.mod.scan_lifecycle, 'Thread') as thread:
            self.coordinator.start(action)
        thread.assert_called_once()
        self.assertTrue(self.coordinator.operation_lock.locked())
        self.coordinator.operation_lock.release()

    def test_persistence_failure_after_begin_releases_input(self):
        action = self.action()
        with patch.object(self.coordinator.registry, 'persist', side_effect=RuntimeError('write failed')):
            self.coordinator.start(action)
        self.assertFalse(self.coordinator.operation_lock.locked())
        self.assertNotEqual(self.coordinator.session(action).snapshot().status, 'scanning')

    def test_thread_start_failure_releases_input(self):
        action = self.action()
        thread = Mock()
        thread.start.side_effect = RuntimeError('thread unavailable')
        with patch.object(self.mod.scan_lifecycle, 'Thread', return_value=thread):
            self.coordinator.start(action)
        self.assertFalse(self.coordinator.operation_lock.locked())
        self.assertEqual(self.coordinator.session(action).snapshot().status, 'failed')

    def test_failed_main_context_queue_cancels_without_worker_render(self):
        action = self.rendering_action(self.mod.AutomaticStratagem)
        action.render = Mock()
        action.on_ready_called = True
        self.coordinator.actions.add(action)
        with patch.object(self.mod.scan_lifecycle, 'Thread') as thread, \
             patch.object(self.mod.scan_lifecycle, 'run_scan', return_value={'status': 'matched', 'rows': [{'id': 'A'}]}), \
             patch.object(self.mod.scan_lifecycle.GLib, 'idle_add', side_effect=RuntimeError('queue closed')):
            self.coordinator.start(action, replace=True)
            action.render.reset_mock()
            thread.call_args.kwargs['target']()
        self.assertFalse(self.coordinator.operation_lock.locked())
        self.assertEqual(self.coordinator.session(action).snapshot().status, 'idle')
        action.render.assert_not_called()

    def test_real_worker_process_finishes_through_queued_main_callback(self):
        from automatic_stratagems import scan_runner
        action = self.rendering_action(self.mod.AutomaticStratagem)
        action.on_ready_called = True
        self.coordinator.actions.add(action)
        report = {'schema_version': 1, 'status': 'matched',
                  'rows': [{'id': 'A', 'name': 'A', 'sequence': ['UP']}],
                  'warnings': []}
        command = [sys.executable, '-c', f'import json; print(json.dumps({report!r}))']
        queued = []
        with TemporaryDirectory() as directory, \
             patch.object(scan_runner, 'check_scan_setup'), \
             patch.object(scan_runner, 'resolve_scanner_runtime', return_value=Mock(
                 interpreter=Path(sys.executable), env={}, profile='native',
                 runtime_root=None)), \
             patch.object(scan_runner, 'scan_command', return_value=command), \
             patch.object(self.mod.scan_lifecycle, 'run_scan', side_effect=scan_runner.run_scan), \
             patch.object(self.mod.scan_lifecycle.GLib, 'idle_add',
                          side_effect=lambda callback, *args: queued.append((callback, args)) or 1):
            self.plugin.PATH = directory
            self.coordinator.start(action, replace=True)
            self.wait_for_input_release()
        self.assertEqual(self.coordinator.session(action).snapshot().status, 'scanning')
        self.assertEqual(len(queued), 1)
        callback, args = queued.pop()
        callback(*args)
        self.assertEqual(self.coordinator.session(action).snapshot().assignments[1], 'A')

    def test_disable_cancels_and_reaps_real_worker_process(self):
        from automatic_stratagems import scan_runner
        action = self.rendering_action(self.mod.AutomaticStratagem)
        action.on_ready_called = True
        self.coordinator.actions.add(action)
        with TemporaryDirectory() as directory:
            child_pid = Path(directory) / 'scanner.pid'
            command = [sys.executable, '-c',
                       f'import os,pathlib,time; pathlib.Path({str(child_pid)!r}).write_text(str(os.getpid())); time.sleep(60)']
            with patch.object(scan_runner, 'check_scan_setup'), \
                 patch.object(scan_runner, 'resolve_scanner_runtime', return_value=Mock(
                     interpreter=Path(sys.executable), env={}, profile='native',
                     runtime_root=None)), \
                 patch.object(scan_runner, 'scan_command', return_value=command), \
                 patch.object(self.mod.scan_lifecycle, 'run_scan', side_effect=scan_runner.run_scan), \
                 patch.object(self.mod.scan_lifecycle.GLib, 'idle_add', return_value=1):
                self.plugin.PATH = directory
                self.coordinator.start(action, replace=True)
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline and not child_pid.exists():
                    time.sleep(.01)
                self.assertTrue(child_pid.exists())
                self.coordinator.disable_compatibility('unsupported')
                self.wait_for_input_release()
            pid = int(child_pid.read_text())
            self.assertFalse(Path(f'/proc/{pid}').exists())
            self.assertEqual(self.coordinator.session(action).snapshot().status, 'idle')

    def test_shutdown_cancels_joins_and_rejects_future_scans(self):
        from automatic_stratagems import scan_runner
        action = self.rendering_action(self.mod.AutomaticStratagem)
        action.on_ready_called = True
        self.coordinator.actions.add(action)
        with TemporaryDirectory() as directory:
            child_pid = Path(directory) / 'scanner.pid'
            command = [sys.executable, '-c',
                       f'import os,pathlib,time; pathlib.Path({str(child_pid)!r}).write_text(str(os.getpid())); time.sleep(60)']
            with patch.object(scan_runner, 'check_scan_setup'), \
                 patch.object(scan_runner, 'resolve_scanner_runtime', return_value=Mock(
                     interpreter=Path(sys.executable), env={}, profile='native',
                     runtime_root=None)), \
                 patch.object(scan_runner, 'scan_command', return_value=command), \
                 patch.object(self.mod.scan_lifecycle, 'run_scan', side_effect=scan_runner.run_scan), \
                 patch.object(self.mod.scan_lifecycle.GLib, 'idle_add', return_value=1):
                self.plugin.PATH = directory
                self.coordinator.start(action, replace=True)
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline and not child_pid.exists():
                    time.sleep(.01)
                self.assertTrue(child_pid.exists())
                self.assertTrue(self.coordinator.shutdown())
                self.assertFalse(self.coordinator.operation_lock.locked())
                with patch.object(self.mod.scan_lifecycle, 'Thread') as thread:
                    self.coordinator.start(action, replace=True)
                thread.assert_not_called()
            pid = int(child_pid.read_text())
            self.assertFalse(Path(f'/proc/{pid}').exists())

    def test_shutdown_blocks_retained_assignment_execution(self):
        action = self.rendering_action(self.mod.AutomaticStratagem)
        session = self.coordinator.session(action)
        token = session.begin({1: 'any'})
        session.finish(token, {'status': 'matched', 'rows': [{'id': 'A'}]},
                       self.plugin.stratagems)
        action.displayed = (session.snapshot().revision, 1, 'A')
        self.coordinator.shutdown()
        with patch.object(self.host, 'dispatch') as execute:
            action.on_key_down()
            action.on_key_short_up()
        execute.assert_not_called()

    def test_disable_during_blocked_setup_prevents_worker_launch(self):
        action = self.rendering_action(self.mod.AutomaticStratagem)
        action.on_ready_called = True
        self.coordinator.actions.add(action)
        entered = threading.Event()
        resume = threading.Event()
        original_persist = self.coordinator.registry.persist

        def blocked_persist(*args):
            entered.set()
            self.assertTrue(resume.wait(3))
            original_persist(*args)

        scanner_thread = Mock()
        with patch.object(self.coordinator.registry, 'persist', side_effect=blocked_persist), \
             patch.object(self.mod.scan_lifecycle, 'Thread', return_value=scanner_thread):
            setup = threading.Thread(target=self.coordinator.start, args=(action,),
                                     kwargs={'replace': True})
            setup.start()
            self.assertTrue(entered.wait(3))
            self.assertIn(self.coordinator.context(action), self.coordinator.active_scans)
            self.coordinator.disable_compatibility('unsupported')
            resume.set()
            setup.join(3)
        self.assertFalse(setup.is_alive())
        scanner_thread.start.assert_not_called()
        self.assertFalse(self.coordinator.operation_lock.locked())

    def test_shutdown_waits_for_blocked_setup_to_abort(self):
        action = self.rendering_action(self.mod.AutomaticStratagem)
        action.on_ready_called = True
        self.coordinator.actions.add(action)
        entered = threading.Event()
        resume = threading.Event()
        original_persist = self.coordinator.registry.persist

        def blocked_persist(*args):
            entered.set()
            self.assertTrue(resume.wait(3))
            original_persist(*args)

        scanner_thread = Mock()
        result = []
        with patch.object(self.coordinator.registry, 'persist', side_effect=blocked_persist), \
             patch.object(self.mod.scan_lifecycle, 'Thread', return_value=scanner_thread):
            setup = threading.Thread(target=self.coordinator.start, args=(action,),
                                     kwargs={'replace': True})
            setup.start()
            self.assertTrue(entered.wait(3))
            shutdown = threading.Thread(
                target=lambda: result.append(self.coordinator.shutdown()))
            shutdown.start()
            operation = self.coordinator.active_scans[self.coordinator.context(action)]
            self.assertTrue(operation.cancel.wait(3))
            self.assertTrue(shutdown.is_alive())
            resume.set()
            setup.join(3)
            shutdown.join(3)
        self.assertEqual(result, [True])
        scanner_thread.start.assert_not_called()
        self.assertFalse(self.coordinator.operation_lock.locked())

    def test_disable_after_worker_exit_rejects_queued_completion(self):
        action = self.rendering_action(self.mod.AutomaticStratagem)
        action.on_ready_called = True
        self.coordinator.actions.add(action)
        queued = []
        with patch.object(self.mod.scan_lifecycle, 'run_scan',
                          return_value={'status': 'matched', 'rows': [{'id': 'A'}]}), \
             patch.object(self.mod.scan_lifecycle.GLib, 'idle_add',
                          side_effect=lambda callback, *args: queued.append((callback, args)) or 1):
            self.coordinator.start(action, replace=True)
            self.wait_for_input_release()
        self.assertEqual(self.coordinator.active_scans, {})
        self.coordinator.disable_compatibility('unsupported')
        callback, args = queued.pop()
        callback(*args)
        self.assertNotIn('A', self.coordinator.session(action).snapshot().assignments.values())

    def test_automatic_ignores_stale_display_revision(self):
        a=self.mod.AutomaticStratagem.__new__(self.mod.AutomaticStratagem)
        a.plugin_base=self.plugin; self.plugin.scan_coordinator=self.coordinator
        a.deck_controller=self.deck; a.page=self.page
        a.get_settings=lambda:{'slot':1}; a.get_is_present=lambda:True
        a.has_custom_user_asset=lambda:False; a.has_image_control=lambda:True
        a.has_label_controls=lambda:[True]*3
        a.displayed=None
        s=self.coordinator.session(a); t=s.begin([1]); s.finish(t,{'status':'matched','rows':[{'id':'A'}]},self.plugin.stratagems)
        with patch.object(self.host, 'dispatch') as execute:
            a.on_key_down(); a.on_key_short_up(); execute.assert_not_called()
            a.displayed=(s.snapshot().revision,1,'A'); a.on_key_down(); a.on_key_short_up()
            self.assertEqual(execute.call_args.args, ('A', ['UP']))
            a.on_key_down()
            s.cancel()
            a.on_key_short_up()
            execute.assert_called_once()

    def test_host_update_forces_redraw_of_same_snapshot(self):
        a=self.rendering_action(self.mod.AutomaticStratagem)
        a.displayed=(1,1,'A'); a.render=Mock()
        a.on_update()
        self.assertIsNone(a.displayed)
        a.render.assert_called_once()

    def test_scan_completion_updates_slots_and_releases_input(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.coordinator = self.make_coordinator(state_dir=directory.name)
        self.deck = type('Deck', (), {'serial_number': lambda self: 'deck-one'})()
        a=self.action()
        a.get_settings.return_value={'capture_backend':'gamescope'}
        slot=self.mod.AutomaticStratagem.__new__(self.mod.AutomaticStratagem)
        slot.deck_controller=self.deck; slot.page=self.page; slot.plugin_base=self.plugin
        slot.get_settings=lambda:{'slot':1}; slot.get_is_present=lambda:True
        slot.on_ready_called=True; slot.render=Mock()
        self.coordinator.actions.add(slot)
        report={'status':'matched','rows':[{'id':'A'}]}
        with patch.object(self.mod.scan_lifecycle,'Thread') as thread, patch.object(self.mod.scan_lifecycle,'run_scan',return_value=report) as scan, patch.object(self.mod.scan_lifecycle.GLib,'idle_add',side_effect=lambda f,*args:f(*args)):
            thread.side_effect=lambda **kw: types.SimpleNamespace(start=kw['target'])
            self.coordinator.start(a)
            scan.assert_called_once_with('/tmp/plugin', backend='gamescope', workers=2,
                                         cancel_event=ANY, upstream_path=Path('/tmp/plugin'),
                                         owner_id=self.host.config.owner_id, cache_root=self.host.config.cache_root)
        self.assertEqual(self.coordinator.session(a).snapshot().assignments[1],'A')
        self.assertFalse(self.coordinator.operation_lock.locked())
        self.assertEqual(slot.render.call_count,2)
        saved = json.loads(self.coordinator.store.path(self.coordinator.identity(a)).read_text())
        self.assertEqual(saved['slots']['1']['id'], 'A')
        self.assertEqual(saved['status'], 'ready')
        self.assertIsNotNone(saved['last_scan_at'])

    def test_scanner_failure_releases_input_and_retains_old_results(self):
        a=self.action()
        slot=self.mod.AutomaticStratagem.__new__(self.mod.AutomaticStratagem)
        slot.deck_controller=self.deck; slot.page=self.page; slot.plugin_base=self.plugin
        slot.get_settings=lambda:{'slot':1}; slot.get_is_present=lambda:True
        slot.on_ready_called=True; slot.render=Mock()
        self.coordinator.actions.add(slot)
        s=self.coordinator.session(a); t=s.begin([1]); s.finish(t,{'status':'matched','rows':[{'id':'A'}]},self.plugin.stratagems)
        with patch.object(self.mod.scan_lifecycle,'Thread') as thread, patch.object(self.mod.scan_lifecycle,'run_scan',side_effect=ValueError('Focus game')), patch.object(self.mod.scan_lifecycle.GLib,'idle_add',side_effect=lambda f,*args:f(*args)):
            thread.side_effect=lambda **kw: types.SimpleNamespace(start=kw['target'])
            self.coordinator.start(a)
        self.assertEqual(s.snapshot().status,'failed')
        self.assertEqual(s.snapshot().assignments[1],'A')
        self.assertFalse(self.coordinator.operation_lock.locked())

    def test_image_report_is_validated_without_persisting_history(self):
        action, root = self.temporary_setup()
        settings = {'group': 'HD2', 'scan_mode': 'new_page',
                    'capture_backend': 'screenshot'}
        self.plugin_settings['screenshot_folder'] = str(root / 'captures')

        def set_settings(updated):
            settings.clear()
            settings.update(updated)

        action.get_settings.side_effect = lambda: dict(settings)
        action.set_settings.side_effect = set_settings
        metadata = {
            'kind': 'file', 'selection': 'folder',
            'path': str(root / 'captures' / 'latest.png'),
            'mtime_ns': 123, 'size_bytes': 456, 'fingerprint': 'a' * 64,
        }
        report = {'status': 'no_detections', 'rows': [], 'source': metadata}

        with patch.object(self.mod.scan_lifecycle, 'Thread') as thread, \
             patch.object(self.mod.scan_lifecycle, 'run_scan', return_value=report) as scan, \
             patch.object(self.mod.scan_lifecycle.GLib, 'idle_add',
                          side_effect=lambda callback, *args: callback(*args)):
            thread.side_effect = lambda **kwargs: types.SimpleNamespace(
                start=kwargs['target'])
            self.coordinator.start(action, replace=True)

        scan.assert_called_once_with(
            self.plugin.PATH, backend='screenshot', workers=2,
            cancel_event=ANY, upstream_path=Path('/tmp/plugin'),
                                         owner_id=self.host.config.owner_id, cache_root=self.host.config.cache_root,
            image_source={'kind': 'folder', 'path': str(root / 'captures'),
                          'trigger': 'hotkey', 'hotkey': 'KEY_F12',
                          'script': '', 'delete_after_scan': True,
                          'previous_fingerprint': None, 'allow_rescan': True})
        self.assertEqual(settings, {
            'group': 'HD2', 'scan_mode': 'new_page',
            'capture_backend': 'screenshot'})
        self.assertEqual(list((root / 'temporary-pages').glob('*.json')), [])

    def test_image_result_after_direct_source_change_is_rejected(self):
        action, root = self.temporary_setup()
        settings = {'group': 'HD2', 'scan_mode': 'new_page',
                    'capture_backend': 'screenshot'}
        self.plugin_settings['screenshot_folder'] = str(root)
        action.get_settings.side_effect = lambda: dict(settings)
        action.set_settings.side_effect = lambda updated: settings.update(updated)
        report = {
            'status': 'matched', 'rows': [{'id': 'A'}],
            'source': {'kind': 'file', 'selection': 'folder',
                       'path': str(root / 'first.png'), 'mtime_ns': 123,
                       'size_bytes': 456, 'fingerprint': 'a' * 64},
        }
        queued = []
        with patch.object(self.mod.scan_lifecycle, 'Thread') as thread, \
             patch.object(self.mod.scan_lifecycle, 'run_scan', return_value=report), \
             patch.object(self.mod.scan_lifecycle.GLib, 'idle_add',
                          side_effect=lambda callback, *args:
                          queued.append((callback, args)) or 1):
            self.coordinator.start(action, replace=True)
            thread.call_args.kwargs['target']()
            self.plugin_settings['screenshot_folder'] = str(root / 'other')
            callback, args = queued.pop()
            callback(*args)

        self.assertNotIn('image_source_last_fingerprint', settings)
        self.assertEqual(list((root / 'temporary-pages').glob('*.json')), [])
        self.assertFalse(self.coordinator.operation_lock.locked())

    def test_image_result_outside_selected_path_is_rejected(self):
        action, root = self.temporary_setup()
        settings = {
            'group': 'HD2', 'scan_mode': 'new_page',
            'capture_backend': 'steam', 'image_source_kind': 'folder',
            'image_source_path': str(root / 'selected'),
        }
        action.get_settings.side_effect = lambda: dict(settings)
        action.set_settings.side_effect = lambda updated: settings.update(updated)
        report = {
            'status': 'matched', 'rows': [{'id': 'A'}],
            'source': {'kind': 'file', 'selection': 'folder',
                       'path': str(root / 'other' / 'frame.png'),
                       'mtime_ns': 123, 'size_bytes': 456,
                       'fingerprint': 'a' * 64},
        }

        self.synchronous_scan(action, report)

        self.assertNotIn('image_source_last_fingerprint', settings)
        self.assertEqual(list((root / 'temporary-pages').glob('*.json')), [])
        self.assertEqual(action._scan_attempt.status, 'failed')


    def test_an_ordinary_scan_failure_reports_the_scanner_error(self):
        action = self.action()
        slot = self.rendering_action(self.mod.AutomaticStratagem)
        self.coordinator.actions.add(slot)

        self.synchronous_scan(action, error=RuntimeError('scanner crashed'))
        self.assertEqual(self.coordinator.session(action).snapshot().message,
                         'scanner crashed')



class ActionEntryExitTests(ActionTestHarness, unittest.TestCase):
    """Action presses that end before reaching the scan lifecycle."""

    def pressed_slot(self, *, scanning=False):
        action = self.rendering_action(self.mod.AutomaticStratagem)
        action.show_error = Mock()
        session = self.coordinator.session(action)
        if scanning:
            session.begin({1: 'any'})
        action.on_key_down()
        action.displayed = (session.snapshot().revision, 1, None)
        return action, session

    def test_tapping_an_empty_slot_while_its_group_scans_marks_it_busy(self):
        action, session = self.pressed_slot(scanning=True)
        with patch.object(self.coordinator, 'start') as start:
            action.on_key_short_up()
        start.assert_not_called()
        action.show_error.assert_called_once_with(duration=3)
        self.assertEqual(session.snapshot().status, 'scanning')
        self.assertFalse(self.coordinator.operation_lock.locked())

    def test_tapping_an_empty_slot_while_disabled_does_nothing(self):
        action, _ = self.pressed_slot()
        self.coordinator.disable_compatibility('unsupported')
        with patch.object(self.coordinator, 'start') as start:
            action.on_key_short_up()
        start.assert_not_called()
        action.show_error.assert_not_called()

    def test_tapping_an_idle_empty_slot_starts_a_scan(self):
        action, _ = self.pressed_slot()
        with patch.object(self.coordinator, 'start') as start:
            action.on_key_short_up()
        start.assert_called_once_with(action, replace=True)

    def page_opener(self):
        action = self.rendering_action(
            self.mod.AutomaticStratagemPage, {'capture_backend': 'gamescope'})
        action.show_error = Mock()
        action.on_key_down()
        return action

    def test_page_opener_scans_only_on_cache_miss(self):
        for cached in (True, False):
            action = self.page_opener()
            with self.subTest(cached=cached), \
                 patch.object(self.coordinator, 'open_cached_page', return_value=cached) as open_page, \
                 patch.object(self.coordinator, 'start') as start:
                action.on_key_short_up()
                open_page.assert_called_once_with(action)
                if cached:
                    start.assert_not_called()
                else:
                    start.assert_called_once_with(action, replace=True)
                action.show_error.assert_not_called()

    def test_a_page_opener_whose_cache_cannot_open_is_marked_without_scanning(self):
        action = self.page_opener()
        with patch.object(self.coordinator, 'open_cached_page',
                          side_effect=OSError('unreadable')), \
             patch.object(self.coordinator, 'start') as start, \
             patch.object(self.mod, 'log'):
            action.on_key_short_up()
        start.assert_not_called()
        action.show_error.assert_called_once_with(duration=3)
        self.assertFalse(self.coordinator.operation_lock.locked())


class ActionSlotCapacityTests(ActionTestHarness, unittest.TestCase):
    """Update scans fill the present slots they can and fail on what does not fit."""

    def slots(self, *present):
        self.plugin.stratagems = {key: ['UP'] for key in 'ABCD'}
        actions = []
        for slot, visible in enumerate(present, start=1):
            action = self.page_automatic_action(
                (0, slot), {'slot': slot}, state=0 if visible else 1)
            action.get_is_present = lambda visible=visible: visible
            action.on_ready_called = True
            self.coordinator.actions.add(action)
            actions.append(action)
        session = self.coordinator.session(actions[0])
        token = session.begin(range(1, len(present) + 1))
        session.finish(token, {'status': 'matched', 'rows': [{'id': 'A'}, {'id': 'B'}]},
                       self.plugin.stratagems)
        scanner = self.action()
        scanner.get_settings.return_value = {'capture_backend': 'gamescope'}
        return session, scanner

    def test_live_mission_additions_only_fill_visible_compatible_vacancies(self):
        self.temporary_setup()
        self.plugin.stratagems.update(BomberNuke=['UP'], BomberRearm=['DOWN'], Hellbomb=['LEFT'])
        self.colors.update(A='blue', BomberNuke='red', BomberRearm='red', Hellbomb='yellow')
        mission = frozenset({'Hellbomb', 'ReinforcementBeacon', 'AmmoRack', 'SOSBeacon'})
        self.plugin.stratagems.update(dict.fromkeys(mission, ['LEFT']))
        self.colors.update(dict.fromkeys(mission, 'yellow'))
        self.coordinator.resources = replace(self.coordinator.resources, mission=mission)
        filters = {1: 'any', 2: 'red', 3: 'yellow', 4: 'blue', 5: 'yellow'}
        actions = []
        for slot, color in filters.items():
            action = self.page_automatic_action((0, slot), {'slot': slot, 'color_filter': color})
            action.on_ready_called = True
            action.get_is_present = lambda slot=slot: slot != 3
            self.coordinator.actions.add(action)
            actions.append(action)
        session = self.coordinator.session(actions[0])
        token = session.begin(filters)
        session.finish(token, {'status': 'matched', 'rows': [{'id': 'BomberNuke'}]},
                       self.plugin.stratagems, self.colors)
        self.assertEqual(dict(session.snapshot().assignments),
                         {1: 'BomberRearm', 2: 'BomberNuke', 3: None, 4: None, 5: None})
        observe = self.coordinator.observe_mission
        with self.coordinator.operation_lock:
            self.assertFalse(observe(self.page, ['Hellbomb']))
            self.assertFalse(self.coordinator.reset_mission(self.page))
        self.assertTrue(observe(self.page, ['Hellbomb', 'Hellbomb', 'Unknown']))
        self.assertFalse(observe(self.page, ['Hellbomb']))
        actions[-1].render.assert_called_once()
        saved = self.coordinator.store.load(self.coordinator.identity(actions[0]), self.plugin.stratagems)
        self.assertEqual(dict(saved.snapshot().assignments),
                         {1: 'BomberRearm', 2: 'BomberNuke', 3: None, 4: None, 5: 'Hellbomb'})
        reset = self.coordinator.reset_mission
        self.assertTrue(reset(self.page))
        self.assertEqual(dict(session.snapshot().assignments),
                         {1: 'BomberRearm', 2: 'BomberNuke', 3: None, 4: None, 5: None})
        self.assertTrue(observe(self.page, ['SOSBeacon', 'Hellbomb', 'AmmoRack', 'ReinforcementBeacon']))
        self.assertEqual(session.snapshot().assignments[5], 'ReinforcementBeacon')
        # Neither a normal nor a replacing mission scan can give Reinforce's slot to Hellbomb.
        visible = {k: v for k, v in filters.items() if k != 3}
        for replacing in (False, True):
            token = session.begin(visible, replace=replacing)
            session.finish(token, {'status': 'matched', 'mode': 'mission',
                                   'rows': [{'id': 'BomberNuke'}, {'id': 'Hellbomb'},
                                            {'id': 'BomberRearm'}]},
                           self.plugin.stratagems, self.colors, mission)
            self.assertEqual(session.snapshot().assignments[5], 'ReinforcementBeacon')
        session.finish(session.begin(visible), {'status': 'matched', 'mode': 'selection',
                                                 'rows': [{'id': 'A'}, {'id': 'AmmoRack'}]},
                       self.plugin.stratagems, self.colors, mission)
        self.assertNotIn('ReinforcementBeacon', session.snapshot().assignments.values())
        self.assertNotIn('BomberRearm', session.snapshot().assignments.values())
        self.assertTrue(reset(self.page))
        self.assertEqual(session.snapshot().assignments[5], 'AmmoRack')
        self.assertFalse(observe(self.page, ['AmmoRack']))
        self.assertTrue(reset(self.page))
        self.assertIsNone(session.snapshot().assignments[5])
        # A new lobby restores equipment, but neither objective variant carries over.
        frv, extended = 'FRV_Flamethrower', 'FRV_Flamethrower_Extended'
        mission = mission | {extended, 'CarryData', 'CyborgCarryData'}
        self.plugin.stratagems.update(dict.fromkeys([frv, extended, 'CarryData', 'CyborgCarryData'], ['UP']))
        self.colors.update({frv: 'blue', extended: 'blue', 'CarryData': 'yellow', 'CyborgCarryData': 'yellow'})
        self.coordinator.resources = replace(self.coordinator.resources, mission=mission)
        session.finish(session.begin(visible, replace=True),
                       {'status': 'matched', 'mode': 'mission', 'rows': [{'id': frv}, {'id': 'CarryData'}]},
                       self.plugin.stratagems, self.colors, mission)
        self.assertTrue(observe(self.page, [extended, 'CyborgCarryData'],
                                {frv: extended, 'CarryData': 'CyborgCarryData'}))
        self.assertEqual(session.snapshot().assignments[4], extended)
        self.assertEqual(session.snapshot().assignments[5], 'CyborgCarryData')
        reset(self.page)
        self.assertEqual(session.snapshot().assignments[4], frv)
        self.assertIsNone(session.snapshot().assignments[5])
        self.assertTrue(observe(self.page, ['CarryData']))
        self.assertEqual(session.snapshot().assignments[5], 'CarryData')
        reset(self.page)
        self.assertIsNone(session.snapshot().assignments[5])
        self.coordinator.clear(actions[0])
        self.assertFalse(observe(self.page, ['Hellbomb']))
        self.assertFalse(any(session.snapshot().assignments.values()))

    def test_overflow_fills_present_slots_keeps_hidden_ones_and_fails(self):
        session, scanner = self.slots(True, False)
        self.synchronous_scan(scanner, {'status': 'matched', 'rows': [
            {'id': 'C'}, {'id': 'D'}]}, replace=True)
        snapshot = session.snapshot()
        self.assertEqual(dict(snapshot.assignments), {1: 'C', 2: 'B'})
        self.assertEqual((snapshot.status, snapshot.message),
                         ('failed', '1 stratagem did not fit; add more Automatic slots'))
        scanner.show_error.assert_called_with(duration=3)
        self.assertFalse(self.coordinator.operation_lock.locked())

    def test_no_present_slot_fails_before_capture_and_clears_nothing(self):
        session, scanner = self.slots(False, False)
        with patch.object(self.mod.scan_lifecycle, 'Thread') as thread:
            self.coordinator.start(scanner, replace=True)
        thread.assert_not_called()
        snapshot = session.snapshot()
        self.assertEqual(dict(snapshot.assignments), {1: 'A', 2: 'B'})
        self.assertEqual((snapshot.status, snapshot.message), (
            'failed', 'No Automatic slots to fill; add Automatic Stratagem buttons'))
        scanner.show_error.assert_called_once_with(duration=3)
        self.assertFalse(self.coordinator.operation_lock.locked())


if __name__ == '__main__':
    unittest.main()
