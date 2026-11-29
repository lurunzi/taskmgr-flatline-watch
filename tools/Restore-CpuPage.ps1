param(
    [Parameter(Mandatory=$true)][int]$TargetPid,
    [string]$DiagnoseFolder
)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @'
using System;
using System.Text;
using System.Runtime.InteropServices;
public class WindowFinderUtil {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")]
    public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")]
    public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
    [DllImport("user32.dll", CharSet = CharSet.Auto)]
    public static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);
    [DllImport("user32.dll")]
    public static extern bool IsIconic(IntPtr hWnd);
    [DllImport("user32.dll")]
    public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow);

    public static IntPtr FindTaskmgrWindow(int targetPid) {
        IntPtr found = IntPtr.Zero;
        EnumWindows((hWnd, lParam) => {
            uint pid;
            GetWindowThreadProcessId(hWnd, out pid);
            if (pid == (uint)targetPid) {
                StringBuilder sb = new StringBuilder(256);
                GetClassName(hWnd, sb, 256);
                if (sb.ToString() == "TaskManagerWindow") {
                    found = hWnd;
                    return false;
                }
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }
}
'@ -ErrorAction SilentlyContinue

$clock=[System.Diagnostics.Stopwatch]::StartNew()
function Step($label) { [Console]::Out.WriteLine(('{0} {1}ms' -f $label,$clock.ElapsedMilliseconds)) }
# Identify the target by process name, retrying briefly, and by window
# ownership. A Get-Process miss alone once failed every attempt on a PID that
# did own a TaskManagerWindow; the reason is now printed for diagnosis.
$process=$null; $lookupError=$null
for ($i=0; $i -lt 8 -and -not $process; $i++) {
    try { $process=Get-Process -Id $TargetPid -ErrorAction Stop }
    catch { $lookupError=$_.Exception.Message; Start-Sleep -Milliseconds 250 }
}
$ownedWindow=[IntPtr]::Zero
try { $ownedWindow=[WindowFinderUtil]::FindTaskmgrWindow($TargetPid) } catch {}
if ($process -and $process.ProcessName -ne 'Taskmgr') {
    throw ('Target is not Task Manager (process name {0})' -f $process.ProcessName)
}
if (-not $process -and $ownedWindow -eq [IntPtr]::Zero) {
    throw ('Target is not Task Manager (Get-Process: {0}; no TaskManagerWindow)' -f $lookupError)
}
Step ('target name={0} window={1} lookup_error={2}' -f $(if ($process) { $process.ProcessName } else { '-' }),($ownedWindow -ne [IntPtr]::Zero),$lookupError)

# A freshly launched Task Manager may not have published its main window yet.
$targetHwnd = [IntPtr]::Zero
while ($clock.ElapsedMilliseconds -lt 10000) {
    if ($process -and $process.MainWindowHandle -and $process.MainWindowHandle -ne [IntPtr]::Zero) {
        $targetHwnd = $process.MainWindowHandle
        break
    }
    try {
        $candidate = [WindowFinderUtil]::FindTaskmgrWindow($TargetPid)
        if ($candidate -and $candidate -ne [IntPtr]::Zero) {
            $targetHwnd = $candidate
            break
        }
    } catch {}
    Start-Sleep -Milliseconds 250
    if ($process) { try { $process.Refresh() } catch { $process=$null } }
}
if ($targetHwnd -eq [IntPtr]::Zero) { throw 'Task Manager window is unavailable' }
try {
    if ([WindowFinderUtil]::IsIconic($targetHwnd)) {
        [WindowFinderUtil]::ShowWindowAsync($targetHwnd, 4) | Out-Null
        Start-Sleep -Milliseconds 250
    }
} catch {}
$root=[System.Windows.Automation.AutomationElement]::FromHandle($targetHwnd)
Step 'window'

function Activate-Element($element) {
    $pattern=$null
    if ($element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)) { $pattern.Invoke(); return $true }
    if ($element.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern,[ref]$pattern)) { $pattern.Select(); return $true }
    return $false
}
function Test-Stale($record) {
    return $record.Exception.GetBaseException() -is [System.Windows.Automation.ElementNotAvailableException]
}
# Navigation entries are list or tab items. Asking Taskmgr for those types
# filters on its side, so the Processes list is never copied out. The whole
# tree is read only as a fallback (condition $null), at most every 2 s.
$navCondition=New-Object System.Windows.Automation.OrCondition(
    [System.Windows.Automation.Condition[]]@(
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::ListItem)),
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::TabItem))))
function Kind($element) {
    try { return $element.Cached.ControlType.ProgrammaticName -replace '^ControlType\.','' } catch {}
    try { return $element.Current.ControlType.ProgrammaticName -replace '^ControlType\.','' } catch { return '?' }
}
# Fetch names and types in one cached request; reading Current.* per element
# is a cross-process call each.
function Find-Named($pattern, $condition=$navCondition) {
    if ($null -eq $condition) { $condition=[System.Windows.Automation.Condition]::TrueCondition }
    $cache=New-Object System.Windows.Automation.CacheRequest
    $cache.Add([System.Windows.Automation.AutomationElement]::NameProperty)
    $cache.Add([System.Windows.Automation.AutomationElement]::ControlTypeProperty)
    $cache.TreeScope=[System.Windows.Automation.TreeScope]::Element
    $cache.Push()
    try {
        $elements=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition)
    } catch {
        if (-not (Test-Stale $_)) { throw }
        return @()  # The tree changes while a page switches; poll again.
    } finally { $cache.Pop() }
    return @($elements | Where-Object { $_.Cached.Name -match $pattern })
}
function Save-Diagnostics($exitCode) {
    if (-not $DiagnoseFolder) { return }
    try {
        if (-not (Test-Path -LiteralPath $DiagnoseFolder)) { return }
        $diagPath = Join-Path $DiagnoseFolder 'navigation-uia-tree.json'
        $cache = New-Object System.Windows.Automation.CacheRequest
        $cache.Add([System.Windows.Automation.AutomationElement]::NameProperty)
        $cache.Add([System.Windows.Automation.AutomationElement]::AutomationIdProperty)
        $cache.Add([System.Windows.Automation.AutomationElement]::ClassNameProperty)
        $cache.Add([System.Windows.Automation.AutomationElement]::ControlTypeProperty)
        $cache.TreeScope = [System.Windows.Automation.TreeScope]::Element
        $cache.Push()
        # Navigation-type elements only: a full dump would read the whole
        # process list at the moment the user is already waiting.
        $scope = 'list_and_tab_items'
        try {
            $allElements = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $navCondition)
            if ($allElements.Count -eq 0) {
                $scope = 'children'
                $allElements = $root.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
            }
        } catch {
            $allElements = @()
        } finally {
            $cache.Pop()
        }
        $sample = @()
        $idx = 0
        foreach ($el in $allElements) {
            $idx++
            if ($idx -gt 150) { break }
            $sample += @{
                Name = $el.Cached.Name
                AutomationId = $el.Cached.AutomationId
                ClassName = $el.Cached.ClassName
                ControlType = if ($el.Cached.ControlType) { $el.Cached.ControlType.ProgrammaticName } else { $null }
            }
        }
        $summary = @{
            exit_code = $exitCode
            target_pid = $TargetPid
            timestamp = (Get-Date).ToUniversalTime().ToString('o')
            scope = $scope
            elements_count = $allElements.Count
            elements_sample = $sample
        }
        $json = $summary | ConvertTo-Json -Depth 4
        [System.IO.File]::WriteAllText($diagPath, $json, [System.Text.Encoding]::UTF8)
    } catch {}
}

