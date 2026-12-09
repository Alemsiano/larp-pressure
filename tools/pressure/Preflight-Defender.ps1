# Read-only observation; no exclusions, services, or security settings are changed.
function Get-PressureDefenderObservation {
    $serviceStatus = 'unknown'; $engineStatus = 'unknown'; $engineFiles = @(); $errors = @()
    try {
        $serviceStatus = if (@(Get-CimInstance Win32_Service -Filter "Name='WinDefend'" -ErrorAction Stop).Count) { 'present' } else { 'absent' }
    } catch { $errors += 'WinDefend service query failed' }
    try {
        if (-not $env:ProgramFiles -or -not $env:ProgramData) { throw 'Missing Windows program paths' }
        $candidates = @((Join-Path $env:ProgramFiles 'Windows Defender\MsMpEng.exe'))
        if (${env:ProgramFiles(x86)}) { $candidates += Join-Path ${env:ProgramFiles(x86)} 'Windows Defender\MsMpEng.exe' }
        $platform = Join-Path $env:ProgramData 'Microsoft\Windows Defender\Platform'
        if (Test-Path -LiteralPath $platform -PathType Container -ErrorAction Stop) {
            $candidates += @(Get-ChildItem -LiteralPath $platform -Directory -Force -ErrorAction Stop | ForEach-Object {
                Join-Path $_.FullName 'MsMpEng.exe'
            })
        }
        $engineFiles = @($candidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf -ErrorAction Stop })
        $engineStatus = if ($engineFiles.Count) { 'present' } else { 'absent' }
    } catch { $errors += 'Known Defender engine path query failed' }
    [pscustomobject]@{ service_status = $serviceStatus; engine_status = $engineStatus
        engine_files = $engineFiles; errors = $errors }
}

function Resolve-PressureDefenderPreflight($Declared, $Observation) {
    if ($Declared -is [bool] -and $Declared) {
        $status = 'operator-confirmed-exclusion'
        $reason = 'Operator attests the staged cache exclusion; this probe does not verify or add exclusions'
    } elseif ($Declared -is [string] -and $Declared -ceq 'not-installed' -and
        $Observation.service_status -is [string] -and $Observation.service_status -ceq 'absent' -and
        $Observation.engine_status -is [string] -and $Observation.engine_status -ceq 'absent') {
        $status = 'not-applicable'
        $reason = 'WinDefend service and known MsMpEng.exe paths were absent; no exclusion was added'
    } else {
        throw 'Precondition not confirmed: defender_staged_cache_exclusion (use true, or not-installed only when native service and engine observations are absent)'
    }
    [pscustomobject]@{ declared = $Declared; status = $status; reason = $reason; observed = $Observation }
}
