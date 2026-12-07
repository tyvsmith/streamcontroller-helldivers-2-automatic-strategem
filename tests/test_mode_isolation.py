import json
import os
from dataclasses import replace
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from automatic_stratagems import host_commands as hc, scan_diagnostics
from automatic_stratagems.scanner.recognition_cache import scanner_cache
from automatic_stratagems.shared.host_job import validate_job
from automatic_stratagems.temporary_scan_page import MARKER, TemporaryScanPages
from automatic_stratagems.tests.test_temporary_scan_page import Deck, PageManager
from automatic_stratagems.visibility import update_visibility


COMPANION = 'net_ty_helldivers_2_companion'
EMBEDDED = 'net_jslay_helldivers_2'


class ModeIsolationTests(unittest.TestCase):
    def test_chooser_leaves_other_mode_rows_alone(self):
        rows = {}
        for owner in (COMPANION, EMBEDDED):
            for suffix in ('ScanStratagems', 'AutoStratagems', 'AutomaticStratagem',
                           'TemporaryScanBack', 'ScanSavedHUD'):
                action_id = f'{owner}::{suffix}'
                rows[action_id] = SimpleNamespace(
                    action_holder=SimpleNamespace(action_id=action_id), set_visible=Mock())
        chooser = SimpleNamespace(plugin_group=SimpleNamespace(
            expander=[SimpleNamespace(get_rows=rows.values)]))
        update_visibility(chooser, True, COMPANION)
        for action_id, row in rows.items():
            if action_id.startswith(EMBEDDED):
                row.set_visible.assert_not_called()
            else:
                row.set_visible.assert_called_once_with(
                    action_id.split('::')[1] not in ('ScanSavedHUD', 'TemporaryScanBack'))

    def test_foreign_page_cannot_be_registered_or_discarded(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            address = dict(input_type='keys', identifier='0x0', state=0, index=0)
            manager = PageManager()
            for owner, foreign in ((COMPANION, EMBEDDED), (EMBEDDED, COMPANION)):
                pages = TemporaryScanPages(root / owner, manager, owner_id=owner)
                path = pages.create(Deck('source'), 'source', 'HD2', 'gamescope', address)
                page = json.loads(Path(path).read_text())
                self.assertEqual(page[MARKER]['owner'], owner)
                for key in page['keys'].values():
                    action_id = key['states']['0']['actions'][0]['id']
                    self.assertEqual(action_id.split('::')[0], owner)
                other = TemporaryScanPages(root / owner, PageManager(), owner_id=foreign)
                self.assertEqual(other.manager.custom_pages, [])
                with self.assertRaisesRegex(ValueError, 'owned'):
                    other.discard(path)
                self.assertTrue(Path(path).is_file())

    def test_diagnostics_cannot_close_or_prune_other_owner(self):
        with TemporaryDirectory() as directory:
            cache = Path(directory) / 'diagnostics'
            run = scan_diagnostics.prepare_diagnostic_run(cache, EMBEDDED)
            with self.assertRaises(ValueError):
                scan_diagnostics.close_diagnostic_run(run, 'failed', COMPANION)
            with self.assertRaises(ValueError):
                scan_diagnostics.prune_diagnostics(cache, COMPANION)
            marker = json.loads((run / scan_diagnostics.RUN_MARKER).read_text())
            self.assertEqual((marker['owner'], marker['status']), (EMBEDDED, 'open'))

    def test_job_owner_survives_transport_and_wrong_owner_fails_closed(self):
        with TemporaryDirectory(prefix='hd2 job ') as base:
            for owner, foreign in ((COMPANION, EMBEDDED), (EMBEDDED, COMPANION)):
                with hc.create_host_job(base=base, owner_id=owner) as job:
                    env = hc.host_job_environment(job)
                    self.assertEqual(env['HD2_OWNER_ID'], owner)
                    self.assertEqual(hc._job_from_environment(env), job)
                    wrong = replace(job, owner_id=foreign)
                    with self.assertRaises(hc.HostCommandError):
                        validate_job(wrong)
                    with self.assertRaises(hc.HostCommandError):
                        hc._job_from_environment(dict(env, HD2_OWNER_ID=foreign))
                    self.assertTrue(job.path.is_dir())

    def test_real_guard_and_launcher_publish_the_embedded_owner(self):
        with TemporaryDirectory(prefix='hd2 job ') as base:
            with hc.create_host_job(base=base, owner_id=EMBEDDED, hard_timeout=5) as job:
                with patch.dict(os.environ, hc.host_job_environment(job)):
                    command, operation = hc.guard_command(['/usr/bin/true'], operation='smoke')
                launcher = hc.launcher_command(['/usr/bin/setsid', *command], operation)
                subprocess.run(launcher, timeout=5, capture_output=True)
                self.assertEqual(hc.wait_operation(operation, timeout=2).command_status, 0)
                for name in (hc.INTENT_FILE, hc.SUBMITTED_FILE, hc.READY_FILE,
                             hc.RESULT_FILE, hc.COMPLETE_FILE):
                    record = json.loads((operation.path / name).read_text())
                    self.assertEqual((record['owner'], record['job_nonce']), (EMBEDDED, job.nonce))

    def test_registry_refuses_stale_nonce_deadline_uid_mode_and_symlink(self):
        with TemporaryDirectory() as base:
            with hc.create_host_job(base=base, owner_id=EMBEDDED) as job:
                link = Path(base) / 'linked-job'
                link.symlink_to(job.path, target_is_directory=True)
                for other in (replace(job, nonce='stale'), replace(job, path=link),
                              replace(job, hard_deadline=job.hard_deadline - 1)):
                    with self.subTest(other=other), self.assertRaises(hc.HostCommandError):
                        validate_job(other)
                job.path.chmod(0o755)
                try:
                    with self.assertRaises(hc.HostCommandError):
                        validate_job(job)
                finally:
                    job.path.chmod(0o700)
                with patch('os.getuid', return_value=job.path.stat().st_uid + 1):
                    with self.assertRaises(hc.HostCommandError):
                        validate_job(job)

    def test_foreign_mode_cannot_dispose_retained_capture(self):
        with TemporaryDirectory() as base:
            with hc.create_host_job(base=base, owner_id=COMPANION) as job:
                env = hc.host_job_environment(job)
                with patch.dict(os.environ, env), self.assertRaises(hc.HostArtifactCleanupError):
                    with hc.shared_host_directory(retain_on_error=True) as capture:
                        proof = capture / 'capture-record'
                        proof.write_text('retain')
                        raise hc.HostArtifactCleanupError('retain this capture')
            with self.assertRaises(hc.HostCommandError):
                hc._job_from_environment(dict(env, HD2_OWNER_ID=EMBEDDED))
            with hc.create_host_job(base=base, owner_id=EMBEDDED):
                pass
            self.assertEqual(proof.read_text(), 'retain')

    def test_foreign_completed_staging_intent_is_retained(self):
        with TemporaryDirectory() as base:
            with hc.create_host_job(base=base, owner_id=EMBEDDED) as job:
                op = hc.reserve_operation(job, ['true'], 'scan')
                staged = op.path.with_name('.operation-stage-' + op.nonce)
                op.path.rename(staged)
                path = staged / hc.INTENT_FILE
                original = json.loads(path.read_text())
                try:
                    for changes in ({'owner': COMPANION}, {'job_nonce': 'stale'},
                                    {'operation_nonce': 'other'}):
                        path.write_text(json.dumps(dict(original, **changes)))
                        with self.assertRaises(hc.HostCommandError):
                            hc._remove_staging(job)
                        self.assertTrue(staged.is_dir())
                finally:
                    if staged.exists():
                        path.write_text(json.dumps(original))

    def test_unverifiable_staging_is_retained_after_job_finishes(self):
        with TemporaryDirectory() as base:
            with self.assertRaisesRegex(hc.HostCommandError, 'intent identity changed'):
                with hc.create_host_job(base=base, owner_id=COMPANION) as job:
                    staged = job.path / '.operation-stage-leftover'
                    staged.mkdir(mode=0o700)
                    intent = staged / hc.INTENT_FILE
                    intent.write_text(json.dumps({'owner': EMBEDDED}))
            self.assertTrue(intent.is_file())

    def test_capture_exit_rechecks_registry_marker_and_directory_identity(self):
        for change in ('registry', 'marker', 'directory'):
            with self.subTest(change=change), TemporaryDirectory() as base:
                with hc.create_host_job(base=base, owner_id=EMBEDDED) as job:
                    with patch.dict(os.environ, hc.host_job_environment(job)):
                        try:
                            with self.assertRaises(hc.HostCommandError):
                                with hc.shared_host_directory(retain_on_error=True) as capture:
                                    marker = job.path / hc.RETAIN_FILE
                                    registry = job.path / hc.REGISTRY_FILE
                                    if change == 'registry':
                                        value = json.loads(registry.read_text())
                                        registry.write_text(json.dumps(dict(value, owner=COMPANION)))
                                    elif change == 'marker':
                                        value = json.loads(marker.read_text())
                                        marker.write_text(json.dumps(dict(value, owner=COMPANION)))
                                    else:
                                        capture.rename(capture.with_name('original'))
                                        capture.mkdir(mode=0o700)
                                    proof = capture / 'keep'
                                    proof.write_text('preserve')
                            self.assertEqual(proof.read_text(), 'preserve')
                            self.assertTrue(marker.is_file())
                        finally:
                            if change == 'registry':
                                registry.write_text(json.dumps(value))

    def test_invalid_owner_rejected_before_creating_job(self):
        with TemporaryDirectory() as base:
            for owner in ('', 'bad/owner', 'bad"owner', 'bad\nowner', '..'):
                with self.subTest(owner=owner), self.assertRaises(ValueError):
                    with hc.create_host_job(base=base, owner_id=owner):
                        self.fail('invalid owner acquired job')
            self.assertEqual(list(Path(base).iterdir()), [])

    def test_scanner_cache_follows_child_cache_root(self):
        with TemporaryDirectory() as directory:
            for owner in (COMPANION, EMBEDDED):
                root = Path(directory) / owner
                with patch.dict(os.environ, HD2_CACHE_ROOT=str(root), HD2_OWNER_ID=owner):
                    cache = scanner_cache()
                self.assertEqual(cache.path.parent, root / 'recognition')