# Find Performance with a provider-side name condition and FindFirst. The old
# full-tree FindAll every 250 ms copied thousands of process-list elements
# out of the high-priority Taskmgr UI thread while it sat on Processes; on
# 2026-11-29 one attempt timed out after 30 s.
$performanceNames=@('Performance',([string][char]0x6027+[char]0x80fd))
$performanceCondition=New-Object System.Windows.Automation.OrCondition(
    [System.Windows.Automation.Condition[]]@($performanceNames | ForEach-Object {
        New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty,$_) }))
$performance=('^(Performance|{0})$' -f ([string][char]0x6027+[char]0x80fd))
function Activate-Performance {
    $deadline=$clock.ElapsedMilliseconds+8000
    $nextFallback=$clock.ElapsedMilliseconds+3000
    do {
        try {
            $element=$root.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$performanceCondition)
            if ($element -and (Activate-Element $element)) { Step ('performance type={0}' -f (Kind $element)); return $true }
        } catch { if (-not (Test-Stale $_)) { throw } }
        if ($clock.ElapsedMilliseconds -ge $nextFallback) {
            $nextFallback=$clock.ElapsedMilliseconds+2000
            foreach ($element in (Find-Named $performance $null)) {
                try { if (Activate-Element $element) { Step ('performance-fallback type={0}' -f (Kind $element)); return $true } }
                catch { if (-not (Test-Stale $_)) { throw } }
            }
        }
        Start-Sleep -Milliseconds 250
    } while ($clock.ElapsedMilliseconds -lt $deadline)
    Step 'performance-not-found'
    return $false
}
if (-not (Activate-Performance)) {
    Save-Diagnostics 2
    exit 2
}

# The CPU tile's name carries live values ("CPU 12% 3.5 GHz"), so it is
# matched by prefix among list/tab items; the whole tree only as a fallback.
$cpuPattern = '^(CPU(\s|$)|' + ([string][char]0x4e2d+[char]0x592e+[char]0x5904+[char]0x7406+[char]0x5668) + '|Cpu)'
$foundCpu = $false
$cpuDeadline = $clock.ElapsedMilliseconds + 8000
$nextCpuFallback = $clock.ElapsedMilliseconds + 3000
while ($clock.ElapsedMilliseconds -lt $cpuDeadline) {
    $fallback = $clock.ElapsedMilliseconds -ge $nextCpuFallback
    if ($fallback) { $nextCpuFallback = $clock.ElapsedMilliseconds + 2000 }
    $candidates = if ($fallback) { Find-Named $cpuPattern $null } else { Find-Named $cpuPattern }
    foreach ($element in $candidates) {
        try {
            if (Activate-Element $element) {
                Step ('{0} type={1}' -f $(if ($fallback) { 'cpu-fallback' } else { 'cpu' }),(Kind $element))
                $foundCpu = $true
                break
            }
        } catch { if (-not (Test-Stale $_)) { throw } }
    }
    if ($foundCpu) { break }
    if ($clock.ElapsedMilliseconds -gt ($cpuDeadline - 5500)) {
        try {
            $pEl=$root.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$performanceCondition)
            if ($pEl) { Activate-Element $pEl | Out-Null }
        } catch {}
    }
    Start-Sleep -Milliseconds 250
}
if (-not $foundCpu) {
    Step 'cpu-not-found'
    Save-Diagnostics 3
    exit 3
}
exit 0
