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
