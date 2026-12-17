import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))

from RealtimeTrace import RealtimeConsumer


def wil_payload(hresult, file_name, line, module):
    tags = struct.pack('<QQ', 16777216, 16777216)
    return (tags + struct.pack('<I', hresult) + file_name + b'\x00' + struct.pack('<I', line)
            + module + b'\x00' + struct.pack('<I', 1) + b'\x00\x00')


class FailureLogTests(unittest.TestCase):
    def test_first_occurrence_per_pid_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/'taskmgr-errors.jsonl'
            consumer = RealtimeConsumer(enabled=False)
            consumer.error_log_path = log
            gpu = wil_payload(0x80004005, b'base\\diagnosis\\pdui\\atm\\GpuDataSource.cpp', 263, b'TaskManagerDataLayer.dll')
            empty = wil_payload(0x8007029C, b'', 0, b'taskmgr.exe')
            for raw in (gpu, gpu, empty):
                consumer.log_first_failure(raw, 76264, '2026-12-17T22:07:30+00:00')
            consumer.log_first_failure(gpu, 1, '2026-12-17T22:08:00+00:00')
            rows = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]['hresult'], '0x80004005')
        self.assertEqual(rows[0]['file'], 'base\\diagnosis\\pdui\\atm\\GpuDataSource.cpp')
        self.assertEqual(rows[0]['line'], 263)
        self.assertEqual(rows[0]['module'], 'TaskManagerDataLayer.dll')
        self.assertEqual((rows[1]['file'], rows[1]['module'], rows[1]['hresult']), ('', 'taskmgr.exe', '0x8007029C'))
        self.assertEqual(rows[2]['pid'], 1)

    def test_no_path_writes_nothing(self):
        consumer = RealtimeConsumer(enabled=False)
        consumer.log_first_failure(wil_payload(0x80004005, b'a.cpp', 1, b'x.dll'), 1, 'now')


if __name__ == '__main__':
    unittest.main()
