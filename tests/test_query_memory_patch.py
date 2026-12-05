"""Unit tests for the experimental exit-check patch locator and the live-patch guards."""
import importlib.util
from pathlib import Path
import sys
import unittest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import query_exit_patch as qp  # noqa: E402

spec = importlib.util.spec_from_file_location("patch_query_memory", TOOLS / "patch-query-memory.py")
pqm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pqm)

# Exit block of 384ee66e at QueryProcessInformation+0x1cd: cmp r14d,3; jne +1b; cmp rcx,rbx
EXIT_BLOCK = bytes.fromhex("4183fe03751b483bcb7405")


def function_bytes(prefix_len=0x1cd):
    return b"\x90" * prefix_len + EXIT_BLOCK + b"\xcc" * 0x40


class LocatorTests(unittest.TestCase):
    def test_finds_384ee66e_offset(self):
        code = function_bytes()
        self.assertEqual(qp.find_exit_check(code), 0x1cd)
        self.assertEqual(qp.patch_offset(code), 0x1d0)

    def test_refuses_missing_or_duplicate(self):
        with self.assertRaises(ValueError):
            qp.find_exit_check(b"\x90" * 0x300)
        with self.assertRaises(ValueError):
            qp.find_exit_check(function_bytes(0x10) + EXIT_BLOCK)

    def test_ignores_match_beyond_scan_limit(self):
        code = b"\x90" * qp.SCAN_LIMIT + EXIT_BLOCK
        with self.assertRaises(ValueError):
            qp.find_exit_check(code)

    def test_state_names(self):
        self.assertEqual(qp.state_of(3), "original")
        self.assertEqual(qp.state_of(4), "patched")
        self.assertEqual(qp.state_of(5), "unknown")


class LiveGuardTests(unittest.TestCase):
    def setUp(self):
        self.file_code = function_bytes()
        self.offset = qp.patch_offset(self.file_code)

    def live(self, byte=None, flip=None):
        b = bytearray(self.file_code)
        if byte is not None:
            b[self.offset] = byte
        if flip is not None:
            b[flip] ^= 0xFF
        return bytes(b)

    def test_original_and_patched(self):
        self.assertEqual(pqm.classify_live_code(self.file_code, self.live(), self.offset), "original")
        self.assertEqual(pqm.classify_live_code(self.file_code, self.live(4), self.offset), "patched")

    def test_unknown_byte_and_other_differences_are_refused(self):
        self.assertEqual(pqm.classify_live_code(self.file_code, self.live(7), self.offset), "unknown")
        self.assertTrue(pqm.classify_live_code(self.file_code, self.live(flip=5), self.offset).startswith("mismatch"))
        self.assertTrue(pqm.classify_live_code(self.file_code, self.live()[:-1], self.offset).startswith("mismatch"))

    def test_plan_write(self):
        self.assertEqual(pqm.plan_write("original", "apply"), 4)
        self.assertIsNone(pqm.plan_write("patched", "apply"))
        self.assertEqual(pqm.plan_write("patched", "revert"), 3)
        self.assertIsNone(pqm.plan_write("original", "revert"))
        for bad in ("unknown", "mismatch: x"):
            with self.assertRaises(RuntimeError):
                pqm.plan_write(bad, "apply")


if __name__ == "__main__":
    unittest.main()
