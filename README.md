# Pressure

**Pressure** is a public fork of [larpcity/larp](https://github.com/larpcity/larp),
derived from CNF's original `larp`: an Xbox Series to Windows D3D12 compatibility
layer. It focuses on measuring VRAM, host commit and frame pacing on 8 GB GPUs.
Credit belongs to **CNF**, **LarpCity and its contributors**,
[**VIctory**](https://github.com/Marvisak/VIctory) by Marvisak,
[**Darner**](https://github.com/tyr0nsur/Darner) and
[**XCL**](https://github.com/ivall/xcl) by ivall (behavioral reference).
The complete inherited contributor credits are preserved below.

Licensed under **GPL-3.0-or-later**; see [LICENSE](LICENSE). **This repository
includes no game files, game code or game assets. You supply your own copy.**
It is not affiliated with or endorsed by any console maker, game developer or
publisher. Runtime SDK redistributables and generated binaries do not belong in
this source tree.

[![CI](https://github.com/Alemsiano/larp-pressure/actions/workflows/ci.yml/badge.svg)](https://github.com/Alemsiano/larp-pressure/actions/workflows/ci.yml)

## Status and target

Initial upstream base: `9135afc812c1e42a41f1f9ef49b0fd6ad336aa4a`.
Pressure has no measured performance improvement or validated release yet.
Changes go through focused PRs against this fork's `main` and retain upstream
cache identity, platform gates and regression checks.

The first target is an RTX 4060 Laptop (8 GB), i7-13700H and 24 GB RAM, using
the Series S feature envelope at 1920x1080 output with DLSS Performance and
frame generation disabled for baseline measurements. Fidelity, stability and
pacing must be measured before changing the memory policy. A 16 GB GPU at
Series X 4K remains a separate regression reference.

The executable remains `larp.exe`; `Larp/`, settings, crates and all `LARP_*`
variables keep their names. The player-facing brand is **Pressure**.

## Build and contribute

Requirements: Windows x64, Rust, Visual Studio C++ Build Tools and Windows SDK.
Use the upstream-supported stable toolchain; record the exact compiler version
with each measurement.

```powershell
$env:RUSTUP_TOOLCHAIN = 'stable'
cargo test --workspace
cargo check --workspace --features diagnostics
cargo build --release -p larp
```

Read [AGENTS.md](AGENTS.md) and [CONTRIBUTING.md](CONTRIBUTING.md).
Use `feat/`, `fix/` or `perf/` branches and one idea per PR. Performance changes
need before/after evidence. Never commit game files, tokens, SDK binaries,
`target/`, runtime folders, caches, dumps or release archives.

## Runtime documentation

The guides below describe inherited LarpCity behavior. References to upstream
releases and historical fixes identify upstream artifacts; they are not
Pressure releases. A source build needs the runtime dependencies described in
the setup guide, including `bin/dlss/nvngx_dlss.dll` for NVIDIA Series S.

| Guide | Purpose |
|---|---|
| [Pressure memory map](docs/pressure-memory-map.md) | Existing policies, ownership and measurement priorities |
| [Phase 0 protocol](docs/pressure-phase0.md) | Baseline gates, worker matrix and 60-minute acceptance route |
| [Measurement harness](tools/pressure/README.md) | Isolated runtime staging, capture and CSV reporting |
| [Setup](docs/setup-and-quickstart.md) | Runtime layout, NVIDIA shader heap, adapter selection and saves |
| [Environment reference](docs/environment-variables.md) | Existing runtime controls and CLI |
| [Troubleshooting](docs/troubleshooting-and-crashes.md) | Exit codes, DRED and log collection |
| [Controls](docs/controls-and-input.md) | Input and settings |
| [Upstream releases](docs/releases.md) | Inherited packaging conventions |

Pressure release tags will encode their upstream base, with source and credits
in the notes. FULL/UPDATE archives belong only in release assets. No Pressure
release is published before its validation requirements pass.

## Credits, Contributors & License

### Upstream Foundations
- **CNF (`larp` commit `1c2a608`, `GPL-3.0-or-later`)** — original `larp` base preserved untouched on the [`stock-original`](https://github.com/larpcity/larp/tree/stock-original) branch.
- **[VIctory](https://github.com/Marvisak/VIctory)** by Marvisak and contributors (`GPL-3.0-or-later`).
- **[Darner](https://github.com/tyr0nsur/Darner)** and contributors (`GPL-3.0-or-later`) for DualSense HID, button prompts, `nv-profile`, HDR10, exposure, AMD `amdxc64` fixes, phone audio, direct mouse camera, and Z-ROX controller hold.
- **[XCL](https://github.com/ivall/xcl)** by ivall and contributors (`GPL-2.0-only`) as behavioral reference.

### Community Contributors & Maintainers
Huge thanks to everyone whose PRs, debugging, DRED/RGD captures, and hardware testing made LarpCity possible:
- **Core Reviewers, GPU, Shaders, Memory & Stability:** `@vanya890`, `@ZerefDragnee1l`, `@Kal0s-design`, `@weidana678-star`, `@snakeed`, `@erdtreefaithful`, `@yyc160`, `@kadiratesdev`, `@ambrosia-works`, `@Lakanya`, `@smacket-dev`, `@prikhi`, `@SteamEngineAmur`, `@ExzoTikStyle`, `@unluckiestly`, `@mikakod`, `@az1111mb`, `@HolyRoses`, `@DriifterSelf`, `@Logan1h`, `@iws322112`, `@rtho782`, `@kirksw`, `@talfour`, `@Sans0001010`, `@owsware`, `@Bud-Open`, **Mitto** (`drawn-pipelines.txt` hot-PSO residency design).
- **AMD RDNA Debugging, Live-Quads Breakthrough & Community Forks:** `@Dyll-Dot`, `@Skilletz-ttv`, `@Spo7ty`, `@iceboerg00` (`larp-amd`), `@Bov3rs` (`larp-amd`), `@Zelbrad` (`VIda-LARP`), `@StormicK` (`larp-amd-linux`), `@MrStuffnStuff` ([`MrStuffnStuff/larp-amd-linux`](https://github.com/MrStuffnStuff/larp-amd-linux)).
- **Linux / SteamOS / Proton:** `@cadae`, `@r32601366`.
- **Controls, Input, Ultrawide, UI & Localisation:** `@greedtv92`, `@IndianStalker`, `@Kassadd`, `@860776819`, `@Logard0`, `@Lynat1k`, `@Wraithstalker90`, `@H-Bole`, `@Magn-coder`, `@SheppardX`, `@Omnicrash`, `@compl3xity1337`.
- **Fluxer Community Moderators:** **Xinsys** (`Xinsys#6772`) and **NotPecunia** (`9soqko#7988`).

Licensed under **GPL-3.0-or-later**. See [LICENSE](LICENSE).

