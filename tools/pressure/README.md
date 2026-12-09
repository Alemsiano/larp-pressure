# Pressure: Phase 0 measurement harness

This harness prepares an isolated runtime, captures evidence, and summarizes a run. It does not tune the renderer or assert that the target is met. **No measured baseline is supplied.** `matrix.csv` contains six unmeasured worker combinations; blank cells are unknown, not zero. Python 3.10+ and Windows PowerShell 5.1+ are required.

`Stage-Runtime.ps1` copies the package's dependencies, settings and saves to a **new directory outside the checkout**. By default it starts without a LARP cache; it never copies the game. It replaces both the executable and the complete generated replacement-shader set with the supplied build. Original saves, cache and launchers stay intact. The caller asserts the build commit; SHA-256 hashes of the actual files are recorded. Existing destinations and paths traversing junctions/symlinks are rejected.

The measured path is still `series-s.cmd`. Its `bin\launch.ps1` clears inherited `LARP_*`, so setting shell variables before starting the launcher would not perform the worker sweep. Staging inserts the existing overrides after the launcher's defaults, adds `--card-budget` before its `--` separator, and records the real process PID/exit. It fails on unknown launcher anchors. This package accepts only `frame_rate` and `stream_budget` in `options.ini`; adding `card_budget` there is an error.

Staging also fixes `RUST_LOG=info` after the launcher's defaults and records it in `pressure-stage.json` under `environment`. An inherited `RUST_LOG=warn` would otherwise hide the INFO compilation milestones and frame reports needed to interpret a run. This applies to newly prepared runtimes; prepare a new stage rather than changing an existing run's launcher or evidence. During a live run, tracing writes to `logs\play.log.err`; the launcher appends that file to `play.log` only after the process exits, so observe both files when checking milestones.

## Prepare a build and one run

Run from the source checkout. Substitute local paths; keep all runtime and evidence directories outside source control. Building a detached upstream worktree keeps the runtime baseline independent of Pressure documentation/branding changes. Install the build dependencies described in the repository's build guide first.

```powershell
$Repo = (Get-Location).Path
$Bench = 'D:\PressureBench'
$SourceRuntime = 'D:\Larp'
$GameExe = 'D:\OwnDump\game_scarlett_master.exe'
$Base = '9135afc812c1e42a41f1f9ef49b0fd6ad336aa4a'
$env:RUSTUP_TOOLCHAIN = 'stable'
git worktree add --detach "$Bench\baseline-src" $Base
cargo build --release -p larp --manifest-path "$Bench\baseline-src\Cargo.toml" --target-dir "$Bench\baseline-target"
# build.rs writes replacement shaders under the source worktree's target/.
$LarpExe = "$Bench\baseline-target\release\larp.exe"
$ReplacementShaders = "$Bench\baseline-src\target\shader-replace"
$Runtime = "$Bench\p6-d6-r1-runtime"
$Run = "$Bench\p6-d6-r1-evidence"
# Explicit experimental ceiling, in MiB; hold it fixed for the worker sweep.
# This is not an automatically derived policy or an accepted optimal value.
# Conservative interpretation of the 7.2 GB criterion as decimal SI bytes.
# Keep both the requested MiB and observed bytes in the evidence.
$CardBudgetMiB = [int][Math]::Floor(7200000000 / 1MB)
& "$Repo\tools\pressure\Stage-Runtime.ps1" -SourceRuntime $SourceRuntime `
  -Destination $Runtime -GameExe $GameExe -LarpExe $LarpExe `
  -ReplacementShaders $ReplacementShaders -BuildCommit $Base `
  -CardBudgetMiB $CardBudgetMiB -PreloadThreads 6 -DStorageWorkers 6
