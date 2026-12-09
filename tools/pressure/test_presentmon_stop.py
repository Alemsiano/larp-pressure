"""Native named-stop regression; no game, PresentMon, ETW, or GPU is used."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


HELPER = Path(__file__).with_name("Stop-PresentMon.ps1")
SHELLS = [path for name in ("powershell", "pwsh") if (path := shutil.which(name))]


@unittest.skipUnless(os.name == "nt" and SHELLS, "Windows native named-stop tests")
class PresentMonStopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        if not compiler.is_file():
            raise unittest.SkipTest(".NET Framework C# compiler is unavailable")
        cls.temporary = tempfile.TemporaryDirectory(prefix="pressure named stop ")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.executable = cls.root / "native stop fixture.exe"
        source = cls.root / "fixture.cs"
        source.write_text("""
using System;
using System.Diagnostics;
using System.Threading;
class NativeFixture {
    static int Main(string[] args) {
        string name = args[args.Length - 1];
        if (args[0] == "--capture") {
            using (var signal = new EventWaitHandle(false, EventResetMode.ManualReset, name))
            using (var naturalExit = new EventWaitHandle(false, EventResetMode.ManualReset, "NaturalExit-" + name)) {
                Console.Out.WriteLine("ready");
                if (WaitHandle.WaitAny(new WaitHandle[] { signal, naturalExit }) == 1) {
                    Thread.Sleep(int.Parse(Environment.GetEnvironmentVariable("PRESSURE_TEST_OWNER_DELAY_MS")));
                    Console.Out.WriteLine("natural exit during helper startup");
                }
                Console.Out.WriteLine("capture flushed");
            }
            return int.Parse(Environment.GetEnvironmentVariable("PRESSURE_TEST_OWNER_EXIT"));
        }
        if (args.Length != 3 || args[0] != "--terminate_existing_session" || args[1] != "--session_name") return 24;
        Console.Out.WriteLine("stop stdout");
        Console.Error.WriteLine("stop stderr");
        if (Environment.GetEnvironmentVariable("PRESSURE_TEST_RACE") == "1") {
            // Owner is still waiting when the helper starts: this is not the early HasExited path.
            using (var owner = Process.GetProcessById(int.Parse(Environment.GetEnvironmentVariable("PRESSURE_TEST_OWNER_PID"))))
            using (var naturalExit = EventWaitHandle.OpenExisting("NaturalExit-" + name)) {
                naturalExit.Set();
                if (Environment.GetEnvironmentVariable("PRESSURE_TEST_OWNER_DELAY_MS") == "0") owner.WaitForExit();
                else Console.Out.WriteLine("owner still running before helper exit: " + !owner.HasExited);
            }
        }
        string forcedCode = Environment.GetEnvironmentVariable("PRESSURE_TEST_HELPER_EXIT");
        if (!String.IsNullOrEmpty(forcedCode)) return int.Parse(forcedCode);
        try { using (var signal = EventWaitHandle.OpenExisting(name)) { signal.Set(); } }
        catch (WaitHandleCannotBeOpenedException) { return 23; }
        return 0;
    }
}
""", encoding="utf-8")
        subprocess.run([str(compiler), "/nologo", "/target:exe", f"/out:{cls.executable}", str(source)],
                       check=True, capture_output=True, text=True)

    def run_stop(self, shell, wrong_name=False, helper_exit=None, owner_exit=None, failed=False, owner_delay_ms=0):
        with tempfile.TemporaryDirectory(dir=self.root) as output_dir:
            script = """
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
. $env:PRESSURE_TEST_HELPER
$ownedName = 'Pressure-12345-' + [Guid]::NewGuid().ToString('N')
$otherName = 'Pressure-23456-' + [Guid]::NewGuid().ToString('N')
$owned = $null; $other = $null
try {
    $owned = Start-Process $env:PRESSURE_TEST_EXE -ArgumentList @('--capture', $ownedName) -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $env:PRESSURE_TEST_OUTPUT 'owned.log')
    $other = Start-Process $env:PRESSURE_TEST_EXE -ArgumentList @('--capture', $otherName) -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $env:PRESSURE_TEST_OUTPUT 'other.log')
    $null = $owned.Handle; $null = $other.Handle
    $deadline = [DateTime]::UtcNow.AddSeconds(10)
    while ((Get-Content -LiteralPath (Join-Path $env:PRESSURE_TEST_OUTPUT 'owned.log') -Raw) -notmatch 'ready' -or
           (Get-Content -LiteralPath (Join-Path $env:PRESSURE_TEST_OUTPUT 'other.log') -Raw) -notmatch 'ready') {
        if ([DateTime]::UtcNow -gt $deadline) { throw 'Fixture did not become ready' }
        Start-Sleep -Milliseconds 20
    }
    $env:PRESSURE_TEST_OWNER_PID = [string]$owned.Id
    $nonOwnedRejected = $false
    try { $null = Stop-PressurePresentMon $env:PRESSURE_TEST_EXE $owned 'IntelPresentMon' $env:PRESSURE_TEST_OUTPUT } catch {
        $nonOwnedRejected = -not (Test-Path -LiteralPath (Join-Path $env:PRESSURE_TEST_OUTPUT 'presentmon-stop.json'))
    }
    $name = if ($env:PRESSURE_TEST_WRONG -eq '1') { 'Pressure-12345-' + [Guid]::NewGuid().ToString('N') } else { $ownedName }
    $failed = $false
    try { $null = Stop-PressurePresentMon $env:PRESSURE_TEST_EXE $owned $name $env:PRESSURE_TEST_OUTPUT } catch { $failed = $true }
    @{ failed=$failed; owned_exited=$owned.HasExited; other_exited=$other.HasExited; non_owned_rejected=$nonOwnedRejected
       status=(Get-Content -LiteralPath (Join-Path $env:PRESSURE_TEST_OUTPUT 'presentmon-stop.json') -Raw | ConvertFrom-Json) } | ConvertTo-Json -Depth 5 -Compress
} finally {
    foreach ($fixture in @($owned, $other)) {
        if ($fixture) {
            if (-not $fixture.HasExited) { Stop-Process -InputObject $fixture -Force }
            $fixture.WaitForExit(); $fixture.Dispose()
        }
    }
}
"""
            env = {key: value for key, value in os.environ.items() if key.lower() != "psmodulepath"}
            env.update(PRESSURE_TEST_HELPER=str(HELPER), PRESSURE_TEST_EXE=str(self.executable),
                       PRESSURE_TEST_OUTPUT=output_dir, PRESSURE_TEST_WRONG="1" if wrong_name else "0",
                       PRESSURE_TEST_HELPER_EXIT="" if helper_exit is None else str(helper_exit),
                       PRESSURE_TEST_OWNER_EXIT=str(owner_exit or 0), PRESSURE_TEST_RACE="1" if owner_exit is not None else "0",
                       PRESSURE_TEST_OWNER_DELAY_MS=str(owner_delay_ms))
            encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
            result = subprocess.run([shell, "-NoProfile", "-EncodedCommand", encoded],
                                    env=env, capture_output=True, text=True, timeout=40)
            self.assertEqual(result.returncode, 0, result.stderr)
            captured = json.loads(result.stdout)
            self.assertEqual(captured["failed"], failed)
            owner_finished = owner_exit is not None or (not wrong_name and helper_exit is None)
            self.assertEqual(captured["owned_exited"], owner_finished)
            self.assertFalse(captured["other_exited"])
            self.assertTrue(captured["non_owned_rejected"])
            self.assertTrue(captured["status"]["request_sent"])
            self.assertEqual(captured["status"]["helper_exit_code"], 23 if wrong_name else (helper_exit or 0))
            self.assertEqual(captured["status"]["presentmon_exit_code"], (owner_exit or 0) if owner_finished else None)
            self.assertEqual(captured["status"]["session_already_closed"], helper_exit == 7 and owner_exit == 0)
            self.assertEqual(captured["status"]["error"] is not None, failed)
            for stream, expected in (("stdout", "stop stdout"), ("stderr", "stop stderr")):
                expected_lines = [expected]
                if stream == "stdout" and owner_delay_ms:
                    expected_lines.append("owner still running before helper exit: True")
                self.assertEqual((Path(output_dir) / f"presentmon-stop.{stream}.log").read_text(encoding="utf-8-sig").splitlines(), expected_lines)
            if owner_finished:
                self.assertIn("capture flushed", (Path(output_dir) / "owned.log").read_text(encoding="utf-8-sig"))
            if owner_exit is not None:
                self.assertIn("natural exit during helper startup", (Path(output_dir) / "owned.log").read_text(encoding="utf-8-sig"))

    def test_owned_named_stop_flushes_capture_and_leaves_other_session_running(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                self.run_stop(shell)

    def test_missing_owned_session_retains_nonzero_helper_status_and_output(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                self.run_stop(shell, wrong_name=True, failed=True)

    def test_session_gone_race_accepts_only_exit_seven_with_successful_owner(self):
        for shell in SHELLS:
            for helper_exit, owner_exit, failed in ((7, 0, False), (7, 5, True), (7, None, True), (23, 0, True)):
                with self.subTest(shell=shell, helper_exit=helper_exit, owner_exit=owner_exit):
                    self.run_stop(shell, helper_exit=helper_exit, owner_exit=owner_exit, failed=failed,
                                  owner_delay_ms=250 if helper_exit == 7 and owner_exit == 0 else 0)


if __name__ == "__main__":
    unittest.main()
