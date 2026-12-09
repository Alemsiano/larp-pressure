"""Synthetic evidence and fake staging files only; no game/GPU processes are started."""
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("pressure_summary", HERE / "summarize.py")
summary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summary)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.run = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.put("collection.json", {"schema": "pressure-collection@1", "larp_pid": 42,
                 "larp_exit_code": 0, "presentmon_exit_code": 0,
                 "presentmon_start_qpc_ms": 12000, "presentmon_end_qpc_ms": 3612000})
        self.put("collection-start.json", {"utc": "2026-12-08T00:00:00Z", "qpc_ms": 12000,
                 "local_utc_offset_minutes": 0,
                 "initial_pagefiles": [{"AllocatedBaseSize": 16384, "CurrentUsage": 64}]})
        self.put("pressure-stage.json", {"binary_build_commit": "a" * 40})
        self.put("scene.json", {"scene_id": "synthetic", "start_save_sha256": "b" * 64,
                 "route_instructions": "test", "weather_time_traffic": "test",
                 "internal_resolution_observed": "960x540", "frame_generation": False})
        self.markers = [{"event": event, "qpc_ms": stamp} for event, stamp in (
            ("compilation-start", 1000), ("compilation-done", 11000),
            ("route-start", 12000), ("route-end", 3612000))]
        self.write_markers()
        self.frames("0x1")
        for name in ("presentmon.stdout.log", "presentmon.stderr.log"):
            (self.run / name).write_text("")
        (self.run / "play.log").write_text("INFO build synthetic\nINFO title exited with 0\n")
        self.table("memory.csv", ["qpc_ms", "peak_private_commit_bytes", "pagefile_allocated_mb", "pagefile_used_mb"],
                   [[12000 + i * 1000, 12000000000, 17408, 128] for i in range(3601)])
        first = datetime(2026, 12, 8, tzinfo=timezone.utc)
        self.table("gpu.csv", ["timestamp", "memory.used [MiB]", "power.draw [W]", "clocks.current.graphics [MHz]", "temperature.gpu"],
                   [[(first + timedelta(seconds=i)).strftime("%Y/%m/%d %H:%M:%S.%f"), 7000, 100, 2400, 75] for i in range(3601)])

    def put(self, name, value):
        (self.run / name).write_text(json.dumps(value), encoding="utf-8")

    def table(self, name, fields, rows):
        with (self.run / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(fields)
            writer.writerows(rows)

    def write_markers(self):
        (self.run / "markers.jsonl").write_text("\n".join(json.dumps(marker) for marker in self.markers))

    def frames(self, chain):
        self.table("frames.csv", ["Application", "ProcessID", "SwapChainAddress", "TimeInSeconds", "msBetweenPresents", "QPCTime", "msBetweenDisplayChange"],
                   [["larp.exe", 42, chain, i * 0.25, 250 if i else "NA", (12000 + i * 250) / 1000, 250 if i else "NA"] for i in range(14401)])

    def test_valid_capture_is_not_acceptance_and_commit_is_not_working_set(self):
        report = summary.summarize(self.run)
        self.assertEqual(report["capture_status"], "valid")
        self.assertIn("unassessed", report["acceptance_status"])
        self.assertEqual(report["pacing"]["one_percent_low_fps"], 4)
        self.assertEqual(report["memory"]["peak_process_commit_bytes"], 12000000000)
        self.assertEqual(report["memory"]["pagefile_allocated_growth_mib"], 1024)
        self.assertEqual(report["cold_compile_marked_seconds"], 10)

    def test_p99_is_not_one_percent_low_and_hitch_is_never_trimmed(self):
        fields, rows = summary.read_csv(self.run / "frames.csv")
        rows[-1]["msBetweenPresents"] = "300"
        self.table("frames.csv", fields, [[row[key] for key in fields] for row in rows])
        report = summary.summarize(self.run)
        self.assertEqual(report["pacing"]["hitches_over_250ms"], 1)
        self.assertEqual(report["pacing"]["p99_ms"], 250)
        self.assertAlmostEqual(report["pacing"]["one_percent_low_fps"], 1000 * 144 / (143 * 250 + 300))
        self.assertIn("hitches_need_streaming_boundaries_and_qpc", report["flags"])
        self.markers += [{"event": "streaming-start", "qpc_ms": 3600000},
                         {"event": "streaming-end", "qpc_ms": 3613000}]
        self.write_markers()
        report = summary.summarize(self.run)
        self.assertEqual(report["pacing"]["hitches_inside_marked_streaming"], 1)
        self.assertEqual(report["pacing"]["hitches_outside_marked_streaming"], 0)

    def test_etw_loss_invalidates_even_exit_zero(self):
        (self.run / "presentmon.stderr.log").write_text("warning: 3 ETW events were lost.\n")
        report = summary.summarize(self.run)
        self.assertEqual(report["capture_status"], "inconclusive")
        self.assertIn("presentmon_events_lost_or_overflowed", report["flags"])

    def test_second_swapchain_is_not_silently_combined(self):
        with (self.run / "frames.csv").open("a") as handle:
            handle.write("larp.exe,42,0x2,5,10,17000\n")
        self.assertIn("multiple_swapchains_select_explicitly", summary.summarize(self.run)["flags"])
        self.assertEqual(summary.summarize(self.run, "0x1")["capture_status"], "valid")

    def test_device_removal_is_failure_despite_process_exit_zero(self):
        (self.run / "play.log").write_text("INFO build synthetic\nERROR 0x887A0005\n")
        self.assertEqual(summary.summarize(self.run)["capture_status"], "failed")

    def test_missing_capture_cannot_pass(self):
        (self.run / "frames.csv").unlink()
        self.assertEqual(summary.summarize(self.run)["capture_status"], "inconclusive")

    def test_copied_warm_cache_never_reports_cold_compilation(self):
        self.put("pressure-stage.json", {"cache_state": "copied warm LARP cache; reuse unverified",
                 "cache_provenance": {"mode": "copied-warm", "inventory_sha256": "c" * 64}})
        report = summary.summarize(self.run)
        self.assertEqual(report["capture_status"], "valid")
        self.assertIsNone(report["cold_compile_marked_seconds"])
        self.assertIn("warm", report["cold_compile_exclusion_reason"])
        self.assertEqual(report["startup_marked_seconds"], 10)
        self.assertEqual(report["cache_inventory_sha256"], "c" * 64)

    def test_sparse_telemetry_does_not_prove_hour_coverage(self):
        self.table("memory.csv", ["qpc_ms", "peak_private_commit_bytes"], [[12000, 12000000000]])
        self.assertIn("memory_coverage_incomplete_or_gap_over_5_seconds", summary.summarize(self.run)["flags"])
        fields, gpu = summary.read_csv(self.run / "gpu.csv")
        self.table("gpu.csv", fields, [[gpu[0][key] for key in fields]])
        self.assertIn("gpu_coverage_incomplete_or_gap_over_5_seconds", summary.summarize(self.run)["flags"])

    def test_scene_markers_may_repeat_but_route_start_may_not(self):
        self.markers += [{"event": "scene", "qpc_ms": 13000}, {"event": "scene", "qpc_ms": 14000}]
        self.write_markers()
        self.assertEqual(summary.summarize(self.run)["capture_status"], "valid")
        self.markers.append({"event": "route-start", "qpc_ms": 12001})
        self.write_markers()
        self.assertIn("duplicate_marker_route-start", summary.summarize(self.run)["flags"])

    def test_telemetry_outside_capture_cannot_hide_missing_boundary(self):
        self.assertFalse(summary.covered([-10000, *range(1800000, 3600001, 1000)], 0, 3600000))
        self.assertFalse(summary.covered([*range(0, 1800001, 1000), 3610000], 0, 3600000))
        self.assertTrue(summary.covered(range(0, 3600001, 1000), 0, 3600000))

    def test_timestamps_without_numeric_memory_do_not_make_valid_evidence(self):
        fields, rows = summary.read_csv(self.run / "memory.csv")
        for invalid in ("NA", "-1", "nan"):
            for row in rows:
                row["peak_private_commit_bytes"] = invalid
            self.table("memory.csv", fields, [[row[key] for key in fields] for row in rows])
            report = summary.summarize(self.run)
            self.assertEqual(report["capture_status"], "inconclusive")
            self.assertIn("memory_metric_unavailable_or_invalid_peak_private_commit_bytes", report["flags"])


@unittest.skipUnless(os.name == "nt" and shutil.which("powershell"), "Windows PowerShell staging tests")
class StageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.source = self.root / "original runtime"
        (self.source / "bin" / "dlss").mkdir(parents=True)
        (self.source / "data").mkdir()
        (self.source / "cache").mkdir()
        (self.source / "cache" / "keep.txt").write_text("original cache")
        (self.source / "data" / "save").write_text("original save")
        (self.source / "bin" / "larp.exe").write_text("fake, never executed")
        (self.source / "bin" / "dlss" / "nvngx_dlss.dll").write_text("fake")
        (self.source / "series-s.cmd").write_text("@echo off\n")
        (self.source / "bin" / "shader-replace").mkdir()
        (self.source / "bin" / "shader-replace" / "stale.dxil").write_text("old")
        self.shaders = self.root / "new shaders"
        self.shaders.mkdir()
        (self.shaders / "new.dxil").write_text("new")
        self.game = self.root / "gáme folder" / "game_scarlett_master.exe"
        self.game.parent.mkdir()
        self.game.write_text("fake game; never executed")
        self.original = '''Get-ChildItem env:LARP_* | ForEach-Object { Remove-Item "env:$($_.Name)" }
$env:LARP_CACHE_DIR = Join-Path $here 'cache'
$logs = Join-Path $here 'logs'
$args_ += '--'
$null = $p.Handle
exit $p.ExitCode
'''
        (self.source / "bin" / "launch.ps1").write_text(self.original)
        self.dest = self.root / "staged runtime"

    def stage(self, *extra):
        return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
            str(HERE / "Stage-Runtime.ps1"), "-SourceRuntime", str(self.source), "-Destination", str(self.dest),
            "-GameExe", str(self.game), "-LarpExe", str(self.source / "bin" / "larp.exe"),
            "-ReplacementShaders", str(self.shaders), "-BuildCommit", "a" * 40, "-CardBudgetMiB", "7000", *extra],
            capture_output=True, text=True,
            env={key: value for key, value in os.environ.items() if key.lower() != "psmodulepath"})

    def test_stage_preserves_original_and_places_overrides_after_cleanup(self):
        result = self.stage()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.source / "bin" / "launch.ps1").read_text(), self.original)
        self.assertTrue((self.source / "cache" / "keep.txt").is_file())
        self.assertFalse((self.dest / "cache").exists())
        patched = (self.dest / "bin" / "launch.ps1").read_text()
        self.assertLess(patched.index("LARP_CACHE_DIR"), patched.index("LARP_PRELOAD_THREADS"))
        self.assertLess(patched.index("--card-budget"), patched.index("$args_ += '--'"))
        self.assertNotIn("card_budget", (self.dest / "options.ini").read_text())
        self.assertTrue((self.dest / "bin" / "shader-replace" / "new.dxil").is_file())
        self.assertFalse((self.dest / "bin" / "shader-replace" / "stale.dxil").exists())
        self.assertEqual((self.source / "data" / "save").read_text(), "original save")
        env = {key: value for key, value in os.environ.items() if key.lower() != "psmodulepath"}
        env.update(PRESSURE_TEST_FILE=str(self.dest / "game-dir.txt"), PRESSURE_TEST_GAME=str(self.game.parent))
        decoded = subprocess.run(["powershell", "-NoProfile", "-Command",
            "if ((Get-Content -LiteralPath $env:PRESSURE_TEST_FILE -TotalCount 1) -cne (Get-Item -LiteralPath $env:PRESSURE_TEST_GAME).FullName) { exit 1 }"], env=env)
        self.assertEqual(decoded.returncode, 0, "Windows PowerShell 5.1 must decode a Unicode game directory")
        self.assertNotEqual(self.stage().returncode, 0)  # Never overwrite an earlier run.

    def test_unknown_override_and_unknown_launcher_fail_before_copy(self):
        override = self.root / "bad.json"
        override.write_text('{"LARP_UNREVIEWED": "1"}')
        self.assertNotEqual(self.stage("-OverridesPath", str(override)).returncode, 0)
        self.assertFalse(self.dest.exists())
        (self.source / "bin" / "launch.ps1").write_text(self.original.replace("$logs =", "$unknown ="))
        self.assertNotEqual(self.stage().returncode, 0)
        self.assertFalse(self.dest.exists())

    def test_inherited_warn_is_replaced_in_the_staged_child_environment(self):
        # Include a launcher default too: setting INFO before this default would still lose evidence.
        original = self.original.replace("$logs =", "$env:RUST_LOG = 'warn'\n$logs =")
        (self.source / "bin" / "launch.ps1").write_text(original)
        result = self.stage()
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((self.dest / "pressure-stage.json").read_text())
        self.assertEqual(manifest["environment"]["RUST_LOG"], "info")
        env = {key: value for key, value in os.environ.items() if key.lower() != "psmodulepath"}
        env.update(PRESSURE_TEST_RUNTIME=str(self.dest), RUST_LOG="warn", LARP_LOG="warn")
        # Execute the generated launcher's environment preamble, then inspect a real child process.
        # Everything after the logs anchor (including launching any executable) is excluded.
        script = r"""
$here = $env:PRESSURE_TEST_RUNTIME
$launcher = Get-Content -LiteralPath (Join-Path $here 'bin\launch.ps1') -Raw
& ([scriptblock]::Create($launcher.Substring(0, $launcher.IndexOf('$logs ='))))
if (Test-Path env:LARP_LOG) { throw 'Inherited higher-priority LARP_LOG survived cleanup' }
& powershell -NoProfile -Command '$env:RUST_LOG'
"""
        child = subprocess.run(["powershell", "-NoProfile", "-Command", script],
                               env=env, capture_output=True, text=True)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(child.stdout.strip(), "info")
        self.assertEqual((self.source / "bin" / "launch.ps1").read_text(), original)

    def test_destination_under_junction_is_rejected_before_writing_source(self):
        link = self.root / "alias"
        result = subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(link), str(self.source)], capture_output=True)
        if result.returncode:
            self.skipTest("junction creation unavailable")
        self.dest = link / "measurement"
        self.assertNotEqual(self.stage().returncode, 0)
        self.assertFalse((self.source / "measurement").exists())

    def test_destination_inside_replacement_shaders_is_rejected(self):
        self.dest = self.shaders / "run"
        self.assertNotEqual(self.stage().returncode, 0)
        self.assertFalse(self.dest.exists())

    def test_warm_cache_copies_scoped_paths_and_independent_identical_snapshots(self):
        warm = self.root / "frozen cache"
        scoped = Path("pso/adapter-driver-pix/blob.bin")
        contents = ((scoped, b"scoped blob"), (Path("shaders/translation.dxil"), b"shader"), (Path(".meta"), b"metadata"),
                    (Path("Z/Upper.bin"), b"upper"), (Path("a/lower.bin"), b"lower"), (Path("pso.!/nested.blob"), b"punctuation"))
        for relative, content in contents:
            path = warm / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        (warm / "empty-scope").mkdir()
        snapshots = []
        for name, budget in (("warm A", 2000), ("warm B", 2396)):
            self.dest = self.root / name
            result = self.stage("-WarmCache", str(warm), "-StreamBudgetMiB", str(budget))
            self.assertEqual(result.returncode, 0, result.stderr)
            snapshots.append(self.dest)
            self.assertTrue((self.dest / "cache" / "empty-scope").is_dir())
            self.assertEqual((self.dest / "cache" / scoped).read_bytes(), b"scoped blob")
        records = []
        for path in sorted((p for p in warm.rglob("*") if p.is_file()), key=lambda p: p.relative_to(warm).as_posix()):
            record = f"{path.relative_to(warm).as_posix()}\0{path.stat().st_size}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n"
            records.append(record.encode("utf-8"))
        expected_digest = hashlib.sha256(b"".join(records)).hexdigest()
        for snapshot, budget in zip(snapshots, (2000, 2396)):
            manifest = json.loads((snapshot / "pressure-stage.json").read_text())
            self.assertEqual(manifest["cache_provenance"]["mode"], "copied-warm")
            self.assertEqual(manifest["cache_provenance"]["file_count"], len(contents))
            self.assertEqual(manifest["cache_provenance"]["total_bytes"], sum(len(data) for _, data in contents))
            self.assertEqual(manifest["cache_provenance"]["inventory_sha256"], expected_digest)
            self.assertEqual(manifest["stream_budget_mib"], budget)
        (snapshots[0] / "cache" / scoped).write_bytes(b"changed in A")
        (snapshots[0] / "data" / "save").write_text("changed in A")
        self.assertEqual((snapshots[1] / "cache" / scoped).read_bytes(), b"scoped blob")
        self.assertEqual((warm / scoped).read_bytes(), b"scoped blob")
        self.assertEqual((self.source / "data" / "save").read_text(), "original save")
        self.assertEqual((self.source / "cache" / "keep.txt").read_text(), "original cache")

    def test_warm_cache_rejects_nested_destination_empty_cache_and_reparse(self):
        warm = self.root / "frozen cache"
        warm.mkdir()
        self.assertNotEqual(self.stage("-WarmCache", self.root.anchor).returncode, 0)
        self.assertFalse(self.dest.exists())
        self.assertNotEqual(self.stage("-WarmCache", str(warm)).returncode, 0)
        self.assertFalse(self.dest.exists())
        (warm / "blob").write_bytes(b"blob")
        original_dest = self.dest
        self.dest = warm / "nested output"
        self.assertNotEqual(self.stage("-WarmCache", str(warm)).returncode, 0)
        self.assertFalse(self.dest.exists())
        self.dest = original_dest
        link = warm / "linked input"
        result = subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(link), str(self.source)], capture_output=True)
        if result.returncode:
            self.skipTest("junction creation unavailable")
        self.assertNotEqual(self.stage("-WarmCache", str(warm)).returncode, 0)
        self.assertFalse(self.dest.exists())


if __name__ == "__main__":
    unittest.main()
