"""Compile the collector's actual helper; pure cases never call user32 or start a game."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

SHELLS = [path for name in ("powershell", "pwsh") if (path := shutil.which(name))]

@unittest.skipUnless(os.name == "nt" and SHELLS, "Windows PowerShell classification tests")
class ForegroundTests(unittest.TestCase):
    def test_unknown_is_not_false_and_only_a_matching_pid_is_true(self):
        script = r"""
$ErrorActionPreference = 'Stop'
$source = [IO.File]::ReadAllText($env:PRESSURE_TEST_CAPTURE)
$native = [regex]::Match($source, "(?s)Add-Type -TypeDefinition @'\r?\n(.*?)\r?\n'@")
Add-Type -TypeDefinition $native.Groups[1].Value
[ordered]@{
    no_window = [PressureMemory]::ForegroundMatches([IntPtr]::Zero, 1, 42, 42)
    no_thread = [PressureMemory]::ForegroundMatches([IntPtr]1, 0, 42, 42)
    no_process = [PressureMemory]::ForegroundMatches([IntPtr]1, 1, 0, 42)
    matching = [PressureMemory]::ForegroundMatches([IntPtr]1, 1, 42, 42)
    foreign = [PressureMemory]::ForegroundMatches([IntPtr]1, 1, 43, 42)
} | ConvertTo-Json -Compress
"""
        env = {k: v for k, v in os.environ.items() if k.lower() != "psmodulepath"}
        env["PRESSURE_TEST_CAPTURE"] = str(Path(__file__).with_name("Capture-Run.ps1"))
        for shell in SHELLS:
            with self.subTest(shell=shell):
                result = subprocess.run([shell, "-NoProfile", "-EncodedCommand", base64.b64encode(script.encode("utf-16-le")).decode("ascii")], env=env, text=True, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), dict(no_window=None, no_thread=None, no_process=None, matching=True, foreign=False))
