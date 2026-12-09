# Native preflight output must not become a PowerShell 5.1 ErrorRecord.
function Invoke-PressureNativePreflight {
    param(
        [Parameter(Mandatory)][string]$FilePath,
        [Parameter(Mandatory)][ValidateSet('--help', 'nv-profile')][string]$Argument,
        [Parameter(Mandatory)][string]$OutputPath
    )
    $stdout = [IO.Path]::ChangeExtension($OutputPath, '.stdout.txt')
    $stderr = [IO.Path]::ChangeExtension($OutputPath, '.stderr.txt')
    $process = Start-Process -FilePath $FilePath -ArgumentList $Argument -WindowStyle Hidden `
        -RedirectStandardOutput $stdout -RedirectStandardError $stderr -Wait -PassThru
    try {
        # Legacy combined file: stdout then stderr, not their original interleaving.
        [IO.File]::WriteAllText($OutputPath,
            [IO.File]::ReadAllText($stdout) + [IO.File]::ReadAllText($stderr),
            (New-Object Text.UTF8Encoding($false)))
        if ($null -eq $process.ExitCode) { throw 'Native preflight exit code is unavailable' }
        return $process.ExitCode
    } finally {
        $process.Dispose()
    }
}

function Test-PressurePresentMonHelp {
    param([int]$ExitCode, [string]$HelpText)
    # The pinned 2.6.1 CLI prints help to stderr and exits 1, not 0.
    return ($ExitCode -eq 1 -and $HelpText -match '(?m)^PresentMon 2\.6\.1\r?$')
}
