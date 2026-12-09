#!/usr/bin/env python3
"""Summarize local evidence; valid capture does not mean acceptance criteria passed."""
from __future__ import annotations

import argparse
import csv
import importlib.util
import io
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "pressure_measure_analyzer", Path(__file__).resolve().parent.parent / "measure" / "analyze.py"
)
measure = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure)


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def read_json(path, default=None):
    if not path.is_file():
        return default
    return json.loads(measure.read_text(path))


def read_csv(path):
    if not path.is_file():
        return [], []
    reader = csv.DictReader(io.StringIO(measure.read_text(path)))
    fields = reader.fieldnames or []
    return fields, [{k.strip(): v.strip() for k, v in row.items() if k and v is not None} for row in reader]


def maximum(rows, key):
    values = [value for row in rows if (value := number(row.get(key))) is not None]
    return max(values) if values else None


def covered(timestamps, begin, end):
    """Require samples over the measured interval, including its boundaries, within 5 s."""
    if begin is None or end is None or end <= begin:
        return False
    ordered = sorted(timestamps)
    if len(ordered) < 2 or ordered[0] > begin + 5000 or ordered[-1] < end - 5000:
        return False
    relevant = [stamp for stamp in ordered if begin - 5000 <= stamp <= end + 5000]
    return (len(relevant) >= 2 and relevant[0] <= begin + 5000 and relevant[-1] >= end - 5000
            and all(b - a <= 5000 for a, b in zip(relevant, relevant[1:])))


