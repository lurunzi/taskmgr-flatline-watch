"""Locate and describe the one-byte experimental fix for QueryProcessInformation.

`ProcessDataGenerator::QueryProcessInformation` counts attempts in r14d. The loop
head copies the counter, increments it and leaves the loop when the old value
reaches 3, so the counter is 4 after three STATUS_INFO_LENGTH_MISMATCH results
and 1..3 after a real success. The exit block then tests

    41 83 FE 03    cmp r14d, 3
    75 xx          jne <publish snapshot>

which treats 4 (exhausted) as success and 3 (third call succeeded) as failure.
Changing the immediate from 3 to 4 makes only the exhausted case take the
existing failure branch (free the buffer, return E_OUTOFMEMORY) and lets a
successful third call publish its snapshot. This is an experiment to test the
diagnosis, not a supported fix; Microsoft's own fix may look different.
"""
from __future__ import annotations

EXIT_CHECK = bytes.fromhex("41 83 FE 03 75")
IMMEDIATE_OFFSET = 3           # offset of the 0x03 immediate inside EXIT_CHECK
ORIGINAL_BYTE = 0x03
PATCHED_BYTE = 0x04
SCAN_LIMIT = 0x400             # the 9549 and 384ee66e functions are about 0x260 bytes


def find_exit_check(code: bytes, scan_limit: int = SCAN_LIMIT) -> int:
    """Returns the offset of the exit check within `code` (function bytes from entry).

    Raises ValueError unless exactly one match exists in the first `scan_limit` bytes,
    so an unexpected build is refused instead of patched at a guess.
    """
    window = code[:scan_limit]
    hits = []
    start = 0
    while True:
        i = window.find(EXIT_CHECK, start)
        if i < 0:
            break
        hits.append(i)
        start = i + 1
    if len(hits) != 1:
        raise ValueError(f"expected exactly one exit check `cmp r14d,3; jne`, found {len(hits)}")
    return hits[0]


def patch_offset(code: bytes) -> int:
    """Offset (from function entry) of the byte that the experiment changes."""
    return find_exit_check(code) + IMMEDIATE_OFFSET


def state_of(byte: int) -> str:
    if byte == ORIGINAL_BYTE:
        return "original"
    if byte == PATCHED_BYTE:
        return "patched"
    return "unknown"
