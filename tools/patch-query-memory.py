#!/usr/bin/env python3
"""Apply, inspect or revert the experimental exit-check fix in a running Task Manager.

Changes one byte of `QueryProcessInformation` in the target process's private copy
of TaskManagerDataLayer.dll (see tools/query_exit_patch.py). No file on disk changes;
the patch disappears when that Task Manager exits. Must run elevated, because Task
Manager runs elevated.

Safety checks before any write:
- the module's file on disk is hashed and the function is located with public symbols;
- the live function bytes must equal the file bytes, except the patch byte itself,
  which must hold either the original or the patched value;
- the byte is read back after writing.

Every action appends one JSON line to <receipts>/patch-log.jsonl.

Usage (elevated):
    python tools/patch-query-memory.py status [--pid N]
    python tools/patch-query-memory.py apply  [--pid N]
    python tools/patch-query-memory.py revert [--pid N]
    python tools/patch-query-memory.py follow [--interval 2]   # keep every new Taskmgr patched until Ctrl+C
"""
from __future__ import annotations

import argparse
import ctypes as C
from ctypes import wintypes as W
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import query_exit_patch as qp  # noqa: E402

DEFAULT_RECEIPTS = Path(r"D:\TaskmgrFreezeCaptures\memory-patch")
MODULE_NAME = "taskmanagerdatalayer.dll"


def _load_verify():
    spec = importlib.util.spec_from_file_location("verify_query_fix", TOOLS / "verify-query-fix.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# -----------------------------------------------------------------------------
# Pure logic (unit-tested)
# -----------------------------------------------------------------------------

def classify_live_code(file_code: bytes, live_code: bytes, offset: int) -> str:
    """Compares live function bytes with the file. Returns original, patched or a refusal reason."""
    if len(live_code) != len(file_code):
        return "mismatch: short read"
    if file_code[offset] != qp.ORIGINAL_BYTE:
        return "mismatch: file byte is not the original exit check"
    for i, (a, b) in enumerate(zip(file_code, live_code)):
        if i != offset and a != b:
            return f"mismatch: live code differs from file at +0x{i:x}"
    return qp.state_of(live_code[offset])


def plan_write(state: str, action: str) -> int | None:
    """Byte to write for an action, or None when nothing needs writing."""
    if state not in ("original", "patched"):
        raise RuntimeError(f"refusing to write: {state}")
    if action == "apply":
        return None if state == "patched" else qp.PATCHED_BYTE
    if action == "revert":
        return None if state == "original" else qp.ORIGINAL_BYTE
    raise ValueError(action)


# -----------------------------------------------------------------------------
# Win32
# -----------------------------------------------------------------------------

k32 = C.WinDLL("kernel32", use_last_error=True) if os.name == "nt" else None

TH32CS_SNAPPROCESS = 0x2
TH32CS_SNAPMODULE = 0x8
TH32CS_SNAPMODULE32 = 0x10
PROCESS_ACCESS = 0x0008 | 0x0010 | 0x0020 | 0x1000  # VM_OPERATION | VM_READ | VM_WRITE | QUERY_LIMITED
PAGE_EXECUTE_READWRITE = 0x40


class PROCESSENTRY32W(C.Structure):
    _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                ("th32DefaultHeapID", C.c_size_t), ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD),
                ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", C.c_long), ("dwFlags", W.DWORD),
                ("szExeFile", W.WCHAR * 260)]


class MODULEENTRY32W(C.Structure):
    _fields_ = [("dwSize", W.DWORD), ("th32ModuleID", W.DWORD), ("th32ProcessID", W.DWORD),
                ("GlblcntUsage", W.DWORD), ("ProccntUsage", W.DWORD), ("modBaseAddr", C.c_void_p),
                ("modBaseSize", W.DWORD), ("hModule", W.HMODULE), ("szModule", W.WCHAR * 256),
                ("szExePath", W.WCHAR * 260)]


