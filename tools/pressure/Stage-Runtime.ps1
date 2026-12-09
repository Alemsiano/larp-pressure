#Requires -Version 5.1
# A measurement copy only: no game files or writes to source inputs.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$SourceRuntime,
    [Parameter(Mandatory)][string]$Destination,
    [Parameter(Mandatory)][string]$GameExe,
    [Parameter(Mandatory)][string]$LarpExe,
    [Parameter(Mandatory)][string]$ReplacementShaders,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$BuildCommit,
    [Parameter(Mandatory)][ValidateRange(1, 1048576)][int]$CardBudgetMiB,
    [ValidateSet(6, 8, 10)][int]$PreloadThreads = 6,
    [ValidateSet(6, 8)][int]$DStorageWorkers = 6,
    [ValidateRange(1, 1048576)][int]$StreamBudgetMiB = 2000,
    [string]$OverridesPath,
    [string]$WarmCache
)
$ErrorActionPreference = 'Stop'

function Full-Path([string]$Path) {
    $absolute = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
    Assert-NoReparseAncestors $absolute
    $tail = New-Object 'Collections.Generic.Stack[string]'
    while (-not (Test-Path -LiteralPath $absolute)) {
        $tail.Push((Split-Path -Leaf $absolute))
        $parent = Split-Path -Parent $absolute
        if (-not $parent -or $parent -eq $absolute) { throw 'Path has no accessible existing ancestor' }
        $absolute = $parent
    }
    # FileInfo expands 8.3 aliases too; normalize before containment and relative-path checks.
    $absolute = (Get-Item -LiteralPath $absolute -Force).FullName
    while ($tail.Count) { $absolute = Join-Path $absolute $tail.Pop() }
    if ($absolute.Length -gt [IO.Path]::GetPathRoot($absolute).Length) { $absolute = $absolute.TrimEnd('\', '/') }
    $absolute
}
function Within([string]$Child, [string]$Parent) {
    $Child.Equals($Parent, [StringComparison]::OrdinalIgnoreCase) -or
        $Child.StartsWith($Parent.TrimEnd('\', '/') + '\', [StringComparison]::OrdinalIgnoreCase)
}
function Write-Utf8([string]$Path, [string]$Text) {
    [IO.File]::WriteAllText($Path, $Text, (New-Object Text.UTF8Encoding($false)))
}
function Assert-NoReparseAncestors([string]$Path) {
    $cursor = $Path
    while ($cursor) {
        if (Test-Path -LiteralPath $cursor) {
            $item = Get-Item -LiteralPath $cursor -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Reparse point is not supported: $cursor" }
        }
        $parent = Split-Path -Parent $cursor
        if ($parent -eq $cursor) { break }
        $cursor = $parent
    }
}
function Assert-NoReparseTree([string]$Path) {
    Assert-NoReparseAncestors $Path
    $pending = New-Object 'Collections.Generic.Stack[string]'
    $pending.Push($Path)
    while ($pending.Count) {
        foreach ($item in Get-ChildItem -LiteralPath $pending.Pop() -Force) {
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Reparse point is not supported: $($item.FullName)" }
            if ($item.PSIsContainer) { $pending.Push($item.FullName) }
        }
    }
}
function Insert-Before([string]$Text, [string]$Anchor, [string]$Block) {
    if (($Text.Split(@($Anchor), [StringSplitOptions]::None).Count - 1) -ne 1) {
        throw "Unsupported launch.ps1: expected exactly one anchor: $Anchor"
    }
    $Text.Replace($Anchor, $Block + "`r`n" + $Anchor)
}
function Cache-Inventory([string]$Root) {
    $Root = (Get-Item -LiteralPath $Root -Force).FullName.TrimEnd('\', '/')
    $digest = [Security.Cryptography.SHA256]::Create()
    [long]$count = 0; [long]$total = 0
    try {
        $files = [Collections.Generic.SortedDictionary[string,IO.FileInfo]]::new([StringComparer]::Ordinal)
        foreach ($file in Get-ChildItem -LiteralPath $Root -Recurse -File -Force) {
            $files.Add($file.FullName.Substring($Root.Length + 1).Replace('\', '/'), $file)
        }
        foreach ($entry in $files.GetEnumerator()) {
            $relative = $entry.Key; $file = $entry.Value
            $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            $record = $relative + [char]0 + $file.Length.ToString() + [char]0 + $hash + "`n"
            $bytes = [Text.Encoding]::UTF8.GetBytes($record)
            $null = $digest.TransformBlock($bytes, 0, $bytes.Length, $bytes, 0)
            $count++; $total += $file.Length
        }
        $null = $digest.TransformFinalBlock([byte[]]@(), 0, 0)
        @{ file_count = $count; total_bytes = $total
            inventory_sha256 = ([BitConverter]::ToString($digest.Hash)).Replace('-', '').ToLowerInvariant() }
    } finally { $digest.Dispose() }
}

$source = Full-Path $SourceRuntime
$dest = Full-Path $Destination
$game = Full-Path $GameExe
$binary = Full-Path $LarpExe
$shaders = Full-Path $ReplacementShaders
$repo = Full-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
foreach ($path in @($source, $dest, $game, $binary, $shaders, $repo)) { Assert-NoReparseAncestors $path }
if (-not (Test-Path -LiteralPath $source -PathType Container)) { throw 'SourceRuntime is not a directory' }
if (Test-Path -LiteralPath $dest) { throw 'Destination must be new; existing runs are never overwritten' }
if ((Within $dest $repo) -or (Within $dest $source) -or (Within $source $dest) -or
    (Within $dest (Split-Path -Parent $game)) -or (Within $dest $shaders) -or (Within $shaders $dest)) {
    throw 'Destination must be outside the checkout, source runtime, game directory, and replacement shader tree'
}
if (-not (Test-Path -LiteralPath $game -PathType Leaf) -or
    [IO.Path]::GetFileName($game) -ne 'game_scarlett_master.exe') { throw 'GameExe must name the existing game_scarlett_master.exe' }
if (-not (Test-Path -LiteralPath $binary -PathType Leaf)) { throw 'LarpExe must be the binary built from BuildCommit' }
if (-not (Test-Path -LiteralPath $shaders -PathType Container)) { throw 'ReplacementShaders must be generated by the same build as LarpExe' }
$warm = $null
if ($WarmCache) {
    $warm = Full-Path $WarmCache
    Assert-NoReparseAncestors $warm
    if (-not (Test-Path -LiteralPath $warm -PathType Container)) { throw 'WarmCache must be an existing, quiescent cache directory' }
    if ($warm.TrimEnd('\', '/') -eq [IO.Path]::GetPathRoot($warm).TrimEnd('\', '/')) { throw 'WarmCache must not be a filesystem root' }
    if ((Within $warm $dest) -or (Within $dest $warm) -or (Within $warm $repo) -or
        (Within $warm (Split-Path -Parent $game)) -or (Within $warm (Join-Path $source 'bin')) -or
        (Within $warm (Join-Path $source 'data'))) { throw 'WarmCache overlaps a protected input or destination' }
    foreach ($inputPath in @($source, $repo, $game, $binary, $shaders)) {
        if (Within $inputPath $warm) { throw 'WarmCache must not contain a runtime, checkout, game, binary, or shader input' }
    }
    Assert-NoReparseTree $warm
}
foreach ($relative in @('bin\larp.exe', 'bin\launch.ps1', 'bin\dlss\nvngx_dlss.dll', 'series-s.cmd', 'data')) {
    if (-not (Test-Path -LiteralPath (Join-Path $source $relative))) { throw "Missing runtime input: $relative" }
}
# Walk before copying, rejecting each link before descending into it.
foreach ($directory in @('bin', 'data')) { Assert-NoReparseTree (Join-Path $source $directory) }
Assert-NoReparseTree $shaders
$configFiles = @(Get-ChildItem -LiteralPath $source -File | Where-Object {
    $_.Extension -eq '.ini' -or $_.Name -in @('series-s.cmd', 'series-x.cmd', 'BUILD.txt', 'LICENSE.txt')
})
foreach ($file in $configFiles) { Assert-NoReparseAncestors $file.FullName }
$envValues = [ordered]@{
    RUST_LOG = 'info'
    LARP_PRELOAD_THREADS = "$PreloadThreads"; LARP_DSTORAGE_WORKERS = "$DStorageWorkers"
    LARP_KEPT_MIPS_MB = '512'; LARP_RESOLUTION = '1920x1080'
    LARP_UPSCALER = 'dlss'; LARP_UPSCALER_SCALE = 'performance'; LARP_FRAME_GENERATION = 'off'
}
$allowed = @('LARP_TEXTURE_DETAIL', 'LARP_KEPT_MIPS_MB', 'LARP_RESIDENCY_PRIORITY',
    'LARP_MEMORY_ORPHANS', 'LARP_HOST_RAM_FLOOR_MB', 'LARP_RT_WHOLE', 'LARP_CVV',
    'LARP_DSTORAGE_STAGING_MB', 'LARP_PIPELINE_BLOBS_MEMORY_MB')
if ($OverridesPath) {
    $overrides = Get-Content -LiteralPath $OverridesPath -Raw | ConvertFrom-Json
    if ($overrides -isnot [pscustomobject]) { throw 'OverridesPath must contain a JSON object' }
    foreach ($entry in $overrides.PSObject.Properties) {
        if ($entry.Name -notin $allowed -or $null -eq $entry.Value -or
            $entry.Value -is [array] -or $entry.Value -is [pscustomobject] -or $entry.Value -is [bool]) {
            throw "Unsupported override: $($entry.Name)"
        }
        $value = [string]$entry.Value
        if ($value -match '[\r\n\x00]') { throw 'Override values must be single-line strings or numbers' }
        $envValues[$entry.Name] = $value
    }
}
$launchPath = Join-Path $source 'bin\launch.ps1'
$launcher = [IO.File]::ReadAllText($launchPath)
$cleanup = 'Get-ChildItem env:LARP_* | ForEach-Object { Remove-Item "env:$($_.Name)" }'
$environmentAnchor = '$logs = Join-Path $here ''logs'''
if ($launcher.IndexOf($cleanup) -lt 0 -or $launcher.IndexOf($cleanup) -gt $launcher.IndexOf($environmentAnchor)) {
    throw 'Unsupported launch.ps1 cleanup order'
}
$block = @('# Pressure measurement overrides: applied after launcher cleanup/defaults.')
foreach ($key in $envValues.Keys) {
    $escaped = $envValues[$key].Replace("'", "''")
    $block += ('$env:' + $key + " = '" + $escaped + "'")
}
$launcher = Insert-Before $launcher $environmentAnchor ($block -join "`r`n")
$launcher = Insert-Before $launcher '$args_ += ''--''' ('$args_ += @(''--card-budget'', ''' + $CardBudgetMiB + ''')')
$launcher = Insert-Before $launcher '$null = $p.Handle' '$p.Id | Set-Content -LiteralPath (Join-Path $here ''pressure-pid.tmp'') -Encoding ASCII; Move-Item -LiteralPath (Join-Path $here ''pressure-pid.tmp'') -Destination (Join-Path $here ''pressure-pid.txt'')'
$launcher = Insert-Before $launcher 'exit $p.ExitCode' '$p.ExitCode | Set-Content -LiteralPath (Join-Path $here ''pressure-exit-code.tmp'') -Encoding ASCII; Move-Item -LiteralPath (Join-Path $here ''pressure-exit-code.tmp'') -Destination (Join-Path $here ''pressure-exit-code.txt'')'
$tokens = $null; $parseErrors = $null
$null = [Management.Automation.Language.Parser]::ParseInput($launcher, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors) { throw 'Patched launcher did not parse' }
$cacheProvenance = [ordered]@{ mode = 'empty' }
if ($warm) {
    $inventory = Cache-Inventory $warm
    if (-not $inventory.file_count) { throw 'WarmCache is empty; omit it for a cold LARP-cache run' }
}

$null = New-Item -ItemType Directory -Path $dest
$null = New-Item -ItemType Directory -Path (Join-Path $dest 'bin')
# Do not merge replacement shaders from different builds: copy the new set in full.
foreach ($item in Get-ChildItem -LiteralPath (Join-Path $source 'bin') -Force | Where-Object Name -ne 'shader-replace') {
    Copy-Item -LiteralPath $item.FullName -Destination (Join-Path $dest 'bin') -Recurse
}
Copy-Item -LiteralPath $shaders -Destination (Join-Path $dest 'bin\shader-replace') -Recurse
Copy-Item -LiteralPath (Join-Path $source 'data') -Destination $dest -Recurse
if ($warm) {
    $cacheCopy = Join-Path $dest 'cache'
    Copy-Item -LiteralPath $warm -Destination $cacheCopy -Recurse -Force
    $copied = Cache-Inventory $cacheCopy
    if ($copied.inventory_sha256 -ne $inventory.inventory_sha256) { throw 'WarmCache copy differs from source inventory; stage is incomplete' }
    $cacheProvenance = [ordered]@{ mode = 'copied-warm'; source = $warm
        file_count = $copied.file_count; total_bytes = $copied.total_bytes; inventory_sha256 = $copied.inventory_sha256 }
}
Copy-Item -LiteralPath $binary -Destination (Join-Path $dest 'bin\larp.exe') -Force
foreach ($file in $configFiles) { Copy-Item -LiteralPath $file.FullName -Destination $dest }
# Windows PowerShell 5.1 Get-Content defaults to ANSI unless it detects a BOM.
[IO.File]::WriteAllText((Join-Path $dest 'game-dir.txt'), ((Split-Path -Parent $game) + "`r`n"), (New-Object Text.UTF8Encoding($true)))
# This package parser accepts only these two keys. Card budget is a CLI argument.
Write-Utf8 (Join-Path $dest 'options.ini') "frame_rate = 60`r`nstream_budget = $StreamBudgetMiB`r`n"
Write-Utf8 (Join-Path $dest 'bin\launch.ps1') $launcher
$manifest = [ordered]@{
    schema = 'pressure-stage@1'; utc = [DateTime]::UtcNow.ToString('o')
    source_runtime = $source; runtime = $dest; game_exe = $game
    console = 'series-s'
    cache_state = $(if ($warm) { 'copied warm LARP cache; reuse unverified; driver cache uncontrolled' } else { 'empty LARP cache; driver cache uncontrolled' })
    cache_provenance = $cacheProvenance
    card_budget_mib = $CardBudgetMiB; stream_budget_mib = $StreamBudgetMiB; environment = $envValues
    larp_sha256 = (Get-FileHash -LiteralPath (Join-Path $dest 'bin\larp.exe') -Algorithm SHA256).Hash
    source_launcher_sha256 = (Get-FileHash -LiteralPath $launchPath -Algorithm SHA256).Hash
    launcher_sha256 = (Get-FileHash -LiteralPath (Join-Path $dest 'bin\launch.ps1') -Algorithm SHA256).Hash
    replacement_shaders_sha256 = @(Get-ChildItem -LiteralPath (Join-Path $dest 'bin\shader-replace') -Recurse -File | ForEach-Object {
        @{ relative_path = $_.FullName.Substring($dest.Length + 1); sha256 = (Get-FileHash -LiteralPath $_.FullName).Hash }
    })
    game_sha256 = (Get-FileHash -LiteralPath $game -Algorithm SHA256).Hash
    binary_build_commit = $BuildCommit
    build_commit_provenance = 'caller assertion; binary and replacement shader hashes are measured'
    harness_commit = (& git -C $repo rev-parse HEAD 2>$null)
    data_sha256 = @(Get-ChildItem -LiteralPath (Join-Path $dest 'data') -Recurse -File | ForEach-Object {
        @{ relative_path = $_.FullName.Substring($dest.Length + 1); sha256 = (Get-FileHash -LiteralPath $_.FullName).Hash }
    })
}
Write-Utf8 (Join-Path $dest 'pressure-stage.json') ($manifest | ConvertTo-Json -Depth 8)
Write-Host "Prepared $dest. Original runtime, cache, and saves were not changed."
