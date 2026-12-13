The English version governs.

<a id="en"></a>

# In-memory exit-check patch experiment, 5 December 2026 (J22)

**English** · [中文](#zh)

## Question

Is the `QueryProcessInformation` retry-counter defect enough to cause the freeze? If a running Task Manager with only that defect corrected no longer freezes under the thread-churn recipe, the query fix alone is sufficient. If it still freezes with `0x8007139F`, the aggregation layer also needs a fix, and that is worth telling Microsoft. Status: tool and plan ready; no live run yet.

## The patch

- In both 9549 and 11 November 2026 (`384ee66e`), the loop exit block is `cmp r14d,3` / `jne <publish>`. The counter is 1 to 3 after a real success and 4 after three `STATUS_INFO_LENGTH_MISMATCH` results.
- The experiment changes the immediate from 3 to 4, one byte:
  - `df207283` (OS build 26300.10248): RVA `0x4F450` (function `0x4F280` + `0x1D0`)
  - `384ee66e`: RVA `0x4E604` (function `0x4E434` + `0x1D0`)
  - 9549: RVA `0x4BE78`
- After the change:
  - an exhausted query takes the existing failure branch, frees its buffer and returns `0x8007000E`;
  - a successful third call publishes its snapshot.
- This tests the diagnosis. It is not a supported fix, and Microsoft's fix may differ.

## Offline verification (done, 5 December 2026)

- `tools/verify-query-fix.py --apply-exit-patch` applies the byte in the isolated child before the controlled cases.
- Unpatched, both files give `DEFECTIVE_9549_CONFIRMED`. Patched, both give `PASS`:

  | Case | Unpatched | Patched |
  |---|---|---|
  | Success on second call | `S_OK`, 8192 bytes | `S_OK`, 8192 bytes |
  | Success on third call | `0x8007000E`, 0 bytes | `S_OK`, 8192 bytes |
  | Three mismatches | `S_OK`, 16384 bytes, ghost record | `0x8007000E`, 0 bytes |
  | Access denied on second call | `0x80070005` | `0x80070005` |

- `tools/patch-query-memory.py` was exercised end to end against an unelevated helper process that loaded the System32 DLL: status, apply, a second apply (no write), status, revert, status. Each step was read back.
- Not yet covered: a live elevated Task Manager. The tool needs an elevated shell, which this session did not have.

## Safety

- Only the target process's private copy of the code page changes. No file changes, and nothing is attached.
- Before writing, the tool requires all of the following, and refuses otherwise:
  - the module file is hashed and the function is located by public symbols;
  - the live function bytes equal the file bytes, except the patch byte;
  - the patch byte holds 3 or 4.
- The tool reads the byte back after every write. Every action is logged to `D:\TaskmgrFreezeCaptures\memory-patch\patch-log.jsonl` with the PID, process start time, SHA-256 and before/after state.
- Undo: `revert`, or restart Task Manager.
- The failure branch is already exercised about six times an hour in normal use (`ProcessDataSource2.cpp:821`), so returning `0x8007000E` more often is low risk. If Task Manager crashes, the watcher restarts it.
- The one-byte store races with other threads that may be running the code at the same moment. A concurrent call sees either the old or the new instruction. At most one query runs with the old behaviour.

## Procedure

Run from an elevated PowerShell in the repository. The watcher keeps running throughout, because it is the detector. Goal 2 tracking is gated on goal 1 and is not running on `384ee66e`, so goal 2 is not contaminated. The windows are still recorded below for the daily statistics.

1. **Check.** Run `status`. It should report `original`. The watcher's `status.json` should show `dump_running: false`.
2. **Control, unpatched (1 h).** Run `churn-stress.py --load threads --thread-workers 4 --thread-batch 64 --blocks 2 --block-minutes 30 --first load`. This gives a fresh baseline on `384ee66e` and build 26300.
3. **Patched (2 h).** In a second elevated window, start `patch-query-memory.py follow`. It patches the current instance and every instance the watcher restarts. Confirm `status` shows `patched`, then run the same churn command with `--blocks 4`.
4. **Natural use (48 h effective).** Leave `follow` running during ordinary use, then stop it with Ctrl+C and run `revert`.
5. **Analyse.** For every freeze in a patched window, check two things:
   - the PID was patched before its native error time, using `patch-log.jsonl` and the incident folder;
   - whether the freeze carries the `0x8007139F` chain.

```powershell
.\.venv\Scripts\python.exe tools\patch-query-memory.py status
.\.venv\Scripts\python.exe tools\churn-stress.py --load threads --thread-workers 4 --thread-batch 64 --blocks 2 --block-minutes 30 --first load
.\.venv\Scripts\python.exe tools\patch-query-memory.py follow          # second window, keep open
.\.venv\Scripts\python.exe tools\churn-stress.py --load threads --thread-workers 4 --thread-batch 64 --blocks 4 --block-minutes 30 --first load
.\.venv\Scripts\python.exe tools\patch-query-memory.py revert
```

## Decision rule

- **Query fix sufficient.** Patched load gives 0 freezes and 0 `0x8007139F` in 1 h, while the control gives at least 3. At the J17 rate of 9 an hour, 0 in an hour has probability about 0.01%. The natural phase then also gives 0 in 48 effective hours, against about 46 expected at the current 0.96 an hour.
- **Aggregation layer also needed.** A patched instance freezes with the `0x8007139F` chain. Record the native error time and conflict identity, then post a short follow-up to AA13rk15.
- **Different cause.** A patched instance freezes without `0x8007139F`. Treat it as a new lead, not as evidence about this defect.
- **Inconclusive.** The control gives fewer than 3 freezes in its hour. Repeat the control before drawing conclusions.

## Windows (fill in during the run)

| Phase | UTC start | UTC end | Evidence folder |
|---|---|---|---|
| Control 1 (unpatched) | `2026-12-13T00:14:17Z` | `2026-12-13T01:14:18Z` (+90 s settle) | `D:\TaskmgrFreezeCaptures\stress-20261213-001417` |
| Patched load (PID 69560) | `2026-12-13T01:15:51Z` | `2026-12-13T03:13:24Z` (interrupted ~2.5 min before block 3 quiet ended) | `D:\TaskmgrFreezeCaptures\stress-20261213-011551` |
| Control 2 (unpatched repeat) | `2026-12-13T03:19:28Z` | `2026-12-13T04:19:29Z` (+90 s settle) | `D:\TaskmgrFreezeCaptures\stress-20261213-031928` |
| Natural (48 h) | Not run (out of scope for 13 Dec run) | — | — |

## Result, 13 December 2026

- **Target:** `C:\Windows\System32\TaskManagerDataLayer.dll`, SHA-256 `df207283f42f4727439d75a3f97ed2d4f59b771333317dbb4935a8bd665d7170` (OS build 26300.10248), running in Task Manager PID `69560` (started `2026-12-12T23:28:06Z`). Pre-check `status` reported `original` at RVA `0x4f450`, and watcher `status.json` showed `state: normal`, `dump_running: false`, `native_coverage: ok`.
- **Control 1 (unpatched, 1 h):** `15,024,192` thread starts (`8,343.5/s`) in the 30 min load block, `0` freezes, `0` `0x8007139F` errors (`stress-20261213-001417\receipt.json`).
- **Patched load (2 h planned):** `follow` patched PID `69560` at `01:15:50Z` (`original` -> `patched`, `wrote: true`), confirmed by `status` at `01:15:51Z`. Both 30 min load blocks (`17,707,136` and `17,590,656` thread starts; `35,297,792` total across 1.0 h of load) and block 1 quiet (30 min) completed with `0` freezes and `0` `0x8007139F` errors (`stress-20261213-011551\progress.json`). An Orca restart at `03:13:24Z` stopped the runner ~2.5 min before block 3 quiet ended (so no final `receipt.json` was written).
- **Revert:** `revert` at `03:19:15Z` restored PID `69560` (`patched` -> `original`, `wrote: true`), confirmed `original` by `status` (`memory-patch\j22-20261213\05-revert.log`, `05-status-after.log`, `memory-patch\patch-log.jsonl`).
- **Control 2 (unpatched repeat, 1 h):** `18,180,736` thread starts (`10,098.4/s`) in the 30 min load block, `0` freezes, `0` `0x8007139F` errors (`stress-20261213-031928\receipt.json`). Across all phases PID `69560` stayed alive without restarts and the native listener remained active (`provider_event_count` rose from `8,924` to `83,589`).
- **Broader 26300.10248 context (since 9 December 2026):** `daily-monitoring.json` records `0` native `0x8007139F` errors on 10, 11, 12, and 13 December (`37.28` effective monitoring hours). The last native-triggered restart was `restart-20261209-022957-936523` (before `df207283` was written at `2026-12-09T05:00:54Z`). The 6 restarts on 11–12 December (`restart-20261211-*`, `restart-20261212-*`) were all `trigger_kind: visual` with no native `0x8007139F`; because clean restart-only mode saves no charts, whether those were real freezes is unknown.
- **Verdict:** **inconclusive: 10248 did not freeze under the J17 recipe unpatched.** Both unpatched controls gave `0` freezes (below the decision rule's minimum of 3), so a patched `0` cannot be read as "query fix sufficient". Hypothesis to investigate separately (not proved): on 26300.10248 the `QueryProcessInformation` defect remains, but the downstream freeze chain or its native error no longer triggers under the J17 thread-churn recipe.
- **Evidence:** `D:\TaskmgrFreezeCaptures\stress-20261213-001417`, `D:\TaskmgrFreezeCaptures\stress-20261213-011551`, `D:\TaskmgrFreezeCaptures\stress-20261213-031928`, `D:\TaskmgrFreezeCaptures\memory-patch\j22-20261213\`, `D:\TaskmgrFreezeCaptures\memory-patch\patch-log.jsonl`. The 48 h natural-use phase was not run.

---

<a id="zh"></a>

# 内存补丁验证实验（出口判断），2026 年 12 月 5 日（J22）

[English](#en) · **中文**

以英文为准。

## 问题

`QueryProcessInformation` 的重试计数缺陷，单独是否足以导致冻结？如果只修正这一处缺陷的运行中任务管理器，在线程增减配方下不再冻结，说明只修查询就够了。如果仍然出现带 `0x8007139F` 的冻结，说明聚合层也必须修，这一点值得补报微软。现状：工具和方案已就绪，尚未实机运行。

## 补丁

- 9549 和 2026-11-11 的 `384ee66e` 里，循环出口都是 `cmp r14d,3` / `jne <交出快照>`。真正成功时计数器为 1 到 3，三次 `STATUS_INFO_LENGTH_MISMATCH` 之后为 4。
- 实验把立即数从 3 改成 4，只改一个字节：
  - `df207283`（系统版本 26300.10248）：RVA `0x4F450`（函数 `0x4F280` + `0x1D0`）
  - `384ee66e`：RVA `0x4E604`（函数 `0x4E434` + `0x1D0`）
  - 9549：RVA `0x4BE78`
- 改后：
  - 三次全失败时走已有的失败分支，释放缓冲区，返回 `0x8007000E`；
  - 第三次成功时正常交出快照。
- 这是验证诊断用的，不是受支持的修复，微软的修法可能不同。

## 离线验证（已完成，2026-12-05）

- `tools/verify-query-fix.py --apply-exit-patch` 在隔离子进程里先打补丁，再跑受控用例。
- 不打补丁时，两个文件都是 `DEFECTIVE_9549_CONFIRMED`；打补丁后两个都是 `PASS`：

  | 用例 | 未打补丁 | 打补丁后 |
  |---|---|---|
  | 第二次成功 | `S_OK`，8192 字节 | `S_OK`，8192 字节 |
  | 第三次成功 | `0x8007000E`，0 字节 | `S_OK`，8192 字节 |
  | 三次长度不符 | `S_OK`，16384 字节，含幽灵记录 | `0x8007000E`，0 字节 |
  | 第二次拒绝访问 | `0x80070005` | `0x80070005` |

- `tools/patch-query-memory.py` 已对一个加载 System32 DLL 的普通权限辅助进程完整跑过：status、apply、再次 apply（不写入）、status、revert、status，每步都回读核对。
- 尚未覆盖：以管理员身份运行的真实任务管理器。工具需要管理员 shell，本会话没有。

## 安全性

- 只改目标进程私有的那份代码页。不改任何文件，不挂调试器。
- 写入前必须同时满足以下条件，否则拒绝：
  - 已对模块文件算哈希，并用公共符号定位到函数；
  - 运行中的函数字节与文件一致（补丁字节本身除外）；
  - 补丁字节为 3 或 4。
- 每次写入后回读。每个操作都记到 `D:\TaskmgrFreezeCaptures\memory-patch\patch-log.jsonl`，含 PID、进程启动时间、SHA-256 和前后状态。
- 还原：执行 `revert`，或重启任务管理器。
- 失败分支在日常使用中本来就每小时约走六次（`ProcessDataSource2.cpp:821`），所以多返回几次 `0x8007000E` 风险很低。万一任务管理器崩溃，监测器会把它重启。
- 写这一个字节时，其他线程可能正在执行这段代码。同时进行的那次调用看到的要么是旧指令、要么是新指令，最多一次查询仍按旧逻辑运行。

## 步骤

在仓库目录下用管理员 PowerShell 运行。监测器全程保持运行，因为它负责检测冻结。目标二的统计要等目标一通过才开始，在 `384ee66e` 上没有运行，所以不会被污染。下面仍然登记各时段，便于核对每日统计。

1. **检查。** 运行 `status`，应报 `original`；监测器的 `status.json` 里 `dump_running` 应为 false。
2. **对照组，不打补丁（1 小时）。** 运行 `churn-stress.py --load threads --thread-workers 4 --thread-batch 64 --blocks 2 --block-minutes 30 --first load`，在 `384ee66e` 和 26300 上重新取一份基线。
3. **打补丁（2 小时）。** 在第二个管理员窗口启动 `patch-query-memory.py follow`。它会给当前实例打补丁，监测器每重启一个新实例也会补上。确认 `status` 报 `patched` 后，把同一条压测命令改成 `--blocks 4` 运行。
4. **自然使用（有效 48 小时）。** 日常使用期间让 `follow` 一直开着，结束时按 Ctrl+C 停掉，再执行 `revert`。
5. **分析。** 打补丁时段内的每次冻结，核对两件事：
   - 该 PID 在原生错误时间之前已经打上补丁（对照 `patch-log.jsonl` 和事件目录）；
   - 这次冻结是否带 `0x8007139F` 错误链。

命令见英文部分的代码块。

## 判定规则

- **只修查询就够。** 打补丁后加压 1 小时，冻结和 `0x8007139F` 都是 0，而对照组至少 3 次。按 J17 每小时 9 次的速率，一小时 0 次的概率约 0.01%。之后的自然使用阶段在有效 48 小时内也是 0 次，而按当前每小时 0.96 次的速率应有约 46 次。
- **聚合层也要修。** 打过补丁的实例仍出现带 `0x8007139F` 错误链的冻结。记下原生错误时间和冲突身份，到 AA13rk15 补发一条简短评论。
- **另有原因。** 打过补丁的实例出现不带 `0x8007139F` 的冻结。当作新线索处理，不作为这个缺陷的证据。
- **无法判定。** 对照组一小时内冻结少于 3 次。先重跑对照组，再下结论。

## 时段登记

时段登记表见英文部分，运行时只在那里填写。

## 实机结果，2026 年 12 月 13 日

- **目标：** `C:\Windows\System32\TaskManagerDataLayer.dll`，SHA-256 `df207283f42f4727439d75a3f97ed2d4f59b771333317dbb4935a8bd665d7170`（系统版本 26300.10248），运行于任务管理器 PID `69560`（启动于 `2026-12-12T23:28:06Z`）。预检 `status` 报 RVA `0x4f450` 为 `original`，监测器 `status.json` 显示 `state: normal`、`dump_running: false`、`native_coverage: ok`。
- **对照组 1（未打补丁，1 小时）：** 30 分钟加压块完成 `15,024,192` 次线程启动（`8,343.5/s`），冻结 `0` 次，`0x8007139F` 为 `0` 次（`stress-20261213-001417\receipt.json`）。
- **打补丁加压（计划 2 小时）：** `follow` 于 `01:15:50Z` 对 PID `69560` 打补丁（`original` -> `patched`，`wrote: true`），`01:15:51Z` 的 `status` 确认。两个 30 分钟加压块（`17,707,136` 与 `17,590,656` 次线程启动，1.0 小时负载共 `35,297,792` 次）和 block 1 安静块（30 分钟）全部完成，冻结 `0` 次，`0x8007139F` 为 `0` 次（`stress-20261213-011551\progress.json`）。`03:13:24Z` Orca 重启中断了后台脚本，距 block 3 安静块结束差约 2.5 分钟（未生成最终 `receipt.json`）。
- **还原：** `03:19:15Z` 执行 `revert` 将 PID `69560` 还原（`patched` -> `original`，`wrote: true`），随后 `status` 确认为 `original`（`memory-patch\j22-20261213\05-revert.log`、`05-status-after.log`、`memory-patch\patch-log.jsonl`）。
- **对照组 2（未打补丁复测，1 小时）：** 30 分钟加压块完成 `18,180,736` 次线程启动（`10,098.4/s`），冻结 `0` 次，`0x8007139F` 为 `0` 次（`stress-20261213-031928\receipt.json`）。全程 PID `69560` 无重启，原生监听保持活跃（`provider_event_count` 从 `8,924` 增至 `83,589`）。
- **26300.10248 同期背景（自 12 月 9 日起）：** `daily-monitoring.json` 在 12 月 10、11、12、13 日（共 `37.28` 有效监测小时）记录到 `0` 次原生 `0x8007139F`。最近一次原生触发重启是 `restart-20261209-022957-936523`（早于 `df207283` 写入时间 `2026-12-09T05:00:54Z`）。12 月 11–12 日的 6 次重启（`restart-20261211-*`、`restart-20261212-*`）均为 `trigger_kind: visual` 且无原生 `0x8007139F`；由于干净仅重启模式不保存图表，这些是否为真冻结未知。
- **结论：** **无法判定：10248 未打补丁时在 J17 配方下未发生冻结（inconclusive: 10248 did not freeze under the J17 recipe unpatched）。** 两次未打补丁对照组均为 `0` 次冻结（低于判定规则的至少 3 次门槛），因此不能把打补丁后的 `0` 次解读为「只修查询就够」。待另行验证的假设（尚未证实）：26300.10248 上 `QueryProcessInformation` 缺陷仍在，但下游冻结链或其原生错误在 J17 线程增减配方下不再触发。
- **证据：** `D:\TaskmgrFreezeCaptures\stress-20261213-001417`、`D:\TaskmgrFreezeCaptures\stress-20261213-011551`、`D:\TaskmgrFreezeCaptures\stress-20261213-031928`、`D:\TaskmgrFreezeCaptures\memory-patch\j22-20261213\`、`D:\TaskmgrFreezeCaptures\memory-patch\patch-log.jsonl`。48 小时自然使用阶段本次未运行。
