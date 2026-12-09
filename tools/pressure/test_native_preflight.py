"""Exercise native stderr/exit codes without Capture-Run, game, or security changes."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


HELPER = Path(__file__).with_name("Preflight-Native.ps1")
SHELLS = [path for name in ("powershell", "pwsh") if (path := shutil.which(name))]


@unittest.skipUnless(os.name == "nt" and SHELLS, "Windows native preflight tests")
class NativePreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        if not compiler.is_file():
            raise unittest.SkipTest(".NET Framework C# compiler is unavailable")
        cls.temporary = tempfile.TemporaryDirectory(prefix="pressure native 'io' ")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.executable = cls.root / "native fixture.exe"
        source = cls.root / "fixture.cs"
        source.write_text("""
using System;
class NativeFixture {
    static int Main(string[] args) {
        Console.Out.WriteLine("fixture stdout");
        Console.Error.WriteLine(args.Length > 0 && args[0] == "--help"
            ? "PresentMon 2.6.1" : "larp.exe: shader heap 1024 MiB");
        return int.Parse(Environment.GetEnvironmentVariable("PRESSURE_TEST_EXIT"));
    }
}
""", encoding="utf-8")
        subprocess.run([str(compiler), "/nologo", "/target:exe", f"/out:{cls.executable}", str(source)],
                       check=True, capture_output=True, text=True)

    def capture(self, shell, argument, exit_code):
        with tempfile.TemporaryDirectory(dir=self.root) as output_dir:
            output = Path(output_dir) / "native evidence.txt"
            script = """
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if (Get-Variable PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {
    $PSNativeCommandUseErrorActionPreference = $true
}
. $env:PRESSURE_TEST_HELPER
$code = Invoke-PressureNativePreflight $env:PRESSURE_TEST_EXE $env:PRESSURE_TEST_ARGUMENT $env:PRESSURE_TEST_OUTPUT
@{ exit_code = $code; error_action = $ErrorActionPreference.ToString()
   help_valid = (Test-PressurePresentMonHelp $code ([IO.File]::ReadAllText($env:PRESSURE_TEST_OUTPUT)))
   wrong_version_valid = (Test-PressurePresentMonHelp 1 'PresentMon 2.6.0') } | ConvertTo-Json -Compress
"""
            encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
            env = {key: value for key, value in os.environ.items() if key.lower() != "psmodulepath"}
            env.update(PRESSURE_TEST_HELPER=str(HELPER), PRESSURE_TEST_EXE=str(self.executable),
                       PRESSURE_TEST_ARGUMENT=argument, PRESSURE_TEST_OUTPUT=str(output),
                       PRESSURE_TEST_EXIT=str(exit_code))
            result = subprocess.run([shell, "-NoProfile", "-EncodedCommand", encoded],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            captured = json.loads(result.stdout)
            self.assertEqual(captured["exit_code"], exit_code)
            self.assertEqual(captured["error_action"], "Stop")
            self.assertEqual(captured["help_valid"], argument == "--help" and exit_code == 1)
            self.assertFalse(captured["wrong_version_valid"])
            expected_error = "PresentMon 2.6.1" if argument == "--help" else "larp.exe: shader heap 1024 MiB"
            self.assertEqual(output.with_suffix(".stdout.txt").read_text(encoding="utf-8-sig").splitlines(),
                             ["fixture stdout"])
            self.assertEqual(output.with_suffix(".stderr.txt").read_text(encoding="utf-8-sig").splitlines(),
                             [expected_error])
            self.assertEqual(output.read_text(encoding="utf-8-sig").splitlines(),
                             ["fixture stdout", expected_error])

    def test_stderr_does_not_abort_a_zero_exit_native_command(self):
        for shell in SHELLS:
            for argument in ("--help", "nv-profile"):
                with self.subTest(shell=shell, argument=argument):
                    self.capture(shell, argument, 0)

    def test_presentmon_help_requires_exit_one_and_the_pinned_version(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                self.capture(shell, "--help", 1)

    def test_nonzero_native_exit_is_retained_with_both_streams(self):
        for shell in SHELLS:
            for argument in ("--help", "nv-profile"):
                with self.subTest(shell=shell, argument=argument):
                    self.capture(shell, argument, 23)


if __name__ == "__main__":
    unittest.main()