```

A new LARP cache is translation/PSO cold, while the driver's own cache remains uncontrolled. Do not label the run fully driver-cold. Do not delete original driver/LARP caches. Each replicate must start from the same source saves/settings and a new staged runtime. The copies can contain personal data and must remain local. Do not commit or attach a runtime, game file, save, DLL, executable, raw cache or zip.

For a separate **warm diagnostic A/B**, add `-WarmCache 'D:\PressureBench\frozen-9135-cache'` to each staging command. Use that same quiescent, frozen cache, build and source saves/settings for both new destinations; change only `-StreamBudgetMiB 2000` versus `2396`. The latter is an observed comparison level, not an optimum or a new policy. The complete cache is copied without flattening/rekeying adapter/driver PSO paths. Source files remain untouched. Source/copy file inventories must match; the manifest records their file count, bytes and SHA-256 digest of UTF-8 records `relative/path + NUL + decimal size + NUL + lowercase file SHA-256 + LF`, ordered by ordinal normalized relative path. Keep the source idle throughout copying and hashing. This preparatory I/O must finish before measurement. A matching copy does not guarantee cache hits or control the driver's cache. `summarize.py` reports marked startup time separately and leaves cold-compilation time null with a warm-cache reason. These comparisons are diagnostic and do not satisfy the cold-worker matrix or baseline acceptance.

Use the pinned [official PresentMon 2.6.1 console executable](https://github.com/GameTechDev/PresentMon/releases/tag/v2.6.1). `Capture-Run.ps1` requires SHA-256 `809c339627136cb618b1c702a330045614d90bed42a9a4c74f0d817d8142845a` for `PresentMon-2.6.1-x64.exe`. The version pin fixes both the CLI and CSV schema.

Before launching, complete the project's blocking preconditions for **the staged path**:

1. From Administrator PowerShell, run the two commands below and verify 1024 MiB for `larp.exe`.
2. In Windows Graphics settings, add `$Runtime\bin\larp.exe` and select High performance. The selection for the original installation is not sufficient.
3. Configure the system-managed pagefile on NVMe to satisfy the 16–32 GiB protocol before the run; capture refuses an allocated size outside that interval. Reboot if the configuration requires it.
4. Apply the cache exclusion to `$Runtime\cache` using the project's existing exclusion instructions. If Defender is not installed, explicitly set `defender_staged_cache_exclusion` to `"not-installed"` instead of `true`. The collector permits this only when its native read-only probe finds neither the `WinDefend` service (even a stopped service counts as present) nor `MsMpEng.exe` in the known Program Files and ProgramData platform locations. Missing or unknown observations reject that value. `true` remains an operator attestation of an exclusion; it does not mean the collector verified or added one. `collection-start.json` records the declared value, observed state and reason. No antivirus or system security setting is changed. Ensure AC power, the specified power profile, fixed fan curve and elevated laptop position.
5. Copy the templates below and fill the `null` fields. Set checklist fields to `true` only after checking them. Fan/Defender/NVMe/power-profile entries are operator attestations; the harness also records independently observable state. No system setting is changed by these scripts.

```powershell
& "$Runtime\bin\larp.exe" nv-profile --mb 1024
& "$Runtime\bin\larp.exe" nv-profile
Copy-Item "$Repo\tools\pressure\preflight.example.json" "$Bench\preflight.json"
Copy-Item "$Repo\tools\pressure\scene.template.json" "$Bench\scene.json"
nvidia-smi -L
```

The scene template is an itinerary to complete, not a known game reproduction. Supply the exact save SHA-256, starting location, weather/time/traffic, driving/camera instructions and five camera positions. Its five 12-minute segments cover dense city, fast driving, interior, water and camera cuts. Observe and record the actual internal resolution. Keep DLSS Performance, output 1920×1080 and frame generation off. No route/save coordinates are inferred from the game. Incomplete scene identity produces an inconclusive report.

## Capture and mark the route

Run the collector in Administrator PowerShell so PresentMon can access the required ETW providers. `$GpuUuid` is the RTX UUID returned by `nvidia-smi -L`. This command **launches the game**; preparation alone does not.

```powershell
$PresentMon = 'D:\Tools\PresentMon-2.6.1-x64.exe'
$GpuUuid = 'GPU-REPLACE-WITH-ACTUAL-UUID'
& "$Repo\tools\pressure\Capture-Run.ps1" -Runtime $Runtime `
  -PresentMon $PresentMon -GpuUuid $GpuUuid -Preflight "$Bench\preflight.json" `
  -Scene "$Bench\scene.json" -RunDir $Run
