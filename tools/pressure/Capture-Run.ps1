#Requires -Version 5.1
[CmdletBinding(DefaultParameterSetName = 'Capture')]
param(
    [Parameter(Mandatory, ParameterSetName = 'Capture')][string]$Runtime,
    [Parameter(Mandatory, ParameterSetName = 'Capture')][string]$PresentMon,
    [Parameter(Mandatory, ParameterSetName = 'Capture')][string]$Preflight,
    [Parameter(Mandatory, ParameterSetName = 'Capture')][ValidatePattern('^GPU-[0-9a-fA-F-]+$')][string]$GpuUuid,
    [Parameter(Mandatory, ParameterSetName = 'Capture')][string]$Scene,
    [Parameter(Mandatory)][string]$RunDir,
    [Parameter(ParameterSetName = 'Capture')][ValidateRange(1, 2147483647)][int]$AttachPid,
    [Parameter(Mandatory, ParameterSetName = 'Mark')]
    [ValidateSet('compilation-start', 'compilation-done', 'route-start', 'route-end', 'scene', 'streaming-start', 'streaming-end')][string]$Mark,
    [Parameter(ParameterSetName = 'Mark')][string]$Detail
)
$ErrorActionPreference = 'Stop'
function Qpc-Ms { [Diagnostics.Stopwatch]::GetTimestamp() * 1000.0 / [Diagnostics.Stopwatch]::Frequency }
function Write-Json([string]$Path, $Value) {
    [IO.File]::WriteAllText($Path, ($Value | ConvertTo-Json -Depth 10), (New-Object Text.UTF8Encoding($false)))
}
function Add-Marker([string]$EventName, [string]$EventDetail = '') {
    $entry = @{ event = $EventName; detail = $EventDetail; utc = [DateTime]::UtcNow.ToString('o'); qpc_ms = Qpc-Ms }
    $name = [Guid]::NewGuid().ToString('N')
    $temp = Join-Path $RunDir ('markers\' + $name + '.tmp')
    Write-Json $temp $entry
    [IO.File]::Move($temp, (Join-Path $RunDir ('markers\' + $name + '.json')))
}
function Read-Markers {
    @(Get-ChildItem -LiteralPath (Join-Path $RunDir 'markers') -Filter '*.json' | ForEach-Object {
        Get-Content -LiteralPath $_.FullName -Raw | ConvertFrom-Json
    } | Sort-Object qpc_ms)
}
$RunDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($RunDir)
$cursor = $RunDir
while ($cursor) {
    if ((Test-Path -LiteralPath $cursor) -and
        ((Get-Item -LiteralPath $cursor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'RunDir must not traverse reparse points'
    }
    $parent = Split-Path -Parent $cursor
    if ($parent -eq $cursor) { break }; $cursor = $parent
}
if ($PSCmdlet.ParameterSetName -eq 'Mark') {
    if (-not (Test-Path -LiteralPath (Join-Path $RunDir 'collection-start.json'))) { throw 'No active collection in RunDir' }
    if (Test-Path -LiteralPath (Join-Path $RunDir 'collection.json')) { throw 'Collection already finished' }
    Add-Marker $Mark $Detail
    Write-Host "Marked $Mark"
    return
}
$Runtime = (Resolve-Path -LiteralPath $Runtime).Path
$PresentMon = (Resolve-Path -LiteralPath $PresentMon).Path
$presentMonHash = (Get-FileHash -LiteralPath $PresentMon -Algorithm SHA256).Hash
if ($presentMonHash -ne '809C339627136CB618B1C702A330045614D90BED42A9A4C74F0D817D8142845A') {
    throw 'Use the pinned official PresentMon-2.6.1-x64.exe; hash does not match'
}
$stage = Get-Content -LiteralPath (Join-Path $Runtime 'pressure-stage.json') -Raw | ConvertFrom-Json
if ($stage.schema -ne 'pressure-stage@1') { throw 'Runtime must be prepared with Stage-Runtime.ps1' }
if ((Get-FileHash -LiteralPath (Join-Path $Runtime 'bin\launch.ps1')).Hash -ne $stage.launcher_sha256) {
    throw 'Staged launcher changed after preparation; prepare a new stage'
}
if ((Get-FileHash -LiteralPath (Join-Path $Runtime 'bin\larp.exe')).Hash -ne $stage.larp_sha256) {
    throw 'Staged binary changed after preparation; prepare a new stage'
}
$checks = Get-Content -LiteralPath $Preflight -Raw | ConvertFrom-Json
foreach ($key in @('nv_profile_1024_mib', 'windows_high_performance_gpu', 'pagefile_nvme_16_to_32_gib',
    'ac_high_performance_power', 'fixed_fan_and_elevated')) {
    if ($checks.$key -isnot [bool] -or -not $checks.$key) { throw "Precondition not confirmed: $key" }
}
. (Join-Path $PSScriptRoot 'Preflight-Defender.ps1')
$defenderPreflight = Resolve-PressureDefenderPreflight $checks.defender_staged_cache_exclusion (Get-PressureDefenderObservation)
if (-not (Test-Path -LiteralPath (Join-Path $Runtime 'bin\dlss\nvngx_dlss.dll'))) { throw 'DLSS DLL missing' }
$gpuPreferences = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\DirectX\UserGpuPreferences' -ErrorAction SilentlyContinue
$preferenceName = Join-Path $Runtime 'bin\larp.exe'
if (-not $gpuPreferences -or $gpuPreferences.$preferenceName -notmatch '(?:^|;)GpuPreference=2(?:;|$)') {
    throw 'Set the staged bin\larp.exe to High performance in Windows Graphics settings first'
}
$initialPagefiles = @(Get-CimInstance Win32_PageFileUsage)
$allocatedMiB = ($initialPagefiles | Measure-Object AllocatedBaseSize -Sum).Sum
if ($allocatedMiB -lt 16384 -or $allocatedMiB -gt 32768) { throw 'Protocol requires 16-32 GiB of pagefile allocated on NVMe before the run' }
Add-Type -AssemblyName System.Windows.Forms
if ([Windows.Forms.SystemInformation]::PowerStatus.PowerLineStatus.ToString() -ne 'Online') { throw 'AC power is required' }
if (Test-Path -LiteralPath $RunDir) { throw 'RunDir must be new; evidence is never overwritten' }
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if ($RunDir.StartsWith($repo + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'RunDir must be outside the checkout' }
if (-not $AttachPid -and ((Test-Path -LiteralPath (Join-Path $Runtime 'pressure-pid.txt')) -or
    (Test-Path -LiteralPath (Join-Path $Runtime 'pressure-exit-code.txt')))) { throw 'This runtime was already used; use a new stage for cold runs' }
$smi = (Get-Command nvidia-smi -ErrorAction Stop).Source
$null = New-Item -ItemType Directory -Path $RunDir
$null = New-Item -ItemType Directory -Path (Join-Path $RunDir 'markers')
Copy-Item -LiteralPath $Preflight -Destination (Join-Path $RunDir 'preflight.json')
Copy-Item -LiteralPath $Scene -Destination (Join-Path $RunDir 'scene.json')
Copy-Item -LiteralPath (Join-Path $Runtime 'pressure-stage.json') -Destination $RunDir
. (Join-Path $PSScriptRoot 'Preflight-Native.ps1')
. (Join-Path $PSScriptRoot 'Stop-PresentMon.ps1')
$helpExit = Invoke-PressureNativePreflight $PresentMon '--help' (Join-Path $RunDir 'presentmon-help.txt')
if (-not (Test-PressurePresentMonHelp $helpExit (Get-Content -LiteralPath (Join-Path $RunDir 'presentmon-help.txt') -Raw))) {
    throw 'PresentMon --help did not return the expected 2.6.1 help/status; no game was launched'
}
$profileExit = Invoke-PressureNativePreflight (Join-Path $Runtime 'bin\larp.exe') 'nv-profile' (Join-Path $RunDir 'nv-profile.txt')
if ($profileExit -ne 0 -or (Get-Content -LiteralPath (Join-Path $RunDir 'nv-profile.txt') -Raw) -notmatch 'larp\.exe:.*shader heap 1024 MiB') {
    throw 'nv-profile did not confirm 1024 MiB for larp.exe; no game was launched'
}
Write-Json (Join-Path $RunDir 'collection-start.json') @{
    utc = [DateTime]::UtcNow.ToString('o'); qpc_ms = Qpc-Ms; attach = [bool]$AttachPid
    presentmon_sha256 = (Get-FileHash -LiteralPath $PresentMon).Hash; gpu_uuid = $GpuUuid
    os = [Environment]::OSVersion.VersionString
    memory_bytes = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
    processor = (Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name)
    initial_pagefiles = @($initialPagefiles | Select-Object Name,AllocatedBaseSize,CurrentUsage)
    automatic_managed_pagefile = (Get-CimInstance Win32_ComputerSystem).AutomaticManagedPagefile
    local_utc_offset_minutes = [DateTimeOffset]::Now.Offset.TotalMinutes
    local_time_zone = [TimeZoneInfo]::Local.Id
    windows_gpu_preference = $gpuPreferences.$preferenceName
    ac_power = [Windows.Forms.SystemInformation]::PowerStatus.PowerLineStatus.ToString()
    defender_preflight = $defenderPreflight
    gpu_identity = (& $smi --id=$GpuUuid --query-gpu=name,uuid,driver_version,memory.total --format=csv)
}
# Win32 APIs avoid localized counter names and distinguish commit from working set.
if (-not ('PressureMemory' -as [type])) { Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class PressureMemory {
    [StructLayout(LayoutKind.Sequential)] public struct ProcessInfo {
        public uint cb, PageFaultCount;
        public UIntPtr PeakWorkingSetSize, WorkingSetSize, QuotaPeakPagedPoolUsage, QuotaPagedPoolUsage,
            QuotaPeakNonPagedPoolUsage, QuotaNonPagedPoolUsage, PagefileUsage, PeakPagefileUsage, PrivateUsage;
    }
    [StructLayout(LayoutKind.Sequential)] public struct SystemInfo {
        public uint cb;
        public UIntPtr CommitTotal, CommitLimit, CommitPeak, PhysicalTotal, PhysicalAvailable, SystemCache,
            KernelTotal, KernelPaged, KernelNonpaged, PageSize;
        public uint HandleCount, ProcessCount, ThreadCount;
    }
    [DllImport("psapi.dll", SetLastError=true)] public static extern bool GetProcessMemoryInfo(
        IntPtr handle, out ProcessInfo info, uint size);
    [DllImport("psapi.dll", SetLastError=true)] public static extern bool GetPerformanceInfo(
        out SystemInfo info, uint size);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr window, out uint processId);
    public static bool? ForegroundMatches(IntPtr window, uint threadId, uint processId, uint gameProcessId) {
        if (window == IntPtr.Zero || threadId == 0 || processId == 0 || gameProcessId == 0) return null;
        return processId == gameProcessId;
    }
}
'@
}
$launcherProcess = $null; $telemetry = $null; $pm = $null; $gameProcess = $null
$collection = [ordered]@{ schema = 'pressure-collection@1'; attached = [bool]$AttachPid
    larp_pid = $null; larp_exit_code = $null; presentmon_exit_code = $null
    presentmon_session_name = $null; presentmon_stop = $null
    presentmon_start_qpc_ms = $null; presentmon_end_qpc_ms = $null; collector_error = $null }
try {
    $gpuArgs = @(('--id=' + $GpuUuid),
        '--query-gpu=timestamp,uuid,memory.used,memory.free,power.draw,clocks.current.graphics,clocks.current.memory,temperature.gpu,pstate,utilization.gpu',
        '--format=csv,nounits', '--loop-ms=1000', ('--filename="' + (Join-Path $RunDir 'gpu.csv') + '"'))
    $telemetry = Start-Process -FilePath $smi -ArgumentList $gpuArgs -WindowStyle Hidden -PassThru `
        -RedirectStandardError (Join-Path $RunDir 'nvidia-smi.stderr.log')
    if ($AttachPid) { $larpProcessId = $AttachPid } else {
        Add-Marker 'launcher-start'
        $launcherProcess = Start-Process -FilePath $env:ComSpec -ArgumentList '/d /c series-s.cmd' `
            -WorkingDirectory $Runtime -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $RunDir 'launcher.stdout.log') `
            -RedirectStandardError (Join-Path $RunDir 'launcher.stderr.log')
        $deadline = [DateTime]::UtcNow.AddSeconds(120)
        $pidFile = Join-Path $Runtime 'pressure-pid.txt'
        while (-not (Test-Path -LiteralPath $pidFile)) {
            if ($launcherProcess.HasExited -or [DateTime]::UtcNow -gt $deadline) { throw 'Launcher did not publish larp PID; inspect launcher logs' }
            Start-Sleep -Milliseconds 100
        }
        $larpProcessId = [int](Get-Content -LiteralPath $pidFile -Raw).Trim()
    }
    $gameProcess = Get-Process -Id $larpProcessId
    if ($gameProcess.Path -ne (Join-Path $Runtime 'bin\larp.exe')) { throw 'PID does not belong to the staged larp.exe' }
    $null = $gameProcess.Handle # Keep the handle so the actual process exit code remains readable.
    $collection.larp_pid = $larpProcessId
    $collection.presentmon_session_name = 'Pressure-' + $larpProcessId + '-' + [Guid]::NewGuid().ToString('N')
    Add-Marker 'process-observed'
    Write-Host "Recording PID $larpProcessId into $RunDir. Mark compilation-start/done; mark route-start only at 100% and the fixed scene."
    $pmFinished = $false
    while (-not $gameProcess.HasExited) {
        $tick = Qpc-Ms
        $markers = Read-Markers
        if (-not $pm -and @($markers | Where-Object event -eq 'route-start').Count) {
            if (-not @($markers | Where-Object event -eq 'compilation-done').Count) { throw 'route-start requires compilation-done first' }
            $pmArgs = @('--process_id', "$larpProcessId", '--output_file', ('"' + (Join-Path $RunDir 'frames.csv') + '"'),
                '--v1_metrics', '--qpc_time_ms', '--no_console_stats', '--session_name', $collection.presentmon_session_name,
                '--timed', '3600', '--terminate_after_timed', '--terminate_on_proc_exit')
            $collection.presentmon_start_qpc_ms = Qpc-Ms
            $pm = Start-Process -FilePath $PresentMon -ArgumentList $pmArgs -WindowStyle Hidden -PassThru `
                -RedirectStandardOutput (Join-Path $RunDir 'presentmon.stdout.log') `
                -RedirectStandardError (Join-Path $RunDir 'presentmon.stderr.log')
            $null = $pm.Handle
            Add-Marker 'presentmon-start'
            Write-Host 'PresentMon started: drive the fixed route for 60 minutes; keep the same internal resolution.'
        }
        if ($pm -and -not $pm.HasExited -and @($markers | Where-Object event -eq 'route-end').Count) {
            $collection.presentmon_stop = Stop-PressurePresentMon $PresentMon $pm $collection.presentmon_session_name $RunDir
        }
        if ($pm -and $pm.HasExited -and -not $pmFinished) {
            $collection.presentmon_exit_code = $pm.ExitCode
            $collection.presentmon_end_qpc_ms = Qpc-Ms
            Add-Marker 'presentmon-end'
            $pmFinished = $true
            Write-Host 'PresentMon ended. Mark route-end and exit the game normally; inspect capture validity before treating this as a baseline.'
        }
        $pi = New-Object PressureMemory+ProcessInfo
        $si = New-Object PressureMemory+SystemInfo
        $processOk = [PressureMemory]::GetProcessMemoryInfo($gameProcess.Handle, [ref]$pi, [Runtime.InteropServices.Marshal]::SizeOf($pi))
        $systemOk = [PressureMemory]::GetPerformanceInfo([ref]$si, [Runtime.InteropServices.Marshal]::SizeOf($si))
        if (-not $processOk -or -not $systemOk) {
            if ($gameProcess.HasExited) { break }
            throw 'Memory sampling API failed'
        }
        $pagefiles = @(Get-CimInstance Win32_PageFileUsage)
        # Passive observation only; its own clock anchor excludes the preceding CIM delay.
        $foregroundTick = Qpc-Ms
        $foregroundWindow = [PressureMemory]::GetForegroundWindow()
        [uint32]$foregroundProcessId = 0
        $foregroundThreadId = [PressureMemory]::GetWindowThreadProcessId($foregroundWindow, [ref]$foregroundProcessId)
        [pscustomobject]@{
            utc = [DateTime]::UtcNow.ToString('o'); qpc_ms = $tick.ToString('R', [Globalization.CultureInfo]::InvariantCulture)
            foreground_qpc_ms = $foregroundTick.ToString('R', [Globalization.CultureInfo]::InvariantCulture)
            foreground_game = [PressureMemory]::ForegroundMatches($foregroundWindow, $foregroundThreadId, $foregroundProcessId, [uint32]$larpProcessId)
            private_commit_bytes = $pi.PrivateUsage.ToUInt64(); peak_private_commit_bytes = $pi.PeakPagefileUsage.ToUInt64()
            working_set_bytes = $pi.WorkingSetSize.ToUInt64()
            system_commit_bytes = $si.CommitTotal.ToUInt64() * $si.PageSize.ToUInt64()
            system_commit_limit_bytes = $si.CommitLimit.ToUInt64() * $si.PageSize.ToUInt64()
            physical_available_bytes = $si.PhysicalAvailable.ToUInt64() * $si.PageSize.ToUInt64()
            pagefile_allocated_mb = ($pagefiles | Measure-Object AllocatedBaseSize -Sum).Sum
            pagefile_used_mb = ($pagefiles | Measure-Object CurrentUsage -Sum).Sum
        } | Export-Csv -LiteralPath (Join-Path $RunDir 'memory.csv') -Append -NoTypeInformation -Encoding UTF8
        try {
            $gpuMemory = @(Get-CimInstance -Query ("SELECT Name,DedicatedUsage,SharedUsage,TotalCommitted FROM Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory WHERE Name LIKE 'pid_" + $larpProcessId + "_%'"))
            foreach ($item in $gpuMemory) {
                [pscustomobject]@{ qpc_ms = (Qpc-Ms).ToString('R', [Globalization.CultureInfo]::InvariantCulture)
                    instance = $item.Name; dedicated_bytes = $item.DedicatedUsage; shared_bytes = $item.SharedUsage
                    total_committed_bytes = $item.TotalCommitted } |
                    Export-Csv -LiteralPath (Join-Path $RunDir 'gpu-process.csv') -Append -NoTypeInformation -Encoding UTF8
            }
        } catch { $_.Exception.Message | Add-Content -LiteralPath (Join-Path $RunDir 'gpu-counter-errors.log') }
        $delay = 1000 - ((Qpc-Ms) - $tick)
        if ($delay -gt 0) { Start-Sleep -Milliseconds ([int]$delay) }
    }
    $gameProcess.WaitForExit()
    $collection.larp_exit_code = $gameProcess.ExitCode
    Add-Marker 'process-exit'
    if ($pm -and -not $pm.HasExited) {
        $collection.presentmon_stop = Stop-PressurePresentMon $PresentMon $pm $collection.presentmon_session_name $RunDir
    }
    if ($pm) {
        $collection.presentmon_exit_code = $pm.ExitCode
        if (-not $collection.presentmon_end_qpc_ms) { $collection.presentmon_end_qpc_ms = Qpc-Ms }
    }
    $exitFile = Join-Path $Runtime 'pressure-exit-code.txt'
    if (-not $AttachPid) {
        $deadline = [DateTime]::UtcNow.AddSeconds(10)
        while (-not (Test-Path -LiteralPath $exitFile) -and [DateTime]::UtcNow -lt $deadline) { Start-Sleep -Milliseconds 100 }
        if (Test-Path -LiteralPath $exitFile) {
            $collection.launcher_larp_exit_code = [int](Get-Content -LiteralPath $exitFile -Raw).Trim()
        }
    }
} catch {
    $collection.collector_error = $_.Exception.Message
    Write-Warning $_.Exception.Message
} finally {
    foreach ($helper in @($telemetry, $pm)) {
        if ($helper -and -not $helper.HasExited) { Stop-Process -Id $helper.Id -Force }
    }
    if ($launcherProcess -and $gameProcess -and $gameProcess.HasExited -and -not $launcherProcess.HasExited) {
        Stop-Process -Id $launcherProcess.Id -Force # The cmd launcher is waiting at pause; the game has exited.
    }
    foreach ($name in @('play.log', 'play.log.err')) {
        $log = Join-Path $Runtime ('logs\' + $name)
        if (Test-Path -LiteralPath $log) { Copy-Item -LiteralPath $log -Destination (Join-Path $RunDir $name) }
    }
    $collection.end_utc = [DateTime]::UtcNow.ToString('o')
    [IO.File]::WriteAllLines((Join-Path $RunDir 'markers.jsonl'),
        [string[]]@(Read-Markers | ForEach-Object { $_ | ConvertTo-Json -Compress }), (New-Object Text.UTF8Encoding($false)))
    Write-Json (Join-Path $RunDir 'collection.json') $collection
}
if ($collection.collector_error) { exit 2 }
