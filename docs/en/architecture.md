[简体中文](../architecture.md) | **English** | [日本語](../ja/architecture.md)

# System Architecture

XB-SVCB is a local-first desktop application. The frontend handles interaction and state display, Python orchestrates application logic, and heavy models and audio tools run in isolated workers, subprocesses, or a native process.

## Overall Structure

    Entry
      Desktop user ──▶ pywebview + Vue 3 ──▶ Bridge API
      External client ──▶ FastAPI (optional, reuses the same Api)
            │
            ▼
    Use cases: app/application (depends only on ports declared in application/ports.py)
      works / conversion / models · editor / rendering · AI editing assistant · real-time cover · hub / plugins / media
            │                    │                      │
            ▼                    ▼                      ▼
    Runtime (separate interpreters, subprocesses, or a native process)
      serial inference queue → EngineRegistry → model workers x4 (So-VITS-SVC / RVC / SeedVC / DDSP)
      separation worker (UVR / PyMSS, may stay resident) · enhancement and pitch worker · FFmpeg (mixing / transcoding / waveform)
      plugin runtime (restricted iframe + Python worker) · JUCE VST3 Host (native process)
            │
            ▼
    Data and assets
      .xb_svcb user data · assets/models offline models · engines/ sources · runtimes/ interpreters · runtime.json

Open the [annotated system architecture diagram](../archify/xb-svcb-system.architecture.html) for the complete layout and explanatory cards, or the [startup and inference sequence diagram](../archify/xb-svcb-startup-inference.sequence.html).

## Connections

| Connection | Purpose |
| --- | --- |
| Desktop user -> pywebview + Vue | Select audio, models, devices, and inference parameters, and view task state. |
| External client -> FastAPI | Upload audio, create tasks, query progress, and download results over HTTP. The service is disabled by default. |
| Vue -> Bridge API | The frontend calls Python methods through `window.pywebview.api`. |
| FastAPI -> Bridge API | The HTTP layer reuses the same `Api` as the desktop bridge instead of duplicating business rules. |
| Bridge API -> use cases | Dispatch UI or HTTP requests to works, conversion, models, editor, AI editing, real-time, hub, and plugin services. |
| Use cases -> serial inference queue | Normal jobs and editor re-inference share one queue to bound peak GPU memory and task state. |
| Serial inference queue -> EngineRegistry | Select the So-VITS-SVC, RVC, SeedVC, or DDSP-SVC adapter from the model's `framework`. |
| EngineRegistry -> model worker | Start or reuse an isolated worker. Checkpoints are loaded inside the worker. |
| Use cases -> separation worker | Vocal/accompaniment separation and dereverb; stays resident in real-time mode. |
| Use cases -> enhancement and pitch worker | Vocal enhancement, F0, high-note, and MIDI pitch processing according to task settings. |
| Use cases -> FFmpeg | Normalization, LUFS balancing, mixing, transcoding, waveform generation, and export. |
| Use cases -> plugin runtime / VST3 host | Plugin pages run in a restricted iframe and Python actions in a worker; VST3 effects load through the native host process. |
| AI assistant -> AI Gateway | `AiGateway` calls OpenAI-compatible / Anthropic / Gemini endpoints and only produces domain commands, never direct file edits. |
| Model worker -> offline model assets | Read the main model, base models, F0 model, vocoder, and framework configuration, and resolve the interpreter from `runtime.json`. |
| Use cases -> local user data | Store model records, works, editor projects, plugin data, settings, logs, and caches. |

## Layering Contract

`app/api` (presentation) → `app/application` (use cases) → `app/domain` (domain rules), with
`app/infrastructure` (adapters) implementing the ports the use-case layer declares. The only
assembly point is `app/composition.py`. Dependency rules, port conventions, placement guidance
and the migration ledger live in [Layering Constraints (DDD)](../ddd-architecture.md), and
`app/tests/test_architecture.py` enforces them automatically.

## Main Modules

### `app/main.py`

Desktop entry point. It enforces a single instance, resolves development or production mode, creates the pywebview window, binds the API, and stops background services and removes temporary files on exit.

### `app/api/`

Presentation layer:

- `bridge.py` defines the API exposed to Vue. The composition root is `build_api()` in `app/composition.py`, which wires infrastructure and application services.
- `http_server.py` creates the FastAPI/Uvicorn service that users start and stop manually.

### `app/composition.py`

The composition root: creates the infrastructure adapters and repositories, injects the use-case services and assembles the presentation-layer `Api`; `main.py` only calls its `build_api()`.

### `app/application/`

Use-case and orchestration layer. It contains services for models, the workflow store (`workflow_hub_service` handles paginated search, preview, upload, download and PyMSS dependency sync), works, music sources, audio editing (`audio_editor_service` for projects, clips and plugin sessions; `editor_render_service` for rendering and waveforms), the AI editing assistant (`ai_editor_service` for connections, quota, sessions and the tool loop), media preview/export, drag-and-drop audio import, theme media, data-directory maintenance, real-time conversion, plugins, and conversion tasks. Normal inference tasks enter the serial queue in `conversion_service.py`.

### `app/domain/`

Contains domain objects and enums for editor projects, tasks, and models, plus workflow-store manifest rules (`workflow_manifest.py`), the AI provider catalog, and the editor commands the assistant may call (`ai_providers.py`, `ai_editor_commands.py`), with minimal dependency on pywebview, FastAPI, or concrete AI frameworks.

### `app/infrastructure/`

Implements file storage, paths, FFmpeg, system audio, UVR, F0, engine adapters, and workers. `svc_engine.py`, `rvc_engine.py`, `seedvc_engine.py`, and `ddsp_engine.py` are the framework adapter entry points. The RVC adapter loads the vendored official inference stack in `engines/rvc` instead of the third-party `rvc-python` package. ModelScope search, manifest reading and subprocess uploads for the workflow store live in `workflow_hub_client.py`, which implements the `WorkflowHubGateway` port; provider wire protocols and balance parsing live in `ai_gateway.py`, API-key protection in `secret_codec.py`, and the VST3 host in `juce_vst3_host.py`.

### `web/`

Vue 3 + Vite frontend. `views/` organizes pages (including `views/workflows/market.vue` for the workflow store), `stores/` manages cross-page state, `components/workflow` provides read-only workflow previews, and `src/api/` defines pywebview bridge and HTTP types.

## Runtime Boundaries

- The main environment contains only the desktop shell, APIs, and application services.
- NVIDIA CUDA126/CUDA128 uses two shared layers by default: UVR, SeedVC, and DDSP in `runtimes/core-*`; So-VITS-SVC, RVC, and Vocal in `runtimes/svc-*`. SVC/RVC/Vocal share `runtimes/svc-rocm10` on ROCm 10. Other ROCm components and CPU/DirectML use isolated environments, while legacy installations may fall back to `.venv-*`. The installer writes interpreters to `runtime.json` only after dependencies, Torch/device checks, and critical imports pass. See [Shared Runtime and Compatibility Layout](runtime-consolidation.md).
- Workers are separate processes; dependencies are isolated only when separate Python environments are used. Separate processes using a shared interpreter do not eliminate package-version conflicts and are not an OS security sandbox.
- FastAPI and the desktop UI share one task queue, so tasks created through either entry point are visible in the same application.
- Normal tasks usually run serially. Real-time mode keeps UVR and model workers alive to reduce repeated loading.
