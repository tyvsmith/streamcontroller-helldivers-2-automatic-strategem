from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from .action_test_support import ActionTestHarness


class ResourceLifecycleTests(ActionTestHarness, TestCase):
    def test_queued_report_survives_only_compatible_catalog_changes(self):
        for change in ('replacement', 'missing', 'addition'):
            with self.subTest(change=change):
                action = self.rendering_action(self.mod.AutomaticStratagem)
                action.on_ready_called = True
                action.show_error = Mock()
                self.coordinator.actions.add(action)
                queued = []
                key = 'New' if change == 'addition' else 'A'
                report = {'status': 'matched', 'rows': [{'id': key}]}
                with patch.object(self.mod.scan_lifecycle, 'run_scan', return_value=report), \
                     patch.object(self.mod.scan_lifecycle.GLib, 'idle_add',
                                  side_effect=lambda cb, *args: queued.append((cb, args))):
                    self.coordinator.start(action, replace=True)
                    self.wait_for_queue(queued)
                    self.wait_for_input_release()
                    complete, args = queued.pop()
                    view = self.coordinator.host.refresh_resources()
                    changed = replace(view, generation=object())
                    if change == 'addition':
                        changed = replace(view, catalog_stamp=object(),
                                          stratagems={**view.stratagems, 'New': ('DOWN',)})
                        self.coordinator.replace_resources(changed, None)
                    error = self.mod.FeatureUnavailable('Install HELLDIVERS 2') if change == 'missing' else None
                    with patch.object(self.coordinator.host, 'refresh_resources',
                                      return_value=changed, side_effect=error):
                        complete(*args)
                assigned = self.coordinator.session(action).snapshot().assignments.get(1)
                self.assertEqual(assigned, 'New' if change == 'addition' else None)
                self.assertNotEqual(self.coordinator.session(action).snapshot().status, 'scanning')
                self.coordinator.actions.discard(action)

    def test_page_reload_refreshes_labels_and_dependency_status_once_for_all_slots(self):
        integration = self.plugin._automatic_integration
        def publish():
            try:
                view = self.host.refresh_resources()
            except self.mod.FeatureUnavailable as error:
                self.coordinator.replace_resources(None, str(error))
            else:
                self.coordinator.replace_resources(view, None)
        integration.resources_changed = publish
        self.plugin.lm = {'actions.A.labels.bottom': 'Laser'}
        self.plugin.get_show_labels = lambda: True
        publish()
        first = self.rendering_action(self.mod.AutomaticStratagem)
        second = self.rendering_action(self.mod.AutomaticStratagem)
        first.on_ready_called = second.on_ready_called = True
        session = self.coordinator.session(first)
        token = session.begin([1])
        session.finish(token, {'status': 'matched', 'rows': [{'id': 'A'}]}, self.plugin.stratagems)
        pending = []
        with patch.object(self.mod.GLib, 'idle_add', side_effect=pending.append):
            first.on_ready()
            second.on_ready()
            first.set_bottom_label.assert_called_with('Laser')
            self.plugin.get_show_labels = lambda: False
            first.on_update()
            second.on_update()
            self.assertEqual(len(pending), 1)
            pending.pop()()
            for slot in (first, second):
                slot.set_bottom_label.assert_called_with('')
            with patch.object(self.host, 'refresh_resources',
                              side_effect=self.mod.FeatureUnavailable('Enable HELLDIVERS 2')):
                first.on_update()
                pending.pop()()
            self.assertEqual(self.coordinator.resource_error, 'Enable HELLDIVERS 2')
            second.set_bottom_label.assert_called_with('See setup')
            first.on_update()
            pending.pop()()
            self.assertIsNone(self.coordinator.resource_error)

    def test_dependency_loss_during_preparation_prevents_worker_launch(self):
        action = self.rendering_action(self.mod.AutomaticStratagem)
        action.on_ready_called = True
        self.coordinator.actions.add(action)
        source = self.coordinator.page_flow._operation_image_settings
        def withdraw(*args):
            self.coordinator.replace_resources(None, 'Disabled in Store')
            return source(*args)
        with patch.object(self.coordinator.page_flow, '_operation_image_settings', side_effect=withdraw), \
             patch.object(self.mod.scan_lifecycle, 'Thread') as thread:
            self.coordinator.start(action, replace=True)
        thread.assert_not_called()
        self.assertFalse(self.coordinator.operation_lock.locked())
        self.assertFalse(self.coordinator.active_scans)

    def test_detached_action_cannot_prevent_a_sibling_from_updating(self):
        bad = self.action()
        bad.get_is_present.side_effect = RuntimeError('deck was removed')
        healthy = self.action()
        with patch.object(self.coordinator, '_attached_actions', return_value=[bad, healthy]):
            self.coordinator.replace_resources(None, 'Disabled in Store')
        healthy.show.assert_called_once()
        self.assertEqual(self.coordinator.resource_error, 'Disabled in Store')

    def test_slot_dispatch_observes_local_lock_and_current_sequence(self):
        action = self.rendering_action(self.mod.AutomaticStratagem)
        action.show_error = Mock()
        session = self.coordinator.session(action)
        token = session.begin([1])
        session.finish(token, {'status': 'matched', 'rows': [{'id': 'A'}]}, self.plugin.stratagems)
        action.displayed = (session.snapshot().revision, 1, 'A')
        called = []
        def dispatch(key, sequence):
            called.append((self.coordinator.operation_lock.locked(), key, tuple(sequence)))
            return True
        with patch.object(self.coordinator.host, 'dispatch', side_effect=dispatch):
            action.on_key_down()
            action.on_key_short_up()
            with self.coordinator.operation_lock:
                action.on_key_down()
                action.on_key_short_up()
        self.assertEqual(called, [(True, 'A', ('UP',))])
        self.assertFalse(self.coordinator.operation_lock.locked())