def summarize(run: Path, swapchain=None):
    flags = []
    collection = read_json(run / "collection.json", {})
    start = read_json(run / "collection-start.json", {})
    stage = read_json(run / "pressure-stage.json", {})
    cache_provenance = stage.get("cache_provenance") or {}
    warm_cache = cache_provenance.get("mode") == "copied-warm"
    scene = read_json(run / "scene.json", {})
    if collection.get("schema") != "pressure-collection@1":
        flags.append("collection_missing")
    if collection.get("collector_error"):
        flags.append("collector_error")
    if collection.get("attached"):
        flags.append("attach_cannot_establish_cold_compile_baseline")
    markers = []
    if (run / "markers.jsonl").is_file():
        markers = [json.loads(line) for line in measure.read_text(run / "markers.jsonl").splitlines() if line.strip()]
    events = {}
    for marker in markers:
        name = marker.get("event")
        if name in events and name not in ("scene", "streaming-start", "streaming-end"):
            flags.append("duplicate_marker_" + str(name))
        events[name] = number(marker.get("qpc_ms"))
    compilation_seconds = None
    for event in ("compilation-start", "compilation-done", "route-start", "route-end"):
        if events.get(event) is None:
            flags.append("missing_marker_" + event)
    if all(events.get(key) is not None for key in ("compilation-start", "compilation-done", "route-start")):
        if not events["compilation-start"] < events["compilation-done"] <= events["route-start"]:
            flags.append("marker_order_invalid")
        else:
            compilation_seconds = (events["compilation-done"] - events["compilation-start"]) / 1000
    if events.get("route-start") is not None and events.get("route-end") is not None:
        if events["route-end"] - events["route-start"] < 3_600_000:
            flags.append("route_marked_shorter_than_3600_seconds")
    if not scene.get("scene_id") or not re.fullmatch(r"[0-9a-fA-F]{64}", str(scene.get("start_save_sha256", ""))):
        flags.append("fixed_scene_identity_missing")
    for key in ("route_instructions", "weather_time_traffic", "internal_resolution_observed"):
        if not scene.get(key):
            flags.append("scene_" + key + "_missing")
    if scene.get("frame_generation") is not False:
        flags.append("frame_generation_not_confirmed_off")

    fields, frames = read_csv(run / "frames.csv")
    expected_pid = str(collection.get("larp_pid"))
    if any(row.get("ProcessID") != expected_pid for row in frames):
        flags.append("foreign_pid_in_capture")
    frames = [row for row in frames if row.get("ProcessID") == expected_pid]
    chains = {row.get("SwapChainAddress") for row in frames}
    if swapchain is None and len(chains) > 1:
        flags.append("multiple_swapchains_select_explicitly")
        frames = []
    if swapchain is not None:
        frames = [row for row in frames if row.get("SwapChainAddress") == swapchain]
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=fields)
    if fields:
        writer.writeheader()
        writer.writerows(frames)
    csv_error, intervals, times = measure.parse_csv_text(text.getvalue())
    if csv_error:
        flags.append("frames_" + csv_error)
    duration = max(times) - min(times) if times else None
    if duration is None or duration < 3598:
        flags.append("presentmon_coverage_shorter_than_3598_seconds")
    if any(b < a for a, b in zip(times, times[1:])):
        flags.append("presentmon_time_not_monotonic")
    if duration is not None and abs(sum(intervals) / 1000 - duration) > 1:
        flags.append("presentmon_intervals_disagree_with_elapsed_time")
    if collection.get("presentmon_exit_code") != 0:
        flags.append("presentmon_exit_not_zero_or_missing")
    pm_logs = "\n".join(measure.read_text(run / name) for name in (
        "presentmon.stdout.log", "presentmon.stderr.log"
    ) if (run / name).is_file())
    if not all((run / name).is_file() for name in ("presentmon.stdout.log", "presentmon.stderr.log")):
        flags.append("presentmon_diagnostics_missing")
    # A successful exit and existing CSV do not imply loss-free ETW capture.
    if re.search(r"(?:warning:.*(?:lost|overflow)|(?:EventsLost|BuffersLost|OverflowedPresents)\s*=\s*[1-9])", pm_logs, re.I):
        flags.append("presentmon_events_lost_or_overflowed")
    ordered = sorted(intervals)
    tail = ordered[-max(1, math.ceil(len(ordered) * 0.01)):] if ordered else []
    pacing = {
        "frames": len(intervals), "seconds": duration,
        "average_fps": 1000 * len(intervals) / sum(intervals) if intervals else None,
        "one_percent_low_fps": 1000 * len(tail) / sum(tail) if tail else None,
        "p99_ms": measure._percentile(ordered, 99) if ordered else None,
        "max_ms": ordered[-1] if ordered else None,
        "hitches_over_250ms": sum(value > 250 for value in intervals),
        "basis": "application msBetweenPresents; all positive gaps; no outlier trimming",
        "p99_method": "existing tools/measure analyzer: round(0.99*(N-1)) index",
    }
    display = [value for row in frames
               if (value := number(next((value for key, value in row.items()
                                         if key.lower() == "msbetweendisplaychange"), None))) is not None and value > 0]
    pacing["display_p99_ms"] = measure._percentile(sorted(display), 99) if display else None
    pacing["display_interval_count"] = len(display)
    if not display:
        flags.append("display_pacing_unavailable")
    streaming = []
    opened = None
    for marker in sorted(markers, key=lambda entry: number(entry.get("qpc_ms")) or 0):
        if marker.get("event") == "streaming-start":
            if opened is not None:
                flags.append("streaming_markers_unbalanced")
            opened = number(marker.get("qpc_ms"))
        elif marker.get("event") == "streaming-end":
            end = number(marker.get("qpc_ms"))
            if opened is None or end is None or end < opened:
                flags.append("streaming_markers_unbalanced")
            else:
                streaming.append((opened, end))
            opened = None
    if opened is not None:
        flags.append("streaming_markers_unbalanced")
    hitch_times = []
    for row in frames:
        lowered = {key.lower(): value for key, value in row.items()}
        gap = number(lowered.get("msbetweenpresents"))
        stamp = number(lowered.get("qpctime"))
        if gap is not None and gap > 250 and stamp is not None:
            # Pinned 2.6.1 legacy writer emits seconds here even with --qpc_time_ms.
            # CsvOutput.cpp PrintCsvRowV1 applies 0.001 to its millisecond conversion.
            stamp *= 1000
            hitch_times.append((stamp - gap, stamp))
    classified = bool(streaming) and len(hitch_times) == pacing["hitches_over_250ms"]
    inside = sum(any(a < end and b > begin for begin, end in streaming) for a, b in hitch_times)
    pacing["hitches_inside_marked_streaming"] = inside if classified else None
    pacing["hitches_outside_marked_streaming"] = len(hitch_times) - inside if classified else None
    if pacing["hitches_over_250ms"] and not classified:
        flags.append("hitches_need_streaming_boundaries_and_qpc")
    _, memory = read_csv(run / "memory.csv")
    if not memory:
        flags.append("memory_samples_missing")
    for key in ("qpc_ms", "peak_private_commit_bytes", "pagefile_allocated_mb", "pagefile_used_mb"):
        if not memory or any(number(row.get(key)) is None or number(row.get(key)) < 0 for row in memory):
            flags.append("memory_metric_unavailable_or_invalid_" + key)
    memory_times = [value for row in memory if (value := number(row.get("qpc_ms"))) is not None]
    gaps = [b - a for a, b in zip(memory_times, memory_times[1:])]
    capture_begin = number(collection.get("presentmon_start_qpc_ms"))
    capture_end = number(collection.get("presentmon_end_qpc_ms"))
    if not covered(memory_times, capture_begin, capture_end):
        flags.append("memory_coverage_incomplete_or_gap_over_5_seconds")
    initial_pagefiles = start.get("initial_pagefiles") or []
    initial_allocated = sum(number(row.get("AllocatedBaseSize")) or 0 for row in initial_pagefiles)
    initial_used = sum(number(row.get("CurrentUsage")) or 0 for row in initial_pagefiles)
    if not initial_pagefiles:
        flags.append("initial_pagefile_snapshot_missing")
    elif any(number(row.get(key)) is None or number(row.get(key)) < 0
             for row in initial_pagefiles for key in ("AllocatedBaseSize", "CurrentUsage")):
        flags.append("initial_pagefile_fields_invalid")
    _, gpu = read_csv(run / "gpu.csv")
    gpu_times = []
    try:
        origin = datetime.fromisoformat(start["utc"].replace("Z", "+00:00"))
        zone = timezone(timedelta(minutes=start["local_utc_offset_minutes"]))
        origin_qpc = float(start["qpc_ms"])
        for row in gpu:
            stamp = datetime.strptime(row["timestamp"], "%Y/%m/%d %H:%M:%S.%f").replace(tzinfo=zone)
            gpu_times.append(origin_qpc + (stamp - origin).total_seconds() * 1000)
    except (KeyError, ValueError, TypeError):
        flags.append("gpu_timestamps_or_clock_origin_unavailable")
    if not covered(gpu_times, capture_begin, capture_end):
        flags.append("gpu_coverage_incomplete_or_gap_over_5_seconds")
    def gpu_peak(prefix):
        key = next((key for key in gpu[0] if key.startswith(prefix)), None) if gpu else None
        return maximum(gpu, key) if key else None
    peak_adapter_mib = gpu_peak("memory.used")
    if peak_adapter_mib is None:
        flags.append("adapter_vram_unavailable")
    power = gpu_peak("power.draw")
    clock = gpu_peak("clocks.current.graphics")
    temperature = gpu_peak("temperature.gpu")
    if any(value is None for value in (power, clock, temperature)):
        flags.append("power_clock_or_temperature_unavailable")
    _, process_gpu = read_csv(run / "gpu-process.csv")
    log_text = "\n".join(measure.read_text(run / name) for name in ("play.log", "play.log.err") if (run / name).is_file())
    log_result = measure.parse_log_text(log_text)
    exit_code = collection.get("larp_exit_code")
    failed = bool(log_result["crash"] or log_result["device_removed"] or exit_code not in (0, None))
    if exit_code is None:
        flags.append("real_larp_exit_code_missing")
    if collection.get("launcher_larp_exit_code", exit_code) != exit_code:
        flags.append("launcher_and_process_exit_disagree")
    if not log_result["recognized"]:
        flags.append("runtime_log_missing_or_unrecognized")
    report = {
        "schema": "pressure-report@1",
        "capture_status": "failed" if failed else ("inconclusive" if flags else "valid"),
        "acceptance_status": "unassessed; compare with baseline and fidelity evidence",
        "flags": sorted(set(flags)), "scene_id": measure.redact(str(scene.get("scene_id"))) if scene.get("scene_id") else None,
        "binary_build_commit": stage.get("binary_build_commit"), "larp_sha256": stage.get("larp_sha256"),
        "presentmon_sha256": start.get("presentmon_sha256"), "environment": stage.get("environment"),
        "cache_state": stage.get("cache_state"), "cache_inventory_sha256": cache_provenance.get("inventory_sha256"),
        "startup_marked_seconds": compilation_seconds,
        "cold_compile_marked_seconds": None if warm_cache else compilation_seconds,
        "cold_compile_exclusion_reason": "Copied warm LARP cache: startup timing is not cold compilation" if warm_cache else None,
        "compile_timing_source": "manual QPC markers; human reaction latency included; verify against runtime log",
        "pacing": pacing,
        "memory": {
            "peak_process_commit_bytes": maximum(memory, "peak_private_commit_bytes"),
            "peak_adapter_vram_mib_sampled": peak_adapter_mib,
            "peak_process_dedicated_bytes_per_instance_sampled": maximum(process_gpu, "dedicated_bytes"),
            "process_gpu_instances": sorted({row.get("instance") for row in process_gpu if row.get("instance")}),
            "pagefile_allocated_growth_mib": max(0, (maximum(memory, "pagefile_allocated_mb") or 0) - initial_allocated) if initial_pagefiles else None,
            "pagefile_used_growth_mib": max(0, (maximum(memory, "pagefile_used_mb") or 0) - initial_used) if initial_pagefiles else None,
            "sample_count": len(memory), "max_memory_sample_gap_ms": max(gaps) if gaps else None,
        },
        "gpu": {"peak_power_w_sampled": power, "peak_graphics_clock_mhz_sampled": clock, "peak_temperature_c_sampled": temperature},
        "larp_exit_code": exit_code,
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--swapchain", help="exact SwapChainAddress; required if capture contains multiple swapchains")
    args = parser.parse_args()
    try:
        report = summarize(args.run_dir, args.swapchain)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"Unreadable evidence: {measure.redact(str(error))}\n")
    (args.run_dir / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with (args.run_dir / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        flat = {key: value for key, value in report.items() if not isinstance(value, (dict, list))}
        for section in ("pacing", "memory", "gpu"):
            flat.update({key: value for key, value in report[section].items() if not isinstance(value, (dict, list))})
        writer = csv.DictWriter(handle, fieldnames=list(flat))
        writer.writeheader()
        writer.writerow(flat)
    print(report["capture_status"] + ": " + ", ".join(report["flags"]))
    return {"valid": 0, "failed": 1, "inconclusive": 2}[report["capture_status"]]


if __name__ == "__main__":
    raise SystemExit(main())
