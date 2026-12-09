function Stop-PressurePresentMon {
    param(
        [Parameter(Mandatory)][string]$FilePath,
        [Parameter(Mandatory)][Diagnostics.Process]$CaptureProcess,
        [Parameter(Mandatory)][ValidatePattern('^Pressure-[1-9][0-9]*-[0-9a-f]{32}$')][string]$SessionName,
        [Parameter(Mandatory)][string]$RunDir
    )
    $stopProcess = $null
    $status = [ordered]@{ session_name = $SessionName; presentmon_pid = $CaptureProcess.Id
        request_sent = $false; helper_exit_code = $null; presentmon_exit_code = $null
        session_already_closed = $false; error = $null }
    try {
        if (-not $CaptureProcess.HasExited) {
            # Never issue a global stop: this name belongs to this capture alone.
            $stopProcess = Start-Process -FilePath $FilePath -WindowStyle Hidden -PassThru `
                -ArgumentList @('--terminate_existing_session', '--session_name', $SessionName) `
                -RedirectStandardOutput (Join-Path $RunDir 'presentmon-stop.stdout.log') `
                -RedirectStandardError (Join-Path $RunDir 'presentmon-stop.stderr.log')
            $null = $stopProcess.Handle
            $status.request_sent = $true
            if (-not $stopProcess.WaitForExit(10000)) { throw 'PresentMon stop helper did not finish' }
            $status.helper_exit_code = $stopProcess.ExitCode
            if ($status.helper_exit_code -ne 0) {
                # A removed session can still be draining its CSV before exit.
                if ($status.helper_exit_code -eq 7 -and -not $CaptureProcess.WaitForExit(10000)) {
                    throw 'PresentMon did not finish after its named session disappeared'
                }
                if ($CaptureProcess.HasExited) { $status.presentmon_exit_code = $CaptureProcess.ExitCode }
                # Pinned 2.6.1 returns 7 when the named session is already gone.
                if ($status.helper_exit_code -ne 7 -or $null -eq $status.presentmon_exit_code -or $status.presentmon_exit_code -ne 0) {
                    throw 'PresentMon stop helper failed; inspect its output'
                }
                $status.session_already_closed = $true
            }
            if (-not $CaptureProcess.WaitForExit(10000)) { throw 'PresentMon did not finish after its named session stop' }
        }
        $status.presentmon_exit_code = $CaptureProcess.ExitCode
        if ($status.presentmon_exit_code -ne 0) { throw 'PresentMon exited unsuccessfully after stopping' }
        return [pscustomobject]$status
    } catch {
        $status.error = $_.Exception.Message
        throw
    } finally {
        if ($stopProcess) {
            if (-not $stopProcess.HasExited) { Stop-Process -InputObject $stopProcess -Force -ErrorAction SilentlyContinue }
            $stopProcess.Dispose()
        }
        [IO.File]::WriteAllText((Join-Path $RunDir 'presentmon-stop.json'),
            ($status | ConvertTo-Json -Depth 4), (New-Object Text.UTF8Encoding($false)))
    }
}