def _setup():
    k32.CreateToolhelp32Snapshot.restype = W.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [W.HANDLE, C.POINTER(PROCESSENTRY32W)]
    k32.Module32FirstW.argtypes = k32.Module32NextW.argtypes = [W.HANDLE, C.POINTER(MODULEENTRY32W)]
    k32.OpenProcess.restype = W.HANDLE
    k32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    k32.ReadProcessMemory.argtypes = [W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t)]
    k32.WriteProcessMemory.argtypes = [W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t)]
    k32.VirtualProtectEx.argtypes = [W.HANDLE, C.c_void_p, C.c_size_t, W.DWORD, C.POINTER(W.DWORD)]
    k32.FlushInstructionCache.argtypes = [W.HANDLE, C.c_void_p, C.c_size_t]
    k32.GetProcessTimes.argtypes = [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4
    k32.CloseHandle.argtypes = [W.HANDLE]


def _err(what: str) -> RuntimeError:
    return RuntimeError(f"{what} failed: Win32 error {C.get_last_error()}")


def taskmgr_pids() -> list[int]:
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    entry = PROCESSENTRY32W(dwSize=C.sizeof(PROCESSENTRY32W))
    pids = []
    ok = k32.Process32FirstW(snap, C.byref(entry))
    while ok:
        if entry.szExeFile.lower() == "taskmgr.exe":
            pids.append(entry.th32ProcessID)
        ok = k32.Process32NextW(snap, C.byref(entry))
    k32.CloseHandle(snap)
    return pids


def find_module(pid: int) -> tuple[int, Path]:
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snap in (None, W.HANDLE(-1).value):
        raise _err(f"module snapshot of PID {pid} (run elevated?)")
    entry = MODULEENTRY32W(dwSize=C.sizeof(MODULEENTRY32W))
    try:
        ok = k32.Module32FirstW(snap, C.byref(entry))
        while ok:
            if entry.szModule.lower() == MODULE_NAME:
                return entry.modBaseAddr, Path(entry.szExePath)
            ok = k32.Module32NextW(snap, C.byref(entry))
    finally:
        k32.CloseHandle(snap)
    raise RuntimeError(f"{MODULE_NAME} is not loaded in PID {pid}")


def process_start_utc(handle) -> str:
    times = [W.FILETIME() for _ in range(4)]
    if not k32.GetProcessTimes(handle, *[C.byref(t) for t in times]):
        return ""
    ticks = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    return datetime.fromtimestamp(ticks / 1e7 - 11644473600, timezone.utc).isoformat()


def read_mem(handle, address: int, size: int) -> bytes:
    buf = C.create_string_buffer(size)
    got = C.c_size_t()
    if not k32.ReadProcessMemory(handle, C.c_void_p(address), buf, size, C.byref(got)):
        raise _err("ReadProcessMemory")
    return buf.raw[:got.value]


def write_byte(handle, address: int, value: int) -> None:
    old = W.DWORD()
    if not k32.VirtualProtectEx(handle, C.c_void_p(address), 1, PAGE_EXECUTE_READWRITE, C.byref(old)):
        raise _err("VirtualProtectEx")
    try:
        data = C.c_ubyte(value)
        written = C.c_size_t()
        if not k32.WriteProcessMemory(handle, C.c_void_p(address), C.byref(data), 1, C.byref(written)) or written.value != 1:
            raise _err("WriteProcessMemory")
    finally:
        restored = W.DWORD()
        k32.VirtualProtectEx(handle, C.c_void_p(address), 1, old.value, C.byref(restored))
    k32.FlushInstructionCache(handle, C.c_void_p(address), 1)


# -----------------------------------------------------------------------------
# Actions
# -----------------------------------------------------------------------------

_analysis_cache: dict[str, dict] = {}


def analyse_module(path: Path, verify, symbols: str) -> dict:
    """Hashes the module file and locates the exit check (cached per SHA-256)."""
    image = path.read_bytes()
    sha = hashlib.sha256(image).hexdigest()
    if sha not in _analysis_cache:
        sym = verify.resolve_public_symbols(path, symbol_path=symbols)
        query_rva = int(sym["query_rva"], 16)
        file_code = verify.pe_bytes(image, query_rva, qp.SCAN_LIMIT)
        _analysis_cache[sha] = {"sha256": sha, "query_rva": query_rva, "file_code": file_code,
                                "offset": qp.patch_offset(file_code)}
    return _analysis_cache[sha]


def act(pid: int, action: str, verify, symbols: str, receipts: Path) -> dict:
    base, path = find_module(pid)
    info = analyse_module(path, verify, symbols)
    handle = k32.OpenProcess(PROCESS_ACCESS, False, pid)
    if not handle:
        raise _err(f"OpenProcess({pid}) (run elevated?)")
    try:
        entry = base + info["query_rva"]
        address = entry + info["offset"]
        live = read_mem(handle, entry, qp.SCAN_LIMIT)
        before = classify_live_code(info["file_code"], live, info["offset"])
        record = {
            "utc": datetime.now(timezone.utc).isoformat(), "action": action, "pid": pid,
            "process_start_utc": process_start_utc(handle), "module": str(path),
            "sha256": info["sha256"], "module_base": hex(base),
            "patch_rva": hex(info["query_rva"] + info["offset"]), "before": before,
        }
        if action != "status":
            value = plan_write(before, action)
            if value is not None:
                write_byte(handle, address, value)
            after = qp.state_of(read_mem(handle, address, 1)[0])
            record["after"] = after
            record["wrote"] = value is not None
            expected = "patched" if action == "apply" else "original"
            if after != expected:
                record["error"] = f"read-back is {after}, expected {expected}"
    finally:
        k32.CloseHandle(handle)
    receipts.mkdir(parents=True, exist_ok=True)
    with open(receipts / "patch-log.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    return record


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["status", "apply", "revert", "follow"])
    ap.add_argument("--pid", type=int)
    ap.add_argument("--interval", type=float, default=2.0, help="follow: seconds between scans")
    ap.add_argument("--receipts", type=Path, default=DEFAULT_RECEIPTS)
    ap.add_argument("--symbols", default=None, help="symbol path (defaults to verify-query-fix's)")
    args = ap.parse_args(argv)

    _setup()
    verify = _load_verify()
    symbols = args.symbols or verify.DEFAULT_SYMBOLS

    if args.action == "follow":
        done: set[int] = set()
        print("[*] Following Task Manager instances; Ctrl+C to stop (patches stay until each exits).")
        try:
            while True:
                for pid in taskmgr_pids():
                    if pid in done:
                        continue
                    try:
                        rec = act(pid, "apply", verify, symbols, args.receipts)
                        print(json.dumps(rec))
                        done.add(pid)
                    except RuntimeError as exc:
                        print(f"[!] PID {pid}: {exc}", file=sys.stderr)
                time.sleep(args.interval)
        except KeyboardInterrupt:
            return 0

    pids = [args.pid] if args.pid else taskmgr_pids()
    if len(pids) != 1:
        print(f"[!] expected one Task Manager, found {pids}; pass --pid", file=sys.stderr)
        return 2
    try:
        rec = act(pids[0], args.action, verify, symbols, args.receipts)
    except RuntimeError as exc:
        print(f"[!] {exc}", file=sys.stderr)
        return 1
    print(json.dumps(rec, indent=2))
    return 1 if "error" in rec or rec["before"].startswith("mismatch") else 0


if __name__ == "__main__":
    sys.exit(main())
