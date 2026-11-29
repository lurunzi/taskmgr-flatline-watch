"""Load probe: deltas, ranking, capture windows, native baseline, recorder retry."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from isolated_test_case import IsolatedTestCase
import AutomaticWatch as watch
import LoadProbe
from LoadProbe import LoadProbe as Probe, compare, summarize, headline, filetime_iso


def proc(pid, name, cpu=0, threads=1, new_threads=0, faults=0, io=0, ppid=1, create=None):
    return {'pid': pid, 'ppid': ppid, 'name': name, 'create': create or pid * 10, 'threads': threads,
            'cpu': cpu, 'hard_faults': faults, 'handles': 0, 'private': 0, 'io': io,
            'new_threads': new_threads}


def table(*records):
    return {(r['pid'], r['create']): r for r in records}


class FakeSampler:
    """Each call returns the next table; CPU counters advance one second per call."""
    def __init__(self, tables):
        self.tables = list(tables)
        self.calls = 0

    def __call__(self):
        t = self.tables[min(self.calls, len(self.tables) - 1)]
        self.calls += 1
        n = self.calls
        cpu = [n * 4e7, n * 8e7, n * 2e7, 0, 0]  # 8 CPUs: idle 4 s of 10 s => 60% busy
        memory = {'avail_phys': 8 * 1024**3, 'total_phys': 16 * 1024**3,
                  'commit_used': 10 * 1024**3, 'commit_limit': 20 * 1024**3}
        return t, cpu, memory, 0, 1.5


class CompareTests(unittest.TestCase):
    def test_deltas_starts_exits_and_idle_excluded(self):
        before = table(proc(0, 'System Idle Process', cpu=0), proc(10, 'busy.exe', cpu=0),
                       proc(11, 'gone.exe'), proc(20, 'parent.exe'))
        after = table(proc(0, 'System Idle Process', cpu=9e7), proc(10, 'busy.exe', cpu=5e6, new_threads=3),
                      proc(20, 'parent.exe'), proc(30, 'child.exe', ppid=20))
        active, started, exited = compare(before, after, 1.0)
        names = {a['name']: a for a in active}
        self.assertNotIn('System Idle Process', names)
        self.assertEqual(names['busy.exe']['cpu_pct'], 50.0)
        self.assertEqual(names['busy.exe']['new_threads'], 3)
        self.assertEqual(started, [{'pid': 30, 'name': 'child.exe', 'parent': 'parent.exe'}])
        self.assertEqual(exited, [{'pid': 11, 'name': 'gone.exe'}])

    def test_pid_reuse_is_a_new_process(self):
        before = table(proc(10, 'old.exe', cpu=1e9, create=100))
        after = table(proc(10, 'new.exe', cpu=1e6, create=200))
        _, started, exited = compare(before, after, 1.0)
        self.assertEqual([s['name'] for s in started], ['new.exe'])
        self.assertEqual([e['name'] for e in exited], ['old.exe'])

    def test_summary_ranks_by_name_and_headline(self):
        samples = [{'utc': 'u', 'elapsed': 1.0,
                    'system': {'cpu_busy_pct': 50, 'tick_lag_ms': lag, 'commit_used_gb': 1,
                               'commit_limit_gb': 2, 'avail_phys_gb': 3},
                    'processes': [{'pid': 1, 'name': 'a.exe', 'cpu_pct': 200.0, 'new_threads': 0,
                                   'threads': 5, 'hard_faults': 0, 'io_mb': 0},
                                  {'pid': 2, 'name': 'b.exe', 'cpu_pct': 10.0, 'new_threads': 40,
                                   'threads': 50, 'hard_faults': 0, 'io_mb': 0}],
                    'started': [{'pid': 9, 'name': 'c.exe', 'parent': 'b.exe'}], 'exited': []}
                   for lag in (5, 900)]
        s = summarize(samples, 'w')
        self.assertEqual(s['top_cpu'][0]['name'], 'a.exe')
        self.assertEqual(s['top_cpu'][0]['cpu_core_seconds'], 4.0)
        self.assertEqual(s['top_new_threads'][0], {**s['top_new_threads'][0], 'name': 'b.exe', 'new_threads': 80})
        self.assertEqual(s['process_starts_by_parent'], [{'name': 'b.exe', 'count': 2}])
        self.assertEqual(s['system']['tick_lag_ms_max'], 900)
        line = headline(s)
        self.assertIn('a.exe', line); self.assertIn('b.exe +80', line); self.assertIn('900', line)
        self.assertEqual(headline(summarize([], 'w')), 'no samples')


class CaptureTests(IsolatedTestCase):
    def wait(self, condition, seconds=5):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if condition():
                return
            time.sleep(.02)
        self.fail('condition not reached')

    def test_capture_writes_before_after_and_summary(self):
        tables = [table(proc(10, 'busy.exe', cpu=n * 1e7, new_threads=2)) for n in range(1, 200)]
        probe = Probe(sample_seconds=.05, window_seconds=1, after_seconds=.3, sampler=FakeSampler(tables))
        with tempfile.TemporaryDirectory() as d:
            probe.start()
            self.wait(lambda: len(probe.ring) >= 5)
            probe.capture(d)
            before = json.loads((Path(d) / 'load-before.json').read_text(encoding='utf-8'))
            self.assertGreaterEqual(len(before['samples']), 5)
            self.wait(lambda: (Path(d) / 'load-summary.json').exists())
            probe.stop()
            summary = json.loads((Path(d) / 'load-summary.json').read_text(encoding='utf-8'))
            self.assertEqual(summary['before']['top_new_threads'][0]['name'], 'busy.exe')
            self.assertGreater(summary['after']['samples'], 0)
            self.assertEqual(summary['before']['system']['cpu_busy_pct_max'], 60.0)
            self.assertIn('busy.exe', probe.status()['last_headline_before'])
            self.assertTrue((Path(d) / 'load-after.json').exists())

    def test_capture_without_running_probe_still_writes_files(self):
        probe = Probe(sampler=FakeSampler([table()]))
        with tempfile.TemporaryDirectory() as d:
            probe.capture(d)
            summary = json.loads((Path(d) / 'load-summary.json').read_text(encoding='utf-8'))
            self.assertEqual(summary['before']['samples'], 0)
            self.assertIn('not running', summary['note'])

    def test_sampler_error_is_recorded_not_fatal(self):
        def broken():
            raise OSError('boom')
        probe = Probe(sample_seconds=.02, sampler=broken)
        probe.start()
        self.wait(lambda: probe.status().get('errors', 0) >= 2)
        self.assertTrue(probe.thread.is_alive())
        probe.stop()

    def test_stop_flushes_pending_capture(self):
        probe = Probe(sample_seconds=.05, after_seconds=60, sampler=FakeSampler([table(proc(1, 'x'))]))
        with tempfile.TemporaryDirectory() as d:
            probe.start()
            self.wait(lambda: len(probe.ring) >= 1)
            probe.capture(d)
            probe.stop()
            summary = json.loads((Path(d) / 'load-summary.json').read_text(encoding='utf-8'))
            self.assertEqual(summary['note'], 'stopped early')


class NativeSnapshotTests(unittest.TestCase):
    """Read-only queries of this machine; no process is opened for writing."""

    def test_process_table_contains_this_process(self):
        import os
        rows = LoadProbe.process_table(thread_creates_after=0)
        mine = [r for r in rows.values() if r['pid'] == os.getpid()]
        self.assertEqual(len(mine), 1)
        self.assertTrue(mine[0]['name'].lower().startswith('python'))
        self.assertGreaterEqual(mine[0]['new_threads'], 1)

    def test_baseline_matches_former_wmi_schema_and_parses(self):
        spec_path = Path(__file__).resolve().parents[1] / 'tools/correlate-process-trace.py'
        import importlib.util
        spec = importlib.util.spec_from_file_location('decoder_for_test', spec_path)
        decoder = importlib.util.module_from_spec(spec); spec.loader.exec_module(decoder)
        rows = LoadProbe.process_baseline()
        self.assertGreater(len(rows), 10)
        self.assertEqual(set(rows[0]), {'ProcessId', 'ParentProcessId', 'ExecutablePath', 'Name', 'CreateTime'})
        for r in rows:
            if r['CreateTime']:
                decoder.ticks(r['CreateTime'])

    def test_filetime_round_trip(self):
        spec_path = Path(__file__).resolve().parents[1] / 'tools/correlate-process-trace.py'
        import importlib.util
        spec = importlib.util.spec_from_file_location('decoder_for_test2', spec_path)
        decoder = importlib.util.module_from_spec(spec); spec.loader.exec_module(decoder)
        value = 134088123456789012
        self.assertEqual(decoder.ticks(filetime_iso(value)), value)


class RecorderRetryTests(IsolatedTestCase):
    def test_error_state_is_retried_with_backoff(self):
        class FakeRecorder:
            def __init__(self): self.starts = 0
            def status(self): return {'state': 'error'}
            def start(self): self.starts += 1
            def stop(self): pass
        with tempfile.TemporaryDirectory() as d, patch.object(watch, 'OUTPUT', Path(d)), \
                patch.object(watch.Monitor, 'watch_origin'):
            monitor = watch.Monitor()
            monitor._mock_taskmgr_pids = []
            fake = FakeRecorder(); monitor.recorder = fake
            monitor.tick(); monitor.tick()
            self.assertEqual(fake.starts, 1)
            monitor.recorder_retry_at = 0
            monitor.tick()
            self.assertEqual(fake.starts, 2)


if __name__ == '__main__':
    unittest.main()
