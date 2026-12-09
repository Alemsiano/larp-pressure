"""Read-only preflight regression tests; no Capture-Run, game, or security changes."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest


HELPER = Path(__file__).with_name("Preflight-Defender.ps1")


@unittest.skipUnless(os.name == "nt" and shutil.which("powershell"), "Windows PowerShell preflight tests")
class DefenderPreflightTests(unittest.TestCase):
    def powershell(self, body, **inputs):
        script = ". $env:PRESSURE_TEST_HELPER\n" + body
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        env = {key: value for key, value in os.environ.items() if key.lower() != "psmodulepath"}
        env.update(PRESSURE_TEST_HELPER=str(HELPER), PRESSURE_TEST_INPUT=json.dumps(inputs))
        result = subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", encoded],
                                env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def resolve(self, declared, observation):
        return self.powershell("""
$inputValue = $env:PRESSURE_TEST_INPUT | ConvertFrom-Json
try {
    $resolved = Resolve-PressureDefenderPreflight $inputValue.declared $inputValue.observation
    @{ allowed = $true; result = $resolved } | ConvertTo-Json -Depth 8 -Compress
} catch { @{ allowed = $false } | ConvertTo-Json -Compress }
""", declared=declared, observation=observation)

    def test_not_installed_requires_both_native_observations_absent(self):
        absent = {"service_status": "absent", "engine_status": "absent", "engine_files": [], "errors": []}
        allowed = self.resolve("not-installed", absent)
        self.assertTrue(allowed["allowed"])
        self.assertEqual(allowed["result"]["status"], "not-applicable")
        self.assertEqual(allowed["result"]["observed"], absent)
        self.assertIn("no exclusion was added", allowed["result"]["reason"])
        for observation in (None, {}, {"service_status": "absent"},
                            {"service_status": "unknown", "engine_status": "absent"},
                            {"service_status": "absent", "engine_status": "unknown"},
                            {"service_status": "present", "engine_status": "absent"},
                            {"service_status": "absent", "engine_status": "present"}):
            with self.subTest(observation=observation):
                self.assertFalse(self.resolve("not-installed", observation)["allowed"])

    def test_boolean_attestation_remains_compatible_and_missing_declaration_rejects(self):
        unknown = {"service_status": "unknown", "engine_status": "unknown"}
        result = self.resolve(True, unknown)
        self.assertTrue(result["allowed"])
        self.assertEqual(result["result"]["status"], "operator-confirmed-exclusion")
        self.assertEqual(result["result"]["observed"], unknown)
        for declared in (None, False, "true", "unknown"):
            with self.subTest(declared=declared):
                self.assertFalse(self.resolve(declared, {"service_status": "absent", "engine_status": "absent"})["allowed"])

    def test_native_probe_errors_remain_unknown_and_block_not_installed(self):
        result = self.powershell("""
function Get-CimInstance { throw 'synthetic service access denied' }
function Test-Path { throw 'synthetic path access denied' }
$observation = Get-PressureDefenderObservation
$allowed = $false
try { $null = Resolve-PressureDefenderPreflight 'not-installed' $observation; $allowed = $true } catch {}
@{ observed = $observation; allowed = $allowed } | ConvertTo-Json -Depth 8 -Compress
""")
        self.assertFalse(result["allowed"])
        self.assertEqual(result["observed"]["service_status"], "unknown")
        self.assertEqual(result["observed"]["engine_status"], "unknown")
        self.assertEqual(len(result["observed"]["errors"]), 2)

    def test_native_probe_absence_and_present_engine_do_not_require_security_changes(self):
        for present in (False, True):
            with self.subTest(engine_present=present):
                result = self.powershell("""
function Get-CimInstance { return @() }
$enginePresent = ($env:PRESSURE_TEST_INPUT | ConvertFrom-Json).present
function Test-Path { param($LiteralPath, $PathType, $ErrorAction) return ($enginePresent -and $PathType -eq 'Leaf') }
Get-PressureDefenderObservation | ConvertTo-Json -Depth 8 -Compress
""", present=present)
                self.assertEqual(result["service_status"], "absent")
                self.assertEqual(result["engine_status"], "present" if present else "absent")
                self.assertEqual(result["errors"], [])


if __name__ == "__main__":
    unittest.main()
