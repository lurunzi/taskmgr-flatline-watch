
<a id="en"></a>

**English** · [中文](#zh)

English is the controlling version.


# Change log and operating notes

This file is the former README: every change and operating note from 29 September 2026 onward, newest first, kept unchanged. The plain-language explainer is now [`README.md`](../README.md).

## Former README: Task Manager automatic freeze capture

💡 Vote on Feedback Hub: If you are affected by this bug, please upvote the official report so it gets escalated faster: [aka.ms/AA13rk15](https://aka.ms/AA13rk15).

Personal Windows diagnostic extension of [ScreenWatcher](https://github.com/bigzeze/ScreenWatcher), based on commit `e10fcd2`. The original MIT license, source and icon attribution are retained. The automatic native chart capture, detector and dump workflow were added with Codex as an AI collaborator.
The original upstream README is kept unchanged as [`UPSTREAM-README.md`](../UPSTREAM-README.md).

## Full investigation report (1 November 2026)

The [full investigation report](investigation-report-20261101.md) covers the whole investigation from 29 September to 1 November 2026: the mechanism with the status of each step, the evidence for the function defect, the native signature, the live A7 lineage, the provoked reproduction, corrected claims, the timeline, the mitigation, escalation, the path to done and where the evidence is kept.

## Summary report (1 November 2026)

The [summary report](summary-20261101.md) gives the whole investigation on one page: the located defect, the native freeze signature, the provoked reproduction, what is still unproven, the status of goals 1–3, the owner action still open, and where each kind of evidence is kept.

## Roadmap (25 October 2026)

The [roadmap](roadmap.md) defines when the flatline problem counts as resolved, gives the status of each workstream, records a critical review of the work so far and lists the next actions in order. Its main finding: the detector flags a candidate only after the total line has been flat for 11–14 seconds, so the "before-first" analysis window lies inside the freeze rather than before it. Task Manager's own ETW provider `Microsoft.Windows.Taskmgr` reports failures with their HRESULT without a debugger; a probe now checks whether `0x8007139F` marks each freeze, before any pixel-based reanalysis.

## The 9 December update stopped the freezes, not the defect (13 December 2026)

- `docs/investigation-status.md` has a new section: since the 9 December 2026 update (OS build 26300.10248) there have been 0 native `0x8007139F` errors in 46 effective hours and 0 freezes under the J17 recipe, while a 120-second real-kernel run still gave 14 exhausted `S_OK` queries (11 with a ghost record) and 477 rejected third-call successes. The change is downstream of the query; this project did not cause it. The README status line links to it.

## First occurrence of every Taskmgr failure is logged (17 December 2026)

- **Why**: on 17 December 2026 the GPU 0 thumbnail drew nothing while it read 95 %. A task that dies reports its failure once, at the moment it dies, and the realtime consumer only acted on `0x8007139F`, so the cause of a chart that dies for another reason was lost. A 60 s Error-level capture afterwards showed no GPU data source failure, which is expected once the failure has passed.
- **Change**: the realtime consumer, already subscribed to `Microsoft.Windows.Taskmgr`, now appends the first occurrence of each (Taskmgr PID, module, file, line, HRESULT) of an Error-level WIL failure to `D:\TaskmgrFreezeCaptures\taskmgr-errors.jsonl`, at most 2000 keys per watcher run. No extra trace session and no extra capture.
- **Validation**: `tools\ci-local.ps1` runs 321 tests and all pass (10 skipped). After restarting the watcher, the file held 12 rows for the new Taskmgr instance, matching `tracerpt` output for the same provider.

## Clean restart mode keeps the charts behind a chart-only trigger (13 December 2026)

- **Why**: since DLL 26300.10248 arrived on 9 December 2026 there have been no native `0x8007139F` errors, but the watcher made 6 chart-only (`trigger_kind: visual`) restarts on 11 and 12 December. Clean restart mode saved only `event.json`, so whether those were real freezes could not be checked.
- **Change**: in clean restart mode, a chart-only trigger now writes the first, middle and last total/per-core chart pairs from the 30 s it was judged on (`NN-total.png`, `NN-cores.png`, 6 small PNGs) and `charts.json` with every frame's detector verdict (state, tail height and spread, system CPU, core change). `event.json` lists them under `charts`. A trigger backed by a native error still saves nothing extra. A write failure is recorded in `charts.error` and never delays the restart.
- **Validation**: `tools\ci-local.ps1` runs 319 tests and all pass (10 skipped).

## J22 live memory-patch run on 26300.10248 inconclusive (13 December 2026)

- **Live run on `df207283` (OS build 26300.10248)**: ran the [J22 in-memory exit-check patch experiment](memory-patch-experiment-20261205.md) against Task Manager PID `69560` (RVA `0x4F450`, `cmp r14d,3` -> 4 in memory only). Unpatched Control 1 (`00:14:17`–`01:14:18Z`, `stress-20261213-001417`, 15.02M thread starts) gave `0` freezes and `0` `0x8007139F`. Patched load (`01:15:51`–`03:13:24Z`, `stress-20261213-011551`, 35.30M thread starts across both 30-min load blocks; interrupted ~2.5 min before block 3 quiet ended by an Orca restart) gave `0` freezes and `0` `0x8007139F`. `revert` at `03:19:15Z` restored PID `69560` to `original`, and an unpatched Control 2 repeat (`03:19:28`–`04:19:29Z`, `stress-20261213-031928`, 18.18M thread starts) again gave `0` freezes and `0` `0x8007139F`.
- **Verdict and 10248 context**: **inconclusive: 10248 did not freeze under the J17 recipe unpatched** (both controls fell below the 3-freeze minimum, so the patched `0` cannot prove the query fix alone is sufficient). Since `df207283` arrived on 9 December 2026, `daily-monitoring.json` shows `0` native `0x8007139F` errors across 10–13 December (37.28 effective hours); the 6 restarts on 11–12 December were all `trigger_kind: visual` with no saved charts in clean mode, and the last native-triggered restart was `restart-20261209-022957-936523`. The 48 h natural-use phase was not run.
- **Validation**: `tools\ci-local.ps1` runs 319 tests and all pass (10 skipped, as before).

## Address-chain table pins the December 2026 DLL (12 December 2026)

- **New build pinned**: `TaskManagerDataLayer.dll` `df207283…7170` (OS build 26300.10248, copy in `D:\TaskmgrFreezeCaptures\fix-verification\dll-df207283`) is now in `AddressChain.BUILDS`. Each of the 15 sites was mapped from `384ee66e` by its public-symbol function (overloads told apart by full signature) plus the same offset inside that function. Every mapped function has the same length in both files and differs only in 0–45 relocated-operand bytes, and every site instruction matches. `_Destroy_range<ProcessDataUnit2>` still steps `0x240`.
- **The off-by-one is still in this build**: the Goal 1 run on 9 December 2026 (`fix-verification\goal1-20261209-140149`, verdict FAIL) already executed both query defects on this file. The disassembly agrees: `QueryProcessInformation` (`0x4F280`, 600 bytes) is instruction-for-instruction the same as in `384ee66e` once addresses are removed, including the exit check `cmp r14d,3`.
- **Validation**: `tools\ci-local.ps1` runs 319 tests and all pass (10 skipped, as before).

## Full-load ceiling no longer triggers a restart on its own (12 December 2026)

- **Problem**: under sustained full load (total CPU at about 98–100%), the total chart sits in its top 2 pixels and looks flat while a few per-core charts still move. In a simulation the detector judged that a freeze after 30 seconds and would have restarted Task Manager. No real restart in `D:\TaskmgrFreezeCaptures` had happened at the ceiling (0 of 106 suspect records).
- **Fix**: a flat line in the top 2 pixels now counts only with native `0x8007139F` for the same Task Manager, or when processor time from `GetSystemTimes` is at most 30%. The 30% margin exists because Task Manager plots processor utility, which turbo can push to 100% at well under 100% processor time. Without either, the sample is `ceiling_uncorroborated`: no candidate time, no alert. A line just below the ceiling band still triggers visually as before.
- **Validation**: `tools\ci-local.ps1` runs 319 tests; 318 pass. The one failure is `test_installed_dll_matches_a_pinned_build`: Windows Update installed a new `TaskManagerDataLayer.dll` (SHA-256 `df207283…7170`) that is not yet pinned. This change does not cause it.

## Load probe at freeze time and light ETW revival (29 November 2026)

- **Who loads the machine around a freeze**: `src/LoadProbe.py` takes one `NtQuerySystemInformation(SystemProcessInformation)` snapshot per second (no PowerShell, WMI, debugger or extra ETW session; about 25–30 ms per sample on this machine with ~830 processes and ~21,000 threads) and keeps the last two minutes in memory. On each confirmed freeze, in restart-only and capture mode alike, it writes `load-before.json` to the incident folder before recovery, keeps sampling for 60 s through the restart, then writes `load-after.json` and `load-summary.json`. The summary ranks processes by CPU core-seconds, new threads, process starts (also by parent), hard faults and I/O for the last 30 s before the trigger and for the 60 s after it, with system CPU, DPC, interrupt, commit charge and `tick_lag_ms`. `tick_lag_ms` is how late the normal-priority sampler woke: a proxy for starved ordinary threads, not a mouse or keyboard latency measurement. Rankings are temporal association, not proof of cause. `status.json` shows the latest headline under `load_probe`.
- **Light ETW recorder no longer dies on one timeout**: on 25 November 2026 at 20:36 UTC the recorder's re-arm baseline (`Get-CimInstance Win32_Process` through PowerShell, 10 s limit) timed out. `tick()` only restarted a `stopped` recorder, so the `error` state was terminal and every later `restart-*` folder repeated that stale `TimeoutExpired` without any ETW evidence. The process baseline now comes from the same native snapshot (same fields, about 50 ms instead of about 1 s idle) and an `error` recorder is retried every 5 minutes.
- **Post-restart CPU navigation follows the window owner**: from 16 to 29 November 2026, 7 of 96 restarts ended in `restarted_waiting_for_cpu_page`. Both navigation attempts failed in about 0.5 s with `Target is not Task Manager` on the launched PID, although `navigation-window.png` shows a Task Manager window on the Processes page, and later retries kept targeting the same PID. Before each attempt, `restore_cpu_page()` now navigates the PID that owns a `TaskManagerWindow`: the launched PID when it owns one, otherwise another Task Manager instance, never the closed one. It records `navigation_handoff`, `target_pid` per attempt and `navigation_pid`. Blind-navigation retries switch to the current window owner instead of giving up on a dead PID. `tools/Restore-CpuPage.ps1` retries `Get-Process` for up to 2 s, also accepts a PID that owns a `TaskManagerWindow`, and prints the process name or lookup error when it refuses. Why the launched PID failed the check was not established from the retained files; the next failure will record it. With this change `tools\ci-local.ps1` runs 301 tests with the same single unrelated failure described below.
- **Clean restart-only mode**: setting `clean_restart=true` in `.local/preferences.ini` (or starting once with `--clean-restart`; `--no-clean-restart` reverts) keeps only freeze detection, restart and the return to the CPU page. Detection still uses the native `0x8007139F` listener on Task Manager's own provider (about 10 s) and the 30-second chart check. The circular ETW recorder, load probe, offline analysis and chart, observation and heartbeat files are off; each `restart-*` folder holds only `event.json`. Daily counters and Goal 1/2 tracking continue. The tray shows "Clean restart only" and locks the restart-only switch. This workstation runs in this mode from 29 November 2026. With it `tools\ci-local.ps1` runs 302 tests with the same single unrelated failure.
- **Address-chain table pins the 11 November 2026 DLL**: `TaskManagerDataLayer.dll` `384ee66e…94e6` (OS build 26200.9974) is now in `AddressChain.BUILDS`. Each of the 15 sites was mapped from 9549 by its public-symbol function (overloads told apart by full signature) plus the same offset inside that function. Every mapped function has the same length in both files and differs only in 0–33 relocated-operand bytes, every site instruction matches, and `_Destroy_range<ProcessDataUnit2>` still steps `0x240`. `test_installed_dll_matches_a_pinned_build` passes again, and a new test checks that each pinned build names only verified sites. `tools\ci-local.ps1` now runs 303 tests and all pass. The query-trace debugger guard in `QueryTrace.py` stays pinned to the historical 9278 file.
- **Cheaper switch from Processes to Performance**: `tools/Restore-CpuPage.ps1` used to enumerate the whole Task Manager UI tree every 250 ms to find "Performance". On the Processes page that is thousands of elements served by the high-priority Taskmgr UI thread; on 29 November 2026 one attempt timed out after 30 s. It now asks Task Manager for the item by name (`FindFirst` with a name condition) and keeps a full enumeration only as a fallback, at most once every 2 s; the step is logged as `performance` or `performance-fallback`. Setting Task Manager's default start page to Performance (Settings > Default start page, stored as `DefaultStartPage` in `%LOCALAPPDATA%\Microsoft\Windows\TaskManager\settings.json`) avoids the switch altogether.
- **No full-tree reads in the normal navigation path**: the CPU tile lookup and the failure diagnostics in `tools/Restore-CpuPage.ps1` now ask Task Manager only for list and tab items, so the process list is never copied out; the whole tree is read only as a fallback after 3 s, at most every 2 s. Each step logs the control type it matched (for example `performance type=ListItem`), and `navigation-uia-tree.json` records its `scope`. The Chinese CPU name is now built from character codes: the BOM-less script was read by Windows PowerShell 5.1 in the ANSI code page, so the literal never matched. This workstation now opens Task Manager on Performance (`DefaultStartPage: 1`, set by the owner on 29 November 2026), so the switch normally does not run at all.
- **Validation**: `tools\ci-local.ps1` runs 293 tests; one fails: `test_installed_dll_matches_a_pinned_build`, because Windows Update installed a new `TaskManagerDataLayer.dll` (SHA-256 `384ee66e…94e6`, OS build 26200.9974) on 11 November 2026 that is not yet pinned in the address-chain table. This change does not cause that failure. The Goal 1 run on that file (`fix-verification\goal1-20261111-140903`) still found both query defects (verdict FAIL).

## A7 live address-chain tracing fixes and N1 tally correction (1 November 2026)

To resolve debugger session crashes during live query tracing, capture conflict breakpoint identities, close ETW hand-back recording gaps, and safeguard incident analysis against cross-incident directory contamination:
- **First A7 live debugger trace results**: Under real natural system load, the initial A7 trace (`D:\TaskmgrFreezeCaptures\a7-trace-20261101-222205`) successfully captured natural exhausted ghost query Q262 (`0xC0000004` on third call) and tracked its buffer moving into cache generation before halting on duplicate breakpoint slot 41 (`KeyError: 41`). This confirms in the wild that exhausted ghost query buffers are indeed delivered upstream to the cache layer.
- **Session breakpoint caching and slot sharing**: Investigated the tracker halt at event 66 (`KeyError: 41`). Root cause: `ProcessDataUnit2` stride in build 9549 is `0x240` (vs `0x220` in 9278). When thread `10e24` hit MOVE breakpoint `bp12`, `refresh()` re-emitted `bp12` at the stopped RIP, causing cdb to re-trigger `bp12` upon resume. When slot 41 was armed at the same return address as slot 40, cdb redefined slot 40 without creating 41. When the return hit, the pending slot lookup raised `KeyError(41)`. Resolved by caching breakpoint conditions in `Session` to avoid re-emitting active breakpoints, detecting duplicate `operation_begin` at matching `(tid, sp, ret)` without corrupting pending slots, sharing return breakpoint slots across concurrent calls to identical return addresses, safely continuing on unmapped `DONE` events, and logging individual event errors without terminating the debug session.
- **Element stride alignment**: Updated `BUILDS` in `src/AddressChain.py` with `'stride': 0x240` for build 9549 (preserving `0x220` for 9278), and updated `tools/audit-address-chain.py` to support dynamic stride offsets.
- **Conflict breakpoint identity recording**: Updated `CreateAggregatorsForNewEntities` breakpoint handling to extract `current_identity`, `existing_identity`, `query`, `manager`, `vector_end`, and `raw_buffer`, establishing direct provenance linking conflicting entities to upstream query buffers.
- **ETW hand-back gap closure and debug string parsing**: `tools/capture-address-chain.py` now waits for the restarted watcher to arm light ETW with confirmed `armed_qpc` before stopping its own ETW trace, ensuring continuous coverage across the transition. In addition, `extract_cdb_debug_strings()` extracts WIL `OutputDebugString` entries from `cdb.log` directly into `capture.json`.
- **Incident analysis directory isolation**: Fixed a severe defect in `src/IncidentAnalysis.py` where `extract_native_signature()` scanned sibling directories (such as `wil-probe-20261025`), falsely attaching 26 October native events to the 1 November incident (`restart-20261101-222829-047746`) with negative QPC (`-3395986853910`) and 539,029.7s lead. The signature extractor now strictly restricts file scans to the incident's own directory, requires positive QPC (`qpc_val > 0`), validates temporal windows, and marks incidents as `indeterminate` (`reason: "挂调试器追踪期间未记录到原生错误"`, `recorded: false`, `qpc: null`) when no native events occurred during tracing.
- **Authoritative N1 tally correction**: Backed up `D:\TaskmgrFreezeCaptures\n1-summary.json` to `n1-summary.before-a7-fix-20261101-225125.json` (SHA-256 `d117f3bbb1832a8e492cc80ad28e0e78b0fc447585283395a2faa7718b1f7916`). Corrected `restart-20261101-222829-047746` in place to `indeterminate`, and re-analyzed it into `restart-20261101-222829-047746-reanalysis` (original directory preserved untouched). Authoritative N1 tally across 33 recorded incidents now stands at 28 conforming, 5 indeterminate, 0 non-conforming (`qualifying_count: 28`, `conforming_count: 28`, `indeterminate_count: 5`, `non_conforming_count: 0`).

## Daily counter under-counting fix and backfill (1 November 2026, J20)

To resolve under-counting in `daily-monitoring.json` and align telemetry definitions across components:
- **Confirmed flatline increment**: In `AutomaticWatch.py`, `flatlines_confirmed` was previously initialized to 0 and never incremented. Non-verification confirmations in `trigger()` and `restart_now()` now increment `flatlines_confirmed` on the UTC date entry under `daily_lock`, ensuring newly confirmed flatlines are recorded immediately.
- **Native error deduplication and event tally**: Native aggregation errors (`0x8007139F`) from `TaskManagerDataLayer.dll` are now recorded directly via the real-time ETW callback path regardless of whether a freeze is triggered. Events for the same `taskmgr_pid` within 1.0 second are merged into a single incident (`native_0x8007139f_count`), while raw events are accumulated in `native_0x8007139f_events`. Incrementing inside `accept()` for outside-flatline branches was removed to prevent double-counting.
- **Goal 2 occurrence accounting**: `Goal2Tracker` now applies the same 1-second per-PID deduplication rule to `aggregation_errors_0x8007139F_count`, while recording total raw events in `aggregation_errors_0x8007139F_events`. The zero-defect pass criteria remain strict (`aggregation_errors_0x8007139F_count == 0`).
- **Effective monitoring criteria alignment**: `_is_monitor_effective()` in `GoalAutomation.py` was unified with `AutomaticWatch.is_effective()`, explicitly treating `minimized` state as non-effective (preventing false high-load window accumulation during window minimization).
- **Authoritative historical backfill**: `tools/backfill-daily-counters.py` backed up `daily-monitoring.json` to `daily-monitoring.before-counter-fix-20261101-222900.json` and recalculated daily counters from authoritative `restart-*` evidence folders: 2026-10-30 (1 flatline, 1 native error), 2026-10-31 (4 flatlines, 4 native errors), and 2026-11-01 (17 flatlines, 17 native errors), leaving time accounting fields untouched and updating explanatory notes.

## Minimized window auto-restoration, Goal 2 gating, and delayed-onset thread window fix (1 November 2026)

To resolve monitoring blindness during window minimization, prevent premature Goal 2 failure evaluation, and correct thread window calculation when visual onset is delayed:
- **Minimized Task Manager window detection and auto-restoration**: When Task Manager is minimized (`IsIconic` returns true, window rect at `(-32000, -32000)`), the watcher detects the iconic state, publishes `minimized` in `status.json` and observation records, and restores the window via Win32 `ShowWindowAsync(hwnd, SW_SHOWNOACTIVATE)` (4) when the user is idle (idle >= 10s). If the user is actively interacting with the system, restoration is deferred using the A8 exponential backoff schedule (`120, 300, 600, 1200, 1800` s, capped at 4/h). Minimization periods are accounted as blind monitoring intervals (`reason: 'window_minimized'`), and the tray tooltip and status display "Minimized; will restore automatically". `tools/Restore-CpuPage.ps1` was also updated with P/Invoke `IsIconic` and `ShowWindowAsync` to restore minimized windows during navigation attempts. Isolated unit tests in `tests/test_minimized_window.py` validate detection, idle restore, active user backoff, backoff expiration, blind interval lifecycle, and bilingual tray text without touching real windows.
- **Goal 2 gating and clean baseline reset**: Fixed a defect where `Goal2Tracker` recorded native errors and confirmed flatlines prior to Goal 1 passing, causing Goal 2 to falsely evaluate and record `status: goal2_failed`. All event accumulation and criteria evaluation methods in `GoalAutomation.py` are now strictly gated to `not_started` while Goal 1 remains `waiting_for_update`. Tracking starts from zero only after Goal 1 transitions to `passed`. The existing live `D:\TaskmgrFreezeCaptures\goal2.json` was backed up to `goal2.before-fix-20261101-175608.json` (preserving prior recorded state: `aggregation_errors_0x8007139F_count: 5`, `confirmed_flatlines_count: 1`, `process_datasource2_821_count: 562`) and reset to clean `not_started` state with zeroed counts. Unit tests in `tests/test_goal_automation.py` verify that Goal 2 remains `not_started` and rejects event recording while Goal 1 is pending.
- **Delayed visual onset ETW thread decoding window**: Investigated incident `restart-20261101-171355-621305` where offline analysis reported `process_starts: 564`, `thread_starts: 0`, and `control_thread_starts_median: 0.0` despite `events.json.gz` containing 209,190 raw `thread_start` and 41,166 raw `process_start` records. Root cause: Task Manager had been minimized for 3,191.2 seconds prior to detection, causing visual candidate onset to lag 301 seconds after native error `0x8007139F` (`target_qpc = 1802745871121` at 17:08:42 vs `first_candidate = 1805756795745` at 17:13:43). `IncidentAnalysis.py` previously evaluated `min_clock = min(clocks_to_keep) - 130 * freq` using only visual sample and candidate timestamps, placing the thread decoding window 171 seconds after the native error and dropping all pre-native thread starts. Fixed by incorporating native event timestamps (`observation['native_event']['timestamp_qpc']`) into `clocks_to_keep` (`min(clocks_to_keep) - 140 * freq`). Reanalyzed into new sibling directory `D:\TaskmgrFreezeCaptures\restart-20261101-171355-621305-reanalysis` (`process_starts: 564`, `thread_starts: 2869`, `control_thread_starts_median: 2798.0`, `control_thread_starts_max: 3417`, `control_process_starts_median: 551.5`, `control_process_starts_max: 678`), preserving the original directory untouched, and updated `D:\TaskmgrFreezeCaptures\n1-summary.json` in place via `IncidentAnalysis.update_n1_summary()`.

## Goal 1 verification and Goal 2 metric tracking automation (1 November 2026)

To ensure the roadmap's resolution criteria advance unattended upon Windows Update delivery (J16):
- **Automatic Goal 1 execution on DLL change**: The watcher checks `TaskManagerDataLayer.dll`'s SHA-256 hash at startup and hourly against `target-dll-baseline.json`. Upon detecting a hash change, `GoalAutomation.py` automatically:
  1. Archives the candidate DLL and matching PDB into `D:\TaskmgrFreezeCaptures\fix-verification\dll-<version>\` along with a standardized `MANIFEST.json`.
  2. Runs `tools/verify-query-fix.py` in an isolated child process against the new file.
  3. Executes the same controlled harness against the preserved `dll-9549` negative control.
  4. Explicitly records Criterion 5 (real-kernel churn run) as unexecuted / deferred to manual evaluation.
  5. Writes structured verification receipts to `D:\TaskmgrFreezeCaptures\fix-verification\goal1-<timestamp>\`.
  6. On failure, generates an English summary formatted for direct submission to Microsoft Feedback Hub.
  7. Updates `status.json` with a dedicated `goal1` block (`waiting_for_update`, `passed`, or `failed`).
- **Automatic Goal 2 metric tracking**: Once Goal 1 passes, `Goal2Tracker` begins real-time accumulation towards the 14-day resolution criteria:
  - Tracks calendar days (>= 14).
  - Tracks effective monitoring hours (>= 150.0h, continuously accumulated from J5 `daily-monitoring.json`).
  - Tracks high-load bursts in effective monitoring time (>= 20 windows with >= 50 process starts within 2 seconds, tracked live via `Microsoft-Windows-Kernel-Process` EID 1).
  - Verifies zero `0x8007139F` native aggregation errors from `TaskManagerDataLayer.dll` (any occurrence immediately sets `goal2_failed`).
  - Verifies zero confirmed flatlines (any occurrence immediately sets `goal2_failed`).
  - Records occurrences of `0x8007000E` at `ProcessDataSource2.cpp:821` (reported for monitoring only).
  - Persists state to `goal2.json` and exposes it in `status.json`.
  - Upon meeting all criteria, marks `goal2_passed` and alerts the owner via system tray that Goal 3 may be performed manually.
- **Strict Goal 3 boundary**: The automation never automatically unregisters scheduled tasks, never stops the watcher, and never cleans evidence.

## Direct ETW trace decoding, N1 de-duplication, and 7th conforming flatline (31 October 2026)

To resolve offline analysis decoding failures on large circular traces, prevent duplicate counting across re-analysis runs, and incorporate the 31 October 19:39 incident into the N1 tally:
- **Direct Win32 ETW reader and byte limit resolution**: In 128 MB circular ETW sessions, Task Manager frequently emits tens of thousands of verbose or fallback events (e.g. ~24,000 error events, mostly `applications.cpp:12414` noise). The inbox `tracerpt.exe` tool expanded a 134 MB `process.etl` to over 1.09 GB of localized XML text, exceeding the 1024 MB decoder output limit (`decoder output byte limit exceeded`) and failing offline incident analysis during the decode stage. `ProcessTrace.py` now implements a high-performance in-process ETW reader via Win32 `advapi32.OpenTraceW` and `ProcessTrace` with `PROCESS_TRACE_MODE_RAW_TIMESTAMP` (`0x00001000`). The reader streams binary event records directly, performs in-flight filtering to retain only `Microsoft-Windows-Kernel-Process` (EIDs 1, 2, 3, 4) and `Microsoft.Windows.Taskmgr` `FallbackError` (`0x8007139F` from `TaskManagerDataLayer.dll`), and emits a compact `events.json.gz` (7.4 MB gzipped vs >1 GB XML) in ~3.6 seconds (down from >17 seconds failure). Direct decode is bounded by `DIRECT_DECODE_EVENT_LIMIT = 2_000_000` events and `DIRECT_DECODE_JSON_LIMIT = 512 MiB`. Both `correlate-process-trace.py` and `IncidentAnalysis.py` now support `.json.gz` / `.json` alongside legacy `.xml.gz` / `.xml`.
- **N1 tally de-duplication and canonical naming**: When incidents are re-analysed or retried into new target directories (e.g. `--output <incident>-reanalysis` or `-retry`), `canonical_incident_name()` normalizes the incident name by inspecting `provenance.json` sources and stripping re-analysis suffixes. `update_n1_summary()` matches existing entries by canonical identity and updates them in place, preserving existing notes and preventing re-analyses from inflating flatline counts. Prior duplicate `restart-20261030-140608-487205-reanalysis` in `D:\TaskmgrFreezeCaptures\n1-summary.json` was corrected after backing up the original to `D:\TaskmgrFreezeCaptures\n1-summary.before-dedupe-20261031-224142.json` (SHA-256 `0334348c9a566ca555f5d169f18ab119d7fbe0418aeb7a6527d5dad85fc05697`).
- **31 October 19:39 incident backfill (7th conforming flatline)**: Incident `restart-20261031-193909-000213` was backfilled into `D:\TaskmgrFreezeCaptures\restart-20261031-193909-000213-reanalysis` using direct decode in 6.766s total (`decode: 3.641s`, `analyze: 3.125s`). Analysis confirmed:
  - Native signature: Conforming `0x8007139F` on target PID 26488 with a 14.332 s lead time before the first flat candidate (`call_chain_event_count: 5`, `trigger_kind: native_fast`).
  - Heartbeat continuity (N4): Heartbeat continued throughout the freeze (`classification: heartbeat_continued_during_freeze`, 3600 events, 1800 pairs).
  - Frozen line discrepancy (A3): Total chart froze at 41.3% height (`tail_height_px: 27.0`, `inner_height_px: 46.0`) against an actual system CPU median of 34.8% (max 48.0%), with a -6.5% median and +6.7% max discrepancy during confirmation.
- **TraceLogging wilResult schema restoration (1 November 2026, commit c78b2db)**: The initial J15 direct decoder extracted only module names and hardcoded empty string/zero fallback values for `file`, `line`, and `failure_type`. `ProcessTrace.py` was enhanced to use Win32 TDH (`TdhGetEventInformation`) to dynamically decode the self-describing TraceLogging struct layout, with a robust direct binary unpacking fallback for `wilResult`. Regression testing validated all 25 events across 5 conforming freezes field-by-field against tracerpt XML output, restoring complete 5-node call chains (`aggregationdatamonitor.cpp:640 -> :159 -> Core.cpp:407`) across all affected incidents into new `-reanalysis2` folders without inflating N1 tally counts.
- **N1 tally status**: Live tally in `n1-summary.json` and `status.json` now stands at 7 of 7 qualifying flatlines conforming (100% conforming; 0 outside flatlines across 57+ hours of recording) across 11 unique incidents (7 conforming, 4 indeterminate).

## Controlled query defect verification (31 October 2026)

To implement Goal 1 and J14 of the [roadmap](roadmap.md), `tools/verify-query-fix.py` provides an isolated controlled-execution harness that verifies Microsoft's `TaskManagerDataLayer.dll` query machine code (`QueryProcessInformation`) against the two confirmed query defects:
- **Public symbol resolution**: Resolves `ProcessDataGenerator::QueryProcessInformation` and `std::vector<unsigned char>::_Tidy` directly via Microsoft public symbol servers using `cdb.exe`. If symbols cannot be resolved, execution halts explicitly without falling back to pinned RVAs.
- **Dynamic PE import patching**: Automatically parses the target PE import directory to locate the IAT slot for `ntdll.dll!NtQuerySystemInformation`. The slot is temporarily redirected within an isolated child process to synthetic mock handlers and restored immediately upon test completion.
- **Goal 1 criteria evaluation**: Executes the four controlled query test cases:
  1. *Exhaustion*: Three consecutive `0xC0000004` (STATUS_INFO_LENGTH_MISMATCH) returns. On a fixed binary, must return an error HRESULT and publish no buffer.
  2. *Third-call success*: Two length mismatches followed by success on the third call. On a fixed binary, must return `S_OK` with a valid buffer, never `E_OUTOFMEMORY` (`0x8007000E`).
  3. *Baseline & error propagation*: Second-call success returns `S_OK`; access denied (`0xC0000022`) on call 2 propagates as `0x80070005`.
  4. *Negative control on 9549*: Executed against the live 9549 binary (`10.0.26100.9549`, SHA-256 `0cc75ace…3867`), confirming both defects reproduce as expected (criteria 1 and 2 fail, criterion 3 passes; 100% match with 2026-10-21 reference; receipt saved at `D:\TaskmgrFreezeCaptures\fix-verification\negative-control-9549-20261031-220249\`).
- **No live interference**: The harness runs in an isolated child process without attaching debuggers or touching running Task Manager instances. Supported by unit tests in `tests/test_verify_query_fix.py`.

Usage:

```powershell
# Run controlled execution against target DLL (default: C:\Windows\System32\TaskManagerDataLayer.dll)
.\.venv\Scripts\python.exe tools\verify-query-fix.py

# Specify custom DLL, symbol path, or output directory
.\.venv\Scripts\python.exe tools\verify-query-fix.py --dll <path-to-dll> --output <output-dir>

# Optional live kernel execution under process churn (5 seconds)
.\.venv\Scripts\python.exe tools\verify-query-fix.py --real-kernel --churn-seconds 5

# Check the experimental one-byte exit-check fix in the isolated child (J22)
.\.venv\Scripts\python.exe tools\verify-query-fix.py --apply-exit-patch --dll <path-to-dll> --output <output-dir>
```

`tools/patch-query-memory.py` (elevated) applies the same byte to a running Task Manager's memory only, with `status`, `apply`, `revert` and `follow`. See the [J22 experiment plan](memory-patch-experiment-20261205.md).

## Test isolation, monotonic heartbeat tracking, and daily wall-clock accounting (31 October 2026)

To harden test reliability and resolve false telemetry anomalies during extended monitoring:
- **Test environment isolation and execution guards**: In unit test mode (`TASKMGR_WATCH_TEST=1` or `unittest` module loaded), write operations targeting live evidence directories (`D:\TaskmgrFreezeCaptures` and repository `.local/`) are intercepted by `assert_not_protected_test_path()` and fail immediately with `TEST ISOLATION VIOLATION`. All system probes (`get_taskmgr_pids`, `is_pid_alive`, `is_desktop_ready`, `is_user_interacting_system`, `is_user_interacting_with_window`) default to safe, isolated mocks. Real system actions (`launch_taskmgr`, `restore_cpu_page`, `restart_taskmgr`, `NativeCapture.capture`) throw hard isolation violations if invoked in test mode, guaranteeing unit tests never depend on, interact with, or mutate live Task Manager instances.
- **Monotonic heartbeat tracking and false gap elimination**: Previously, `check_heartbeat_coverage()` determined heartbeat arrival by checking whether `heartbeat_count` (`len(deque(maxlen=3600))`) had increased. Once the rolling buffer filled to capacity (3600 items), buffer length stopped increasing, causing the watcher to erroneously declare an open heartbeat coverage gap that could never close. `RealtimeConsumer` now tracks total received heartbeats via a monotonic counter (`total_heartbeat_count`). Coverage checks evaluate the monotonic count alongside advancing heartbeat timestamps (`last_heartbeat_mono` / `last_heartbeat_utc`), ensuring active heartbeats promptly close open gaps and buffer saturation never triggers false coverage warnings.
- **Daily monitoring wall-clock accounting (J5)**: `update_daily_monitoring()` now accounts for the complete wall-clock progression (`wall_seconds`). Sample intervals exceeding 5.0 seconds (e.g. during heavy system load, navigation, or recovery) are counted in `intervals_over_5s_count` and categorized as `unaccounted`. Intervals under 5.0 seconds are partitioned into `effective`, `blind`, `native_gap`, or `unaccounted`, maintaining strict category sum equality (`wall_seconds == effective + blind + native_gap + unaccounted`). Prior telemetry entries for 2026-10-30 and 2026-10-31 are preserved and annotated with explanatory notes regarding previous under-counting and buffer saturation artifacts.

## Native ranking anchor, discrepancy reporting, heartbeat repair, and daily monitoring (30 October 2026)

Following N1's qualification pass (owner decision: 6 of 6 conforming, 0 outside flatlines across 57+ hours) and subsequent roadmap deliverables (N2, A3, N4, J5):
- **Native-anchored offline ranking (N2)**: Offline analysis now anchors the primary event ranking directly on the native aggregation error `0x8007139F` (`target_qpc`). A dedicated phase `pre_native` covers `[native_qpc - 2*freq, native_qpc]`, establishing the companion process ranking immediately preceding the internal data layer fault. A1 (pixel onset estimation) and A2 (batch cross-incident pixel ranking) are retired as no longer needed.
- **Frozen-line discrepancy reporting (A3)**: Each observation and incident report now quantifies the discrepancy between the frozen total line height percentage (`(1.0 - tail_height / inner_height) * 100.0`) and the independent system CPU counter `system_cpu_percent`. Discrepancies (median and maximum during confirmation) are recorded in `observation.json`, `incident-analysis.json`, and rendered in bilingual reports to document divergence between Task Manager's frozen summary and actual machine utilization (e.g. 67.4% vs 100.0%, +32.6% on 24 October 16:06).
- **Heartbeat repair, watchdog, and first freeze result (N4)**: The event-name filter payload was fixed to match the exact 53-byte descriptor size (correcting Win32 error 87 that previously caused provider downgrade). A 10-second silence watchdog automatically detects heartbeat gaps when the target Task Manager is alive, re-enables Level 5 Verbose filtering, and distinguishes `heartbeat_stopped_during_freeze` (data model stopped cycling at onset) from `heartbeat_uncovered` (heartbeat missing or gap before onset) in reports. In addition, the consumer thread lifecycle, memory retention of the Win32 logfile structure, and lock-free provider re-enabling were resolved (eliminating an outage between 02:00 and 13:22 UTC), with automatic session recreation on thread termination. In `restart-20261030-140608-487205`, the first real N4 heartbeat result confirmed that Task Manager PID 62476 continued emitting `UpdateStarted/UpdateFinalized` pairs at ~1.0 s intervals throughout the freeze until recovery (`continued_during_freeze: True`, 53 events), proving the data model updates keep cycling and the freeze is confined to the aggregation/summary layer.
- **Daily monitoring tracking (J5)**: `status.json` and `daily-monitoring.json` track daily effective monitoring hours (requiring Task Manager running on the CPU page, valid detector state, and unbroken native ETW coverage), blind duration, native gap duration, and heartbeat gap duration, retaining 30 days of history.

## Idle floor flatline corroboration and N1 evaluation (30 October 2026)

To eliminate false-positive freeze restarts caused by idle low load on empty or baseline charts (A11):
- **False-positive root cause**: On the 50-pixel high CPU chart with 46 pixels of usable height, low load under ~4.3% occupies only 1–2 vertical pixels. Due to anti-aliasing, baseline grid lines, and integer coordinate rounding, such low load often renders as an empty chart or a flat line resting on the floor (`tail_height >= inner_height - 2.0`). Because previous detection allowed any `2 <= system_cpu_percent <= 100`, prolonged idle sitting erroneously triggered false-positive recoveries (observed on 27 October at 18:15 and 29 October at 17:11).
- **Independent corroboration derivation**: 100% CPU occupies the full inner usable height (`inner_height = 46.0` px on standard charts), where 1 pixel represents `100.0 / 46.0 = 2.17%`. At least 3 vertical pixels (`3.0 * (100.0 / inner_height)` = 6.52%) are required for guaranteed visible rendering above baseline borders and anti-aliasing. Floor-level flatlines (`empty_aggregate` or `tail_height >= inner_height - 2.0`) now require independent corroboration before advancing to candidate confirmation:
  1. The native ETW error signal `0x8007139F` from `TaskManagerDataLayer.dll` on the target Taskmgr PID, or
  2. Sustained system CPU utilization `>= 3.0 * (100.0 / inner_height)` (~6.52%).
- **Suppression of uncorroborated idle flatlines**: Samples lacking both corroborating signals are classified as `idle_floor_uncorroborated` (`state: 'idle_floor_uncorroborated'`, `seconds: 0`, `alert: False`). Candidate progression and recovery are completely suppressed, allowing normal idle sitting without disruption.
- **N1 signature progress**: 6 of 6 qualifying flatlines are conforming (100% conforming; 0 outside flatlines across 57+ hours of recording). The 2 suspected false positives (27 Oct 18:15 and 29 Oct 17:11) are annotated as `indeterminate` idle false positives. Outside flatlines are automatically tracked in `n1-summary.json` if a pending native error exceeds 25 seconds without a corroborated flat chart.
- **Real-time ETW event timestamp correction**: Compensates for ETW buffer delivery latency (~1.3–1.5 seconds) by computing `delay_sec = max(0.0, (qpc() - EventHeader.TimeStamp) / freq)` and anchoring `timestamp_utc` and `timestamp_qpc` to the exact hardware QPC generation tick.

## Automatic startup and off-page CPU navigation (27 October 2026)

To resolve blind monitoring after system boot and prevent prolonged `waiting` intervals when Task Manager is absent or navigates away from the CPU page:
- **Boot auto-launch on desktop ready**: When the watcher starts (such as via logon scheduled task) and detects no running Task Manager, it monitors desktop readiness (verifying `explorer.exe` is running and the interactive desktop is unlocked via `OpenInputDesktop` and `SwitchDesktop`). Once ready, it launches Task Manager using Win32 `SW_SHOWNOACTIVATE` (`wShowWindow = 4`) so it does not steal active window focus, and invokes `Restore-CpuPage.ps1` to route the interface to **Performance > CPU > Logical processors**.
- **Automatic navigation for off-page instances**: Any Task Manager instance remaining in `waiting` state for longer than 2 minutes (whether manually started by the user or switched to another tab) is automatically scheduled for navigation back to the CPU logical processor grid. The retry schedule reuses the A8 exponential backoff (`120s, 300s, 600s, 1200s, 1800s`) capped at 4 attempts per rolling 60 minutes.
- **User non-interference and activity guards**: If the user has interacted with the system in the last 10 seconds (`GetLastInputInfo` idle time < 10000 ms) while Task Manager is in the foreground, navigation is deferred by 60 seconds to prevent disrupting user workflows.
- **10-minute cooldown on user closure**: If the user explicitly closes Task Manager during monitoring, the watcher respects user intent and initiates a 10-minute cooldown timer before automatically reopening Task Manager, requiring system-wide mouse and keyboard idle state before launching.
- **Status metrics and bilingual tray updates**: `status.json` exposes `auto_open` metrics (`count`, `last_result`, `last_time`, `next_open_time`, `reason`, `text_zh`, `text_en`) and `auto_navigation` metrics (`count`, `last_result`, `last_time`, `next_retry`). While waiting for automatic reopening, the status window and system tray tooltip display the localized scheduled reopening time (e.g. "Task Manager not running; will open automatically at HH:MM:SS").

## Native coverage watchdog and session capacity (26 October 2026)

To guard against ETW event dropouts and ensure continuous monitoring of Task Manager's internal events, a real-time native coverage watchdog monitors event delivery from `Microsoft.Windows.Taskmgr` (`{2e635d8e-1107-4555-9319-32eeb895aaae}`):
- **15-second provider silence detection**: While the target Task Manager PID remains running, if no provider events of any kind are received for 15 seconds, the watcher flags a native coverage gap.
- **Idempotent provider re-enabling**: Upon detecting silence, the watcher invokes `EnableTraceEx2` for both `TaskmgrRealtime-Live` and the active file session `TaskmgrCorrelation-*` (querying its live session handle via `ControlTraceW`). This re-enables the provider in place without stopping, recreating, or losing historical circular buffers. Continued silence triggers retries on an exponential backoff schedule (`5s, 10s, 20s, 30s, 60s`).
- **Target PID exit guard**: When the target Task Manager process exits or changes PID, silence is expected and is not counted as a provider gap; any open gap is cleanly closed without false alarms.
- **Status reporting and tray alerts**: `status.json` exposes `native_coverage` (`ok` or `gap`), `native_coverage_gap_started`, `native_coverage_gap_seconds`, and `native_coverage_cumulative_gap_seconds`. If a gap persists for over 60 seconds, the status window appends ` · Native recording interrupted` and the system tray tooltip alerts `Native recording interrupted (<seconds> s)`.
- **Offline N2 verdict integration**: Any ongoing or completed provider gap is saved in `Observations` and `observation.json`. Offline analysis inspects whether the first flat candidate falls within a gap or within 10 seconds after a gap ended; if so, the freeze onset is flagged as indeterminate and the N2 signature verdict evaluates to `indeterminate` (`reason: 'provider_gap'`).
- **Session capacity experiment**: A controlled in-vivo experiment tested whether an ETW session count ceiling caused event delivery dropouts. Incrementing sessions from 6 to 12 showed that `EnableTraceEx2` succeeded at every step, `EnumerateTraceGuidsEx` showed the target PID's `enable_count` scaling linearly to 12, and both realtime and probe sessions received continuous events without loss. The hypothesis that exceeding 8 sessions shuts down provider event delivery was refuted; all temporary sessions were cleanly stopped and baseline buffer increments fully recovered.

## Data layer heartbeat recording (26 October 2026)

To test whether Task Manager's data model keeps cycling during a visual freeze, the real-time ETW consumer enables `Microsoft.Windows.Taskmgr` up to Level 5 (Verbose) using `EnableTraceEx2` with an event-name filter (`EVENT_FILTER_TYPE_EVENT_NAME = 0x80000400`). This targets exclusively `CurrentUpdateCycle` and `FallbackError`, completely suppressing high-volume `NetworkUtilizationRefresh` events (which fire hundreds of times per second) without kernel or buffer overhead.
- **Heartbeat capture**: The consumer parses `CurrentUpdateCycle` payload fields (`layer`, `operation`, `tab`, `correlation_id`) into a rolling in-memory buffer (retaining up to 3600 updates, or roughly 1 hour of runtime at ~1 update pair per second).
- **Incident evidence**: On incident preservation, the buffer is saved to `heartbeat.json` inside the incident directory.
- **Offline continuity evaluation**: `IncidentAnalysis` inspects `heartbeat.json` across the freeze window:
  - Verifies whether `UpdateStarted` and `UpdateFinalized` cycles continued after the flatline onset (`continued_during_freeze: true|false`).
  - Reports cycle count, data model layer breakdown, and cycle interval statistics (median, minimum, maximum; normally ~1.0 s).
  - Determines the lead time of the last recorded heartbeat cycle before the visual flat candidate and relative timing to the native `0x8007139F` error.
  - Generates a dedicated evaluation section in `incident-analysis.json` and bilingual markdown reports (`incident-analysis.md`).
- **Consumer resilience and lifecycle fix (30 October 2026)**: Resolved a consumer outage spanning 02:00 to 13:22 UTC caused by Python garbage collection reclaiming the `EVENT_TRACE_LOGFILEW` structure and lock contention during PID updates; anchored the logfile structure on instance state, decoupled Win32 `EnableTraceEx2` from internal locking, and added auto-recovery on thread termination.

## Native freeze error fast recovery (26 October 2026)

The watcher now consumes `Microsoft.Windows.Taskmgr` (`{2e635d8e-1107-4555-9319-32eeb895aaae}`) in real time via a dedicated Win32 ETW consumer (`RealtimeConsumer`). When `TaskManagerDataLayer.dll` reports `0x8007139F` on the currently monitored Task Manager process:
- **Fast recovery path (`native_fast`)**: The watcher checks whether the total CPU chart stays flat (`tail_spread == 0.0`) for at least 10 seconds following the native error. If corroborated, it immediately triggers incident preservation and recovery without waiting for the full 30-second visual threshold.
- **Uncorroborated guard**: If the chart continues fluctuating or does not stay flat for 10 seconds within 25 seconds of the native error, the signal is recorded as "Native error not corroborated visually" (`chart_not_flat_for_10s`) and no recovery is triggered.
- **Visual fallback and cross-check**: The 30-second visual flatline detector remains active as a safety net. Each incident records its trigger path (`native_fast`, `visual`, or `both`), native error timestamp, and visual corroboration duration in `event.json`, `observation.json`, and offline reports. Cooldown and deduplication rules ensure that repeat events on the same target trigger recovery only once.

## Native freeze signature recording (26 October 2026)

Lightweight incident recording now includes Task Manager's own TraceLogging provider `Microsoft.Windows.Taskmgr` (`{2e635d8e-1107-4555-9319-32eeb895aaae}`) at Level 2 (Error) alongside kernel process and thread start/exit events. Both providers are captured in a single unified circular ETW session using `logman -pf providers.guid` with the buffer size increased to 128 MB (providing over 2 hours of history, well above the 20-minute minimum requirement).

Offline incident analysis extracts the native signature and call chain:
- **Native error extraction**: Searches for the first `FallbackError` event with `module=TaskManagerDataLayer.dll` and `hresult=0x8007139F` within `[coverage_begin, confirmed]`. It records the exact QPC and UTC timestamps, thread ID, lead time relative to the first visually flagged flat candidate, and the full WIL call chain (source file, line number, failure type, and message) within 50 ms on the same thread.
- **Process and thread activity**: Calculates process and thread start counts in the 2-second window `[-2, 0)` seconds prior to the native error, started processes' parent-child chains, and top thread-creating processes. It compares these against baseline statistics (median and maximum) computed across fifty 2-second control windows in `[-120, -20)` seconds prior to the error.
- **Missing reason accounting**: If no native error is detected, the report states "No native freeze signature recorded" with explicit categorization: `uncovered` (recording began after the incident), `blind` (incident occurred during an inactive/blind monitoring interval), or `not_present` (events fully covered but no `0x8007139F` found).
- **Automated N1 tally**: Incidents automatically evaluate the N1 qualification criteria (`conforming`, `non_conforming`, or `indeterminate`) and accumulate the running count in `n1-summary.json` and `status.json`.

## Post-recovery navigation retry and blind monitoring (26 October 2026)

When Task Manager is restarted following an incident, a failed initial navigation attempt (e.g. `cpu-not-found` while the WinUI 3 XAML island initialises) previously left the watcher in an indefinite `waiting` state once the initial 3 retries were exhausted. Because the CPU page was missing, monitoring was effectively blind (as observed in incident `restart-20261025-170806-531483`, where the watcher remained in `waiting` for 22.5 hours until manual page re-selection revealed a flatline already at 71/71 pixels). This operational gap is resolved:

- **Navigation-only retries with exponential backoff**: After `retry_exhausted` is flagged on `restarted_waiting_for_cpu_page`, the watcher schedules background navigation retries without restarting Task Manager again. The retry schedule follows an exponential backoff (`120s, 300s, 600s, 1200s, 1800s`, continuing at 1800s) capped at a maximum of 4 retries per rolling 60-minute window. Retries are guarded: if the target Task Manager process has exited or its PID changed, retries stop immediately.
- **User non-interference guard**: The watcher inspects whether the target Task Manager is the active foreground window and checks whether the user has interacted with the system in the last 10 seconds (`GetLastInputInfo` idle time < 10000 ms). If the user is actively working with Task Manager, the navigation retry is deferred by 60 seconds rather than stealing focus or overriding user page choices.
- **Visible blind monitoring in tray and status**: `status.json` now exposes `waiting_since`, `blind_seconds`, `blind_after_recovery`, and `next_navigation_retry`. When the watcher remains in `waiting` for 300 seconds (5 minutes) or longer, the status window text displays "Monitoring inactive" and the tray icon tooltip alerts "Monitoring inactive (waiting for CPU page)".
- **Evidence audit and indeterminate onset in offline analysis**: Completed and ongoing blind periods are recorded in `Observations` and saved in `observation.json` as `blind_intervals` (stating start, end, duration, and reason `post_recovery_navigation_exhausted`). When an incident occurs after a blind interval, `incident-analysis.py` flags the onset as indeterminate (`freeze_onset_indeterminate: true`), suppresses using the blind interval as a normal control, and prepends an explicit bilingual warning in the incident analysis report.
- **Bounded failure diagnostics and navigation enhancement**: On navigation failure (exit code 2 or 3), `Restore-CpuPage.ps1` and `TaskmgrRecovery.py` save diagnostics to the incident folder: a bounded UI Automation tree (`navigation-uia-tree.json`, capped at 150 elements) and a Taskmgr-only window screenshot (`navigation-window.png`, capturing only the Task Manager HWND, strictly avoiding desktop or other windows). Furthermore, `Restore-CpuPage.ps1` now falls back to Win32 `FindWindowEx` when `.MainWindowHandle` is unavailable, adds localized CPU aliases (`中央处理器`, `Cpu`), and re-triggers the Performance navigation tab after 2.5 seconds if the CPU element is not immediately ready, mitigating race conditions during XAML island page routing.
- **Overview diagram rationale**: The high-level workflow architecture remains `Observe` -> `Preserve incident` -> `Recover and analyse`. The "Restart + CPU" node topology and evidence structure are preserved; navigation backoff retries and bounded diagnostics are internal reliability enhancements of that node, so the diagram in `docs/diagrams/` is kept unchanged.

## Offline analysis retry (25 October 2026)

A failed automatic analysis is now retried instead of left for manual work. A timeout, a snapshot still pending after 30 seconds, or an exit code other than 0 or 2 schedules up to two more attempts: the second after 60 seconds with a 300-second limit, the third after another 300 seconds with a 300-second limit (the first attempt keeps 120 seconds). Exit code 2 means the retained data cannot support a ranking and is final. Each retry reanalyses a verified copy in a new sibling directory `analysis-retry<n>-<incident>`, logs to `analysis-attempt<n>.log` in the incident folder and never replaces the original evidence or an earlier attempt. `analysis-status.json` shows `retry_pending` while waiting and finally lists every attempt; its `report` points to the successful directory. New incidents are queued (at most eight) and run before delayed retries, instead of being deferred while the decoder is busy. Retry copies count towards the ETW storage budget. Pending retries are not resumed after the watcher exits; a running attempt finishes within its limit. Trigger: on 24 October an analysis timed out after 120 seconds while all 32 logical processors were saturated; a manual rerun completed in 34 seconds once load fell. Detection and recovery are unchanged; the overview diagram is unchanged because the analysis step it shows is the same.

## Operational reliability and DLL baseline (25 October 2026)

Operational gaps in offline processing and startup/shutdown lifecycle are resolved:
- **Process tree termination via Job Object**: Each offline analysis attempt executes inside a dedicated Windows Job Object configured with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`. When an analysis times out or the watcher shuts down, the entire process tree—specifically child decoders such as `tracerpt.exe`—is terminated immediately, preventing runaway background decoders from writing to incident directories. Only watcher-spawned subprocesses are assigned to this job; Task Manager, debuggers, and external applications are never affected.
- **Queue capacity and cancellation audit**: Submitted incidents write `analysis-status.json` with status `queued` immediately upon enqueueing. Re-queued retries strictly respect the `MAX_QUEUED` (8) capacity bound; if the queue is full, the attempt is recorded as `deferred` along with explicit manual re-run instructions (`tools/process-incident.py <incident> --output <retry-folder>`). On graceful shutdown (`close()`), all unstarted and waiting items are transitioned to `cancelled` with manual re-run commands.
- **Stage classification and retry bounding**: Failures are classified by stage (`snapshot`, `decode`, `compress`, `analyze`, `timeout`), with reasons, stage durations and attempt history recorded. Retries are restricted to transient conditions (load timeouts, snapshot preparation delays, and decoder time bounds). Deterministic failures—including unusable rankings (exit code 2), decoder XML byte limit exhaustion, corrupt ETLs, or parse crashes—are never retried. For attempts 2 and 3, decoder timeouts are relaxed to 210 seconds within the 300-second attempt budget, while strictly enforcing the upper bound.
- **Shutdown synchronization and heartbeat confirmation**: The single-instance mutex is retained until background analysis threads and Job Objects have terminated completely, eliminating double-decoding race conditions upon restart. `Stop.ps1` requests a graceful stop and waits up to 25 seconds for the process to exit (verifying that `dump_running` is false before signaling; never killing forcibly). `Start.cmd` / `Start.ps1` detects existing instances via the mutex without silent exits, and confirms the new instance heartbeat in `status.json`.
- **Target DLL baseline tracking**: On watcher start, the SHA-256 digest, PE file version, and file modification time of `C:\Windows\System32\TaskManagerDataLayer.dll` are inspected and saved under `target_dll` in `status.json`. If the SHA-256 changes relative to the baseline, `dll_changed: true` is flagged in status for subsequent review without automated disassembly.

## Activity before and after first flat observation (20 October 2026)

New offline reports rank two phases independently: **before-first** is the short transition window `(last_normal, first_candidate)`; **after-first** is companion activity during `[first_candidate, confirmed]`. Events exactly at the first-flat boundary belong only to after-first. The boundary is a visual observation affected by sampling and display latency, not the native fault time. A later process must not become a before-first candidate just because it dominates the confirmation window.

Each phase includes its duration, event and unresolved counts, an independent Top 3, and a contiguous normal control ending at `last_normal`. Controls aim for that phase's duration; shorter controls retain their actual exposure and rates. Without a connected last-normal sample, before-first and the controls are unavailable; after-first uses `(first_candidate, confirmed]`. Missing required coverage or event loss still suppresses named ranks. No missing identities or controls are filled with invented zeroes.

JSON schema 2 adds `phases.before_first` and `phases.after_first`; the top-level `top` now contains **before-first only**, labelled by `top_scope`. Top-level `event_counts` still cover the whole observation window, as stated by `event_counts_scope`. Existing reports remain historical; use the existing offline analysis command with a new `--output` directory to reanalyse retained XML without replacing the originals. Future automatic offline subprocesses load this update without restarting the watcher. This changes analysis only; detection, recovery and the configured recording budget are unchanged.

## Evidence review and recording budget (20 October 2026)

The [consolidated evidence review](investigation-status.md) separates the confirmed historical retry defect, the newer DLL's matching local control flow, and the still-missing same-incident buffer-to-freeze lineage. It corrects the fixed-4-KiB-reserve, inevitable-ghost, thread-death and process-crash claims. New-file static comparison does not authorise old debugger offsets or establish the cause of later visual recoveries. Earlier dated operation and validation entries below remain historical records.

The [21 October 2026 incident review](flatline-incident-20261021.md) records a visual flatline with successful recovery, real-kernel and controlled 9549 query results, and a re-read of the fifteen 9549 address signatures. That incident does not by itself establish the native cause.

Lightweight recording now reports `light_etw.storage` with retained bytes by file type, budget, free disk bytes, check time and `blocked_by` reasons. The existing status label distinguishes budget exhaustion from low disk space. The default budget remains 2 GiB; an explicit whole-number `--etw-budget-gib` from 2 to 64 is saved as `etw_budget_gib` in local preferences. After checking `dump_running: false`, stop gracefully and wait for `state: stopped` before using the following example. Subsequent launches retain the setting. No evidence is removed, and automatic recovery continues when recording is blocked.

```powershell
.\Start.cmd --light-etw --etw-budget-gib 4
```

Usage includes the existing `light-etw` and `restart-*` ETL/XML/compressed/partial files. It is a pre-arm snapshot, not a live disk meter or hard reservation; an active trace or decoder can exceed the soft budget. The 1 GiB minimum free-space guard and 64 MiB circular trace size are unchanged. Expanding the budget resumes future collection only; missing past events remain unavailable.

## Current operation and investigation closure (2026-10-13)

The confirmed retry-count defect in the investigated DLL build is ready for engineering escalation. The three evidence layers are binary control flow, execution of the original native function, and historical aggregation/frozen-state dumps. This closes the local defect investigation; the same-incident buffer-to-freeze address lineage remains unobserved. It is not a Microsoft confirmation or a Windows fix. Live address-chain collection is retired for this investigation; the diagnostic tools and older instructions below are retained for reproducibility, not as a request to resume collection.

This workstation now uses the saved **Restart only, no evidence** preference with `Start.cmd`: after 30 seconds of a flat total curve while logical graphs move, restart Task Manager and restore its CPU page. No ProcDump/cdb origin monitor is attached in this mode. Autostart is unchanged. The current policy supersedes the historical capture-mode and validation descriptions below; the program still supports evidence mode if deliberately selected.

### Lightweight incident recording update

The preceding paragraph describes the earlier restart-only baseline. Optional **light event recording** now adds a separate 64 MiB circular process/thread ETW session to that recovery mode. It uses the existing Microsoft `logman`/`tracerpt` workflow, without Taskmgr breakpoints, injection, command-line collection or stress load. The byte limit does **not** guarantee a fixed history duration. No unique triggering application has been proved.

After checking that `D:\TaskmgrFreezeCaptures\status.json` has `dump_running: false`, stop the watcher with `Stop.ps1` and wait for its `state: stopped`, then run `Start.cmd --light-etw`. Keep restart-only recovery selected; with this option its label becomes **Auto recover, no dumps**. The option is saved in `.local/preferences.ini`, so later `Start.cmd` launches retain it. To disable it, stop gracefully and restart with `Start.cmd --no-light-etw`. Logon autostart is unchanged. The existing status window shows recording errors; `status.json` includes `light_etw` and `incident_analysis` details. No new interface or background service is installed.

Light recording locks the watcher to automatic recovery without dumps; disable the option before selecting the historical capture mode. The tray's **Open latest candidate report** item opens the latest available local report and is disabled until one exists.

A fresh post-stop process snapshot identifies surviving parents after the circular file wraps; a missing snapshot leaves those identities unknown. Creation times must match exactly to merge identities, so differences in timestamp precision can reduce coverage. Candidate JSON also includes the largest direct-child birth count within any 10 ms interval inside the observation window; this is a burst metric, not the time or threshold of the Taskmgr failure.

On a visual trigger, `restart-…` gains `observation.json`, selected chart PNGs, `trace-capture.json` and `process-trace/` containing the stopped raw ETL, baseline process identities and session metadata. The in-memory chart history is bounded to 61 pairs. Markers cover the last normal sample, first flat candidate, confirmation and recovery; these are watcher observations, **not exact native failure times**. Before recovery the worker waits at most two seconds for ETW preservation; a late or failed save is recorded and recovery continues. The collector serialises stop/save/rearm and records the gap. Its own cleanup can take up to 25 seconds; unresolved previous ownership prevents starting a duplicate session.

After recovery, one bounded offline decoder produces `incident-analysis.json` and a bilingual `incident-analysis.md`, with at most three candidates ranked by direct child process starts, then own thread starts. Each row retains the process instance and parent chain; known monitor-related instances are tagged rather than removed by executable name. Reports include actual exposure, a contiguous visually normal control interval when available, unresolved identities, loss and coverage. Circular overwrite alone is allowed, but a missing required interval or lost events suppresses named rankings; overwritten identity history is not filled with a stale baseline. Parent chains are not call stacks. `analysis-status.json` records incomplete or deferred analysis, and the raw ETL remains available. Failed attempts are retried automatically; see the 25 October 2026 update.

For a retained incident, run the following locally; the first command decodes ETL and analyses it, the second only reanalyses existing XML into a new report folder:

```powershell
.\.venv\Scripts\python.exe tools\process-incident.py D:\TaskmgrFreezeCaptures\restart-<incident>
.\.venv\Scripts\python.exe tools\analyze-incident.py D:\TaskmgrFreezeCaptures\restart-<incident> --output .local\incident-review
```

Decoding retains the existing 90-second / 256 MiB XML bounds; the automatic job has a 120-second limit and defers a new report while another decoder is busy. New ETW sessions pause at a 2 GiB accumulated ETL/XML budget or less than 1 GiB free disk space; an already active circular trace or decoder can exceed that soft budget. Existing evidence is never automatically deleted. Failures preserve automatic recovery and are visible in the status files. CPU measurements must state which processes were measured; neither zero overhead nor a universal churn threshold is promised. Repeated incident/control comparisons and separately authorised application stop/start tests can strengthen a candidate; these events do not expose Taskmgr's NtQSI return values, buffer sizes, HRESULTs or a same-incident buffer-to-freeze chain.

### Long-session recovery update (14 October 2026)

Historical address-chain tests select only the pinned DLL hash, using the local Windows component store if the live DLL has changed. An unavailable fixture is reported as skipped, not as new-build validation; production hash/byte guards are unchanged. A changed DLL requires separate investigation before any old RVA or defect claim can be applied to it.

The earlier 256 MiB XML limit still applies to the historical debugger workflow. Lightweight incident decoding now uses a bounded **1 GiB temporary XML file**, checks at least 1.5 GiB free space before starting, and retains the complete decoded stream as lossless `events.xml.gz`. The 90-second decode/compression deadline and 120-second automatic-job deadline remain. The parser scans the complete stream, keeps all process lifetimes for identity resolution, and retains thread events in memory only for the observed/control interval. It records scanned/selected counts and refuses malformed, truncated or over-limit input. Raw ETL is unchanged; an existing failed attempt is preserved. Use `tools/process-incident.py <incident> --output <new-separate-directory>` to recover into a fresh directory with SHA-256-verified source copies and `provenance.json`. The report now shows normal child-start counts beside incident counts.

Visual continuity resets now retain their reason, recent history and the last disconnected normal observation. Reasons include a changed window/geometry, a missing CPU page, invalid chart data, capture timeout, sampling gap and recovery. A disconnected observation is background context only; it is never silently promoted to a continuous normal control. Older incidents lack this audit and cannot be repaired retrospectively.

At startup, an old running journal can be bypassed only when its creation predates the current Windows boot and a read-only query of its exact UUID session reports that it is absent. The old journal and ETL remain unchanged, and `ownership-resolution.json` records the verification. A same-boot, active, malformed or access-denied session remains unresolved; the watcher never stops it by guessing its owner. The cumulative soft storage budget includes compressed and partial outputs. These checks use the existing [Microsoft tracerpt](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/tracerpt) and [ControlTraceW query API](https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-controltracew).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/overview.en.dark.png">
  <img alt="Lightweight incident workflow: circular process/thread events run beside chart detection; save observations and ETL with a bounded wait, recover Taskmgr, then analyse temporal candidates offline. No debugger attachment or dumps in restart-only mode." src="diagrams/overview.en.light.png">
</picture>
<!-- Earlier restart-only diagram caption: Current restart-only workflow: read native CPU charts every 2 seconds, confirm a flat total curve with moving logical graphs for 30 seconds, verify Taskmgr, restart it and restore the CPU page; retain an event.json receipt, without debugger attachment or dumps. -->
<!-- Historical capture-mode caption retained with the earlier operation records: Workflow diagram: the watcher reads Task Manager's native CPU charts every 2 seconds; the freeze detector fires when the total curve stays flat for 30 seconds while the logical-processor curves keep moving, otherwise nothing is captured; after the target is confirmed as System32\Taskmgr.exe, ProcDump writes two full dumps to TaskmgrFreezeCaptures on D:; only when both dumps are valid is Task Manager restarted and returned to the CPU page, and a failed dump or the storage limit means no restart. -->

## Operation

- `Install.cmd`: one administrator approval installs the `TaskmgrFlatlineWatch` scheduled task, starts it immediately, and starts it automatically 15 seconds after this user logs in.
- `Start.cmd`: run manually with administrator approval, without installing a scheduled task.
- The tray menu provides status and exit. Closing the status window hides it; it does not stop monitoring.
- Logon autostart switch: the **Start at logon** item in the tray menu and the checkbox in the status window, or `Autostart.cmd on|off|status` (asks for administrator approval to change). It only enables or disables the registered task; the running watcher keeps running, and `Start.cmd` still works when autostart is off. Autostart was switched off on 2026-10-04.
- Restart-only mode: **Restart only, no evidence** in the tray menu or the status window (saved across restarts). After the same 30-second confirmation, Task Manager is restarted directly: no graph PNGs, no dumps, and no origin monitor; attached debuggers are detached gracefully when the mode is switched on. Each restart leaves only `restart-YYYYMMDD-HHMMSS-ffffff\event.json` on D: (time, PID, restart result). A failed restart is retried as before, and the same-window cooldown is 60 seconds instead of ten minutes.
- `Stop.ps1`: stop this running watcher gracefully. `Uninstall-Autostart.ps1`: remove only this installation's scheduled task and stop the watcher. Evidence is retained.
- For a fresh checkout, install Python 3.12 and run `Setup.cmd`. Dependencies are pinned in `requirements-flatline.txt`. Setup downloads Microsoft's signed ProcDump from the official Sysinternals site and checks its signature. ProcDump is not redistributed in Git.

## Automatic detection

Update 2026-10-23: CPU-page recognition now accepts logical-chart widths differing by one pixel without rounding them into fixed buckets. A 32-chart layout with 24 widths of 101 pixels and eight of 102 pixels previously stayed in `waiting`, preventing confirmation and recovery. The complete logical-processor count and 80% width-agreement guard remain; agreement now means one adjacent pair of integer widths. The 30-second freeze predicate is unchanged.

Validation on 23 October: 127 tests and `compileall` passed. The unchanged live window was recognised after the fix; the restarted watcher confirmed the flat aggregate in 30.4 seconds and automatically recovered Task Manager without forced termination. CPU-page navigation succeeded on its second attempt, normal sampling resumed with 32 charts, and lightweight recording continued. The receipt is `restart-20261023-180302-722186/event.json` in the existing evidence directory. This verifies recovery of the visual incident, not its underlying Windows cause.

Update 2026-10-19: the one-pixel tolerance described below is retired. A non-empty aggregate now requires zero vertical spread in its newest 20% and exactly the same pixel height throughout the 30-second confirmation. Any one-pixel wave or level change restarts confirmation, preventing the observed low-load false positive. Empty-chart corroboration is unchanged. Truly constant load can still satisfy a visual-only predicate; slight rendering noise may delay recovery.

Update 2026-10-16: a zero/empty aggregate chart previously returned `invalid` because it contained no blue curve, so confirmation never started. The additional empty-chart path requires a visibly painted frame on all four sides, a uniform neutral interior, moving logical graphs, and independent CPU-time activity of at least 2% throughout the 30-second confirmation. A borderless blank capture, unavailable CPU sample, low activity or a capture gap resets this path. Each existing capture-helper sample reads [GetSystemTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes); no additional process, debugger, stress load or performance-counter configuration is needed. The first sample establishes a baseline. Above 64 logical processors this corroboration is disabled because that API covers only the caller's processor group. Status and incident measurements include the detector kind and independent CPU percentage. This is a suspected display inconsistency, not proof that this incident shares the historical DLL defect or that a particular application caused it.

Update 2026-10-01: the ten-minute cooldown now applies only to repeated captures of the same PID and window. A replacement Task Manager that freezes again receives a new dump pair and recovery after the 30-second visual confirmation, without waiting for the previous process's cooldown. A blocked capture shows the cooldown and remaining seconds. Fourteen tests pass, including replacement-process recovery eligibility and cooldown persistence across watcher restarts.

Every two seconds a separate helper enumerates Task Manager's native `CvChartWindow` controls. It identifies the leftmost top CPU thumbnail and a complete logical-processor graph grid matching the machine's logical processor count. `PrintWindow` reads those controls directly; no manual region selection, OCR, screenshot of other applications, or upload is involved. Read operations time out after eight seconds by terminating only our own helper.

The newest 20% of the aggregate curve must remain horizontal at the same pixel height for 30 seconds, while logical graphs continue changing. The detector uses a one-pixel tolerance. It reports a **suspected** freeze: genuinely constant total load can also satisfy this visual test. A static entire page does not trigger a dump. Ten seconds of changing aggregate curves rearm detection. A ten-minute capture cooldown also applies.

Task Manager must be running on **Performance → CPU → Logical processors**, with its chart controls rendered. Covered windows can be captured directly; minimized windows, another page, or a closed Task Manager cause the watcher to wait. After two fault dumps pass validation, it closes only the captured Task Manager (with a targeted termination fallback if closing times out), relaunches it and uses bounded UI Automation in an STA PowerShell process to return to Performance / CPU. It verifies the logical graph grid before reporting recovery. Windows itself is never restarted. Ordinary installation verification does not restart Task Manager; an explicitly requested recovery verification exercises that path separately. Display layout changes are rediscovered automatically. The current color detector recognizes blue/cyan CPU plots; unsupported contrast themes can be reported as unrecognized.

## Evidence on D:

All evidence stays in `D:\TaskmgrFreezeCaptures\YYYYMMDD-HHMMSS-ffffff`:

- Two full Task Manager dumps, using `procdump64 -r -ma`, with five seconds between completion of the first and starting the second.
- Aggregate and logical graph PNGs from the in-memory history, at up to three time points.
- `event.json`: detector measurements, timestamps, PID, rectangles and actual dump success/failure.
- ProcDump output logs. `D:\TaskmgrFreezeCaptures\status.json` records current watcher state; its timestamp matters if the process has stopped.

The target executable is verified as Windows `System32\Taskmgr.exe` before each dump. The original window identity is also checked. Dump failures are recorded, not presented as successful captures. No Defender setting, driver, CPU setting or performance counter configuration is changed.

New dumps pause if D: has less than 10 GiB free or existing dumps exceed 50 GiB. One active capture can exceed that soft limit. Existing evidence is never automatically deleted. The history ring holds only 31 pairs of graph images; it does not record the desktop continuously. Exiting during an active dump allows the current capture thread to finish.

## Origin monitor and query trace

Each Task Manager instance gets one debugger. By default ProcDump waits for the first `0x8007139F` aggregation report and writes one full dump to `origin-YYYYMMDD-HHMMSS-PID`. It is detached with `procdump -cancel`, never terminated.

`Start.cmd --query-trace` replaces ProcDump with cdb (WinDbg) for each instance, in `origin-…-PID-trace`. Logging breakpoints in `QueryProcessInformation` record every NtQSI status and buffer length, flag queries whose three attempts all failed but still returned success, and walk the last record of each such buffer. At the first `0x8007139F` report it writes `Taskmgr-origin.dmp` and detaches. `query-trace.jsonl` lists third-call successes, exhausted retries and other errors, and `origin.json` holds the counts. The offsets are valid only for `TaskManagerDataLayer.dll` with SHA-256 `829263f5…5dce`. A different file hash, or different code in memory, means no breakpoint is set and ProcDump is used instead. The breakpoints widen the gap between NtQSI calls, so counts are not natural failure rates. Detach clears breakpoints, resumes for one second, then quits with `qd`. Detaching directly with breakpoints set killed a test process with `0x80000003`. The status window shows **Query trace** while this mode is on.

## Address provenance capture (opt-in)

Historical procedure, retired from the current investigation on 2026-10-13. Do not run another 20–60 minute session as part of this closeout.

`tools/capture-address-chain.py --pid <current PID> --minutes 20 --output D:/TaskmgrFreezeCaptures/address-chain-<unique name>` runs with `.venv/Scripts/python.exe` in an administrator terminal. The output folder must be new and contain no spaces. It verifies the Taskmgr image, process creation time, DLL hash and breakpoint instructions, stops the existing watcher through `Stop.ps1`, and restores its previous mode only after the debugger has exited and detached. It refuses to stop an active dump. No saved preference, autostart or system setting is changed. Creating `stop.request` inside that capture folder requests an early graceful detach.

An exhausted query receives an instance-specific query ID and a saved raw buffer. Only then are sparse address-conditioned breakpoints enabled: `ConvertFrom`, native copy/move/assignment entry and return, destructor/default construction, buffer disposal, cache swaps, vector publication and the exact Idle conflict branch at RVA `0x3E5CF`. The collector records completed source-to-destination operations and retires destroyed or overwritten addresses; equal PID/CreateTime fields alone never establish provenance. Unknown paths, malformed memory or exhausted bounds end that attempt as incomplete. Detailed tracing is limited to 120 seconds, 32 live tracked objects and 4,096 events; raw buffers to 8 MiB and the cdb log to 50 MiB. The overall capture defaults to 20 minutes (maximum 60).

At the precise conflict it saves a full dump and detaches using the existing two-stage handshake. The chart detector starts a fresh observation window after detach. A subsequent 30-second flat total graph with moving logical graphs saves PNGs and another dump. The original watcher is then restored, including after an incomplete attempt; an attached debugger prevents that restoration. This diagnostic temporarily suspends automatic recovery and changes timing. Captured counts are not natural failure rates.

Run `tools/audit-address-chain.py <capture folder>` with Python to rebuild the address lineage from operations and lifetimes, check raw-buffer hashes and the conflict dump, and write `audit.json` and `address-chain.tsv`. `address-events.jsonl`, `query-trace.jsonl`, `cdb.log`, generated scripts and the binary buffers are the retained raw evidence. A successful address audit does not itself prove the update task stopped: independently inspect the conflict and post-freeze dumps. The tool deliberately keeps overall acceptance incomplete until that separate investigation is documented. Historical report packages are not changed automatically.

### Process and thread correlation

Current offline analysis uses **Top Delta**: `tools/correlate-process-trace.py <capture folder> --lookback-ms 10 --output <new report folder>`. It writes `thread-top-delta.tsv` and `thread-top-delta.json`, with at most three process instances per abnormal query, ranked by **Thread Start Count** in the inclusive 0–10 ms window before the final NtQSI return marker is received. `--lookback-ms` accepts a positive value up to 10; rates are counts divided by that window. Each row retains PID, creation time, image path (or available name), query kind and raw QPC boundaries. Unresolved identities are counted separately, never combined into a named creator; event loss suppresses rankings and incomplete query coverage is reported. Historical reports are not overwritten.

These are debugger-host receipt times with unbounded, unmeasured transport latency, not microsecond-accurate target execution times. Thread-start counts are neither net snapshot growth nor proof of responsibility, and no universal churn threshold is claimed. The 8 October trace replays to 12 ranked rows across 15 covered abnormal queries, all `third_success`; it contains no three-failure/S_OK query. No new live trace or stress test is required. The former `--margin-ms` interface and broad candidate output described below apply only to the historical analyser through 2026-10-08.

Data loss or circular overwrite risk suppresses named candidate output. Failed session stop is retried three times; if all fail, stop only the session named in `process-trace/session.json` with `logman stop <saved session name> -ets` from an administrator terminal.

Add `--process-events` to the address-capture command to record process/thread creation and exit with the inbox Microsoft `logman` and `tracerpt` tools. This creates a uniquely named temporary ETW session, records an initial process-path/parent/creation-time snapshot, and stops only its own session. It does not collect command lines or change system logging settings. The circular ETL is limited to 64 MiB; offline XML decoding is limited to 90 seconds and 256 MiB. Raw ETL, scripts, logs and session ownership are retained in `process-trace/`. If cleanup fails, `capture.json` records the error and whether that named session may still be active.

Run `tools/correlate-process-trace.py <capture folder>` after collection. `process-candidates.tsv` lists process identities, paths, parent PIDs and process/thread changes around each abnormal query; `process-correlation.json` retains matching events and data-loss checks. PID reuse is separated by creation time and observed lifetime; unavailable identities stay unresolved. ETW events and query receipts use raw QueryPerformanceCounter ticks, avoiding rendered-timezone ambiguity. Query timestamps are debugger-host receipt times, with no measured latency bound. The default 100 ms margin (adjustable with `--margin-ms`, 0–1000) is only a search heuristic; rows distinguish events inside the receipt window from margin-only events. These are temporal candidates, not proved buffer contributors or responsible applications. Repeated controlled comparisons and the same-incident address chain are still required. Lost events, circular overwrite risk, decode errors and missing coverage are reported explicitly.

## Validation and limitations

Run `tools\ci-local.ps1` for detector tests and syntax checks. Twelve tests pass, covering moving curves, whole-page freezing, flat aggregate with moving cores, changing flat levels, capture gaps, invalid images, rearming, rejecting non-Taskmgr targets, capture orchestration with a mocked dump writer, and restart guards for failed/missing dumps and ordinary installation verification. The mocked test does not validate actual memory dumping. Native capture was exercised against this machine's Windows 11 Task Manager and its 32 charts. Administrator installation completed on 2026-09-29. The scheduled task is running with highest privileges and a 15-second user-logon trigger. Two real full-memory dumps (617,323,753 and 617,434,233 bytes) were written automatically during an explicitly labeled installation verification in `D:\TaskmgrFreezeCaptures\verification-20260929-221333-404379`. Their stream directories and full-memory payload bounds were validated. ProcDump 12.01 returned 1 with successful completion logs; the watcher now requires both a completion log and valid dump structure rather than assuming exit code zero. The earlier verification and its initially incorrect failure status are retained with independent validation results. The installation verification bypassed the freeze predicate. The first real automatic freeze capture completed on 2026-09-30 at 12:11 BST, in `D:\TaskmgrFreezeCaptures\20260930-121116-389740`, with two valid full dumps (655,868,739 and 657,822,657 bytes). Recovery was added after this event; that original PID had already exited before the update, so it was not restarted using the old evidence. On 2026-09-30, the complete recovery verification `verification-20260930-122010-037103` saved two validated dumps, gracefully restarted Task Manager from PID 9804 to 95956, restored the CPU logical-processor page, and resumed normal sampling of all 32 charts. The logon configuration was inspected and the scheduled task started successfully, but no reboot/logon test has been performed. This detector records evidence; it does not establish or fix the underlying Windows bug.

Sources: [Microsoft ProcDump documentation](https://learn.microsoft.com/en-us/sysinternals/downloads/procdump), [Microsoft PrintWindow documentation](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-printwindow). Python dependencies retain their own licenses; the installed distributions contain their license texts.

---


<a id="zh"></a>

[English](#en) · **中文**

以英文为准。

# 变更记录与运行说明

本文件是原 README：2026-09-29 起的全部变更与运行说明，新的在前，内容未改。通俗讲解现在在 [`README.md`](../README.md#zh)。

## 原 README：任务管理器自动冻结取证

💡 反馈中心投票：如果你也遇到了该问题，请在 Windows 反馈中心点赞支持以加快官方排期修复：[aka.ms/AA13rk15](https://aka.ms/AA13rk15)。

这是个人 Windows 诊断工具，基于 [ScreenWatcher](https://github.com/bigzeze/ScreenWatcher) 的 `e10fcd2` 提交扩展。保留上游 MIT 许可、源码和图标归属。原生图表自动抓取、异常判定和转储流程由 Codex 作为 AI 协作贡献者参与实现。
上游原 README 原样保留为 [`UPSTREAM-README.md`](../UPSTREAM-README.md)。

## 完整调查报告（2026-11-01）

[完整调查报告](investigation-report-20261101.md#zh)覆盖 2026-09-29 至 11-01 的全部调查：各环节状态的机制说明、函数缺陷证据、原生特征、A7 现场来源链、诱发复现、已更正的说法、时间线、缓解措施、上报、完成路径和证据位置。

## 总报告（2026-11-01）

[总报告](summary-20261101.md#zh)用一页概括整个调查：已定位的缺陷、原生冻结特征、诱发复现、尚未证明的部分、目标 1–3 的状态、仍待负责人处理的事项，以及各类证据的存放位置。

## 路线图（2026-10-25）

[路线图](roadmap.md#zh)规定平线问题怎样算解决，列出各工作线现状、对已有工作的批判性审查和按顺序的下一步行动。主要发现：检测器在总图已平 11–14 秒后才判为候选，因此"平线前"分析窗口落在冻结期内，而不是冻结之前。任务管理器自带的 ETW 提供程序 `Microsoft.Windows.Taskmgr` 无需调试器即可报告带 HRESULT 的故障；现在先用探测会话检验每次冻结是否都伴随 `0x8007139F`，再决定是否做基于像素的重新分析。

## 12 月 9 日更新止住了冻结，没修缺陷（2026 年 12 月 13 日）

- `docs/investigation-status.md` 新增一节：2026 年 12 月 9 日更新（OS 版本 26300.10248）以后，46 个有效小时内原生 `0x8007139F` 为 0 次，J17 方案下冻结为 0 次；而 120 秒真实内核测试仍有 14 次耗尽却返回 `S_OK`（11 次带幽灵记录），477 次第三次成功被拒。改动在查询之后的环节，不是本项目造成的。README 的状态一行链接到这里。

## 干净仅重启模式保存看图触发所依据的图表（2026 年 12 月 13 日）

- **原因**：2026 年 12 月 9 日装上 26300.10248 版 DLL 以来没有出现原生 `0x8007139F`，但监测程序在 12 月 11、12 日做了 6 次只靠看图（`trigger_kind: visual`）的重启。干净仅重启模式只存 `event.json`，无法核对这些是不是真冻结。
- **改动**：干净仅重启模式下，只靠看图触发时，保存判定所依据的 30 秒里第一、中间、最后三组总图与单核图（`NN-total.png`、`NN-cores.png`，共 6 张小图），并写 `charts.json`，记录每一帧的检测结论（状态、曲线高度与起伏、系统 CPU、单核变化）。`event.json` 在 `charts` 下列出这些文件。有原生报错印证的触发仍不额外保存。写入失败记在 `charts.error`，不会拖慢重启。
- **验证**：`tools\ci-local.ps1` 共 319 项，全部通过（跳过 10 项）。

## 26300.10248 上 J22 内存补丁实机实验无法判定（2026 年 12 月 13 日）

- **`df207283`（OS 版本 26300.10248）实机运行**：对任务管理器 PID `69560`（RVA `0x4F450`，仅在内存中将 `cmp r14d,3` 改为 4）执行了 [J22 内存出口判断补丁实验](memory-patch-experiment-20261205.md#zh)。未打补丁对照组 1（`00:14:17`–`01:14:18Z`，`stress-20261213-001417`，1,502 万次线程启动）为 `0` 冻结、`0` 次 `0x8007139F`；打补丁加压（`01:15:51`–`03:13:24Z`，`stress-20261213-011551`，两个 30 分钟加压块共 3,530 万次线程启动；block 3 安静块结束前约 2.5 分钟因 Orca 重启中断）为 `0` 冻结、`0` 次 `0x8007139F`；`03:19:15Z` 执行 `revert` 将 PID `69560` 还原为 `original`，随后复测未打补丁对照组 2（`03:19:28`–`04:19:29Z`，`stress-20261213-031928`，1,818 万次线程启动）仍为 `0` 冻结、`0` 次 `0x8007139F`。
- **结论与 10248 背景**：**无法判定：10248 未打补丁时在 J17 配方下未发生冻结**（两次对照组均低于至少 3 次冻结的判定门槛，不能据此宣称只修查询就够）。自 2026 年 12 月 9 日 `df207283` 到达以来，`daily-monitoring.json` 在 12 月 10–13 日（37.28 有效小时）记录到 `0` 次原生 `0x8007139F`；12 月 11–12 日的 6 次重启均为 `trigger_kind: visual`（干净模式未留图表），最近一次原生触发重启为 `restart-20261209-022957-936523`。48 小时自然使用阶段本次未运行。
- **验证**：`tools\ci-local.ps1` 共 319 项，全部通过（与之前一样跳过 10 项）。

## 地址链表固定 2026 年 12 月的 DLL（2026 年 12 月 12 日）

- **固定新版本**：`TaskManagerDataLayer.dll` `df207283…7170`（OS 版本 26300.10248，副本在 `D:\TaskmgrFreezeCaptures\fix-verification\dll-df207283`）已加入 `AddressChain.BUILDS`。15 个位点按公开符号所在函数（重载按完整签名区分）加函数内相同偏移，从 `384ee66e` 映射而来。每个对应函数在两个文件中长度相同，只有 0–45 个重定位操作数字节不同，所有位点指令一致。`_Destroy_range<ProcessDataUnit2>` 步长仍是 `0x240`。
- **差一错误在这个版本里仍在**：2026 年 12 月 9 日的目标一运行（`fix-verification\goal1-20261209-140149`，结论 FAIL）已在这个文件上执行复现了两个查询缺陷。反汇编结果一致：去掉地址后，`QueryProcessInformation`（`0x4F280`，600 字节）与 `384ee66e` 逐条指令相同，包括出口判断 `cmp r14d,3`。
- **验证**：`tools\ci-local.ps1` 共 319 项，全部通过（与之前一样跳过 10 项）。

## 满载贴顶不再单独触发重启（2026 年 12 月 12 日）

- **问题**：持续满载（总 CPU 约 98–100%）时，总图停在顶部 2 像素内看似平线，而部分单核图仍在动。模拟中检测器 30 秒后判为冻结，会重启任务管理器。`D:\TaskmgrFreezeCaptures` 中真实重启没有发生在顶部的（106 条 suspect 记录中 0 条）。
- **修复**：顶部 2 像素内的平线，只有同一任务管理器有原生 `0x8007139F`，或 `GetSystemTimes` 处理器时间不超过 30% 时才计入。留 30% 余量是因为任务管理器画的是处理器效用，睿频下处理器时间远低于 100% 时效用也能到 100%。两者都没有时样本记为 `ceiling_uncorroborated`：不累计候选时间、不报警。紧贴顶带下方的平线仍按原逻辑视觉触发。
- **验证**：`tools\ci-local.ps1` 共 319 项，318 项通过。唯一失败为 `test_installed_dll_matches_a_pinned_build`：Windows 更新装了新的 `TaskManagerDataLayer.dll`（SHA-256 `df207283…7170`），尚未固定，与本次改动无关。

## 冻结时负载探针与轻量 ETW 恢复（2026 年 11 月 29 日）

- **冻结前后谁在占用电脑**：`src/LoadProbe.py` 每秒调用一次 `NtQuerySystemInformation(SystemProcessInformation)` 取快照，不用 PowerShell、WMI、调试器或额外 ETW 会话；本机约 830 个进程、约 21,000 个线程，每次采样约 25–30 ms。内存中保留最近两分钟。每次确认冻结（只重启模式与取证模式都一样）时，在恢复前把 `load-before.json` 写入事件目录，并在重启期间继续采样 60 秒，然后写 `load-after.json` 和 `load-summary.json`。摘要分别对触发前 30 秒和触发后 60 秒，按 CPU 核·秒、新建线程、进程启动（含按父进程统计）、硬缺页和 I/O 排序，并给出系统 CPU、DPC、中断、提交内存和 `tick_lag_ms`。`tick_lag_ms` 是普通优先级采样线程迟醒的时间，用来近似普通线程得不到调度，不是鼠标或键盘延迟的测量。排名只表示时间上的关联，不证明因果。`status.json` 的 `load_probe` 下显示最新一行摘要。
- **轻量 ETW 记录器不再因一次超时而停摆**：2026-11-25 20:36 UTC，记录器重新布防时的基线（经 PowerShell 调用 `Get-CimInstance Win32_Process`，限时 10 秒）超时。`tick()` 只重启状态为 `stopped` 的记录器，`error` 成了终态，此后每个 `restart-*` 目录都只重复这条旧的 `TimeoutExpired`，没有 ETW 证据。现在进程基线改用同一原生快照（字段不变，约 50 ms，原来空闲时约 1 秒），处于 `error` 的记录器每 5 分钟重试一次。
- **重启后切回 CPU 页改为跟随窗口所属进程**：2026-11-16 至 11-29 的 96 次重启中有 7 次停在 `restarted_waiting_for_cpu_page`。两次导航都在约 0.5 秒内对启动得到的 PID 报 `Target is not Task Manager`，而 `navigation-window.png` 显示任务管理器窗口在"进程"页；之后的重试仍对准同一个 PID。现在 `restore_cpu_page()` 每次尝试前都改为导航当前拥有 `TaskManagerWindow` 的进程：启动的 PID 拥有窗口就用它，否则用另一个任务管理器实例，绝不选已关闭的那个；并记录 `navigation_handoff`、每次尝试的 `target_pid` 和 `navigation_pid`。失明导航重试遇到已失效的 PID 时会转向当前窗口所属进程，而不是放弃。`tools/Restore-CpuPage.ps1` 对 `Get-Process` 最多重试 2 秒，拥有 `TaskManagerWindow` 的 PID 也接受，拒绝时输出进程名或查询错误。启动的 PID 为何没通过检查，现有文件不足以确定；下次失败时会记录下来。加上本项后 `tools\ci-local.ps1` 共 301 项测试，仍只有下文所述的那 1 项无关失败。
- **干净仅重启模式**：在 `.local/preferences.ini` 设 `clean_restart=true`（或用 `--clean-restart` 启动一次；`--no-clean-restart` 恢复）后，只保留冻结检测、重启和切回 CPU 页。检测仍使用任务管理器自身提供程序上的原生 `0x8007139F` 监听（约 10 秒）和 30 秒图表判断。循环 ETW 记录、负载探针、离线分析以及图表、观察和心跳文件都关闭；每个 `restart-*` 目录只有 `event.json`。每日统计和目标一、二跟踪照常。托盘显示"干净仅重启"，并锁定只重启开关。本工作站自 2026-11-29 起使用该模式。加上本项后 `tools\ci-local.ps1` 共 302 项测试，仍只有同一项无关失败。
- **地址链表录入 2026-11-11 的 DLL**：`TaskManagerDataLayer.dll` `384ee66e…94e6`（系统版本 26200.9974）已加入 `AddressChain.BUILDS`。15 个断点位置都按公开符号找到 9549 中所属函数（同名重载按完整签名区分），再加上函数内相同偏移，映射到新文件。所有映射函数在两个文件中长度相同，只有 0–33 个重定位操作数字节不同，每个断点处的指令字节一致，`_Destroy_range<ProcessDataUnit2>` 的步长仍是 `0x240`。`test_installed_dll_matches_a_pinned_build` 恢复通过，新增测试检查每个已录入版本只引用经核对的位置。`tools\ci-local.ps1` 现为 303 项测试全部通过。`QueryTrace.py` 中查询追踪调试器的保护仍固定在历史 9278 文件。
- **从"进程"切到"性能"的开销降低**：`tools/Restore-CpuPage.ps1` 原来每 250 毫秒枚举一遍任务管理器的整个界面树来找"性能"。停在"进程"页时，这是由高优先级的任务管理器界面线程应答的成千上万个元素；2026-11-29 有一次尝试因此 30 秒超时。现在改为让任务管理器按名字查找（带名字条件的 `FindFirst`），完整枚举只作后备，最多每 2 秒一次；记录中该步骤显示为 `performance` 或 `performance-fallback`。把任务管理器的默认起始页设为"性能"（设置 > 默认起始页，保存在 `%LOCALAPPDATA%\Microsoft\Windows\TaskManager\settings.json` 的 `DefaultStartPage`）就完全不用切页。
- **正常切页不再读取整棵界面树**：`tools/Restore-CpuPage.ps1` 查找 CPU 条目和失败诊断现在只向任务管理器要列表项和标签项，进程列表不会被整份读出；整棵树只在 3 秒后作为后备读取，最多每 2 秒一次。每一步都记录命中的控件类型（如 `performance type=ListItem`），`navigation-uia-tree.json` 记录 `scope`。CPU 的中文名改为用字符码拼接：脚本没有 BOM，Windows PowerShell 5.1 按 ANSI 代码页读取，原来的中文字面量从未匹配成功。本工作站的任务管理器现已默认打开"性能"页（`DefaultStartPage: 1`，负责人于 2026-11-29 设置），通常根本不需要切页。
- **验证**：`tools\ci-local.ps1` 共 293 项测试，1 项失败：`test_installed_dll_matches_a_pinned_build`。原因是 Windows 更新在 2026-11-11 装了新的 `TaskManagerDataLayer.dll`（SHA-256 `384ee66e…94e6`，系统版本 26200.9974），地址链表还没有录入它；与本次改动无关。对该文件运行的目标一验证（`fix-verification\goal1-20261111-140903`）仍检出两个查询缺陷（判定 FAIL）。

## A7 现场地址链追踪修复与 N1 统计更正（2026 年 11 月 1 日）

为解决现场查询追踪期间调试器会话崩溃、捕获冲突断点实体标识、消除与监测器交接时的 ETW 记录缺口、并防止事故分析跨目录污染原生签名：
- **A7 首轮实机追踪成果**：在真实自然系统负载下，首轮 A7 追踪（`D:\TaskmgrFreezeCaptures\a7-trace-20261101-222205`）成功捕获到真实的 Q262 耗尽幽灵查询（第三次调用返回 `0xC0000004`），并完整记录了该幽灵缓冲区向缓存转移的代际变迁与指针流动，随后在断点槽位 41 重复定义处异常中断（`KeyError: 41`）。这证实了在真实自然运行环境中，耗尽幽灵查询缓冲区确实向上游缓存层交付。
- **Session 断点条件缓存与返回槽位共享**：排查追踪器在事件 66 中断（`KeyError: 41`）根因：9549 构建下 `ProcessDataUnit2` 步长为 `0x240`（9278 下为 `0x220`）。线程 `10e24` 命中 MOVE 断点 `bp12` 时，`refresh()` 在当前暂停 RIP 处重发 `bp12`，导致 cdb 恢复执行时重复触发 `bp12`。当槽位 41 在与槽位 40 完全相同的返回地址设断时，cdb 重定义了槽位 40 而未新建 41。当返回命中时，待决槽位查找抛出 `KeyError(41)`。现通过在 `Session` 中缓存断点条件避免重复下发、在匹配 `(tid, sp, ret)` 处识别重复 `operation_begin` 并记录日志而不破坏槽位、在并发调用相同返回地址时共享返回槽位、对未映射的 `DONE` 事件安全记录并继续运行、以及隔离单条事件异常确保调试会话不意外退出。
- **元素跨步对齐**：在 `src/AddressChain.py` 的 `BUILDS` 中为 9549 构建配置 `'stride': 0x240`（保留 9278 的 `0x220`），并同步更新 `tools/audit-address-chain.py` 动态适配元素步长。
- **冲突断点实体标识与元数据记录**：更新 `CreateAggregatorsForNewEntities` 断点处理逻辑，完整提取 `current_identity`、`existing_identity`、`query`、`manager`、`vector_end` 和 `raw_buffer`，建立将冲突实体直接关联至上游查询缓冲区的完整凭据。
- **交接 ETW 无缝衔接与调试字符串提取**：`tools/capture-address-chain.py` 在清理阶段等待重启后的监测器确认 `armed_qpc` 并进入就绪状态后再停止自身 ETW 跟踪，确保交接期间记录无缝覆盖。同时通过 `extract_cdb_debug_strings()` 自动从 `cdb.log` 中解析 WIL 的 `OutputDebugString` 与 HRESULT 至 `capture.json`。
- **事故分析目录隔离与防污染**：修复了 `src/IncidentAnalysis.py` 中 `extract_native_signature()` 错误扫描同级目录（如 `wil-probe-20261025`）的严重缺陷。该缺陷曾导致 10 月 26 日的原生事件被错误关联至 11 月 1 日事件（`restart-20261101-222829-047746`），产生负数 QPC（`-3395986853910`）与 539,029.7 秒前置时间。现严格限制文件扫描范围在事件目录自身内部，要求正数 QPC（`qpc_val > 0`），校验时间窗口，并在挂调试器期间未记录到原生错误时判定为 `indeterminate`（`reason: "挂调试器追踪期间未记录到原生错误"`, `recorded: false`, `qpc: null`）。
- **权威 N1 统计更正**：将 `D:\TaskmgrFreezeCaptures\n1-summary.json` 备份为 `n1-summary.before-a7-fix-20261101-225125.json`（SHA-256 `d117f3bbb1832a8e492cc80ad28e0e78b0fc447585283395a2faa7718b1f7916`）。在 `n1-summary.json` 中就地更正 `restart-20261101-222829-047746` 为 `indeterminate`，并重新分析至同级目录 `restart-20261101-222829-047746-reanalysis`（原始目录完整保留未修改）。实机 33 次事件的权威 N1 统计更正为 28 次符合、5 次无法判定、0 次不符合（`qualifying_count: 28`、`conforming_count: 28`、`indeterminate_count: 5`、`non_conforming_count: 0`）。

## 每日统计漏计修复与历史回填（2026 年 11 月 1 日，J20）

为解决 `daily-monitoring.json` 中平线与原生错误少计问题并统一组件间有效监测口径：
- **确认平线计入每日统计**：`AutomaticWatch.py` 此前仅初始化 `flatlines_confirmed` 为 0 而未在任何地方递增。现已在非 verification 的 `trigger()` 与 `restart_now()` 确认冻结时，于 `daily_lock` 保护下对当天 UTC 条目递增 `flatlines_confirmed`，确保平线即时入账。
- **原生错误按次合并与事件累计**：来自 `TaskManagerDataLayer.dll` 的原生聚合错误（`0x8007139F`）改为在实时 ETW 回调路径统一统计（无论是否伴随冻结）。同一 `taskmgr_pid` 在 1 秒内的事件合并为一次计入 `native_0x8007139f_count`，同时记录原始事件数 `native_0x8007139f_events`。移除 `accept()` 冻结外分支中的重复递增。
- **目标二按次合并口径**：`Goal2Tracker` 采用相同的 1 秒内同 PID 合并规则计算 `aggregation_errors_0x8007139F_count`（按次），并在 `aggregation_errors_0x8007139F_events` 中留存原始事件数。零缺陷通过准则（`aggregation_errors_0x8007139F_count == 0`）保持不变。
- **有效监测口径统一**：将 `GoalAutomation.py` 的 `_is_monitor_effective()` 与 `AutomaticWatch.is_effective()` 统一，把 `minimized` 状态也纳入非有效范围，消除最小化期间可能误计高负载窗口的口径差异。
- **权威历史数据回填**：通过 `tools/backfill-daily-counters.py` 将 `daily-monitoring.json` 备份为 `daily-monitoring.before-counter-fix-20261101-222900.json`，并依据 `restart-*` 权威事件目录重新核算每日数值：2026-10-30（平线 1 次，原生 1 次）、2026-10-31（平线 4 次，原生 4 次）、2026-11-01（平线 17 次，原生 17 次），保持全部时间核算字段不变并更新说明备注。

## 最小化窗口自动还原、目标二门控与视觉滞后线程窗口修复（2026 年 11 月 1 日）

为解决窗口最小化导致的持续失明等待、防止目标二在目标一通过前误判失败，并修复视觉平线滞后时的线程解码窗口截断：
- **最小化任务管理器窗口检测与自动还原**：当任务管理器被最小化（`IsIconic` 为真，窗口坐标为 `(-32000, -32000)`）时，监测器识别最小化状态，在 `status.json` 与观察记录中标记 `minimized`，并在全系统键鼠空闲（空闲 ≥ 10 秒）时通过 Win32 `ShowWindowAsync(hwnd, SW_SHOWNOACTIVATE)`（4）无焦点自动还原窗口。若用户正在交互，按 A8 指数退避序列（`120秒、300秒、600秒、1200秒、1800秒`，每小时上限 4 次）推迟调度。最小化时段记入失明监测区间（`reason: 'window_minimized'`），托盘悬浮提示与状态窗口同步显示「已最小化，将自动还原」/ "Minimized; will restore automatically"。`tools/Restore-CpuPage.ps1` 同步引入 P/Invoke `IsIconic` 与 `ShowWindowAsync`，在离页导航重试时自动还原最小化窗口。`tests/test_minimized_window.py` 补充隔离单元测试，在不触碰真实窗口的前提下覆盖检测、空闲还原、交互退避、退避到期还原、失明区间生命周期与双语托盘文案。
- **目标二前置门控与基线状态重置**：修复了 `Goal2Tracker` 在目标一尚未通过（`waiting_for_update`）时就提前累计原生错误与确认平线、导致目标二被错误标为 `goal2_failed` 的缺陷。`GoalAutomation.py` 中的全部指标累计与准则判定入口现均增设前置门控：只要目标一未通过，目标二严格保持 `not_started` 且全部计数保持归零。仅在目标一状态转为 `passed` 后才从零开始累计。实机 `D:\TaskmgrFreezeCaptures\goal2.json` 已备份至 `goal2.before-fix-20261101-175608.json`（保留原记录数值：`aggregation_errors_0x8007139F_count: 5`、`confirmed_flatlines_count: 1`、`process_datasource2_821_count: 562`），并重置为干净的 `not_started` 初始状态。`tests/test_goal_automation.py` 新增单元测试覆盖目标二门控逻辑。
- **视觉滞后时的 ETW 线程解码窗口修复**：针对 `restart-20261101-171355-621305` 事件离线分析报告 `process_starts: 564`、`thread_starts: 0`、`control_thread_starts_median: 0.0`（而原始 `events.json.gz` 包含 209,190 条 `thread_start` 与 41,166 条 `process_start`）的问题查明根因：任务管理器在被检测到前已最小化持续 3,191.2 秒，导致视觉平线候选点比原生错误 `0x8007139F` 滞后 301 秒（17:08:42 原生错误 `target_qpc = 1802745871121` 对比 17:13:43 首次候选 `first_candidate = 1805756795745`）。`IncidentAnalysis.py` 此前仅依据视觉采样与候选时间戳计算 `min_clock = min(clocks_to_keep) - 130 * freq`，导致线程解码窗口落在原生错误 171 秒之后，将原生错误前的全部线程启动丢弃。现将原生错误时间戳（`observation['native_event']['timestamp_qpc']`）一并纳入 `clocks_to_keep` 并调整为 `min_clock = min(clocks_to_keep) - 140 * freq`。该事件已重新分析至同级新目录 `D:\TaskmgrFreezeCaptures\restart-20261101-171355-621305-reanalysis`（`process_starts: 564`、`thread_starts: 2869`、`control_thread_starts_median: 2798.0`、`control_thread_starts_max: 3417`、`control_process_starts_median: 551.5`、`control_process_starts_max: 678`），原目录保持只读未改动，并通过 `IncidentAnalysis.update_n1_summary()` 在 `D:\TaskmgrFreezeCaptures\n1-summary.json` 中规范化原地更新。

## 目标一受控验证与目标二指标跟踪自动化（2026 年 11 月 1 日）

为确保微软推送更新时各项完成标准能够无人值守自动推进（J16）：
- **DLL 哈希变更时自动运行目标一**：监测器启动时与每小时定期比对 `TaskManagerDataLayer.dll` 的 SHA-256 哈希。一旦发现哈希变化，`GoalAutomation.py` 自动执行以下步骤：
  1. 将新版本 DLL 与匹配 PDB 归档至 `D:\TaskmgrFreezeCaptures\fix-verification\dll-<文件版本>\`，并生成标准 `MANIFEST.json` 清单。
  2. 在独立子进程中对新文件运行 `tools/verify-query-fix.py` 受控执行测试。
  3. 对保存的 `dll-9549` 副本同步运行反向对照。
  4. 在回执中显式注明准则 5（真实内核负载验证）未自动执行，留待手动验证。
  5. 将完整 JSON 回执与 Markdown 总结写入 `D:\TaskmgrFreezeCaptures\fix-verification\goal1-<时间戳>\`。
  6. 若验证失败，在回执目录下生成可直接复制到微软反馈中心的英文摘要。
  7. 在 `status.json` 中增加 `goal1` 状态块（`waiting_for_update`、`passed` 或 `failed`）。
- **目标二指标自动累计**：目标一通过后，`Goal2Tracker` 自动启动为期 14 天的稳定运行口径统计：
  - 累计日历天数（需 ≥ 14 天）。
  - 累计有效监测时长（需 ≥ 150 小时，实时累计自 J5 `daily-monitoring.json`）。
  - 统计有效时间内的高负载窗口数（需 ≥ 20 个“2 秒内进程启动不少于 50 次”的窗口，通过 `Microsoft-Windows-Kernel-Process` EID 1 实时捕捉）。
  - 监测 `TaskManagerDataLayer.dll` 的 `0x8007139F` 原生错误（严格等于 0，一旦发生立即标为 `goal2_failed`）。
  - 监测确认平线次数（严格等于 0，一旦发生立即标为 `goal2_failed`）。
  - 持续记录 `ProcessDataSource2.cpp:821` 处的 `0x8007000E` 次数（只作报告）。
  - 状态持久化至 `goal2.json` 并实时暴露在 `status.json`。
  - 满足全部标准后自动标记为 `goal2_passed`，并通过托盘提示负责人可以手动执行目标三退役。
- **目标三严格手动边界**：代码绝不自动注销计划任务、绝不自动停止监测进程、绝不自动清理任何证据。

## 原生 ETW 跟踪直接解码、N1 计数去重与第 7 次符合平线（2026 年 10 月 31 日）

为解决大容量循环跟踪上的离线解码失败、防止重复分析导致计数虚高，并将 10 月 31 日 19:39 事件回填入 N1 统计：
- **Win32 ETW 直接读取器与解码字节超限解决**：在 128 MB 循环 ETW 会话中，Task Manager 频繁记录上万条详细或回退错误事件（例如约 24,000 条错误事件，绝大部分为 `applications.cpp:12414` 噪声）。系统自带的 `tracerpt.exe` 将 134 MB 的 `process.etl` 膨胀为超过 1.09 GB 的本地化 XML 文本，超出 1024 MB 限制（`decoder output byte limit exceeded`），导致离线分析在解码阶段失败。`ProcessTrace.py` 现通过 Win32 `advapi32.OpenTraceW` 与 `ProcessTrace`（启用 `PROCESS_TRACE_MODE_RAW_TIMESTAMP = 0x00001000`）实现进程内直接读取。读取器直接流式解析二进制事件记录，实时筛选仅保留 `Microsoft-Windows-Kernel-Process`（EID 1, 2, 3, 4）与 `Microsoft.Windows.Taskmgr` 的 `FallbackError`（来自 `TaskManagerDataLayer.dll` 的 `0x8007139F`，剔除大量重复的 `0x8000FFFF` 噪声），并在约 3.6 秒内生成紧凑的 `events.json.gz`（gzip 压缩后 7.4 MB，对比 >1 GB XML），彻底替代耗时超 17 秒后崩溃的原流程。直接解码受限于 `DIRECT_DECODE_EVENT_LIMIT = 2_000_000` 个事件与 `DIRECT_DECODE_JSON_LIMIT = 512 MiB`。`correlate-process-trace.py` 与 `IncidentAnalysis.py` 现均同时支持 `.json.gz` / `.json` 与原有的 `.xml.gz` / `.xml`。
- **N1 计数规范化与去重**：当事件被重新分析或重试到新输出目录（如 `--output <incident>-reanalysis` 或 `-retry`）时，`canonical_incident_name()` 结合 `provenance.json` 来源核查并去除重分析后缀，对事件目录名进行规范化。`update_n1_summary()` 按规范化名称原地更新已有记录，保留原附注并防止重复分析被计为新的独立平线。`D:\TaskmgrFreezeCaptures\n1-summary.json` 中此前因重分析产生的重复项 `restart-20261030-140608-487205-reanalysis` 已在备份原文件至 `D:\TaskmgrFreezeCaptures\n1-summary.before-dedupe-20261031-224142.json`（SHA-256 `0334348c9a566ca555f5d169f18ab119d7fbe0418aeb7a6527d5dad85fc05697`）后完成更正。
- **10 月 31 日 19:39 事件回填（第 7 次符合平线）**：使用直接解码器将 `restart-20261031-193909-000213` 重新分析至 `D:\TaskmgrFreezeCaptures\restart-20261031-193909-000213-reanalysis`，耗时 6.766 秒（`decode: 3.641s`，`analyze: 3.125s`）。分析确认：
  - 原生特征：目标 PID 26488 确认原生 `0x8007139F` 错误，领先首次平线候选 14.332 秒（5 节点调用链，`trigger_kind: native_fast`）。
  - 心跳持续（N4）：心跳在冻结期间全程持续（`classification: heartbeat_continued_during_freeze`，3600 个事件，1800 对）。
  - 冻结线差值（A3）：总图冻结在 41.3% 高度（`tail_height_px: 27.0`，`inner_height_px: 46.0`），而系统独立 CPU 采样中位数为 34.8%（最大 48.0%），确认期内差值中位数 -6.5%、最大 +6.7%。
- **TraceLogging wilResult 架构解析修复（2026 年 11 月 1 日，提交 c78b2db）**：J15 初版直接解码器仅解析了模块名，对 `file`、`line`、`failure_type` 采用了空字符串与零的硬编码回退值。`ProcessTrace.py` 现改用 Win32 TDH（`TdhGetEventInformation`）动态解析自描述 TraceLogging 结构体架构，并配备健壮的直接二进制解包回退。经独立探测 ETL 与 tracerpt XML 解码逐字段回归测试，5 次合格平线的全部 25 条原生错误事件逐字段完全一致，在新的 `-reanalysis2` 目录中完整恢复了 5 节点调用链（`aggregationdatamonitor.cpp:640 -> :159 -> Core.cpp:407`），并在 `n1-summary.json` 中规范化原地更新而不增加重复条目。
- **N1 统计现状**：`n1-summary.json` 与 `status.json` 中的最新统计现为 7 次合格平线中 7 次符合（符合率 100%；57+ 小时记录期内平线外 0 次），共覆盖 11 次独立事件（7 次符合，4 次无法判定）。

## 查询缺陷受控执行验证（2026 年 10 月 31 日）

为落实[路线图](roadmap.md#zh)目标一与 J14，`tools/verify-query-fix.py` 提供了独立的受控执行验证工具，在机器码层面直接验证 `TaskManagerDataLayer.dll` 中的两个已知查询缺陷（`QueryProcessInformation`）：
- **微软公共符号解析**：通过 `cdb.exe` 动态从微软公共符号服务器解析 `ProcessDataGenerator::QueryProcessInformation` 与 `std::vector<unsigned char>::_Tidy` 的入口地址。符号无法解析时直接报错中止，绝不回退至写死的固定 RVA。
- **PE 导入表动态定位**：自动解析目标二进制的 PE 导入表，定位 `ntdll.dll!NtQuerySystemInformation` 的 IAT 槽位。在隔离子进程中临时重定向至合成 mock 回调并在测试结束后立即恢复内存保护与原值。
- **目标一验收准则判定**：受控执行 4 个目标一测试用例：
  1. *重试耗尽*：连续 3 次返回 `0xC0000004`（STATUS_INFO_LENGTH_MISMATCH）。已修复的二进制必须返回错误 HRESULT，且不得发布有效或幽灵缓冲区。
  2. *第三次成功*：前 2 次不匹配、第 3 次成功。已修复的二进制必须返回 `S_OK` 并交付有效快照，严禁返回 `E_OUTOFMEMORY`（`0x8007000E`）。
  3. *基线与错误透传*：第 2 次成功返回 `S_OK`；第 2 次遇到访问被拒绝（`0xC0000022`）透传为 `0x80070005`。
  4. *9549 反向对照*：已对当前 9549 版本（`10.0.26100.9549`，SHA-256 `0cc75ace…3867`）实测确认，准则 1、2 均不通过（耗尽返回 `S_OK` 且发布幽灵记录；第三次成功返回 `0x8007000E`），准则 3 通过，与 2026-10-21 基准结果 100% 吻合，回执归档于 `D:\TaskmgrFreezeCaptures\fix-verification\negative-control-9549-20261031-220249\`。
- **零实机干扰**：全流程在独立工作进程中运行，不附加调试器，绝不触碰正在运行的真实任务管理器实例。配套单元测试由 `tests/test_verify_query_fix.py` 覆盖。

使用方法：

```powershell
# 对目标 DLL 执行受控验证（默认：C:\Windows\System32\TaskManagerDataLayer.dll）
.\.venv\Scripts\python.exe tools\verify-query-fix.py

# 指定 DLL 路径、符号路径或输出目录
.\.venv\Scripts\python.exe tools\verify-query-fix.py --dll <path-to-dll> --output <output-dir>

# 可选：在真实进程增减负载下运行 5 秒实时内核观测
.\.venv\Scripts\python.exe tools\verify-query-fix.py --real-kernel --churn-seconds 5

# 在隔离子进程中检验一字节出口判断实验补丁（J22）
.\.venv\Scripts\python.exe tools\verify-query-fix.py --apply-exit-patch --dll <path-to-dll> --output <output-dir>
```

`tools/patch-query-memory.py`（需管理员权限）只改运行中任务管理器内存里的同一个字节，支持 `status`、`apply`、`revert`、`follow` 四个命令。详见 [J22 实验方案](memory-patch-experiment-20261205.md#zh)。

## 测试环境隔离、单调心跳计数与每日全时长统计（2026 年 10 月 31 日）

为彻底杜绝测试对实机环境与证据目录的干扰，并修复长时间监测下的遥测假异常：
- **测试环境硬隔离与操作守卫**：在单元测试环境（`TASKMGR_WATCH_TEST=1` 或加载 `unittest` 模块）下，任何尝试写入真实证据目录（`D:\TaskmgrFreezeCaptures` 与仓库 `.local/`）的操作均由 `assert_not_protected_test_path()` 硬拦截并抛出 `TEST ISOLATION VIOLATION` 立即失败。系统探针（`get_taskmgr_pids`、`is_pid_alive`、`is_desktop_ready`、`is_user_interacting_system`、`is_user_interacting_with_window`）在测试中默认返回安全的隔离假实现。针对真实环境的操作（`launch_taskmgr`、`restore_cpu_page`、`restart_taskmgr`、`NativeCapture.capture`）在测试中调用一律抛出硬守卫异常，确保全量测试无论本机是否运行真实任务管理器均表现确定、绝不依赖或改变真实任务管理器。
- **单调心跳计数与假缺口根除**：此前 `check_heartbeat_coverage()` 仅依据 `heartbeat_count`（即 `deque(maxlen=3600)` 长度）是否增长来判定是否有新心跳到达。当心跳缓冲达到 3600 条上限后，缓冲长度不再增长，导致监测器误判心跳断流并开启假缺口且无法闭合。`RealtimeConsumer` 新增单调递增的心跳计数器 `total_heartbeat_count`。看门狗综合比对单调计数与持续推进的心跳时间戳（`last_heartbeat_mono` / `last_heartbeat_utc`），确保缓冲存满后心跳覆盖状态始终稳定为 `ok`，有新心跳到达时缺口立即闭合。
- **每日全时长核算与分类平衡（J5）**：`update_daily_monitoring()` 改为基于实际经过物理时间（`wall_seconds`）进行完整核算。超过 5.0 秒的大样本间隔（如高负载、页面导航或转储恢复期间）记入 `intervals_over_5s_count` 并归类为 `unaccounted`（未核算/未知），不再整段丢弃。小于等于 5.0 秒的间隔分别归入 `effective`、`blind`、`native_gap` 或 `unaccounted`，严格保证各类时长之和恒等于 `wall_seconds`。10-30 与 10-31 两日的既有数据保持原始数值并在文件内加注口径说明。

## 原生排行锚定、高度差异报告、心跳修复与日常监测（2026 年 10 月 30 日）

随着 N1 特征判定通过（负责人决定：合格 6 次全部符合，57+ 小时记录期内平线外 0 次）以及路线图后续工作（N2、A3、N4、J5）落地：
- **原生错误锚定离线排行（N2）**：离线分析将事件主排行直接锚定在原生聚合错误 `0x8007139F` 的硬件时刻（`target_qpc`）。专属阶段 `pre_native` 覆盖原生错误前 2 秒 `[native_qpc - 2*freq, native_qpc]`，呈现数据层故障发生瞬间的伴随进程与线程创建。此前用于兜底的 A1（像素起点估算）与 A2（基于像素起点的跨事件批量排行）已正式撤销。
- **冻结线高度与系统 CPU 差异报告（A3）**：每次观察与事件报告均定量计算冻结总线高度换算的百分比（`(1.0 - tail_height / inner_height) * 100.0`）与独立系统 CPU 计数器（`system_cpu_percent`）的差值。确认期间的中位数与最大差值记录于 `observation.json`、`incident-analysis.json` 并渲染至双语报告中，作为图线冻结脱离真实负载的强证据（例如 10 月 24 日 16:06 事件中图线 67.4% 对系统 CPU 100.0%，差值 +32.6%）。
- **心跳修复、看门狗与首个冻结判定（N4）**：修复了事件名过滤器缓冲长度传递（修正此前因多传空字符导致 Win32 87 错误从而降级提供程序的缺陷，精确传入 53 字节）。加入 10 秒心跳无响应看门狗，在目标 Taskmgr 存活时自动重置 Verbose 级别过滤，并在分析报告中严格区分「冻结时数据模型循环停止」（`heartbeat_stopped_during_freeze`）与「心跳未覆盖」（`heartbeat_uncovered`）。此外修复了消费者线程生命周期、Win32 logfile 结构内存持有与免锁重新启用机制（消除了 02:00 至 13:22 UTC 期间的消费者断流），并在线程退出时自动重建会话。在 `restart-20261030-140608-487205` 中，首个真实 N4 结果证实 Task Manager（PID 62476）在原生错误至重启恢复期间，数据模型心跳持续约每秒一对正常触发（`continued_during_freeze: True`，53 次事件），证明冻结局限在聚合/摘要层，底层数据模型未停摆。
- **日常监测指标留存（J5）**：`status.json` 与 `daily-monitoring.json` 开始按天累计有效监测小时数（同时满足在 CPU 页、检测器有效、原生覆盖正常）、失明时长、原生缺口时长与心跳缺口时长，保留最近 30 天历史数据。

## 闲置图底平线印证与 N1 进展（2026 年 10 月 30 日）

为彻底消除闲置低负载下空图或贴底水平线导致的误报重启（A11）：
- **误报根因与像素量化**：在高度 50 像素、可用净高 46 像素的 CPU 图表中，低于 ~4.3% 的极低负载在纵向仅占 1–2 个像素。由于抗锯齿过渡、底边基线遮挡和坐标取整，这部分微弱负载在视觉上往往表现为空白图表或贴紧图底的直线（`tail_height >= inner_height - 2.0`）。此前规则允许 `2 <= system_cpu_percent <= 100` 的任何样本进入平线判定，导致机器在空闲久坐时被误判为冻结并触发重启（如 10 月 27 日 18:15 与 10 月 29 日 17:11）。
- **独立印证推导与可见阈值**：100% CPU 充满整个可用净高（标准图表 `inner_height = 46.0` 像素），每像素折合 `100.0 / 46.0 = 2.17%`。在底边基线与抗锯齿遮挡之上，至少需要 3 个垂直像素（`3.0 * (100.0 / inner_height)` = 6.52%）才能保证图线必定脱离图底可见。因此，贴底平线（`empty_aggregate` 或 `tail_height >= inner_height - 2.0`）必须经独立信号印证方可确认为平线候选：
  1. 当前目标 PID 上来自 `TaskManagerDataLayer.dll` 的原生 ETW 错误信号 `0x8007139F`；或
  2. 持续的系统 CPU 使用率 `>= 3.0 * (100.0 / inner_height)`（约 6.52%）。
- **闲置未印证抑制**：两个印证条件均不具备的样本，直接归类为 `idle_floor_uncorroborated`（`state: 'idle_floor_uncorroborated'`, `seconds: 0`, `alert: False`），清空候选累计且不触发重启，允许正常低载闲置。
- **N1 特征进展**：已记录合格平线 6 次中 6 次符合（符合率 100%；57+ 小时记录期内平线外 0 次）。两例疑似误报（10-27 18:15 与 10-29 17:11）已在 `n1-summary.json` 中批注为闲置图底误报。若待定原生错误超过 25 秒仍未出现印证平线，系统自动记入平线外统计。
- **实时 ETW 时间戳延迟修正**：针对 ETW 管道缓冲投递延迟（约 1.3–1.5 秒），通过 `delay_sec = max(0.0, (qpc() - EventHeader.TimeStamp) / freq)` 回算产生时刻，使 `timestamp_utc` 与 `timestamp_qpc` 精确锚定在硬件 QPC 事件生成瞬间。

## 开机自启动接管与离页自动切回（2026年10月27日）

为解决系统开机后因无任务管理器导致的持续失明等待，以及任务管理器不在 CPU 页面时的长时间失明：
- **开机桌面就绪自启动**：监测器启动后（如登录自启任务）若未检测到任务管理器进程，会自动监测桌面就绪状态（检查 `explorer.exe` 已启动且通过 `OpenInputDesktop` 与 `SwitchDesktop` 确认交互桌面已解锁）。桌面就绪后以 Win32 `SW_SHOWNOACTIVATE`（`wShowWindow = 4`）无焦点启动任务管理器，避免强夺用户前台窗口，并由提权的监测器调用 `Restore-CpuPage.ps1` 自动切至「性能 → CPU → 逻辑处理器」页。
- **离页实例自动切回**：任何处于 `waiting` 状态超过 2 分钟的任务管理器实例（包括用户手动启动或切至其他选项卡的实例），自动按 A8 指数退避序列（`120秒、300秒、600秒、1200秒、1800秒`，每小时上限 4 次）调度纯导航切回 CPU 逻辑处理器网格。
- **用户操作防争抢守卫**：若最近 10 秒内用户在系统有键鼠输入（`GetLastInputInfo` 空闲时间 < 10000 毫秒）且任务管理器处于前台，导航自动推迟 60 秒，避免干扰用户正常操作。
- **用户关闭后 10 分钟冷却**：若监测期间用户主动关闭了任务管理器，监测器尊重用户意图，启动 10 分钟防争抢冷却倒计时，并在全系统键鼠空闲时才重新打开。
- **状态指标与托盘中英同步**：`status.json` 导出 `auto_open`（次数、最近结果、最近时间、计划时间、原因、中英描述）与 `auto_navigation`（次数、最近结果、最近时间、下次重试）指标。在等待自动重新打开期间，状态窗口与托盘悬浮提示同步显示本地化的自动打开时间点（如「任务管理器未运行，将于 HH:MM:SS 自动打开」/ "Task Manager not running; will open automatically at HH:MM:SS"）。

## 原生覆盖看门狗与会话容量（2026年10月26日）

为防止 ETW 事件断流并确保任务管理器内部事件的持续监听，新增实时原生覆盖看门狗监听 `Microsoft.Windows.Taskmgr`（`{2e635d8e-1107-4555-9319-32eeb895aaae}`）：
- **15 秒无提供程序事件检测**：在目标任务管理器 PID 存活期间，若连续 15 秒未收到该提供程序的任何事件，监测器判定为原生覆盖缺口。
- **幂等重新启用提供程序**：检测到静默后，监测器通过 `EnableTraceEx2` 对 `TaskmgrRealtime-Live` 和当前活跃的 `TaskmgrCorrelation-*` 文件会话（通过 `ControlTraceW` 查询获取句柄）原地重新启用提供程序，无需停止或重建会话，不丢失既有循环缓冲区。若静默持续，按指数退避序列（`5秒、10秒、20秒、30秒、60秒`）重试。
- **目标 PID 退出守卫**：当目标任务管理器退出或 PID 变更时，无事件属于正常现象，不计为提供程序缺口；处于活跃状态的缺口立即闭合清理，避免误报。
- **状态报告与托盘告警**：`status.json` 导出 `native_coverage`（`ok` 或 `gap`）、`native_coverage_gap_started`、`native_coverage_gap_seconds` 与 `native_coverage_cumulative_gap_seconds`。当缺口持续超过 60 秒时，状态窗口文本追加 ` · 原生记录中断`，托盘图标悬浮提示显示「原生记录中断（X秒）」。
- **离线 N2 判定联动**：发生过的缺口记录进 `Observations` 并持久化至 `observation.json`。离线分析检验首次平线候选点是否落在缺口内或缺口结束后 10 秒内；若是，冻结起点标记为不可判定，N2 判定输出为 `indeterminate`（原因注明 `provider_gap`）。
- **会话容量受控实验**：实机受控实验检验了“ETW 会话数上限导致提供程序断流”假说。将总会话数由 6 逐个增加至 12，每一步 `EnableTraceEx2` 均返回成功（0），`EnumerateTraceGuidsEx` 显示目标 PID 的 `enable_count` 随之线性增长至 12，实时会话与独立探测会话均持续正常接收事件。此前推测的“超过 8 个会话导致提供程序关闭”假说被证伪；实验临时会话全部安全清理，基线会话缓冲区增量全量恢复。

## 数据层心跳记录（2026年10月26日）

为了检验任务管理器在发生视觉平线冻结期间其数据模型是否仍在持续循环更新，实时 ETW 消费者通过 `EnableTraceEx2` 配合事件名过滤器（`EVENT_FILTER_TYPE_EVENT_NAME = 0x80000400`）将 `Microsoft.Windows.Taskmgr` 启用至 Level 5（详细级别）。该过滤机制精准锁定 `CurrentUpdateCycle` 与 `FallbackError`，在提供程序源头彻底过滤掉同级别每秒数百次的 `NetworkUtilizationRefresh` 高频事件，避免无谓的缓冲区与解析开销。
- **心跳捕获**：消费者实时解析 `CurrentUpdateCycle` 的载荷字段（`layer`、`operation`、`tab`、`correlation_id`），存入滚动内存缓冲（最多保留 3600 条记录，按正常每秒 1 对更新计算可覆盖约 1 小时）。
- **异常留存**：每次触发事件留存时，自动将内存缓冲序列化为事件目录下的 `heartbeat.json`。
- **离线时序评估**：`IncidentAnalysis` 在离线分析中核对 `heartbeat.json`：
  - 判定数据模型循环在可见冻结发生后是否仍在持续（`continued_during_freeze: true|false`）。
  - 统计循环次数、分层分布与更新周期分布（中位数、最小值、最大值；正常周期约为 1.0 秒）。
  - 计算最后一次心跳相对首次视觉平线候选的提前量，以及相对原生 `0x8007139F` 错误的相对时序。
  - 在 `incident-analysis.json` 与双语 Markdown 报告（`incident-analysis.md`）中单独成节给出评估结论。
- **消费者韧性与生命周期修复（2026年10月30日）**：解决了 02:00 至 13:22 UTC 期间因 Python 垃圾回收回收 `EVENT_TRACE_LOGFILEW` 结构以及 PID 采样更新持锁调用 `EnableTraceEx2` 导致的消费者断流；在实例上持久化 logfile 结构、解耦 Win32 调用与内部锁，并在消费者线程异常退出时自动重建会话。

## 原生错误触发快速恢复（2026年10月26日）

监测器现通过专用的 Win32 实时 ETW 消费者（`RealtimeConsumer`）实时监听 `Microsoft.Windows.Taskmgr`（`{2e635d8e-1107-4555-9319-32eeb895aaae}`）。当当前被监测的任务管理器进程中 `TaskManagerDataLayer.dll` 报出 `0x8007139F` 错误时：
- **快速恢复路径（`native_fast`）**：监测器检验总 CPU 图表在原生错误发生后是否保持平直（`tail_spread == 0.0`）至少 10 秒。若得到视觉印证，立即触发事件留存与自动恢复，无需等待满 30 秒视觉阈值。
- **未印证防误触发守卫**：若原生错误发生后图表仍在波动或在 25 秒内未能满足连续 10 秒平直，该信号记录为“原生信号未得到视觉印证”（`chart_not_flat_for_10s`），不触发恢复。
- **视觉兜底与交叉核对**：原有的 30 秒视觉平线检测完整保留作为兜底安全网。每次事件在 `event.json`、`observation.json` 与离线分析报告中记录具体触发方式（`native_fast`、`visual` 或 `both`）、原生事件时间及视觉印证时长。冷却机制与防重复设计确保同一目标上的重复事件只恢复一次。

## 原生卡死特征记录（2026年10月26日）

轻量异常记录现已将任务管理器自身的 TraceLogging 提供程序 `Microsoft.Windows.Taskmgr`（`{2e635d8e-1107-4555-9319-32eeb895aaae}`，错误级 Level 2）与内核进程／线程启停事件合并到同一个循环 ETW 会话中，通过 `logman -pf providers.guid` 统一调度。缓冲区上限提升至 128 MB，可保留超过 2 小时的历史记录，远超 20 分钟覆盖底线。

离线分析新增原生特征与调用链提取：
- **原生错误提取**：在 `[覆盖起点, 确认]` 观察窗口内查找第一条来自 `TaskManagerDataLayer.dll` 且 `hresult=0x8007139F` 的 `FallbackError` 事件。记录精确的 QPC 与 UTC 时间戳、线程 ID、相对首次视觉候选的提前量，以及同线程 50 毫秒内的完整 WIL 调用链（源文件名、行号、failureType 与错误消息）。
- **进程与线程增减分析**：统计原生错误发生前 2 秒区间 `[-2, 0)` 内的进程与线程启动数、新启动进程的父子链与主要线程创建者，并与该错误前 `[-120, -20)` 秒内 50 个 2 秒对照窗口的中位数和最大值进行对比。
- **缺失原因核算**：若未记录到原生错误，报告明确注明“未记录到原生卡死特征”并区分具体原因：`uncovered`（事件前覆盖时长不足）、`blind`（发生在失明监测期间）或 `not_present`（完整覆盖但确实未出现该错误）。
- **自动累计 N1 判定**：每次事件自动判定是否符合 N1 准则（符合 `conforming`、不符合 `non_conforming` 或原因不可判定 `indeterminate`），并在 `n1-summary.json` 和 `status.json` 中累计历史计数。

## 恢复后导航重试与失明监测（2026 年 10 月 26 日）

任务管理器在故障恢复重启后，若初始导航失败（例如 WinUI 3 XAML 孤岛加载竞争导致 `cpu-not-found`），此前的监测器在 3 次初级重试用尽后会无限期停留在 `waiting` 状态。因未切回 CPU 页面，监测实际上处于失明状态（如 `restart-20261025-170806-531483` 事件中监测器在 `waiting` 持续约 22.5 小时，直到人工切页才发现总图已平满 71/71 像素并再次恢复）。现已解决该运行缺口：

- **只导航不重启的指数退避重试**：在状态为 `restarted_waiting_for_cpu_page` 且 `retry_exhausted` 后，监测器安排后台只导航重试，绝不重复重启任务管理器。重试采用指数退避（120 秒、300 秒、600 秒、1200 秒、1800 秒，之后每 1800 秒），并设每 60 分钟最多重试 4 次的上限防护。重试具备存活守卫：若目标 PID 已退出或 PID 变更，立即停止重试。
- **避免干扰前台用户**：重试前检查目标任务管理器是否处于前台，并核对用户在最近 10 秒内是否有系统输入操作（`GetLastInputInfo` 空闲时间 < 10000 毫秒）。若用户正在与任务管理器交互，本次导航自动推迟 60 秒，绝不抢占焦点或强行覆盖用户的切页操作。
- **托盘与状态可见的失明状态**：`status.json` 新增 `waiting_since`、`blind_seconds`、`blind_after_recovery` 与 `next_navigation_retry` 字段。当监测器处于 `waiting` 达到或超过 300 秒（5 分钟）时，状态窗口显示「监测失效」（英文 "Monitoring inactive"），托盘图标悬浮提示显示「监测失效（等待 CPU 页面）」（英文 "Monitoring inactive (waiting for CPU page)"）。
- **失明区间存入证据与离线分析判定**：完成或正在进行的失明时段记录进 `Observations`，并在 `observation.json` 中保存为 `blind_intervals`（记录起止时间、秒数及原因 `post_recovery_navigation_exhausted`）。若在失明区间后发生冻结事件，离线分析标记起点不可判定（`freeze_onset_indeterminate: true`），禁止将失明期作为正常对照，并在双语离线报告开头加入明确警示。
- **有上限的失败诊断与导航定位增强**：导航失败时（退出码 2 或 3），`Restore-CpuPage.ps1` 与 `TaskmgrRecovery.py` 在事件目录留存有上限的诊断：UIA 树摘要（`navigation-uia-tree.json`，最多 150 个元素）与仅包含任务管理器窗口的截图（`navigation-window.png`，仅抓取目标 HWND，绝不截取桌面或其他窗口）。同时增强了 `Restore-CpuPage.ps1`：在 `.MainWindowHandle` 无效时以 Win32 `FindWindowEx` 兜底查找窗口，补充本地化 CPU 别名（`中央处理器`、`Cpu`），并在 2.5 秒后重新激活性能选项卡以消除 XAML 页面初始路由时差。
- **总览流程图不改动理由**：顶层工作流架构仍为 `Observe` -> `Preserve incident` -> `Recover and analyse`。图中的“重启 + CPU”节点拓扑与证据结构未变，退避重试与失败诊断属于该节点内部的可靠性强化，因此 `docs/diagrams/` 流程图保持不变。

## 离线分析自动重试（2026-10-25）

自动分析失败后不再只留给手动处理。超时、等待 30 秒后 ETW 快照仍未保存，或退出码不是 0 或 2，都会再安排至多两次：第二次在 60 秒后、限时 300 秒，第三次再过 300 秒、限时 300 秒（第一次仍限时 120 秒）。退出码 2 表示保留的数据无法支持排行，不再重试。每次重试都把校验过的副本放进新的同级目录 `analysis-retry<n>-<事件目录>` 重新分析，日志写入事件目录下的 `analysis-attempt<n>.log`，不覆盖原始证据或之前的尝试。等待期间 `analysis-status.json` 显示 `retry_pending`，结束后列出每次尝试，`report` 指向成功的目录。解码器忙时，新事件改为排队（最多八个）并优先于延迟中的重试，不再标记为推迟。重试副本计入 ETW 存储预算。监测器退出后不再续跑待重试项；正在进行的尝试会在时限内结束。起因：10 月 24 日 32 个逻辑处理器全部满载时，一次分析在 120 秒时超时；负载回落后手动重跑 34 秒完成。检测与恢复不变；总览图展示的分析步骤没有变化，因此未改图。

## 运行可靠性与 DLL 基线（2026-10-25）

离线分析与起停生命周期中的运行缺口现已修复：
- **作业对象结束进程树**：每次离线分析尝试均放进配置了 `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` 的专用 Windows 作业对象（Job Object）。分析超时或监测器退出时，整个进程树（尤其是 `tracerpt.exe` 等子解码器）会被彻底结束，防止失控的子进程继续向事件目录写入。作业对象仅接管监测器启动的进程，绝不影响任务管理器、调试器或系统外部进程。
- **队列容量与退出取消审计**：新事件提交时立即写入 `analysis-status.json`（状态为 `queued`）。重试重新入队严格受 `MAX_QUEUED`（8项）容量限制；队列满额时记录为 `deferred` 并附带具体的人工重跑命令（`tools/process-incident.py <事件目录> --output <新目录>`）。正常停止（`close()`）时，所有未开始和等待重试的项目全部改写为 `cancelled` 并记录人工重跑命令。
- **阶段化错误分类与确定性失败防重试**：失败按阶段细分为快照未就绪（`snapshot`）、解码（`decode`）、压缩（`compress`）、分析（`analyze`）与超时（`timeout`），并在状态中记录阶段名称、详细原因及各阶段耗时。重试仅限于暂时性故障（负载超时、快照等待、解码超时）；确定性失败（包括数据无法支持排行的退出码 2、XML 字节超限、损坏的 ETL 或解析崩溃）绝不重试。第 2、3 次尝试在 300 秒总体限时内将解码时限放宽至 210 秒，并严格保留时限防线。
- **退出时序屏障与启动心跳核对**：单实例互斥量严格在分析线程及作业对象完全结束之后释放，杜绝旧进程退出期间新实例并发解码。`Stop.ps1` 在确认 `dump_running` 为 false 后发起正常停止，并等待至多 25 秒确认进程退出（超时如实提示，绝不强杀）；`Start.cmd` / `Start.ps1` 启动前通过互斥量检测已有实例避免静默退出，并在启动后核对 `status.json` 新心跳才返回成功。
- **目标 DLL 基线记录与变更标记**：监测器启动时读取 `C:\Windows\System32\TaskManagerDataLayer.dll` 的 SHA-256 哈希、PE 文件版本及修改时间，写入 `status.json` 的 `target_dll` 字段。若哈希相对基线发生改变，在状态中标记 `dll_changed: true` 供人工审查，不自动触发静态反汇编。

## 首次平线前后活动（2026-10-20）

新版离线报告分两段独立排行：**平线前**是最后正常观察到首次平线之间的短暂转变窗口 `(last_normal, first_candidate)`；**平线后**是等待确认期间的伴随活动 `[first_candidate, confirmed]`。恰在首次平线边界的事件只计入后段。边界是受采样与界面延迟影响的视觉观察，不是底层故障时刻。晚出现的进程不会因为确认期间活动较多而成为平线前候选。

每段分别给出时长、事件数、未解析计数、独立前三名，以及以最后正常观察为终点的连续正常对照。对照尽量等长；时长不足时保留实际时长和每秒速率。没有连续的最后正常样本时，平线前和正常对照不可用，后段使用 `(first_candidate, confirmed]`。所需覆盖缺失或丢事件仍禁止具名排行；缺失身份或对照不会补成虚构的零。

JSON schema 2 新增 `phases.before_first` 和 `phases.after_first`；顶层 `top` 现在**仅含平线前**，由 `top_scope` 标明。顶层 `event_counts` 仍覆盖整个观察窗口，由 `event_counts_scope` 说明。旧报告作为历史保留；用已有离线分析命令的 `--output` 指定新目录即可重算已有 XML，不覆盖原件。后续自动离线子进程会加载更新，无需重启监测器。本次只改变分析，检测、恢复和已配置记录预算不变。

## 证据复核与记录预算（2026-10-20）

[统一证据摘要](investigation-status.md#zh)区分历史已证实的重试缺陷、新 DLL 相同的局部控制流，以及尚未捕获的同次缓冲区到冻结完整来源链。它纠正固定 4 KiB 余量、必然假记录、线程死亡和进程崩溃等说法。新版静态比对不允许沿用旧调试地址，也不能证明后续视觉恢复的原因。下方较早日期的运行和验证内容作为历史记录保留。

[2026 年 10 月 21 日事件复核](flatline-incident-20261021.md#zh)记录了一次视觉平线及成功恢复、9549 真实内核与受控查询结果，以及 15 处 9549 地址特征的重读核对。该事件本身不能证明原生成因。

轻量记录新增结构化存储状态，包含按文件类型统计的保留字节、预算、磁盘可用空间、检查时间及阻断原因；现有状态标签区分预算耗尽与磁盘空间不足。默认预算仍为 2 GiB，可通过英文区命令中的参数显式指定 2～64 GiB 整数值，保存到本地偏好。确认无取证任务后正常停止，等到状态为已停止，再启动；后续启动沿用该设置。不会删除证据，记录阻断时自动恢复继续工作。

统计继续包含现有轻量记录目录和重启事件目录中的 ETL、XML、压缩及部分文件。数值是布防前快照，并非实时磁盘仪表或硬性空间预留；已运行的记录或解码可以超过软预算。至少 1 GiB 可用空间检查与 64 MiB 循环文件大小不变。扩容仅恢复之后的采集，无法补回过去漏采的事件。

## 当前运行与调查结案（2026-10-13）

所查 DLL 版本的重试计数缺陷已证实，可以提交工程升级处理。三层证据包括二进制控制流、原生函数机器码执行结果，以及历史聚合错误／冻结状态转储。本地缺陷调查至此结案；同一现场从缓冲区到冻结的完整地址来源仍未观测到。这不代表微软确认或 Windows 已修复。本次调查结束活体地址链采集；下方旧工具与说明仅为保留可复现性，不是继续采集的要求。

本工作站现已保存「只重启，不取证」偏好，并用 `Start.cmd` 运行：总图平直且分线程图仍变化持续 30 秒后，重启任务管理器并恢复 CPU 页面。此模式不挂 ProcDump/cdb 首报监测，自启动设置不变。当前策略优先于下方保留的历史取证模式和验证记录；程序仍保留主动选择取证模式的能力。

### 轻量异常记录更新

上一段描述较早的只重启基线。现在可选用「轻量事件记录」，在自动恢复旁独立运行一个 64 MiB 的进程／线程 ETW 循环会话，复用微软 `logman`／`tracerpt`。不向 Taskmgr 设置断点或注入代码，不采集命令行，不制造压测负载。容量上限**不保证固定的历史秒数**，目前没有证明唯一的触发应用。

先检查 `D:\TaskmgrFreezeCaptures\status.json` 的 `dump_running` 为 `false`，通过 `Stop.ps1` 正常停止，等待状态变为 `stopped`，再运行 `Start.cmd --light-etw`。保持只重启恢复模式；此选项启用后，模式标签改为「自动恢复，不抓转储」。选项保存到 `.local/preferences.ini`，之后普通 `Start.cmd` 仍会启用。关闭时先正常停止，再以 `Start.cmd --no-light-etw` 启动。登录自启动设置不变。原有状态窗口显示采集错误，`status.json` 的 `light_etw` 和 `incident_analysis` 提供详情；不安装新的界面或后台服务。

轻量记录会锁定为不抓转储的自动恢复；如需选择历史取证模式，先关闭此选项。托盘的「打开最近候选报告」可打开已有的最新本地报告，报告尚未生成时不可点击。

停止后的新鲜进程快照用于确认循环覆盖之后仍存活的父进程；快照缺失时，相应身份保持未知。只合并创建时间完全一致的身份，因此时间精度差异可能减少可解析范围。候选 JSON 还列出观察窗口内任意 10 毫秒区间的最大直接子进程新建数；这是突发活动指标，不是 Taskmgr 故障时刻或触发阈值。

触发视觉异常后，`restart-…` 新增 `observation.json`、选定图表 PNG、`trace-capture.json` 和 `process-trace/` 下的已停止原始 ETL、初始进程身份及会话元数据。内存图表最多保留 61 对。记录最后正常样本、首次水平候选、确认和恢复时间；这些是监测器的观察，**不是底层故障的精确时刻**。恢复前最多等待 ETW 保存两秒，保存迟到或失败均会记录，恢复继续。采集器顺序执行停止、保存和重新布防，记录中间缺口；自身退出清理最多等待 25 秒，发现未解决的旧会话归属时拒绝重复启动。

恢复之后，由一个有上限的离线解码任务生成 `incident-analysis.json` 和双语 `incident-analysis.md`，最多列出三个候选，按直接子进程启动数、再按自身线程启动数排序。保留进程实例和父链，已知与监测器有关的实例仅标记，不按程序名一律删除。报告列出实际观察时长、可用时的连续视觉正常对照、未知身份、事件丢失和覆盖范围。循环覆盖本身不使排行失效；但所需时段缺失或丢事件时不输出具名排行，身份历史被覆盖后不用旧快照强行补齐。父链不是调用栈。未完成或推迟分析会写入 `analysis-status.json`，原始 ETL 保留。失败的尝试会自动重试，见 2026-10-25 更新。

离线命令见英文区：第一个命令从 ETL 解码并分析，第二个仅利用已有 XML，向新目录生成报告，不依赖旧的 `query-trace.jsonl`。

解码沿用 90 秒／256 MiB XML 限额；自动任务上限 120 秒，另一解码器忙碌时推迟新报告。累计 ETL／XML 达到 2 GiB 或磁盘可用空间不足 1 GiB 时，暂停新建 ETW 会话；正在运行的循环会话或解码任务可能超过此软限额。旧证据不自动删除。失败仍保留自动恢复并在状态文件显示。CPU 实测必须说明覆盖哪些进程，不承诺零开销或通用扰动阈值。多次异常与正常对照，以及另行授权的应用停启实验可以加强候选证据；这些事件仍看不到 Taskmgr 的 NtQSI 返回值、缓冲长度、HRESULT 或同一现场完整的缓冲区到冻结链。

### 长时记录恢复更新（2026 年 10 月 14 日）

历史地址链测试只选用哈希完全匹配的旧版 DLL；系统文件已更新时，可从本机 Windows 组件库读取。没有匹配文件则明确记为跳过，不算新版本验证；产品的哈希和指令检查保持不变。不能未经另行核验，就把旧 RVA 或缺陷结论套用到更新后的 DLL。

前述 256 MiB XML 限额仍适用于历史调试器流程。轻量事件解码现在使用上限为 **1 GiB 的临时 XML**，开始前核对至少 1.5 GiB 可用空间，完整解码流以无损压缩的 `events.xml.gz` 保存。解码及压缩仍受 90 秒限制，自动任务仍受 120 秒限制。解析器扫描完整事件流，为身份解析保留所有进程生命周期，仅将观察／对照时段的线程事件保留在内存；记录扫描与选取数量，拒绝损坏、截断或超限输入。原始 ETL 不变，旧失败尝试保留。用英文区说明的 `--output` 参数向新的独立目录恢复，源文件副本经 SHA-256 核对，来源写入 `provenance.json`。报告新增正常对照的子进程启动数，便于与异常时段比较。

视觉连续性重置现在保存原因、最近历史及断开前最后正常观察。原因包括窗口／尺寸改变、CPU 页面不可用、图像无效、采样超时、采样间隔过长和恢复。断开前的样本仅作背景，不自动变成连续正常对照；旧事件没有这些审计记录，无法事后补造。

启动时，只有旧记录早于本次 Windows 启动，且对其准确 UUID 会话的只读查询明确报告不存在，才可解除旧“运行中”状态的阻塞。旧日志与 ETL 不改，核验写入 `ownership-resolution.json`。同次启动、仍活跃、记录损坏或无查询权限的会话继续保留为待处理，不猜测归属后停止。累计存储软限额也计入压缩和未完成输出。复用的微软工具及查询接口文档见英文区。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/overview.zh.dark.png">
  <img alt="轻量异常记录流程：循环进程线程事件与图表检测并行，有限等待保存观察记录及 ETL，恢复任务管理器后离线分析时间关联候选。只重启模式不挂调试器、不写转储。" src="diagrams/overview.zh.light.png">
</picture>
<!-- 较早的只重启模式图注：当前只重启流程：每 2 秒读取原生 CPU 图表，总图平直且分线程图变化持续 30 秒后，核对 Taskmgr，重启并恢复 CPU 页面；仅保留 event.json 重启记录，不挂调试器、不写转储。 -->
<!-- 历史取证模式图注，随旧运行记录保留：流程图：监测程序每 2 秒读取任务管理器的原生 CPU 图表；总图持续水平 30 秒且逻辑处理器曲线仍在变化时判为疑似冻结，否则不取证；核对目标确为 System32\Taskmgr.exe 后，ProcDump 把两份完整转储写入 D 盘 TaskmgrFreezeCaptures；两份都有效才重启任务管理器并回到 CPU 页，转储失败或存储超限则不重启。 -->

## 使用

- `Install.cmd`：允许一次管理员提示，安装 `TaskmgrFlatlineWatch` 计划任务并立即运行；以后此用户登录 15 秒后自动启动。
- `Start.cmd`：通过管理员提示手动运行，不安装计划任务。
- 托盘菜单可以查看状态或退出。关闭状态窗口只是隐藏，不会停止监测。
- 开机自启动开关：托盘菜单的「开机自启动」项和状态窗口里的勾选框，或 `Autostart.cmd on|off|status`（修改时需管理员确认）。只启用或禁用已注册的任务；正在运行的监测不受影响，关闭自启动后仍可用 `Start.cmd` 手动启动。2026-10-04 已关闭自启动。
- 只重启模式：托盘菜单或状态窗口里的「只重启，不取证」（重启监测后仍保留）。同样确认 30 秒后，直接重启任务管理器：不存图表 PNG、不写转储、不挂首报监测；打开此模式时已挂上的调试器会正常分离。每次重启只在 D 盘留下 `restart-YYYYMMDD-HHMMSS-ffffff\event.json`（时间、PID、重启结果）。重启失败照旧重试，同一窗口的冷却从十分钟缩短为 60 秒。
- `Stop.ps1`：正常停止当前监测。`Uninstall-Autostart.ps1`：只移除此安装的计划任务并停止监测，保留已有证据。
- 全新检出时先安装 Python 3.12，再运行 `Setup.cmd`。依赖版本固定在 `requirements-flatline.txt`。安装会从微软 Sysinternals 官网下载 ProcDump 并校验微软数字签名；Git 不分发 ProcDump 二进制文件。

## 自动检测

更新 2026-10-23：CPU 页面识别现在允许逻辑图宽度相差一像素，不再按固定区间取整分组。此前 32 张图中 24 张宽 101 像素、8 张宽 102 像素的布局会一直停在 `waiting`，无法进入确认和恢复。完整逻辑处理器数量与 80% 宽度一致性门槛保留；一致性现在指宽度属于相邻两种整数像素值。30 秒冻结判断不变。

10 月 23 日验证：127 项测试及 `compileall` 通过。修复后识别到了未改动的现场窗口；监测器重启后用 30.4 秒确认总图平直，随后自动恢复任务管理器，没有强制终止。CPU 页导航在第二次尝试成功，恢复 32 张图的正常采样，轻量记录继续运行。回执为现有证据目录中的 `restart-20261023-180302-722186/event.json`。这验证了本次视觉异常的恢复，不证明底层 Windows 原因。

更新 2026-10-19：下文的一像素容差已停用。非空总图最新的右侧 20% 必须完全水平，且在 30 秒确认期内保持完全相同的像素高度；任何一像素波动或高度变化都会重新计时，避免本次低负载误报。空图交叉验证不变。真实恒定负载仍可能满足视觉条件，轻微绘制噪声可能延迟恢复。

2026-10-16 更新：零值／空白总图以前因没有蓝色曲线而一直返回 `invalid`，无法开始确认。新增空图分支要求四边有实际绘制的边框、内部为均匀中性色、分线程图持续变化，而且独立 CPU 时间采样在 30 秒确认期间持续不低于 2%。无边框的空白截图、CPU 采样不可用、低负载或采集间断都会重置此分支。现有截图辅助进程每次采样读取英文区链接的 `GetSystemTimes`，无需增加进程、调试器、压测或性能计数器配置；首次读取仅建立基线。超过 64 个逻辑处理器时停用这项交叉校验，因为该 API 只覆盖调用线程所属的处理器组。状态与事件记录保留检测分支和独立 CPU 百分比。这仍是疑似显示不一致，不证明本次与历史 DLL 缺陷同源，也不证明某个应用导致故障。

2026-10-01 更新（取代下方保留的旧行为和验证记录）：十分钟冷却仅限制同一 PID、同一窗口的重复取证。重启后的新任务管理器再次冻结，视觉确认 30 秒后立即重新转储；两份完整转储校验成功后自动关闭并重启该任务管理器，恢复 CPU 逻辑处理器页面，不重启 Windows。受冷却限制时显示冷却状态和剩余秒数。十四项测试通过，包括新实例不受旧实例冷却阻挡，以及监测器重启后同一实例仍受冷却约束。管理员安装、完整转储与自动恢复已于 2026-09-29 至 30 日实测，尚未做系统重启或重新登录实测。本轮实时更新验收另记于项目本地调查笔记。

独立辅助进程每两秒枚举任务管理器的原生 `CvChartWindow` 控件，自动识别左侧顶部的 CPU 缩略图，以及数量与本机逻辑处理器一致的完整分线程图阵列。通过 `PrintWindow` 直接读取控件，无需手动框选、OCR、其他应用截图或上传。读取超过八秒，只终止本软件自己的辅助进程并恢复采集。

CPU 总图最新的右侧 20% 必须连续 30 秒保持同一高度的水平线，同时分线程图仍变化，允许一像素误差。这只能判为**疑似冻结**：真实负载总量恒定也可能满足视觉条件。整页静止不会触发转储。总图连续变化十秒后重新允许触发；每次取证之间还设有十分钟冷却。

任务管理器须运行在 **性能 → CPU → 逻辑处理器** 页面，图表控件处于绘制状态。被其他窗口遮挡时可直接读取；最小化、切到其他页面或关闭任务管理器时等待。本工具不会打开、切页、还原、重启或终止任务管理器。窗口布局变化后自动重新定位。当前颜色检测支持蓝色、青色 CPU 曲线；不支持的高对比度主题可能显示无法识别。

## D 盘证据

全部证据保存在 `D:\TaskmgrFreezeCaptures\YYYYMMDD-HHMMSS-ffffff`：

- 两份任务管理器全内存转储，使用 `procdump64 -r -ma`；第一份完成后间隔五秒再开始第二份。
- 内存历史中最多三个时间点的总图和分线程图 PNG。
- `event.json`：检测数值、时间、PID、控件区域和转储的实际成功或失败状态。
- ProcDump 输出日志。`D:\TaskmgrFreezeCaptures\status.json` 记录监测状态；程序退出后需注意其更新时间。

每次转储前核实目标程序为 Windows `System32\Taskmgr.exe`，并核对原始窗口身份。转储失败会明确记录，不当成成功。本软件不修改 Defender、驱动、CPU 设置或性能计数器配置。

D 盘剩余不足 10 GiB，或已有转储超过 50 GiB 时，暂停新增转储；正在进行的一次取证可能超过此软限额。不会自动删除旧证据。内存仅保留 31 组局部图表，不连续记录桌面。在转储期间退出，会允许当前取证线程完成。

## 聚合错误首报监测与查询追踪

每个任务管理器实例只挂一个调试器。默认由 ProcDump 等待第一条 `0x8007139F` 聚合错误报告，向 `origin-YYYYMMDD-HHMMSS-PID` 写一份完整转储，用 `procdump -cancel` 脱离，绝不强杀。

`Start.cmd --query-trace` 改用 cdb（WinDbg）代替 ProcDump，目录为 `origin-…-PID-trace`。在 `QueryProcessInformation` 中设只记录的断点，记下每次 NtQSI 返回状态和缓冲区长度，标记三次尝试全部失败却仍返回成功的查询，并遍历这类缓冲区的最后一条记录。遇到第一条 `0x8007139F` 报告时写出 `Taskmgr-origin.dmp` 并脱离。`query-trace.jsonl` 列出第三次成功、重试耗尽和其他错误，`origin.json` 保存计数。偏移只适用于 SHA-256 为 `829263f5…5dce` 的 `TaskManagerDataLayer.dll`；文件哈希不同或内存中代码不符时不设断点，改用 ProcDump。断点会拉长 NtQSI 调用间隔，计数不代表自然故障率。脱离时先清除断点、继续运行一秒，再用 `qd` 退出；在断点仍在时直接脱离，曾让测试进程以 `0x80000003` 退出。此模式运行时状态窗口显示「查询追踪」。

## 地址来源采集（可选）

以下为历史流程，自 2026-10-13 起退出本次调查。结案不再运行新的 20–60 分钟采集。

在管理员终端用 `.venv/Scripts/python.exe` 运行 `tools/capture-address-chain.py --pid <当前 PID> --minutes 20 --output D:/TaskmgrFreezeCaptures/address-chain-<唯一名称>`。输出目录必须是新目录且不含空格。程序核对 Taskmgr 路径、进程创建时间、DLL 哈希和断点指令，通过 `Stop.ps1` 正常停止原监测器，仅在调试器退出并分离后恢复原模式；正在转储时拒绝停止。不改变保存的偏好、自启动或系统设置。在本次采集目录创建 `stop.request` 可请求提前正常分离。

重试耗尽的查询获得包含实例身份的唯一编号，并保存原始缓冲区。此后才启用按地址筛选的断点：`ConvertFrom`、原生复制／移动／赋值的入口和返回、析构／默认构造、缓冲区释放、缓存交换、向量发布，以及 RVA `0x3E5CF` 的精确 Idle 冲突分支。采集器记录已完成的源到目标操作，并淘汰已析构或覆盖的地址；相同 PID/CreateTime 字段本身不构成来源证明。未知路径、异常内存或超出边界均记为本次未完成。密集跟踪上限为 120 秒、32 个存活跟踪对象和 4,096 个事件；原始缓冲区上限 8 MiB，cdb 日志上限 50 MiB。整体默认采集 20 分钟，最多 60 分钟。

命中精确冲突后保存完整转储，通过已有的两阶段握手分离。图表检测器在分离后重新开始观察；总图平直持续 30 秒且逻辑处理器图仍变化时，保存 PNG 和另一份转储。最后恢复原监测器，未完成的尝试也会恢复；调试器仍附加时禁止恢复。这种诊断会暂时暂停自动恢复并影响时序，采集计数不代表自然故障率。

用 Python 运行 `tools/audit-address-chain.py <采集目录>`，根据操作及生命周期重建地址来源，核对原始缓冲区哈希与冲突转储，生成 `audit.json` 和 `address-chain.tsv`。`address-events.jsonl`、`query-trace.jsonl`、`cdb.log`、生成的脚本和二进制缓冲区保留为原始证据。地址核对通过本身不能证明更新任务已停止，还须独立检查冲突及冻结后转储；工具会把整体验收保持为未完成，直到另行记录该调查结果。不会自动改写历史报告包。

### 进程与线程关联

当前离线分析采用 **Top Delta**，命令见英文区。新增 `thread-top-delta.tsv` 和 `thread-top-delta.json`：以宿主收到最后一次 NtQSI 返回标记为锚点，统计此前 0–10 毫秒闭区间内的**新建线程数**，每次异常最多输出三个进程实例。`--lookback-ms` 可设为大于零且不超过 10 的值；速率为计数除以窗口时长。每行保留 PID、创建时间、镜像路径（或可用名称）、查询类型和原始 QPC 边界。无法确认的身份单列数量，不合并成具名制造者；数据丢失时不排行，查询覆盖不全时明确报告。历史报告不覆盖。

查询时间是调试器宿主的接收时间，传输延迟没有测得上界，不能当成目标执行的微秒级精确时间。新建线程数不等于快照净增长，也不能证明应用责任；不声明通用 Churn 临界速率。重算 10 月 8 日的记录得到 12 行排行、覆盖 15 次异常，全是 `third_success`，没有三次失败仍返回 S_OK 的查询。不需要新开活体跟踪或压测。下方保留的 `--margin-ms` 接口与全活动候选输出仅适用于截至 2026-10-08 的历史分析器。

出现数据丢失或循环覆盖风险时，不输出具名候选。停止会话失败会重试至三次；若全部失败，应在管理员终端按英文部分命令，仅停止 `process-trace/session.json` 中记录的本任务会话。

在地址采集命令后加 `--process-events`，使用微软自带的 `logman` 和 `tracerpt` 记录进程／线程创建、退出事件。它创建唯一命名的临时 ETW 会话，保存初始进程路径、父进程和创建时间快照，仅停止自己创建的会话。不采集命令行，也不修改系统日志设置。循环 ETL 上限 64 MiB；离线 XML 解码上限为 90 秒、256 MiB。原始 ETL、脚本、日志及会话归属保存到 `process-trace/`；若清理失败，`capture.json` 会记录错误及该命名会话是否可能仍在运行。

采集后运行 `tools/correlate-process-trace.py <采集目录>`。`process-candidates.tsv` 列出每次异常查询附近的进程实例、路径、父 PID 及进程／线程变化；`process-correlation.json` 保留匹配事件和数据丢失检查。按创建时间和观测生命周期区分 PID 复用，无法确认的身份保留为未知。ETW 事件与查询接收时间均使用原始 QueryPerformanceCounter 计数，避开格式化时区歧义。查询时间是调试器宿主收到标记的时间，没有测得延迟上界。默认向两侧扩展 100 毫秒（可用 `--margin-ms` 设置为 0–1000），仅用于搜索；表格区分接收窗口内和仅落在扩展区的事件。这些只是时间关联候选，不能证明缓冲区增长贡献或应用责任，仍需重复对照实验与同次故障的完整地址链。丢事件、循环覆盖风险、解码错误和覆盖缺口都会明确报告。

## 验证与限制

运行 `tools\ci-local.ps1` 执行检测测试和语法检查。九项测试通过，覆盖正常波动、整页静止、总图平直但分线程变化、水平线高度变化、采样中断、无效图像、恢复后再次触发、拒绝非 Taskmgr 目标，以及使用模拟转储函数的完整取证调用流程。模拟测试不代表真实内存转储已经验证。已在本机 Windows 11 任务管理器的 32 个图表上验证原生读取。完整自动转储和登录启动需管理员安装后实测；首次启动尝试在 Windows 提权提示处被取消。尚未执行重启验证。本工具用于保留证据，不代表已确定或修复 Windows 故障根因。

来源：[微软 ProcDump 文档](https://learn.microsoft.com/en-us/sysinternals/downloads/procdump)、[微软 PrintWindow 文档](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-printwindow)。Python 依赖保留各自许可，安装后的发行包包含许可原文。
