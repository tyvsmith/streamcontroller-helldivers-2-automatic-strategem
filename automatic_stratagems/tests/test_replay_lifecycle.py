"""Exercise action-to-page completion with a real offline scanner process."""
import json
import os
from pathlib import Path
from queue import Queue
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch


from automatic_stratagems import scan_runner
from automatic_stratagems.scanner.resources import catalog_root
from automatic_stratagems.scan_session import ScanSession
from automatic_stratagems.temporary_scan_page import TemporaryScanPages
from .action_test_support import ActionTestHarness
from .test_temporary_scan_page import Deck, PageManager
from automatic_stratagems.tests.package_loader import PACKAGE

ROOT = Path(__file__).resolve().parents[2]


class ReplayLifecycleTests(ActionTestHarness, unittest.TestCase):
    def setUp(self):
        super().setUp()
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.plugin.PATH = str(ROOT)
        self.plugin.stratagems = {'Railgun': ['UP'], 'ReinforcementBeacon': ['UP', 'DOWN', 'RIGHT', 'LEFT', 'UP']}
        self.source = self.root / 'source.json'
        self.source.write_text('{"keys": {}}')
        self.deck = Deck(self.source)
        self.page = self.deck.active_page
        self.coordinator = self.make_coordinator(self.root / 'scan-state')
        self.pages = TemporaryScanPages(self.root / 'pages', PageManager(), self.coordinator.store, owner_id=PACKAGE)
        self.coordinator.temporary_pages = self.pages
        self.opener = self.rendering_action(self.mod.AutomaticStratagemPage)
        self.opener.input_ident = type('Input', (), {'input_type': 'keys', 'json_identifier': '0x0'})()
        self.opener.state = 0
        self.opener.get_own_action_index = lambda: 0
        self.opener.on_ready_called = True
        self.opener.render = Mock()
        self.coordinator.actions.add(self.opener)
        source_session = self.coordinator.session(self.opener)
        token = source_session.begin([99])
        source_session.finish(token, {'status': 'matched', 'rows': [{'id': 'Railgun'}]},
                              self.plugin.stratagems)
        self.coordinator.registry.persist(self.opener, source_session)
        self.source_state = self.coordinator.store.path(self.coordinator.identity(self.opener))
        self.source_state_bytes = self.source_state.read_bytes()
        self.queued = Queue()
        self.processes = []
        self.threads = []
        self.launched = threading.Event()
        self.launch_gate = threading.Event()
        self.launch_gate.set()
        self.addCleanup(self.cleanup_workers)

    def cleanup_workers(self):
        self.coordinator.cancel_all()
        self.launch_gate.set()
        self.coordinator.shutdown(timeout=10)
        for thread in self.threads:
            thread.join(10)
        for process in self.processes:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)

    def start_replay(self, command=None):
        real_popen = subprocess.Popen
        real_thread = threading.Thread

        def launch(*args, **kwargs):
            process = real_popen(*args, **kwargs)
            self.processes.append(process)
            self.launched.set()
            if not self.launch_gate.wait(10):
                raise RuntimeError('Replay launch barrier timed out')
            return process

        def thread(**kwargs):
            worker = real_thread(**kwargs)
            self.threads.append(worker)
            return worker

        if command is None:
            # Replay the first worker row. Cancellation must work even with a valid result.
            report = {'schema_version': 1, 'mode': 'mission', 'status': 'matched',
                      'rows': [{'id': 'ReinforcementBeacon', 'name': 'Reinforce',
                                'sequence': self.plugin.stratagems['ReinforcementBeacon'],
                                'box': [104, 162, 87, 87], 'score': .97, 'reason': 'icon'}],
                      'warnings': []}
            command = [sys.executable, '-c', 'import sys; print(sys.argv[1])', json.dumps(report)]
        for replacement in (
            patch.object(scan_runner, 'check_scan_setup'),
            patch.object(scan_runner, 'resolve_scanner_runtime', return_value=Mock(
                interpreter=Path(sys.executable), env=dict(os.environ),
                profile='native', runtime_root=None)),
            patch.object(scan_runner, 'scan_command', return_value=command),
            patch.object(scan_runner.subprocess, 'Popen', side_effect=launch),
            patch.object(self.mod.scan_lifecycle, 'Thread', side_effect=thread),
            patch.object(self.mod.scan_lifecycle, 'run_scan', side_effect=scan_runner.run_scan),
            patch.object(self.mod.scan_lifecycle.GLib, 'idle_add',
                         side_effect=lambda callback, *args: self.queued.put((callback, args)) or 1),
        ):
            replacement.start()
            self.addCleanup(replacement.stop)
        self.coordinator.start(self.opener, replace=True)

    def join_worker(self):
        self.assertEqual(len(self.threads), 1)
        self.threads[0].join(60)
        self.assertFalse(self.threads[0].is_alive(), 'Scanner worker did not finish')
        self.assertFalse(self.coordinator.operation_lock.locked())
        self.assertEqual(len(self.processes), 1)
        self.assertIsNotNone(self.processes[0].poll(), 'Scanner was not reaped')

    def assert_source_preserved(self, before):
        after = self.coordinator.session(self.opener).checkpoint()
        expected = dict(before)
        self.assertGreater(after.pop('scan_number'), expected.pop('scan_number'))
        self.assertEqual(after, expected)
        self.assertEqual(self.source_state.read_bytes(), self.source_state_bytes)

    def test_real_report_creates_page_and_persists_exact_assignments(self):
        from importlib import import_module
        from .package_loader import plugin_module

        adapter = import_module(plugin_module('plugin_adapters.companion'))
        host = adapter.CompanionHost(self.host.config, self.plugin)
        host.root = catalog_root()
        self.host.refresh_resources = host.refresh_resources
        self.coordinator.replace_resources(host.refresh_resources(), None)
        self.plugin.stratagems = self.coordinator.resources.stratagems
        self.assertIn('AmmoRack', self.coordinator.resources.mission)
        colors = {'EagleAirSupport': 'red', 'MachineGunSentry': 'green',
                  'Railgun': 'blue', 'ReinforcementBeacon': 'yellow'}
        self.assertEqual({key: self.coordinator.resources.colors.get(key) for key in colors}, colors)
        expected = json.loads((ROOT / 'fixtures/manifest.json').read_text())['expected']['ids']
        before = self.coordinator.session(self.opener).checkpoint()
        self.start_replay([sys.executable, '-m', 'automatic_stratagems.scanner',
                           '--image', str(ROOT / 'fixtures/hud.jpg'), '--workers', '1', '--json'])
        self.join_worker()
        self.assertEqual(self.deck.active_page.json_path, str(self.source))
        self.assertFalse(list((self.root / 'pages').glob('*.json')))
        callback, args = self.queued.get_nowait()
        callback(*args)
        self.assertTrue(self.queued.empty())
        generated = self.deck.active_page.json_path
        self.assertNotEqual(generated, str(self.source))
        saved = self.coordinator.store.load(
            dict(deck=self.deck.serial_number(), page=generated, group='default'),
            self.plugin.stratagems)
        self.assertEqual([row['id'] for row in saved.latest_report()['rows']], expected)
        self.assertEqual([key for key in saved.snapshot().assignments.values() if key],
                         [*expected, 'EagleRearm'])
        self.assert_source_preserved(before)
        self.assertEqual(json.loads(self.source.read_text()), {'keys': {}})

    def test_cancel_reaps_scanner_and_preserves_existing_cached_page(self):
        address = self.mod.scan_lifecycle.source_action_address(self.opener)
        cached = self.pages.create(self.deck, str(self.source), 'default', 'auto', address)
        identity = dict(deck=self.deck.serial_number(), page=cached, group='default')
        state = ScanSession()
        token = state.begin([1])
        state.finish(token, {'status': 'matched', 'rows': [{'id': 'ReinforcementBeacon'}]}, self.plugin.stratagems)
        self.coordinator.registry.write_state(identity, state)
        page_bytes = Path(cached).read_bytes()
        state_bytes = self.coordinator.store.path(identity).read_bytes()
        before = self.coordinator.session(self.opener).checkpoint()
        self.launch_gate.clear()
        self.start_replay()
        self.assertTrue(self.launched.wait(10))
        self.coordinator.cancel_context(self.coordinator.context(self.opener))
        self.assertTrue(self.coordinator.operation_lock.locked(), 'Ownership released before process cleanup')
        self.launch_gate.set()
        self.join_worker()
        self.assertTrue(self.queued.empty())
        self.assertEqual(Path(cached).read_bytes(), page_bytes)
        self.assertEqual(self.coordinator.store.path(identity).read_bytes(), state_bytes)
        self.assert_source_preserved(before)
        self.assertEqual(self.deck.active_page.json_path, str(self.source))

    def test_cancel_rejects_already_queued_report(self):
        before = self.coordinator.session(self.opener).checkpoint()
        self.start_replay()
        self.join_worker()
        self.assertEqual(self.queued.qsize(), 1)
        self.coordinator.cancel_context(self.coordinator.context(self.opener))
        callback, args = self.queued.get_nowait()
        callback(*args)
        self.assertFalse(list((self.root / 'pages').glob('*.json')))
        self.assertEqual(self.deck.active_page.json_path, str(self.source))
        self.assert_source_preserved(before)
