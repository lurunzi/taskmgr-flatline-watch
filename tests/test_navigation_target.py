"""Post-restart navigation follows the instance that owns the Task Manager window."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from isolated_test_case import IsolatedTestCase
import AutomaticWatch as watch
import TaskmgrRecovery as recovery
from TaskmgrRecovery import resolve_navigation_target


class ResolveTests(unittest.TestCase):
    def test_prefers_launch_pid_when_it_owns_a_window(self):
        self.assertEqual(resolve_navigation_target(10, exclude=5, owners={10, 20}), 10)

    def test_falls_back_to_window_owner_but_never_the_closed_instance(self):
        self.assertEqual(resolve_navigation_target(10, exclude=5, owners={5, 20}), 20)
        self.assertIsNone(resolve_navigation_target(10, exclude=5, owners={5}))
        self.assertIsNone(resolve_navigation_target(10, owners=set()))


class RestoreCpuPageTests(unittest.TestCase):
    """restore_cpu_page with the UI side replaced: no real Taskmgr is touched."""

    def run_restore(self, owners, located_pid):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(int(cmd[cmd.index('-TargetPid') + 1]))
            return subprocess.CompletedProcess(cmd, 0, b'cpu 10ms', b'')

        with patch.object(recovery, 'is_test_environment', return_value=False), \
                patch.object(recovery, 'taskmgr_pids', return_value=owners), \
                patch.object(recovery.subprocess, 'run', side_effect=fake_run), \
                patch.object(recovery, 'locate', return_value=(1, located_pid, None, [1, 2])), \
                patch.object(recovery.time, 'sleep'):
            return recovery.restore_cpu_page(10, exclude=5), calls

    def test_stale_launch_pid_navigates_the_window_owner(self):
        result, calls = self.run_restore(owners={5, 20}, located_pid=20)
        self.assertEqual(calls, [20])
        self.assertEqual(result['status'], 'restarted')
        self.assertEqual(result['new_pid'], 20)
        self.assertEqual(result['navigation_handoff'], {'requested_pid': 10, 'window_pid': 20})
        self.assertEqual(result['navigation'][0]['target_pid'], 20)

    def test_launch_pid_is_kept_when_it_owns_the_window(self):
        result, calls = self.run_restore(owners={10}, located_pid=10)
        self.assertEqual(calls, [10])
        self.assertNotIn('navigation_handoff', result)

    def test_failure_reports_the_navigated_pid(self):
        result, calls = self.run_restore(owners={20}, located_pid=None)
        self.assertEqual(calls, [20, 20])
        self.assertEqual(result['status'], 'restarted_waiting_for_cpu_page')
        self.assertEqual(result['navigation_pid'], 20)


class BlindNavigationTests(IsolatedTestCase):
    def test_dead_target_is_replaced_by_current_window_owner(self):
        with tempfile.TemporaryDirectory() as d, patch.object(watch, 'OUTPUT', Path(d)), \
                patch.object(watch.Monitor, 'watch_origin'), \
                patch.object(watch, 'is_taskmgr_process_alive', side_effect=lambda pid: pid == 20), \
                patch.object(watch, 'resolve_navigation_target', return_value=20), \
                patch.object(watch, 'is_user_interacting_with_window', return_value=False), \
                patch.object(watch, 'restore_cpu_page', return_value={'status': 'restarted', 'new_pid': 20}) as nav:
            monitor = watch.Monitor()
            monitor.blind_navigation_target = {'folder': None, 'evidence': None, 'target_pid': 10}
            monitor.next_navigation_retry_monotonic = 0
            monitor.check_blind_navigation(100.0)
            monitor.dump_thread.join(timeout=3)
            nav.assert_called_once_with(20)

    def test_target_dropped_when_no_window_owner_exists(self):
        with tempfile.TemporaryDirectory() as d, patch.object(watch, 'OUTPUT', Path(d)), \
                patch.object(watch.Monitor, 'watch_origin'), \
                patch.object(watch, 'is_taskmgr_process_alive', return_value=False), \
                patch.object(watch, 'resolve_navigation_target', return_value=None):
            monitor = watch.Monitor()
            monitor.blind_navigation_target = {'folder': None, 'evidence': None, 'target_pid': 10}
            monitor.check_blind_navigation(100.0)
            self.assertIsNone(monitor.blind_navigation_target)

    def test_blind_target_prefers_navigation_pid(self):
        with tempfile.TemporaryDirectory() as d, patch.object(watch, 'OUTPUT', Path(d)), \
                patch.object(watch.Monitor, 'watch_origin'):
            monitor = watch.Monitor()
            monitor.arm_blind_navigation(None, {'recovery': {'launch_pid': 10, 'navigation_pid': 20}}, now=0)
            self.assertEqual(monitor.blind_navigation_target['target_pid'], 20)


if __name__ == '__main__':
    unittest.main()