```

In a second PowerShell window, use the same `$Repo` and `$Run` values. Mark compilation when observed; mark done only at the 100% counter. Load the fixed save, wait for its starting state, then mark the route. Memory and GPU sampling begin at launch; the separate 3600-second PresentMon capture begins only after `route-start`. These compilation times include human reaction delay; reconcile them with the runtime log before choosing the worker balance.

```powershell
& "$Repo\tools\pressure\Capture-Run.ps1" -RunDir $Run -Mark compilation-start
& "$Repo\tools\pressure\Capture-Run.ps1" -RunDir $Run -Mark compilation-done
& "$Repo\tools\pressure\Capture-Run.ps1" -RunDir $Run -Mark route-start
# At each fixed scene/streaming boundary, annotate without changing the game:
& "$Repo\tools\pressure\Capture-Run.ps1" -RunDir $Run -Mark scene -Detail dense-city
& "$Repo\tools\pressure\Capture-Run.ps1" -RunDir $Run -Mark streaming-start -Detail segment-1
& "$Repo\tools\pressure\Capture-Run.ps1" -RunDir $Run -Mark streaming-end -Detail segment-1
# After the collector reports PresentMon ended, mark the end and exit normally.
& "$Repo\tools\pressure\Capture-Run.ps1" -RunDir $Run -Mark route-end
```

The collector waits for the real `larp.exe` exit and records its code; it does not use the launcher's `pause` result, kill the game, or alter its content. Markers use atomic files so a concurrent reader cannot see half a JSON record. `-AttachPid <PID>` can observe an already running staged executable, but such a run cannot establish a cold-compilation baseline and is marked inconclusive for Phase 0.

```powershell
python "$Repo\tools\pressure\summarize.py" $Run
# If multiple swapchains are present, inspect frames.csv and select explicitly:
python "$Repo\tools\pressure\summarize.py" $Run --swapchain 0xACTUAL
```

`summary.json` and `summary.csv` separate `capture_status` from acceptance. A complete capture may still fail every performance target. Exit codes: 0 valid evidence, 1 observed process failure/crash/device removal, 2 inconclusive evidence. Preserve every hitch; never trim intervals over 250 ms as outliers. Streaming annotations classify overlapping hitches without removing them. Missing annotations leave that classification unknown. Capture raw evidence stays local; review summaries and redacted `tools/measure/analyze.py` reports before sharing anything publicly.

## Sweep and comparison

Run the six `(preload, DirectStorage)` combinations in `matrix.csv`, at least three repetitions each in balanced order. Do not launch a batch of concurrent games. Change only those two worker counts during this sweep; retain the same budget, source saves/settings, shader build, driver, scene, DLSS mode and thermal preparation. Report each replicate and the median compilation time against peak process commit. The additional ~0.5 GB/worker is a hypothesis to measure, not a value inserted into results. Select the fastest point within the commit constraints after collecting the curve.

Then test one memory lever per new stage against the selected worker point. `-OverridesPath` accepts a JSON object of the existing memory variables listed in the script, for example `{"LARP_CVV":"1"}`. It refuses unknown variables. No new `LARP_*` variable is introduced. A staging-budget or mip change must not be combined with CVV in the same comparison. Keep a 16 GB/Series X 4K reference as a separate later validation, not mixed into this Series S matrix.

## Metric definitions and limits

- Application pacing uses one PID and one explicitly selected swapchain's positive `msBetweenPresents`. FPS is `1000*N/sum(dt)`; 1% low is `1000/mean(worst ceil(N*0.01) intervals)`, not `1000/p99`. p99 uses the existing `tools/measure` analyzer's `round(0.99*(N-1))` index for consistency. Display p99 is reported separately from positive `msBetweenDisplayChange`.
- The collector fixes PresentMon to v1 metrics and keeps display/GPU tracking. It saves diagnostics. ETW event/buffer loss, overflow, short captures, missing evidence and multiple unselected swapchains cannot yield valid evidence. The 3598-second CSV coverage tolerance allows the first/last event boundaries of a timed 3600-second capture; the marked route must still last at least 3600 seconds. [CLI and columns](https://github.com/GameTechDev/PresentMon/blob/v2.6.1/README-ConsoleApplication.md), [loss diagnostics](https://github.com/GameTechDev/PresentMon/blob/v2.6.1/PresentMon/MainThread.cpp).
- The pinned 2.6.1 legacy CSV writer emits `QPCTime` in **seconds**, even with `--qpc_time_ms`; the streaming classifier explicitly multiplies it by 1000 to compare with the collector's QPC millisecond markers. This conversion is specific to the pinned legacy writer. `TimeInSeconds` remains unchanged. [Writer implementation](https://github.com/GameTechDev/PresentMon/blob/v2.6.1/PresentMon/CsvOutput.cpp#L366).
- Process commit is `PROCESS_MEMORY_COUNTERS_EX.PrivateUsage`; its OS lifetime peak is `PeakPagefileUsage`. Working set is a separate field. System commit and limit are page counts multiplied by page size. [Process API](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex), [system API](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-performance_information).
- Each memory sample passively records `foreground_game` (`True`, `False`, or an empty unknown field) with its own `foreground_qpc_ms` immediately before the window query. No other application's PID, title or input is exported. Sampling roughly once per second can miss brief focus changes and does not establish input activity.
- Pagefile allocation growth and use growth are separate system-wide observations. They are not process commit or proof of which process paged. [Pagefile fields](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-pagefileusage).
- `nvidia-smi memory.used` measures the whole selected adapter. Per-process memory under WDDM comes from the Windows GPU counters, preserved per PID/LUID instance; do not add it to adapter use. Unsupported NVIDIA sensors remain unknown. VRAM/power/temperature peaks are sampled lower bounds; memory/GPU cadence is recorded, and coverage gaps over five seconds make the report inconclusive. GPU timestamps are mapped using the recorded local UTC offset and QPC origin; captures crossing an offset change need separate validation. [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/), [VidMm accounting](https://devblogs.microsoft.com/directx/gpus-in-the-task-manager/), [known counter limitation](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/gpu-process-memory-counters-report-wrong-value).
- All sizes retain units: bytes, MiB (`2^20`) and GiB (`2^30`). A reported GB threshold must be converted explicitly when comparing results. Full raw sensor traces are retained to correlate clocks, power and temperature with hitches; a peak sensor value alone cannot establish throttling.

Synthetic verification, without the game, GPU capture or system changes:

```powershell
python -m unittest discover -s tools/pressure -p 'test_*.py' -v
```
