"""Lightweight system-load probe: who loads the machine around a freeze.

One NtQuerySystemInformation(SystemProcessInformation) call per second gives
every process's CPU time, thread list, hard faults and I/O in a single
syscall; no PowerShell, WMI, debugger or ETW session is involved. A rolling
two-minute window is kept in memory. On a confirmed freeze the window is
written to the incident folder, sampling continues through the restart, and
a summary ranks processes by CPU, new threads, process starts, hard faults
and I/O before and after the restart.

`tick_lag_ms` is how late this normal-priority sampler woke up. It is a
proxy for "ordinary threads are not being scheduled", not a measurement of
mouse or keyboard latency. Rankings are a temporal association with the
freeze, not proof of cause.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import struct
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

SAMPLE_SECONDS = 1.0
WINDOW_SECONDS = 120
AFTER_SECONDS = 60
BEFORE_SUMMARY_SECONDS = 30
TOP = 10

SystemProcessInformation = 5
SystemProcessorPerformanceInformation = 8
STATUS_INFO_LENGTH_MISMATCH = 0xC0000004
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
EPOCH = 116444736000000000  # FILETIME of 1970-01-01

# SYSTEM_PROCESS_INFORMATION (x64)
_P_NEXT, _P_THREADS, _P_HARD, _P_CYCLE, _P_CREATE = 0, 4, 16, 24, 32
_P_USER, _P_KERNEL, _P_NAME_LEN, _P_NAME_BUF = 40, 48, 56, 64
_P_PID, _P_PPID, _P_HANDLES, _P_PRIVATE = 80, 88, 96, 184
_P_IO = 232  # Read, Write, Other transfer counts
_P_SIZE = 256
# SYSTEM_THREAD_INFORMATION (x64)
_T_SIZE, _T_CREATE = 80, 16


def _ntdll():
    lib = ctypes.WinDLL('ntdll')
    fn = lib.NtQuerySystemInformation
    fn.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
    fn.restype = ctypes.c_ulong
    return fn


_query = None
_buffers = {}


def _system_information(cls, unit=1):
    """Query with an explicit retry; accept the buffer only on actual success.

    Each class keeps its own buffer: process records point into it. `unit`
    keeps the length a multiple of a fixed record size where the class needs it.
    """
    global _query
    if _query is None:
        _query = _ntdll()
    size = ctypes.c_ulong(0)
    for _ in range(8):
        buf = _buffers.get(cls)
        if buf is None or len(buf) < size.value:
            want = max(size.value + 256 * 1024, 1024 * 1024)
            buf = _buffers[cls] = ctypes.create_string_buffer(want - want % unit)
        status = _query(cls, buf, len(buf), ctypes.byref(size))
        if status == 0:
            return buf, size.value
        if status != STATUS_INFO_LENGTH_MISMATCH:
            raise OSError(f'NtQuerySystemInformation({cls}) status 0x{status:08X}')
    raise OSError('NtQuerySystemInformation: buffer kept growing')


def filetime_iso(value):
    """FILETIME (UTC) to ISO with seven fractional digits, as WMI baselines use."""
    seconds, rest = divmod(value - EPOCH, 10_000_000)
    base = datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    return f'{base}.{rest:07d}+00:00'


def process_table(thread_creates_after=None):
    """Parse one snapshot. Returns {(pid, create): record}.

    With thread_creates_after (FILETIME), each record also counts its live
    threads created after that time.
    """
    buf, used = _system_information(SystemProcessInformation)
    raw = buf.raw[:used] if used else buf.raw
    base = ctypes.addressof(buf)
    table = {}
    offset = 0
    while True:
        threads = struct.unpack_from('<I', raw, offset + _P_THREADS)[0]
        name_len = struct.unpack_from('<H', raw, offset + _P_NAME_LEN)[0]
        name_ptr = struct.unpack_from('<Q', raw, offset + _P_NAME_BUF)[0]
        pid, ppid = struct.unpack_from('<QQ', raw, offset + _P_PID)
        if name_ptr and name_len:
            start = name_ptr - base
            name = raw[start:start + name_len].decode('utf-16-le', 'replace')
        else:
            name = 'System Idle Process' if pid == 0 else ''
        create = struct.unpack_from('<q', raw, offset + _P_CREATE)[0]
        user, kernel = struct.unpack_from('<qq', raw, offset + _P_USER)
        io = struct.unpack_from('<QQQ', raw, offset + _P_IO)
        record = {
            'pid': pid, 'ppid': ppid, 'name': name, 'create': create,
            'threads': threads,
            'cpu': user + kernel,
            'hard_faults': struct.unpack_from('<I', raw, offset + _P_HARD)[0],
            'handles': struct.unpack_from('<I', raw, offset + _P_HANDLES)[0],
            'private': struct.unpack_from('<Q', raw, offset + _P_PRIVATE)[0],
            'io': io[0] + io[1] + io[2],
        }
        if thread_creates_after is not None and threads:
            first = offset + _P_SIZE + _T_CREATE
            record['new_threads'] = sum(
                1 for i in range(threads)
                if struct.unpack_from('<q', raw, first + i * _T_SIZE)[0] > thread_creates_after)
        table[(pid, create)] = record
        step = struct.unpack_from('<I', raw, offset + _P_NEXT)[0]
        if not step:
            return table
        offset += step


def processor_times():
    """Summed (idle, kernel, user, dpc, interrupt) 100 ns over all CPUs."""
    buf, used = _system_information(SystemProcessorPerformanceInformation, unit=48)
    totals = [0, 0, 0, 0, 0]
    for off in range(0, used - used % 48, 48):
        values = struct.unpack_from('<qqqqq', buf.raw, off)
        for i in range(5):
            totals[i] += values[i]
    return totals


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [('dwLength', wt.DWORD), ('dwMemoryLoad', wt.DWORD),
                ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]


def memory_status():
    status = _MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(status)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return {'avail_phys': status.ullAvailPhys, 'total_phys': status.ullTotalPhys,
            'commit_used': status.ullTotalPageFile - status.ullAvailPageFile,
            'commit_limit': status.ullTotalPageFile}


def executable_path(pid):
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        size = wt.DWORD(32768)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return None
    finally:
        kernel32.CloseHandle(handle)


def process_baseline():
    """Same fields as the former Get-CimInstance Win32_Process baseline."""
    rows = []
    for record in process_table().values():
        rows.append({'ProcessId': record['pid'], 'ParentProcessId': record['ppid'],
                     'ExecutablePath': executable_path(record['pid']) if record['pid'] > 4 else None,
                     'Name': record['name'],
                     'CreateTime': filetime_iso(record['create']) if record['create'] else None})
    return rows


def _now_filetime():
    return time.time_ns() // 100 + EPOCH


def compare(previous, current, elapsed):
    """Per-process deltas between two tables, plus starts and exits."""
    started = [current[k] for k in current.keys() - previous.keys()]
    exited = [previous[k] for k in previous.keys() - current.keys()]
    active = []
    for key, now in current.items():
        if now['pid'] == 0:  # Idle time is not load
            continue
        before = previous.get(key)
        if before is None:
            cpu, faults, io = now['cpu'], now['hard_faults'], now['io']
        else:
            cpu = max(0, now['cpu'] - before['cpu'])
            faults = max(0, now['hard_faults'] - before['hard_faults'])
            io = max(0, now['io'] - before['io'])
        entry = {'pid': now['pid'], 'name': now['name'],
                 'cpu_pct': round(cpu / (elapsed * 1e7) * 100, 1),
                 'new_threads': now.get('new_threads', 0), 'threads': now['threads'],
                 'hard_faults': faults, 'io_mb': round(io / 1048576, 2)}
        if entry['cpu_pct'] >= 1 or entry['new_threads'] or faults >= 20 or io >= 4 * 1048576:
            active.append(entry)
    names = {r['pid']: r['name'] for r in current.values()}
    names.update({r['pid']: r['name'] for r in previous.values() if r['pid'] not in names})
    return active, [{'pid': r['pid'], 'name': r['name'], 'parent': names.get(r['ppid'], str(r['ppid']))}
                    for r in started], [{'pid': r['pid'], 'name': r['name']} for r in exited]


def summarize(samples, label):
    """Rank processes over a window of samples."""
    if not samples:
        return {'window': label, 'samples': 0}
    seconds = sum(s['elapsed'] for s in samples)
    totals = {}
    starts, starts_by_parent, exits = {}, {}, {}
    for s in samples:
        for p in s['processes']:
            t = totals.setdefault(p['name'], {'name': p['name'], 'cpu_core_seconds': 0.0,
                                               'new_threads': 0, 'hard_faults': 0, 'io_mb': 0.0,
                                               'max_threads': 0, 'pids': set()})
            t['cpu_core_seconds'] += p['cpu_pct'] / 100 * s['elapsed']
            t['new_threads'] += p['new_threads']
            t['hard_faults'] += p['hard_faults']
            t['io_mb'] += p['io_mb']
            t['max_threads'] = max(t['max_threads'], p['threads'])
            t['pids'].add(p['pid'])
        for p in s['started']:
            starts[p['name']] = starts.get(p['name'], 0) + 1
            starts_by_parent[p['parent']] = starts_by_parent.get(p['parent'], 0) + 1
        for p in s['exited']:
            exits[p['name']] = exits.get(p['name'], 0) + 1
    rows = []
    for t in totals.values():
        t['cpu_core_seconds'] = round(t['cpu_core_seconds'], 1)
        t['io_mb'] = round(t['io_mb'], 1)
        t['pids'] = len(t['pids'])
        rows.append(t)

    def top(key):
        return [r for r in sorted(rows, key=lambda r: r[key], reverse=True)[:TOP] if r[key]]

    def top_counts(counts):
        return [{'name': k, 'count': v} for k, v in sorted(counts.items(), key=lambda kv: -kv[1])[:TOP]]

    system = [s['system'] for s in samples]

    def peak(key):
        values = [x[key] for x in system if x.get(key) is not None]
        return max(values) if values else None

    def mean(key):
        values = [x[key] for x in system if x.get(key) is not None]
        return round(sum(values) / len(values), 1) if values else None

    return {
        'window': label, 'samples': len(samples), 'seconds': round(seconds, 1),
        'first_utc': samples[0]['utc'], 'last_utc': samples[-1]['utc'],
        'system': {
            'cpu_busy_pct_mean': mean('cpu_busy_pct'), 'cpu_busy_pct_max': peak('cpu_busy_pct'),
            'dpc_pct_max': peak('dpc_pct'), 'interrupt_pct_max': peak('interrupt_pct'),
            'tick_lag_ms_max': peak('tick_lag_ms'), 'tick_lag_ms_mean': mean('tick_lag_ms'),
            'commit_used_gb_max': peak('commit_used_gb'), 'commit_limit_gb': system[-1].get('commit_limit_gb'),
            'avail_phys_gb_min': min((x['avail_phys_gb'] for x in system), default=None),
            'threads_max': peak('threads'), 'processes_max': peak('processes'),
            'probe_cost_ms_max': peak('probe_ms'),
        },
        'top_cpu': top('cpu_core_seconds'),
        'top_new_threads': top('new_threads'),
        'top_hard_faults': top('hard_faults'),
        'top_io': top('io_mb'),
        'process_starts': top_counts(starts),
        'process_starts_by_parent': top_counts(starts_by_parent),
        'process_exits': top_counts(exits),
    }


def headline(summary):
    """One line naming the heaviest process in a window."""
    if not summary.get('samples'):
        return 'no samples'
    parts = []
    if summary['top_cpu']:
        r = summary['top_cpu'][0]
        parts.append(f"CPU {r['name']} {r['cpu_core_seconds']} core-s/{summary['seconds']} s")
    if summary['top_new_threads']:
        r = summary['top_new_threads'][0]
        parts.append(f"threads {r['name']} +{r['new_threads']}")
    if summary['process_starts_by_parent']:
        r = summary['process_starts_by_parent'][0]
        parts.append(f"starts by {r['name']} x{r['count']}")
    lag = summary['system'].get('tick_lag_ms_max')
    if lag is not None:
        parts.append(f'max lag {lag} ms')
    return '; '.join(parts)


def _write_json(path, value):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temp.replace(path)


class LoadProbe:
    """One daemon sampler thread; capture() never blocks recovery."""

    def __init__(self, sample_seconds=SAMPLE_SECONDS, window_seconds=WINDOW_SECONDS,
                 after_seconds=AFTER_SECONDS, sampler=None):
        self.sample_seconds = sample_seconds
        self.after_seconds = after_seconds
        self.ring = deque(maxlen=max(2, int(window_seconds / sample_seconds)))
        self.sampler = sampler or self._sample
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread = None
        self.pending = []  # [folder, trigger_qpc_monotonic, deadline, after_samples]
        self.state = {'state': 'disabled'}
        self.last_table = None
        self.last_cpu = None
        self.last_time = None

    def status(self):
        with self.lock:
            return dict(self.state)

    def start(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                return
            self.stop_event.clear()
            self.state = {'state': 'running', 'started_utc': datetime.now(timezone.utc).isoformat()}
            self.thread = threading.Thread(target=self._run, name='load-probe', daemon=True)
            self.thread.start()

    def stop(self, timeout=5):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout)
        self._flush_pending(force=True)
        with self.lock:
            self.state['state'] = 'stopped'

    def capture(self, folder, label='freeze'):
        """Write the window before the trigger now; the after window follows."""
        folder = Path(folder)
        with self.lock:
            before = list(self.ring)
            running = self.thread is not None and self.thread.is_alive()
        try:
            _write_json(folder / 'load-before.json', {
                'schema_version': 1, 'label': label,
                'trigger_utc': datetime.now(timezone.utc).isoformat(),
                'sample_seconds': self.sample_seconds, 'samples': before})
        except Exception as exc:
            with self.lock:
                self.state['error'] = repr(exc)
            return
        entry = {'folder': folder, 'label': label, 'before': before,
                 'trigger_utc': datetime.now(timezone.utc).isoformat(),
                 'deadline': time.monotonic() + self.after_seconds, 'after': []}
        if not running:
            self._finish(entry, note='probe not running; no after window')
            return
        with self.lock:
            self.pending.append(entry)

    def _sample(self):
        started = time.perf_counter()
        now_ft = _now_filetime()
        after = now_ft - int(self.sample_seconds * 1.5 * 1e7) if self.last_time is None else self.last_time[1]
        table = process_table(thread_creates_after=after)
        cpu = processor_times()
        memory = memory_status()
        return table, cpu, memory, now_ft, (time.perf_counter() - started) * 1000

    def _run(self):
        next_due = time.monotonic()
        while not self.stop_event.is_set():
            wait = next_due - time.monotonic()
            if wait > 0 and self.stop_event.wait(wait):
                break
            woke = time.monotonic()
            lag_ms = max(0.0, (woke - next_due) * 1000)
            next_due = max(next_due + self.sample_seconds, woke)
            try:
                self._tick(lag_ms)
            except Exception as exc:
                with self.lock:
                    self.state['error'] = repr(exc)
                    self.state['errors'] = self.state.get('errors', 0) + 1
            self._flush_pending()

    def _tick(self, lag_ms):
        table, cpu, memory, now_ft, cost = self.sampler()
        mono = time.monotonic()
        if self.last_table is None:
            self.last_table, self.last_cpu, self.last_time = table, cpu, (mono, now_ft)
            return
        elapsed = max(1e-3, mono - self.last_time[0])
        processes, started, exited = compare(self.last_table, table, elapsed)
        deltas = [max(0, a - b) for a, b in zip(cpu, self.last_cpu)]
        idle, kernel, user, dpc, interrupt = deltas
        total = kernel + user  # kernel time includes idle
        busy = (total - idle) / total * 100 if total else None
        processes.sort(key=lambda p: (p['cpu_pct'], p['new_threads']), reverse=True)
        sample = {
            'utc': datetime.now(timezone.utc).isoformat(), 'monotonic': round(mono, 3),
            'elapsed': round(elapsed, 3),
            'system': {
                'cpu_busy_pct': round(busy, 1) if busy is not None else None,
                'dpc_pct': round(dpc / total * 100, 2) if total else None,
                'interrupt_pct': round(interrupt / total * 100, 2) if total else None,
                'tick_lag_ms': round(lag_ms, 1),
                'probe_ms': round(cost, 1),
                'processes': len(table),
                'threads': sum(r['threads'] for r in table.values()),
                'commit_used_gb': round(memory['commit_used'] / 1024**3, 2),
                'commit_limit_gb': round(memory['commit_limit'] / 1024**3, 2),
                'avail_phys_gb': round(memory['avail_phys'] / 1024**3, 2),
            },
            'processes': processes[:40], 'started': started, 'exited': exited,
        }
        self.last_table, self.last_cpu, self.last_time = table, cpu, (mono, now_ft)
        with self.lock:
            self.ring.append(sample)
            for entry in self.pending:
                entry['after'].append(sample)
            self.state.update(last_sample_utc=sample['utc'], last_probe_ms=sample['system']['probe_ms'],
                              last_tick_lag_ms=sample['system']['tick_lag_ms'])

    def _flush_pending(self, force=False):
        with self.lock:
            due = [e for e in self.pending if force or time.monotonic() >= e['deadline']]
            self.pending = [e for e in self.pending if e not in due]
        for entry in due:
            self._finish(entry, note='stopped early' if force and time.monotonic() < entry['deadline'] else None)

    def _finish(self, entry, note=None):
        folder = entry['folder']
        try:
            _write_json(folder / 'load-after.json', {
                'schema_version': 1, 'label': entry['label'], 'trigger_utc': entry['trigger_utc'],
                'sample_seconds': self.sample_seconds, 'samples': entry['after']})
            cut = BEFORE_SUMMARY_SECONDS / self.sample_seconds
            before = entry['before'][-int(cut):] if entry['before'] else []
            summary = {
                'schema_version': 1, 'label': entry['label'], 'trigger_utc': entry['trigger_utc'],
                'attribution': 'temporal association, not proven cause',
                'note': note,
                'before': summarize(before, f'last {BEFORE_SUMMARY_SECONDS} s before trigger'),
                'after': summarize(entry['after'], f'{self.after_seconds} s from trigger (restart)'),
            }
            summary['headline_before'] = headline(summary['before'])
            summary['headline_after'] = headline(summary['after'])
            _write_json(folder / 'load-summary.json', summary)
            with self.lock:
                self.state.update(last_summary=str(folder / 'load-summary.json'),
                                  last_headline_before=summary['headline_before'],
                                  last_headline_after=summary['headline_after'])
        except Exception as exc:
            with self.lock:
                self.state['error'] = repr(exc)
