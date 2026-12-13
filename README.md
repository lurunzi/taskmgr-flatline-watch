<a id="en"></a>

**English** · [中文](#zh)

English is the controlling version.

# Why Task Manager's total CPU chart freezes into a flat line

On Windows 11, Task Manager's big **total CPU** chart sometimes stops dead and draws a perfectly horizontal line, while the small per-core charts keep moving. It stays that way until Task Manager is restarted.

**The cause is an off-by-one retry counter.** The function in `TaskManagerDataLayer.dll` that takes the process snapshot treats "failed three times" as success and "succeeded on the third try" as failure. A failed snapshot can end in a "ghost process" with PID 0 and creation time 0. Further down it collides with the real Idle process (also PID 0), the CPU summary task fails with `0x8007139F` and never restarts, and the total chart keeps redrawing its last value. Only Microsoft can fix the DLL; the newest version, 26300.10248 (on this machine by 9 December 2026), still has the defect.

This repository is the watcher that found it: it detects each freeze, restarts only the frozen Task Manager, and keeps the evidence.

💡 Affected too? Upvote the Feedback Hub report so it gets escalated: [aka.ms/AA13rk15](https://aka.ms/AA13rk15).

| Figure (as of 5 December 2026) | Value |
|---|---|
| Judged freezes that carry error `0x8007139F` | **166 of 166** |
| Freezes in 1 hour of thread churn vs 1 hour of quiet | **9 : 1** |
| Everyday freeze rate on the new DLL (12 Nov – 4 Dec) | **0.93 per hour** |
| Automatic Task Manager restarts by the watcher | **491** |

One workstation: Windows 11 Pro 25H2, 32 logical processors. Four DLL versions (9278, 9549, 9974, 10248) all have the same defect. The live tally is in `D:\TaskmgrFreezeCaptures\status.json` and `n1-summary.json`.

## The short version: seven steps from churn to a flat line

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/chain.en.dark.png">
  <img alt="Seven-step chain: thread churn makes the snapshot too small three times; the off-by-one exit publishes the bad buffer; a PID 0 ghost record clashes with the real Idle process; 0x8007139F stops the summary task and the total chart goes flat. Side branch: a third-call success is silently dropped." src="docs/diagrams/chain.en.light.png">
</picture>

| # | Step | What happens | Evidence |
|---|---|---|---|
| 1 | Threads and processes churn | e.g. ~10,000 short-lived threads per second | Reproduced: 9 vs 1 freezes per hour |
| 2 | Snapshot size keeps changing | The kernel answers "buffer too small" (`0xC0000004`) three times in a row | Supported: association + reproduction |
| 3 | **Off by one** | Three failures are reported as `S_OK` and the bad buffer is published | **Confirmed**: Microsoft's own machine code executed |
| 4 | Ghost record enters the model | A record with PID 0 and CreateTime 0 | Confirmed, not every time (7 of 11) |
| 5 | Identity clash with Idle | Same PID 0, different birth time | Traced live once under a debugger (A7) |
| 6 | Error; summary task stops | `0x8007139F`; the async action stays in Error | In every judged freeze (166 / 166) |
| 7 | Total CPU chart goes flat | The last value is redrawn every second | Supported: dumps + heartbeat |

Step 3 is the defect. Not yet recorded together in one run: the address chain (step 5) and the error report itself (step 6), because a debugger changes the timing.

## How it works, layer by layer

You only need to know what a program, memory, a function and a loop are.

### 1. What you see

CPU usage is the share of an interval the CPU spent working. Task Manager samples once a second and scrolls the chart left. A real curve always wiggles; a perfectly level line means dozens of identical samples in a row, which practically never happens under real load. Here only the **total** chart and the figure beside it stop; the 32 per-core charts keep going. So the CPU and the drawing are fine: the logic that computes the *total* has stopped.

### 2. Processes, threads and the identity card

A process is a running program; its threads are the workers the CPU actually runs. Windows numbers each process with a PID, and PIDs are reused after a process exits. So Task Manager identifies a process by the pair **(PID, creation time)**: same number, different birth time means a different process.

One special member: the **System Idle Process** always has PID 0, and it has a real, non-zero creation time. Remember this; step 5 happens here.

### 3. How Task Manager gets the process list

Programs ask the kernel through `NtQuerySystemInformation`: "here is a buffer of N bytes, write every process and thread into it". The caller cannot know the size in advance. If the buffer is too small the kernel returns `0xC0000004` (`STATUS_INFO_LENGTH_MISMATCH`) with the size it needs now, and the caller allocates and tries again.

But the system keeps changing between calls: new threads appear, the snapshot grows, and the next call can be too small again. This is a classic **race condition**. Task Manager tries at most three times and rounds each allocation up to 4 KiB, leaving 0–4,095 spare bytes. After a mismatch, the buffer is not promised to hold a valid snapshot; it should be thrown away.

### 4. The defect: an off-by-one counter

Microsoft's source is not public, so the logic was read from the disassembly. Reconstructed pseudo-code (variable names are ours):

```c
attempt = 0
loop:
    old = attempt; attempt += 1      // keep the old value, then add 1
    if (old == 3) break              // three tries used up
    status = NtQuerySystemInformation(buf, ...)
    if (status == LENGTH_MISMATCH) { reallocate; goto loop }
    if (status is another error) return error
    break                            // success
if (attempt == 3) {                  // the exit check uses the wrong value
    free buf; return E_OUTOFMEMORY
}
publish buf; return S_OK
```

Work it through: when call *k* succeeds, `attempt` is *k* (1, 2 or 3). When all three calls mismatch, the loop notices `old == 3` only on its fourth pass, when `attempt` is already **4**. The exit check treats only 3 as failure, so:

| Outcome of the calls | `attempt` | Correct behaviour | Actual behaviour |
|---|---|---|---|
| Second call succeeds | 2 | `S_OK`, publish | `S_OK`, publish ✔ |
| Third call succeeds | 3 | `S_OK`, publish | `E_OUTOFMEMORY`, discarded ✘ **defect 2** |
| Three mismatches | 4 | error, publish nothing | `S_OK`, failed buffer published ✘ **defect 1** |

Both defects are one misalignment: a single `cmp r14d, 3` instruction. Defect 2 silently drops a snapshot about six times an hour even without a freeze (seen as `0x8007000E` at `ProcessDataSource2.cpp:821`). Defect 1 is the one that leads to the freeze.

### 5. How the ghost record runs into the real Idle

A snapshot is a chain of records, each saying "the next one starts N bytes further on". Parts of the buffer the kernel never wrote are usually zeros, and a block of zeros read as a record gives **PID 0, creation time 0**. In the real-kernel experiment 7 of 11 exhausted buffers ended this way.

The ghost record becomes an internal entity object and is copied and moved many times (A7 followed it through 18 generations). In `CreateAggregatorsForNewEntities` the program finds a PID 0 already present, the real Idle, with a different creation time. It reports `0x8007139F` (`ERROR_INVALID_STATE`, "the object is not in the correct state") at `aggregationdatamonitor.cpp:640`, through `:159`, to an exception at `Core.cpp:407`. Every freeze shows these five log events within 1 ms.

### 6. Why only the total stops while the program stays alive

Slow work runs as background **async actions** with a state: running, completed or Error. Nothing restarts an action after an error.

- Per-core data comes from processor counters and has nothing to do with the process list, so the small charts keep moving.
- The CPU summary depends on aggregating process data. A dump of a frozen instance shows its async action in Error and the summary pinned at `14.058286822726798`.
- The data model's update-cycle events (`UpdateStarted` / `UpdateFinalized`) kept arriving once a second in every freeze with heartbeat coverage.

No thread died and nothing crashed: one summary task failed and was never restarted. Restarting Task Manager starts it afresh.

### 7. Why thread churn forces it out

The snapshot holds one record per process plus about 80 bytes per thread. With ~830 processes and ~21,000 threads it is about 1.6 MB. The 4 KiB headroom covers only about 50 new threads (4,096 ÷ 80), so under ~10,000 new threads a second the few milliseconds between calls are enough to overflow it, and three mismatches in a row become far more likely. (Order-of-magnitude estimate; the gap between calls was not measured.)

The provoked experiment (J17) alternated 30-minute blocks: 4 child processes repeatedly created batches of 64 threads that exit at once.

| Block | Threads/s | Freezes |
|---|---|---|
| Quiet #0 | 0 | 1 |
| Load #1 | 10,772 | 6 |
| Quiet #2 | 0 | 0 |
| Load #3 | 10,837 | 3 |

If load and quiet had the same rate, each of the 10 freezes would land in either hour like a coin toss; 9 or more in the load hour has probability (10 + 1) / 2¹⁰ ≈ 1.1%. Churn raises the likelihood but is neither necessary nor sufficient: freezes also happen on a quiet machine.

## How it was proven

With no source code, no change to system files and no disruption to daily use, five independent methods each answered one question.

1. **Controlled execution: is the function really defective?** `tools/verify-query-fix.py` loads the real system DLL in an isolated child process, finds `QueryProcessInformation` through Microsoft's public symbols, swaps the import-table slot of `NtQuerySystemInformation` for a scripted fake kernel ("mismatch, mismatch, success" and so on) and runs Microsoft's original machine code. Same result on 9278, 9549 and 9974.
2. **Native logs: does every freeze carry the same signature?** Task Manager ships its own ETW provider, `Microsoft.Windows.Taskmgr`, which reports failures with file, line and HRESULT. Subscribed in real time, it shows the `0x8007139F` chain about 9–29 s (median 13.8 s) before the flat line is visible, in 166 of 166 judged freezes.
3. **Debugger address chain: does the bad data really reach the clash?** A7 set breakpoints at 15 byte-verified sites. In 11 minutes it saw 392 normal queries, 217 wrongly rejected third-call successes and 1 exhausted query; that one ghost object hit the conflict branch 16 s later, and the instance froze.
4. **Statistics and provocation: what triggers it?** Process starts before each error were compared with control windows, then `tools/churn-stress.py` alternated load and quiet (layer 7).
5. **One-byte patch: is fixing this one spot enough?** (J22, in progress.) `tools/patch-query-memory.py` changes the immediate in that instruction from 3 to 4, only in a running Task Manager's private memory: no file change, no debugger. Offline it already passes all controlled cases. Decision rule: 0 freezes in 1 hour of patched load, while the unpatched control gives at least 3, means the query fix alone is enough. See the [J22 plan](docs/memory-patch-experiment-20261205.md).

## Claims that turned out wrong

These corrections are part of the lesson.

- **"A fixed 4 KiB reserve on failure."** Wrong: allocation rounds up to a 4 KiB boundary, so the headroom varies from 0 to 4,095 bytes.
- **"Every exhausted query yields a ghost record."** Wrong: 7 of 11 did; live query Q456 ended in a non-zero PID.
- **"The update thread dies, or Task Manager crashes."** Wrong: one async action fails while the data model keeps cycling; the dumps are error-site dumps, not crash dumps.
- **"The window before the first flat sample precedes the freeze."** Wrong: the visual detector flags a candidate 11–14 s after the line goes flat, so analysis is now anchored on the native error time.
- **"A particular application causes it."** Not supported: companion-process rankings show only association in time.
- **"`0x8007139F` appears only in freezes."** No longer strictly true: since 9 November it appeared 14 times without the chart staying flat for 10 s. These have not been analysed yet, so the safe wording is "every freeze carries `0x8007139F`".

## What the watcher does

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/overview.en.dark.png">
  <img alt="Watcher workflow: native ETW error and chart detection run side by side; on a confirmed freeze it preserves the incident, restarts only that Task Manager, returns to the CPU page and analyses offline." src="docs/diagrams/overview.en.light.png">
</picture>

- **Native detection (primary):** a real-time subscription to `Microsoft.Windows.Taskmgr`. When `0x8007139F` arrives and the total chart has been flat for 10 s, recovery starts.
- **Visual detection (fallback):** every 2 s it captures only Task Manager's chart controls with `PrintWindow` (never the desktop) and measures the blue curve. A freeze needs the newest 20% of the total chart unchanged for 30 s while the core charts move. A line at the very bottom also needs the native error or the system CPU counter as corroboration, so an idle machine is not mistaken for a freeze.
- **Recovery:** close and relaunch only the frozen Task Manager, navigate back to Performance > CPU, and check all logical-processor charts are there. Windows is never restarted.
- **Keeping watch:** start at logon, return to the CPU page with backoff, restore a minimized window while the user is idle, alert when the provider or heartbeat goes silent.
- **Evidence:** optional circular ETW trace, load probe, dumps and offline analysis per incident in `D:\TaskmgrFreezeCaptures`. The **clean restart-only** mode keeps just `event.json` per incident. Evidence is never deleted automatically.
- **Waiting for Microsoft's fix:** when Windows Update replaces the DLL, the controlled execution reruns by itself (goal 1). On a fixed file it then tracks 14 days and 150 effective hours with zero `0x8007139F` and zero flat lines (goal 2) before the owner retires the watcher (goal 3).

## Using it

- First run on a fresh checkout: install Python 3.12 and run `Setup.cmd` (pinned dependencies; downloads Microsoft's signed ProcDump and checks its signature).
- `Install.cmd`: one administrator approval registers the `TaskmgrFlatlineWatch` scheduled task and starts it. `Autostart.cmd on|off|status` switches start at logon; `Start.cmd` runs it by hand.
- Keep Task Manager on **Performance > CPU**; setting its default start page to Performance avoids navigation after each restart.
- The tray menu shows status, the logon switch, **Restart only, no evidence**, and exit. `clean_restart=true` in `.local/preferences.ini` (or `--clean-restart`) keeps only detection, restart and return to the CPU page.
- `Stop.ps1` stops it gracefully (it waits while a dump is being written); `Uninstall-Autostart.ps1` removes the task. Evidence is kept.
- Check the defect on your own DLL (no admin, nothing running is touched):

```powershell
.\.venv\Scripts\python.exe tools\verify-query-fix.py
.\.venv\Scripts\python.exe tools\verify-query-fix.py --apply-exit-patch --dll <path-to-dll> --output <output-dir>
```

- Tests: `tools\ci-local.ps1` (unit tests, `compileall`, repository policy checks).

## Status and open items

- **Unresolved upstream.** Reported as [AA13rk15](https://aka.ms/AA13rk15) on 4 October 2026; corrected material posted on 5 December 2026. Goal 1 on 9974 and 10248: FAIL (both defects remain). Goal 2: not started. Since the 9 December 2026 update, the defect still fires but no freeze has followed ([details](docs/investigation-status.md)).
- **J22 live run:** the unpatched control phase started on 5 December 2026; the patched phase and the 48-hour natural phase have not run yet.
- **14 native errors outside a freeze** since 9 November need checking one by one.
- **Higher freeze rate since 25 November** (about 0.43 → 1.18 per hour): cause not analysed.
- **Limits:** one machine; the ghost-record-to-clash path was traced live once, under a debugger; ETW records thread starts, not exits; the headroom arithmetic in layer 7 is an estimate.

## Further reading

- [Full investigation report](docs/investigation-report-20261101.md) and [one-page summary](docs/summary-20261101.md) (1 November 2026)
- [Roadmap and definition of done](docs/roadmap.md) · [Investigation status](docs/investigation-status.md)
- [A7 live address chain](docs/a7-lineage-20261101.md) · [Cross-incident table](docs/cross-incident-20261101.md) · [Provoked reproduction](docs/stress-reproduction-20261101.md)
- [J22 one-byte patch experiment](docs/memory-patch-experiment-20261205.md) · [First incident write-up](docs/flatline-incident-20261021.md)
- [Change log and detailed operating notes](docs/changelog.md): every change since 29 September 2026, the former README

## Glossary

| Term | Meaning |
|---|---|
| Flatline | The freeze in which the total CPU chart becomes a horizontal line. |
| DLL | Windows' shared library file; here `TaskManagerDataLayer.dll`. |
| RVA | An instruction's offset from where the DLL was loaded; stable across runs. |
| Public symbols / PDB | Files Microsoft publishes that map function names to addresses. |
| NTSTATUS / HRESULT | Two 32-bit result-code schemes: `0xC0000004` length mismatch; `S_OK` success; `0x8007000E` out of memory; `0x8007139F` invalid state; `0x80070005` access denied. |
| ETW / TraceLogging | Windows' built-in low-overhead event logging, and one self-describing format for it. |
| Dump | A copy of a process's memory at one moment, for offline debugging. |
| Heartbeat | The start and end events of each data-model update cycle. |
| N1 tally | The count of judged freezes that carry `0x8007139F` before the flat line appears. |
| A7 / J17 / J22 | Roadmap items: live address-chain trace / provoked reproduction / one-byte patch experiment. |

## Origin and license

A personal diagnostic extension of [ScreenWatcher](https://github.com/bigzeze/ScreenWatcher) (MIT), based on commit `e10fcd2`; the upstream license, source and icon attribution are kept, and the original README is unchanged in [`UPSTREAM-README.md`](UPSTREAM-README.md). The detector, capture and recovery workflow were added with AI collaborators. The pseudo-code and the layer 7 arithmetic are explanations built from the disassembly and the recorded data, not Microsoft source.

---

<a id="zh"></a>

[English](#en) · **中文**

以英文为准。

# 任务管理器总 CPU 图为什么会冻成一条直线

在 Windows 11 上，任务管理器那张大的**总 CPU** 图有时会突然停住，画成一条完全水平的直线，而下面各个逻辑处理器的小图照常跳动。直到重启任务管理器才恢复。

**原因是一个差一的重试计数器。** `TaskManagerDataLayer.dll` 里负责取进程快照的函数，把"失败了三次"当成成功，把"第三次才成功"当成失败。失败的快照末尾可能出现一条 PID 为 0、创建时间为 0 的"幽灵进程"。它在下游和真正的空闲进程（Idle，PID 也是 0）撞车，CPU 汇总任务以 `0x8007139F` 失败且不再重启，总图便一直重画最后一个值。只有微软能修这个 DLL；最新的 26300.10248 版（2026-12-09 前已装到本机）仍有同样缺陷。

本仓库就是找出这个问题的监测程序：发现每一次冻结，只重启那个冻住的任务管理器，并保留证据。

💡 也遇到了？请在反馈中心为该报告点赞，帮助加快处理：[aka.ms/AA13rk15](https://aka.ms/AA13rk15)。

| 数字（截至 2026-12-05） | 值 |
|---|---|
| 判定为冻结且带 `0x8007139F` 错误的次数 | **166 / 166** |
| 1 小时线程翻腾 vs 1 小时安静下的冻结次数 | **9 : 1** |
| 新 DLL 上日常冻结频率（11-12 至 12-04） | **每小时 0.93 次** |
| 监测程序自动重启任务管理器次数 | **491** |

单台工作站：Windows 11 Pro 25H2，32 个逻辑处理器。四个 DLL 版本（9278、9549、9974、10248）缺陷相同。实时统计见 `D:\TaskmgrFreezeCaptures\status.json` 与 `n1-summary.json`。

## 简明版：从线程翻腾到一条直线的七步

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/chain.zh.dark.png">
  <img alt="七步链：线程翻腾使快照连续三次不够大；出口判断差一，发布坏缓冲区；PID 0 幽灵记录与真正的 Idle 进程冲突；0x8007139F 让汇总任务停止，总图变直线。旁支：第三次成功被静默丢弃。" src="docs/diagrams/chain.zh.light.png">
</picture>

| # | 环节 | 发生了什么 | 证据强度 |
|---|---|---|---|
| 1 | 线程和进程大量增减 | 如每秒约 10,000 个短命线程 | 已复现：每小时 9 次 vs 1 次 |
| 2 | 快照大小不停变化 | 内核连续三次回答"缓冲区太小"（`0xC0000004`） | 有支持：时间关联 + 复现 |
| 3 | **差一错误** | 三次失败被报成 `S_OK`，坏缓冲区被发布 | **已证实**：直接执行了微软原版机器码 |
| 4 | 幽灵记录进入数据模型 | 一条 PID 0、创建时间 0 的记录 | 已证实，但不是每次（11 次中 7 次） |
| 5 | 与 Idle 身份冲突 | 同为 PID 0，出生时间不同 | 调试器下现场追踪到一次（A7） |
| 6 | 报错；汇总任务停止 | `0x8007139F`；异步操作停在 Error | 每次判定的冻结都有（166 / 166） |
| 7 | 总 CPU 图变平 | 每秒重画最后一个值 | 有支持：转储 + 心跳 |

第 3 步就是缺陷本身。尚未在同一次运行里同时记录到：地址链（第 5 步）和错误报告本身（第 6 步），因为挂调试器会改变时序。

## 逐层讲解

只需要知道程序、内存、函数和循环是什么。

### 1. 你看到的现象

CPU 使用率是一段时间里 CPU 在干活的比例。任务管理器每秒采样一次，图表向左滚动。真实曲线总在抖动；完全水平的线意味着连续几十个采样一模一样，在真实负载下几乎不可能。这里停住的只有**总**图和旁边的数字，32 张逻辑处理器小图照常走。所以 CPU 和绘图都没问题，停下的是计算**总量**的逻辑。

### 2. 进程、线程与"身份证"

进程是正在运行的程序；线程是 CPU 实际执行的"工人"。Windows 给每个进程编号 PID，进程退出后编号会被复用。所以任务管理器用 **(PID, 创建时间)** 这一对来认人：同号不同出生时间，就是不同的进程。

有个特殊成员：**系统空闲进程**（System Idle Process）的 PID 永远是 0，它有真实的、非零的创建时间。记住这一点，第 5 步就发生在这里。

### 3. 任务管理器怎么拿到进程列表

程序通过 `NtQuerySystemInformation` 问内核："这里有一块 N 字节的缓冲区，把所有进程和线程写进来。"调用方事先不知道需要多大。缓冲区太小，内核就返回 `0xC0000004`（`STATUS_INFO_LENGTH_MISMATCH`）并告知现在需要多少，调用方重新分配再试。

但两次调用之间系统一直在变：新线程出生，快照变大，下一次又可能不够。这是典型的**竞态条件**。任务管理器最多试三次，每次分配向上取整到 4 KiB，留出 0–4,095 字节余量。长度不匹配之后，缓冲区里的内容不保证是有效快照，应当丢弃。

### 4. 缺陷：差一的计数器

微软源码不公开，逻辑是从反汇编读出来的。重建的伪代码（变量名是我们起的）：

```c
attempt = 0
loop:
    old = attempt; attempt += 1      // 先记下旧值，再加 1
    if (old == 3) break              // 三次机会用完
    status = NtQuerySystemInformation(buf, ...)
    if (status == LENGTH_MISMATCH) { 重新分配; goto loop }
    if (status 是其他错误) return 错误
    break                            // 成功
if (attempt == 3) {                  // 出口判断用错了值
    释放 buf; return E_OUTOFMEMORY
}
发布 buf; return S_OK
```

手算一遍：第 *k* 次调用成功时，`attempt` 等于 *k*（1、2 或 3）。三次都不匹配时，循环要到第四次经过循环头才发现 `old == 3`，此时 `attempt` 已经是 **4**。出口判断只把 3 当失败，于是：

| 调用结果 | `attempt` | 正确行为 | 实际行为 |
|---|---|---|---|
| 第二次成功 | 2 | `S_OK`，发布 | `S_OK`，发布 ✔ |
| 第三次成功 | 3 | `S_OK`，发布 | `E_OUTOFMEMORY`，丢弃 ✘ **缺陷 2** |
| 三次都不匹配 | 4 | 报错，不发布 | `S_OK`，发布失败的缓冲区 ✘ **缺陷 1** |

两个缺陷是同一处错位：一条 `cmp r14d, 3` 指令。缺陷 2 即使不冻结，平时每小时也会悄悄丢掉约 6 次快照（表现为 `ProcessDataSource2.cpp:821` 处的 `0x8007000E`）。导致冻结的是缺陷 1。

### 5. 幽灵记录怎样撞上真正的 Idle

快照是一串记录，每条开头写着"下一条在 N 字节之后"。内核没写到的部分通常全是 0，把一块 0 当成记录读，就得到 **PID 0、创建时间 0**。真实内核实验里，11 个耗尽的缓冲区有 7 个以这种记录结尾。

幽灵记录被转换成内部实体对象，又被复制、移动多次（A7 跟踪了 18 代）。到了 `CreateAggregatorsForNewEntities`，程序发现已经有一个 PID 0，即真正的 Idle，但创建时间不同。于是在 `aggregationdatamonitor.cpp:640` 报 `0x8007139F`（`ERROR_INVALID_STATE`，"对象状态不对，无法执行该操作"），经 `:159` 传到 `Core.cpp:407` 变成异常。每次冻结都在 1 毫秒内出现这 5 条日志事件。

### 6. 为什么只有总图停、程序却没死

慢活放在后台**异步操作**里跑，异步操作有状态：运行中、完成或 Error。出错之后没有任何东西重新启动它。

- 各核数据来自处理器计数器，跟进程列表无关，所以小图照走。
- CPU 汇总依赖对进程数据的聚合。冻结实例的转储显示，它的异步操作处于 Error，汇总值钉在 `14.058286822726798`。
- 在有心跳覆盖的每一次冻结里，数据模型的更新周期事件（`UpdateStarted` / `UpdateFinalized`）都照常每秒到来。

没有线程死掉，也没有崩溃：只是一个汇总任务失败后再没重启。重启任务管理器会让它重新开始。

### 7. 为什么线程翻腾会把它逼出来

快照里每个进程一条记录，每个线程约 80 字节。约 830 个进程、21,000 个线程时，快照约 1.6 MB。4 KiB 余量只够大约 50 个新线程（4,096 ÷ 80），所以每秒新增约 10,000 个线程时，两次调用之间几毫秒就足以超出，连续三次不匹配的概率大大上升。（这是数量级估算；调用间隔没有实测。）

诱发实验（J17）以 30 分钟为一段交替：4 个子进程反复成批创建 64 个立即退出的线程。

| 时段 | 每秒线程数 | 冻结次数 |
|---|---|---|
| 安静 #0 | 0 | 1 |
| 负载 #1 | 10,772 | 6 |
| 安静 #2 | 0 | 0 |
| 负载 #3 | 10,837 | 3 |

如果负载和安静时频率相同，10 次冻结各自落在哪一小时就像抛硬币；负载小时占 9 次及以上的概率是 (10 + 1) / 2¹⁰ ≈ 1.1%。翻腾提高了概率，但既不必要也不充分：安静的机器上也会冻结。

## 怎么证明的

不看源码、不改系统文件、不打扰日常使用，用五种相互独立的方法，各回答一个问题。

1. **受控执行：这个函数真的有缺陷吗？** `tools/verify-query-fix.py` 在隔离的子进程里加载真实系统 DLL，借微软公共符号找到 `QueryProcessInformation`，把导入表里 `NtQuerySystemInformation` 的槽位换成按脚本应答的假内核（"不匹配、不匹配、成功"等），然后直接执行微软原版机器码。9278、9549、9974 结果一致。
2. **原生日志：每次冻结都带同一特征吗？** 任务管理器自带 ETW 提供程序 `Microsoft.Windows.Taskmgr`，出错时会报文件、行号和 HRESULT。实时订阅它，能在直线出现前约 9–29 秒（中位数 13.8 秒）看到 `0x8007139F` 调用链，166 次判定的冻结无一例外。
3. **调试器地址链：坏数据真的走到冲突处了吗？** A7 在 15 个逐字节核对过的位置下断点。11 分钟里看到 392 次正常查询、217 次被错误拒绝的第三次成功、1 次耗尽查询；正是那一个幽灵对象 16 秒后进入冲突分支，该实例随即冻结。
4. **统计与诱发：是什么触发的？** 先把每次报错前的进程启动与对照窗口比较，再用 `tools/churn-stress.py` 交替负载与安静（第 7 层）。
5. **一字节补丁：只修这一处够不够？**（J22，进行中）`tools/patch-query-memory.py` 只在运行中任务管理器的私有内存里把那条指令的立即数从 3 改成 4：不改文件、不挂调试器。离线受控用例已全部通过。判定规则：打补丁后 1 小时负载 0 次冻结、而未打补丁的对照至少 3 次，就说明只修查询就够了。见 [J22 实验计划](docs/memory-patch-experiment-20261205.md#zh)。

## 后来被推翻的说法

这些更正本身也是教训的一部分。

- **"失败时固定预留 4 KiB"**：错。分配是向上取整到 4 KiB 边界，余量在 0 到 4,095 字节之间变化。
- **"每次耗尽查询都会产生幽灵记录"**：错。11 次中 7 次；现场查询 Q456 结尾是非零 PID。
- **"更新线程死了，或任务管理器崩溃了"**：错。只是一个异步操作失败，数据模型照常循环；转储是出错点转储，不是崩溃转储。
- **"第一个平线采样之前的时间窗在冻结之前"**：错。视觉检测在线变平 11–14 秒后才标记候选，因此分析改为以原生错误时间为锚点。
- **"某个特定应用导致冻结"**：没有依据。伴随进程排行只说明时间上相关。
- **"`0x8007139F` 只在冻结时出现"**：严格说已不成立。11-09 以来有 14 次出现时图表没有持续平 10 秒。这些尚未逐一分析，稳妥的说法是"每次冻结都带 `0x8007139F`"。

## 监测程序做什么

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/overview.zh.dark.png">
  <img alt="监测流程：原生 ETW 错误与图表检测并行；确认冻结后保留现场，只重启该任务管理器，切回 CPU 页并离线分析。" src="docs/diagrams/overview.zh.light.png">
</picture>

- **原生检测（主路径）**：实时订阅 `Microsoft.Windows.Taskmgr`。收到 `0x8007139F` 且总图已平 10 秒，立即开始恢复。
- **视觉检测（兜底）**：每 2 秒用 `PrintWindow` 只抓任务管理器的图表控件（从不截桌面），测量蓝色曲线。总图最新 20% 连续 30 秒不变、而各核小图在动，才算冻结。贴底的直线还需原生错误或系统 CPU 计数器佐证，免得把真正空闲误判为冻结。
- **恢复**：只关闭并重新打开冻住的那个任务管理器，自动切回"性能 > CPU"，确认所有逻辑处理器图都在。从不重启 Windows。
- **持续值守**：登录自启；离开 CPU 页时按退避切回；用户空闲时还原最小化窗口；提供程序或心跳沉默时告警。
- **证据**：每次事件可选保存循环 ETW、负载探针、转储并离线分析，放在 `D:\TaskmgrFreezeCaptures`。**纯重启模式**每次只留 `event.json`。证据从不自动删除。
- **等微软修复**：Windows 更新替换 DLL 后自动重跑受控执行（目标一）；在修好的文件上再跟踪 14 天、150 有效小时内零 `0x8007139F`、零平线（目标二），之后由负责人决定退役监测程序（目标三）。

## 使用方法

- 新克隆首次运行：安装 Python 3.12，运行 `Setup.cmd`（依赖已锁版本；会从官方下载微软签名的 ProcDump 并校验签名）。
- `Install.cmd`：一次管理员授权，注册 `TaskmgrFlatlineWatch` 计划任务并启动。`Autostart.cmd on|off|status` 切换登录自启；`Start.cmd` 手动运行。
- 任务管理器停在**性能 > CPU**；把默认启动页设为"性能"，每次重启后就不用再导航。
- 托盘菜单：状态、登录自启开关、**只重启，不留证据**、退出。`.local/preferences.ini` 里设 `clean_restart=true`（或用 `--clean-restart` 启动）只保留检测、重启和切回 CPU 页。
- `Stop.ps1` 正常停止（正在写转储时会等待）；`Uninstall-Autostart.ps1` 删除计划任务。证据保留。
- 在你自己的 DLL 上检查缺陷（无需管理员，不碰正在运行的程序）：

```powershell
.\.venv\Scripts\python.exe tools\verify-query-fix.py
.\.venv\Scripts\python.exe tools\verify-query-fix.py --apply-exit-patch --dll <DLL路径> --output <输出目录>
```

- 测试：`tools\ci-local.ps1`（单元测试、`compileall`、仓库规则检查）。

## 现状与未决事项

- **上游未修复。** 2026-10-04 以 [AA13rk15](https://aka.ms/AA13rk15) 上报；2026-12-05 补交了更正材料。9974 和 10248 上目标一：未通过（两个缺陷都在）。目标二：未开始。2026-12-09 更新之后，缺陷照样触发，但再没有引起冻结（[详情](docs/investigation-status.md#zh)）。
- **J22 现场运行**：未打补丁的对照阶段已于 2026-12-05 开始；打补丁阶段和 48 小时自然阶段尚未进行。
- **11-09 以来 14 次冻结之外的原生错误**需要逐一核查。
- **11-25 起冻结频率升高**（约每小时 0.43 → 1.18 次）：原因未分析。
- **局限**：只有一台机器；"幽灵记录 → 冲突"只在调试器下现场追踪到一次；ETW 记录线程启动而不记录退出；第 7 层的余量算术是估算。

## 延伸阅读

- [完整调查报告](docs/investigation-report-20261101.md#zh)与[一页总报告](docs/summary-20261101.md#zh)（2026-11-01）
- [路线图与完成标准](docs/roadmap.md#zh) · [调查状态](docs/investigation-status.md#zh)
- [A7 现场地址链](docs/a7-lineage-20261101.md#zh) · [跨事件对比表](docs/cross-incident-20261101.md#zh) · [诱发复现](docs/stress-reproduction-20261101.md#zh)
- [J22 一字节补丁实验](docs/memory-patch-experiment-20261205.md#zh) · [首次事件记录](docs/flatline-incident-20261021.md#zh)
- [变更记录与详细运行说明](docs/changelog.md#zh)：2026-09-29 以来的全部改动，即原 README

## 术语表

| 术语 | 含义 |
|---|---|
| 平线（Flatline） | 总 CPU 图变成一条水平线的冻结现象。 |
| DLL | Windows 的共享库文件；这里指 `TaskManagerDataLayer.dll`。 |
| RVA | 指令相对 DLL 加载地址的偏移；每次运行都不变。 |
| 公共符号 / PDB | 微软公开的、把函数名对应到地址的文件。 |
| NTSTATUS / HRESULT | 两套 32 位结果码：`0xC0000004` 长度不匹配；`S_OK` 成功；`0x8007000E` 内存不足；`0x8007139F` 状态无效；`0x80070005` 拒绝访问。 |
| ETW / TraceLogging | Windows 内置的低开销事件日志，及其一种自描述格式。 |
| 转储（Dump） | 某一时刻进程内存的副本，用于离线调试。 |
| 心跳 | 数据模型每个更新周期的开始和结束事件。 |
| N1 统计 | 平线出现前带有 `0x8007139F` 的已判定冻结计数。 |
| A7 / J17 / J22 | 路线图条目：现场地址链追踪 / 诱发复现 / 一字节补丁实验。 |

## 来源与许可

本项目是 [ScreenWatcher](https://github.com/bigzeze/ScreenWatcher)（MIT）的个人诊断扩展，基于 `e10fcd2` 提交；保留上游许可、源码与图标归属，上游原 README 原样保留在 [`UPSTREAM-README.md`](UPSTREAM-README.md)。检测、取证与恢复流程由 AI 协作者参与实现。伪代码与第 7 层的算术是根据反汇编描述和记录数据所作的讲解，不是微软源码。
