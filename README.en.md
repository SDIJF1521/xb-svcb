<div align="center">

[简体中文](README.md) | **English** | [日本語](README.ja.md)

<img src="assets/icon/xb-svcb.png" width="132" alt="XB-SVCB Logo" />

# XB-SVCB · AI Song Cover Workstation

**Rework any segment — or run the full pipeline automatically**

Reassign models per segment on the timeline, re-infer a clip in the editor, edit pitch note by note, and adjust the effect chain; when you want the whole song in one pass, vocal separation through final mixing can still run automatically.

<sub>So-VITS-SVC / RVC / SeedVC / DDSP-SVC · multi-singer covers · real-time conversion · VST3 and plugins · music library · model hub · workflow store</sub>

<br/>

[![License](https://img.shields.io/badge/license-GPL--3.0--only-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/SDIJF1521/xb-svcb?include_prereleases&label=release&color=ff6b9d)](https://github.com/SDIJF1521/xb-svcb/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/SDIJF1521/xb-svcb/total?color=brightgreen&label=downloads)](https://github.com/SDIJF1521/xb-svcb/releases)
[![Stars](https://img.shields.io/github/stars/SDIJF1521/xb-svcb?style=flat&color=yellow)](https://github.com/SDIJF1521/xb-svcb/stargazers)

[![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)](#)
[![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)](#)
[![Vue](https://img.shields.io/badge/Vue%203-Element%20Plus-42b883?logo=vuedotjs&logoColor=white)](#)
[![Engines](https://img.shields.io/badge/engines-So--VITS--SVC%20·%20RVC%20·%20SeedVC%20·%20DDSP--SVC-8a2be2)](#architecture)
[![Docs](https://img.shields.io/badge/docs-en-4a90e2?logo=readthedocs&logoColor=white)](docs/en/README.md)
[![main](https://github.com/SDIJF1521/xb-svcb/actions/workflows/main.yml/badge.svg?branch=dev)](https://github.com/SDIJF1521/xb-svcb/actions/workflows/main.yml)

<br/>

### [⬇️ Download the ModelScope online installer](https://github.com/SDIJF1521/xb-svcb/releases/latest)

<sub>Automatic CPU / AMD / NVIDIA selection · one-click Windows installation · frontend and base models included · no manual Python or Node.js setup</sub>

<sub>GitHub Releases provides `XB-SVCB-Online-Setup-ModelScope.exe`. The fallback `XB-SVCB-Online-Setup.exe` is not published on GitHub; contact the developer if you need it.</sub>

<sub>💬 Community **1038366109** · 🌐 [Website](https://xb-svcb.cn) · 📖 [Documentation](docs/en/README.md)</sub>
</div>

---

| 🎛️ Timeline | 🎚️ Editor | 🤖 AI assistant |
| :---: | :---: | :---: |
| Split by lyrics or silence; assign models per segment | Multitrack, notes, effects, and VST3 | Conversational edits with undoable tool calls |

## 🖥️ Application Interface

<div align="center">
  <img src="docs/images/xb-svcb-app-en.png" width="100%" alt="XB-SVCB AI cover workspace running in English" />
  <br/>
  <sub>XB-SVCB 1.0 · Actual AI cover workspace in English</sub>
</div>

## ✨ Overview

XB-SVCB is a local-first Windows workstation for AI song covers and audio production. Its interface is built with Vue 3, its application core is written in Python, and each AI framework runs in an isolated environment and worker process.

After many iterations, the project no longer treats the one-stop pipeline as its only selling point, but the full automatic path remains and is still the default entry point: one submission runs vocal separation, dereverb, F0 analysis, voice conversion, enhancement, and mixing. The difference is that the pipeline is not a black box — afterwards the timeline reassigns models per segment, the editor re-infers a clip, edits pitch note by note, and adjusts the effect chain; changes can be undone.

The project supports So-VITS-SVC, RVC, SeedVC, and DDSP-SVC, plus UVR / PyMSS vocal separation, AI vocal enhancement, high-note protection, Audio Editor Lite, the AI editing assistant, real-time system-audio conversion, an online music library, a model hub, a workflow store, and plugins.

## 🧭 Design Principles

- **Automatic and manual on one path**: the one-click pipeline runs separation through mixing, and its result goes straight into the timeline and editor rather than being a separate mode.
- **Fix the part, not the whole song**: clip-level re-inference, MIDI pitch editing, effect chains, and VST3 only affect the selected range or node; everything else stays untouched.
- **Non-destructive by default**: edits change project JSON only. Deleting clips and tracks removes references, VST3 stays an adjustable node, and one AI turn can be undone as a whole.
- **Reusable and extensible**: projects can be saved and reopened; the desktop UI and FastAPI share one application core; plugins and VST3 extend the workstation further.

## 📱 Mobile Companion App

A separate Android companion, **[XB-SVCB Mobile](https://github.com/SDIJF1521/XB-SVCB-Mobile)** (independent Git repository, GPL-3.0-only).

It covers viewing works and jobs, creating and deleting cover jobs, managing voice models and materials, and downloading results. Audio editing, full timeline editing, custom workflows, and real-time voice conversion remain desktop-only. It connects through this project's FastAPI service, and inference still runs on the desktop.

- Project guide: [XB-SVCB-Mobile](https://github.com/SDIJF1521/XB-SVCB-Mobile)
- API contract: [docs/API.md](https://github.com/SDIJF1521/XB-SVCB-Mobile/blob/main/docs/API.md)
- Build: run `pwsh -File build-apk.ps1` in the mobile project to produce `dist/XB-SVCB-Mobile-0.1.2.apk`

## 🚀 Features

### Automatic Run, Editable Result

- **Timeline segments**: Split songs from lyrics or silence detection, adjust segment boundaries on a visual timeline, and assign one or more models per segment for multi-singer or ensemble covers.
- **One-pass pipeline**: One submission runs vocal separation, dereverb, F0 analysis, conversion, enhancement, and mixing. Afterwards, Audio Editor Lite can still start vocal separation, AI enhancement, and regional re-inference on its own, so only the problem clip is redone instead of the whole song.
- **High-note protection**: Protect notes outside a model's range by retrying affected regions at a lower pitch and restoring the original pitch afterward; the confirmed high-note regions then get their upper band rebuilt by a Snake-HiFiGAN / NSF-HiFiGAN high-note vocoder, which replaces the PSOLA air and missing harmonics.
- **Lyrics and roles**: Import TXT / LRC lyrics and use role-based solo, duet, and harmony timeline templates.

### An Editor, Not Just a Render Button

The editor works on audio: clips, notes, effect chains, and VST3 nodes. It does not rewrite lyric text.

- **Multitrack editing**: Edit tracks, cut and fade clips, route channels, apply effects, and export WAV / MP3 / FLAC with Audio Editor Lite; its built-in MIDI sub-editor (piano roll) edits clip pitch note by note, and preview always plays the clip audio instead of a MIDI synth. Deleting a note mutes its sung range in preview and after applying, and pitch curves are split per stroke so you can redraw just one part or continue from an endpoint.
- **AI editing assistant**: DeepSeek / Kimi / SiliconFlow / OpenRouter / OpenAI / Claude / Gemini and other providers, user-supplied API keys encrypted with Windows DPAPI, automatic model discovery from each provider's API (no manual model names), provider balance or local token usage, and tool-based editing of clips, tracks, roles, effect chains and VST3. VST3 stays an adjustable plugin node; one AI turn is undoable and you can keep editing manually afterwards. A spectrum tool reads FFT band energy, spectral centroid, high-frequency ratio, and silent ranges so the assistant can inspect a problem before choosing denoise, EQ, or re-inference scope.
- **Scoped re-inference and volume**: Re-infer the current clip, a whole track, or a role in one batch. Gaps are never sent to the model; silent, locked, and too-short clips are skipped automatically, and leading/trailing silence is trimmed then padded back to the original timeline. Effect and re-inference targets follow the current selection (clip / track / role) instead of always defaulting to the whole track, and both roles and tracks have independent volume controls.
- **Save and reuse**: Save an Audio Editor Lite render directly to My Works, where it shares the same player, download, and re-editing paths as AI covers.

### Audio, Models, and Playback

- **Four frameworks**: Manage So-VITS-SVC, RVC, SeedVC, and DDSP-SVC models through one interface with framework-specific parameters.
- **Engine Manager**: Manages only the four singing-voice conversion engines (So-VITS-SVC / RVC / SeedVC / DDSP-SVC); deselecting one removes its source and weights. UVR, PyMSS, and AI Vocal Enhancement keep their original installation and detection behavior. Home probes only selected conversion engines. The installer bundles only the SVC engine files; source, weights, and the per-stack offline dependencies needed by shared runtimes are downloaded on demand from the ModelScope repository `lkpp233/xb_svcb_engine`.
- **Real-time conversion**: Convert player audio in real time through WASAPI loopback or VB-CABLE while preserving the accompaniment.
- **Model hub**: Search, upload, and download models through ModelScope with background transfers, resume support, and manifest verification.
- **Workflow store**: Upload, search, paginate, preview, and download AI cover workflows through the Workflow Store. Downloads sync the PyMSS models declared in each manifest and can be opened directly in the AI Cover studio.
- **Music library**: Search, preview, and download songs and lyrics from NetEase Cloud Music, QQ Music, and Kuwo Music.
- **Queued audition**: Clicking a track plays only that track, while queue playback / continuous audition must be chosen explicitly. Queues support in-order, repeat-all, repeat-one, and shuffle play, with lossless direct output and an equalizer; the audition page shows lyrics and MV.
- **Hardware backends**: Select NVIDIA CUDA, Windows AMD ROCm 10, DirectML, or CPU execution.

### Open and Extensible

- **FastAPI**: Enable an optional service for task creation, progress tracking, model management, and result downloads.
- **Plugin system**: Extend the application with custom pages, Python plugin workers, and a C++ JUCE VST3 host.

## ⚡ Quick Start

### System Requirements

- Windows 10 1809 or newer, or Windows 11, 64-bit.
- **Microsoft Visual C++ 2015-2022 x64 Redistributable, latest version**: <https://aka.ms/vs/17/release/vc_redist.x64.exe>. Run it and choose "Repair" even if it is already installed. When it is outdated, or an older `msvcp140.dll` shipped by another application has overwritten it, `onnxruntime` crashes while importing (`0xC0000005`) and the installer stops at step 4/12 or at the final shared-runtime check. See [Troubleshooting](#final-install-step-fails-uvr-probes-crash).
- CUDA126 for NVIDIA RTX 40-series and older, CUDA128 for RTX 50-series, ROCm 10 as the preferred Windows AMD backend (DirectML optional), CPU when no compatible GPU is available.
- 64-bit CPython 3.12.x and MinGit: bundled with the installer, so no separate installation is needed. Source builds require Python 3.12.x and Node.js 20.19+ or 22.12+.

### Installer

For normal use, download the ModelScope edition, `XB-SVCB-Online-Setup-ModelScope.exe`, from the latest GitHub release. It downloads verified offline packages from the ModelScope `v1.0` revision. The fallback `XB-SVCB-Online-Setup.exe` is not published on GitHub; contact the developer to obtain it separately.

1. Run the online installer and use automatic detection, or manually select CPU, ROCm 10, DirectML, CUDA126, or CUDA128.
2. Wait for the matching complete package to download and pass SHA-256 verification, then select both the application directory and user-data directory.
3. Setup extracts the bundled Python 3.12 and MinGit automatically. Keep **Set up the runtime after installation** enabled; no local Python or Git selection is required.
4. Start XB-SVCB from the desktop or Start menu.

For a fully offline installation, download the dedicated hardware package's EXE and every BIN file sharing its prefix, and keep them in one directory. The package contains the built frontend, bundled Python 3.12, bundled MinGit, FFmpeg, engine source code, essential base models, and offline Python dependencies for the selected hardware stack. Use CUDA126 for NVIDIA RTX 40-series and older GPUs, CUDA128 for RTX 50-series GPUs, ROCm 10 as the preferred Windows AMD backend, DirectML as an alternative AMD backend, and CPU when no compatible GPU is available. In the DirectML package, PyMSS and DDSP automatic mode run on the CPU; PyMSS does not use DirectML acceleration.

### Install from source

Source builds require Windows, 64-bit CPython 3.12.x, and Node.js 20.19+ or 22.12+. Run one hardware-specific setup command from the repository root:

```bat
setup_env.bat --cu128
setup_env.bat --cu126
setup_env.bat --rocm10
setup_env.bat --directml
setup_env.bat --cpu
```

CUDA126 and CUDA128 use shared `runtimes/core-*` and `runtimes/svc-*` environments. ROCm 10 shares its SVC, RVC, and vocal-enhancement runtime; CPU and DirectML use isolated environments. See the [English installation guide](docs/en/getting-started.md) for the complete layout and troubleshooting steps.

Useful component-only setup commands:

```bat
setup_env.bat --only uvr seedvc ddsp
setup_env.bat --only svc rvc vocal
setup_env.bat --only models
```

UVR, SeedVC, and DDSP form an atomic CUDA core group and should be repaired together.

### Start the application

Production mode loads the prebuilt `web/dist` frontend:

```bat
run.bat
```

For frontend development, start Vite in one terminal:

```bat
cd web
npm install
npm run dev
```

Then start the Python backend in another terminal:

```bat
app\.venv\Scripts\python.exe app\main.py --dev
```

Development mode connects to `http://localhost:5173` by default. Set `XB_DEV_URL` to use another frontend URL.

## 🎼 Basic Workflow

1. Import or download a voice model in **Model Management**.
2. Select a song, vocal-separation method, target model, and device on the creation page.
3. Submit a single-model task directly, or import lyrics / detect silence to create a timeline for a multi-model cover.
4. Adjust segment boundaries and assign one or more models to each segment.
5. After inference, enhancement, and mixing finish, audition the result in the library. If one segment is off, go back to the timeline, or send the result to Audio Editor Lite for regional re-inference, pitch editing, and effects.
6. Export the result; save the edit project to keep refining it later.

Real-time system-audio mode supports one RVC or SeedVC model. It captures mixed player output, extracts the vocal with UVR, converts it, and mixes it back with the original accompaniment.

<a id="architecture" name="architecture"></a>

## 🏗️ Architecture

The desktop UI and FastAPI interface share the same Python application core. Heavy models and audio tools execute in isolated worker processes, subprocesses, or a native process.

<p align="center">
  <img src="docs/archify/xb-svcb-system.architecture.svg" width="100%" alt="XB-SVCB system architecture" />
</p>

> Rendered from `docs/archify/xb-svcb-system.architecture.json`: static [`.svg`](docs/archify/xb-svcb-system.architecture.svg); interactive version with guided views and cards [`.html`](docs/archify/xb-svcb-system.architecture.html).

How to read the connections:

| Connection | Purpose |
| --- | --- |
| Desktop user -> Vue + pywebview | Pick songs, models, and parameters, and follow task state. |
| External client -> FastAPI | Upload files, create tasks, query progress, and download results over HTTP. The service is disabled by default. |
| Vue -> Bridge API | Call Python methods through pywebview. |
| FastAPI -> Bridge API | The HTTP layer reuses the same `Api` and the same use-case services as the desktop entry point. |
| Bridge API -> use cases | Dispatch to works, conversion, models, editor, AI editing, real-time cover, hub, and plugin services. |
| Use cases -> inference queue | Normal jobs and editor re-inference share one serial queue to bound peak GPU memory. |
| Inference queue -> EngineRegistry | Select the adapter from the model's `framework`. |
| EngineRegistry -> model workers | Start inference in an isolated interpreter; checkpoints are only loaded inside the worker. |
| Use cases -> separation / enhancement / FFmpeg | Vocal separation, dereverb, enhancement, mixing, transcoding, and waveform generation. |
| Use cases -> plugin runtime / VST3 host | Plugin actions run in a worker; VST3 effects load through the native host process. |
| AI assistant -> AI providers | `AiGateway` calls hosted models and only produces domain commands, never direct file edits. |
| Model workers -> assets / runtime.json | Read checkpoints and resolve the actual interpreter from `runtime.json`. |
| Use cases <-> `.xb_svcb` | Store model records, jobs, works, editor projects, plugin data, settings, logs, and caches. |

The main process owns the desktop shell, API, and application orchestration. It does not load every model into one Python process. `runtime.json` maps each component to its actual interpreter.

## 🔌 FastAPI Integration

FastAPI is disabled by default. Open **Library → API Access** in the application, configure its bind address, port, and API key, and start the service manually.

While the API service is running the app stays in tray mode: closing the main window only hides it to the system tray and the service keeps running in the background. Choose **Exit XB-SVCB** from the tray menu to quit the app and stop the service.

The API supports model management, single-model and multi-model inference, batch jobs, streamed uploads, progress and history queries, presets, result downloads, and Audio Editor Lite project operations. The desktop UI and HTTP clients use the same application services and task queue. See the [English API guide](docs/en/api.md) for the endpoint reference.

## 🧩 Plugin System

Plugins are managed by `PluginService`. Plugin pages run in restricted iframes and access host capabilities through the Client SDK and bridge. Python and hybrid plugin actions execute in independent workers. Plugins may contain Vue / HTML / JavaScript pages, Python workers, TypeScript / Python SDK code, manifests, permissions, configuration, and resources.

Start with the [English plugin documentation](docs/en/plugins/README.md). The separate [Plugin SDK README](plugin-sdk/README.md) remains the canonical package-level reference in Chinese.

## 📁 Repository Layout

```text
xb-svcb/
├─ app/               Python backend, services, adapters, and tests
├─ web/               Vue 3 + Vite frontend
├─ engines/           So-VITS-SVC, RVC (official infer stack), SeedVC, DDSP-SVC, and other engines
├─ assets/            Bundled models, tools, and offline wheelhouse
├─ install/           Environment and model deployment scripts
├─ installer/         PyInstaller / Inno Setup packaging
├─ native/            JUCE VST3 host
├─ plugin-sdk/        Plugin SDK
├─ docs/              User, architecture, API, and plugin documentation
├─ run.bat / run.ps1  Source startup entry points
└─ setup_env.bat      Runtime setup entry point
```

## 💾 Data and Configuration

The default user-data directory is `.xb_svcb`. It contains imported models, works, editor projects, uploads, caches, logs, settings, plugins, plugin data, and theme media. Move it from the application or set `XB_DATA_DIR`; installer upgrades normally leave it untouched.

| Variable | Purpose |
| --- | --- |
| `XB_DATA_DIR` | Override the user-data directory. |
| `XB_DEV` | Enable development mode when set to `1`. |
| `XB_DEV_URL` | Override the development frontend URL. |
| `XB_HF_MIRROR` / `HF_ENDPOINT` | Select a Hugging Face mirror. |
| `XB_PYPI_MIRROR` | Select a Python package mirror. |
| `XB_GH_MIRROR` | Select a GitHub resource mirror. |

## 🧪 Development and Tests

Run backend tests from the repository root:

```bat
uv run --project app --with pytest --with scipy==1.13.1 pytest app/tests -q -rs
```

Run frontend checks from `web`:

```bat
npm run type-check
npm run test:unit -- --run
npm run build
```

See the [documentation index](docs/en/README.md) for architecture, startup, testing, packaging, and contributor references.

## ❓ Troubleshooting

### Final install step fails: UVR probes crash

The `uvr_mdx` and `uvr_vr` probes exit with `3221225477` (`0xC0000005`) while `pip check` reports `All installed packages are compatible`. This is not a dependency conflict: the system C++ runtime that `onnxruntime` loads is broken. Windows Event Viewer (Application log, event ID 1000) names `MSVCP140.dll` as the faulting module.

1. Install the latest [Microsoft Visual C++ 2015-2022 x64 Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe); run it and choose "Repair" even if it is already installed.
2. If it still crashes, another application has overwritten `C:\Windows\System32\msvcp140.dll` with an older copy: uninstall the legacy `Microsoft Visual C++ 2015 Redistributable (x64) - 14.0.x` entry under "Apps & features", then repair the 2015-2022 redistributable.
3. All four runtime files must report one version of at least 14.38:

```powershell
foreach ($n in 'msvcp140.dll','msvcp140_1.dll','vcruntime140.dll','vcruntime140_1.dll') {
  "{0} {1}" -f $n, [System.Diagnostics.FileVersionInfo]::GetVersionInfo("$env:SystemRoot\System32\$n").FileVersion
}
```

4. Verify the import, then resume the installer:

```bat
runtimes\core-cu126\Scripts\python.exe -c "import onnxruntime; print('ORT_OK')"
setup_env.bat --cu126 --only uvr seedvc ddsp
```

Reinstalling the application, changing the install directory, or recreating the Python environment cannot bypass this crash, because the fault is in the system runtime rather than in the installation.

### Inference fails with missing `faiss` / `numpy` (RVC runtime not reinstalled)

`No module named 'faiss'` or `No module named 'numpy'` (torch may also print `Failed to initialize NumPy`) means the RVC runtime was not reinstalled after an application upgrade. By that point vocal separation has usually already spent several minutes.

1. Close the app and open a command prompt in the **install directory** (where `XB-SVCB.exe` lives).
2. Run `setup_env.bat --only rvc` and wait for `faiss-cpu`, `numpy`, `fairseq-fixed`, and the other RVC dependencies.
3. Verify the CPU runtime:

```bat
.venv-rvc\Scripts\python.exe -c "import numpy, faiss, fairseq; print('RVC_DEPS_OK')"
```

4. Restart the app and rerun the job.

If the installer step also fails, bootstrap pip in the RVC runtime and install the missing packages directly:

```bat
.venv-rvc\Scripts\python.exe -m ensurepip --upgrade
.venv-rvc\Scripts\python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple "numpy>=1.26.4,<2" "faiss-cpu>=1.8.0,<2"
```

Newer builds report the missing package names and the repair command when a job starts, in the system status page, and in the inference error.

### Repairing RVC fails with `No solution found` (incomplete offline wheelhouse)

If `setup_env.bat --only rvc` stops with:

```
error: No solution found when resolving dependencies
cause: Because there is no version of omegaconf==2.3.0 and all versions of
       fairseq-fixed depend on omegaconf==2.3.0 ...
```

the bundled `assets\wheels` wheelhouse is incomplete (fairseq-fixed's transitive dependencies such as `omegaconf`, `hydra-core`, and `antlr4-python3-runtime` are missing). On a machine with internet access, switch to the online indexes:

```bat
cd /d <install directory>
set XB_WHEELHOUSE_STRICT=0
setup_env.bat --only rvc
```

The installer tries the offline bundle first and then falls back to the Tsinghua mirror, Tencent mirror, and official PyPI. Fully offline machines need a package built with the fixed wheelhouse, which now includes fairseq's runtime dependencies (`antlr4` is sdist-only and is built into a wheel while preparing the bundle).

### PyMSS separation fails: `not enough memory`

When the log contains:

```
Cannot separate track: ... error: [enforce fail at alloc_cpu.cpp:116] data.
DefaultCPUAllocator: not enough memory: you tried to allocate 1429241856 bytes.
```

the model is not corrupt: PyMSS's default `chunk_size: 960000` (~21.8 s) requests about 1.4 GB in one allocation on CPU, which low-memory machines cannot satisfy. Options:

- **Workaround now**: switch the separation engine to **UVR** (faster and lighter), close other memory-hungry applications, or pick a smaller PyMSS model.
- **Increase the Windows page file (confirmed effective)**: Settings → System → About → Advanced system settings → Performance Settings → Advanced → Virtual memory → Change, clear "Automatically manage paging file size for all drives", then set an initial size of 8192 MB and a maximum of 16384 MB on the system SSD (1.5× / 3× RAM also works; reboot afterwards). PyTorch CPU allocation uses committed memory, so a small or disabled page file fails with `DefaultCPUAllocator: not enough memory` even when physical RAM has free space.
- **Newer builds** automatically retry with `485100 → 264600 → 176400` chunk sizes and log `XB: PyMSS 内存不足，降低分块后重试`.
- You can also pin low-memory parameters before launching (newer builds):

```bat
set XB_PYMSS_CHUNK_SIZE=485100
set XB_PYMSS_BATCH_SIZE=1
```

Older builds can edit the model YAML instead, so PyMSS itself uses a smaller chunk. For the default model used in the log, edit `<install dir>\models\pymss\vocal\vocal_extraction\bs_roformer_voc_hyperacev2.yaml` after backing it up:

```yaml
audio:
  chunk_size: 485100      # was 960000
...
inference:
  batch_size: 1           # was 2
  overlap_size: 24000     # was 48000
```

Restart the app; the log should show `MSS model params: chunk_size: 485100, overlap_size: 24000` and `batch_size: 1`. If it still runs out of memory, go down to `264600` (`overlap_size: 22050`) or `176400` (`overlap_size: 14700`). Re-downloading the model overwrites the YAML, so reapply the change afterwards. A lighter model such as `mel_band_roformer_vocals_v2_gabox` (`chunk_size=352800 / batch_size=1`) avoids the edit.

CPU separation is slow: a 40-second clip takes about two minutes, and a four-minute song usually takes ten minutes or more.

## 🗺️ Roadmap

Current version: **v1.0**

The core multi-framework inference workflow, timeline-based multi-singer covers, Audio Editor Lite, ModelScope model hub, FastAPI integration, CUDA / ROCm 10 / DirectML / CPU paths, and plugin runtime are available. Current priorities include automatic lyric recognition, improved automatic timelines, standardized model metadata, project import/export and autosave, more conversion frameworks, video and lyric-video export, and improved Intel GPU / CPU / multi-GPU scheduling.

See the [release-notes directory](docs/release-notes/) for the full version history. The current release is available as [v1.0 release notes](docs/release-notes/release_notes_v1_0.en.md).

## 🤝 Contributors

Thanks to everyone who has contributed to the development and maintenance of XB-SVCB.

> <a href="https://github.com/SDIJF1521" title="SDIJF1521 · YGXB"><img src="https://images.weserv.nl/?url=github.com/SDIJF1521.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="SDIJF1521" /></a>&nbsp;&nbsp;<a href="https://github.com/emptyelse" title="emptyelse"><img src="https://images.weserv.nl/?url=github.com/emptyelse.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="emptyelse" /></a>&nbsp;&nbsp;<a href="https://github.com/GFMAA" title="GFMAA"><img src="https://images.weserv.nl/?url=github.com/GFMAA.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="GFMAA" /></a>&nbsp;&nbsp;<a href="https://github.com/SugarCatCat" title="SugarCatCat · 糖猫猫"><img src="https://images.weserv.nl/?url=github.com/SugarCatCat.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="SugarCatCat" /></a>

Contributors: **SDIJF1521 (YGXB) · emptyelse · GFMAA · SugarCatCat**. Click an avatar to view its GitHub profile, or see the complete [contributor history](https://github.com/SDIJF1521/xb-svcb/graphs/contributors). See the [contributing guide](CONTRIBUTING.md) to participate in the project.

## 🙏 Acknowledgements

- Most bundled and demonstration voice models were provided by **白菜工厂1145号员工**. Model copyrights remain with their respective authors; use each model only within its license or authorization.
- XB-SVCB builds on projects including [so-vits-svc](https://github.com/svc-develop-team/so-vits-svc), [RVC / Retrieval-based-Voice-Conversion-WebUI](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI), [Seed-VC](https://github.com/Plachtaa/seed-vc), [DDSP-SVC](https://github.com/yxlllc/DDSP-SVC), [Ultimate Vocal Remover](https://github.com/Anjok07/ultimatevocalremovergui), [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet), [Pedalboard](https://github.com/spotify/pedalboard), and [ModelScope](https://www.modelscope.cn/).

## 📄 License

The project's own source code is licensed under **[GNU General Public License v3.0 only](LICENSE)**. Copyright © 2026 SDIJF1521.

Bundled third-party components, models, and resources retain their original licenses. In particular, so-vits-svc 4.1 is AGPL-3.0, DDSP-SVC 6.3 is MIT-licensed, the bundled RVC inference stack is MIT-licensed, and base models and UVR models use their respective upstream terms. GPL-3.0-only does not replace those third-party terms.

## ⭐ Star History

<a href="https://www.star-history.com/?repos=sdijf1521%2Fxb-svcb&type=date&legend=bottom-right">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=sdijf1521/xb-svcb&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=sdijf1521/xb-svcb&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=sdijf1521/xb-svcb&type=date&legend=top-left" />
 </picture>
</a>
