[简体中文](../README.md) | **English** | [日本語](../ja/README.md)

# XB-SVCB Documentation

This index groups documentation for users, contributors, and plugin authors. The English project overview is available in the [root README](../../README.en.md).

All current Markdown documentation under `docs/` is available in English. Release notes through v0.0.32 remain Chinese-only; releases from v0.1.0 onward include English and Japanese. Package-level documents outside `docs/` are marked when they remain Chinese.

## Users

- [Installation, source setup, and troubleshooting](getting-started.md): hardware packages, runtime layout, startup modes, data directories, and common repairs.
- [Python 3.12 and ROCm 10 migration](python312-rocm10.md): AMD installation, model compatibility, and dependency migration.
- [FastAPI integration](api.md): server startup, authentication, task endpoints, uploads, downloads, and examples.
- [API management changes](api-management.md): domain binding and multiple API key support.
- Model weights, manifests, and configurations are maintained in the external model community and must be synchronized to local `assets/models/` before a release build.

## Contributors

- [Layering constraints (DDD)](../ddd-architecture.md): dependency rules, ports and adapters, the composition root and placement guidance for new features; enforced by `app/tests/test_architecture.py`.
- [System architecture](architecture.md): responsibilities and connections between the Python backend, Vue frontend, workers, queues, models, and audio tools.
- [Startup and inference flow](startup-chain.md): application startup, normal jobs, and real-time processing.
- [Development and release](development.md): repository layout, tests, frontend builds, JUCE host, and installer builds.
- [Testing and acceptance](testing.md): automated groups, packaging integration, and hardware acceptance boundaries.
- [Installer guide](../../installer/README.md) **Chinese**: PyInstaller, runtimes, the offline wheelhouse, and Inno Setup split archives.
- [Shared runtime and compatibility layout](runtime-consolidation.md): CUDA shared layers, ROCm 10 sharing, CPU / DirectML compatibility, and repair boundaries.
- [Engine Manager](engine-management.md): manage only the four singing-voice conversion engines; UVR / PyMSS / vocal enhancement keep their original installation behavior. Home probes only selected conversion engines, and shared runtimes are released and restored from the ModelScope repository.
- [Contributing guide](../../CONTRIBUTING.md) **Chinese**: issue reports, development setup, testing, and pull-request expectations.

## Plugin Authors

- [Plugin development overview](plugins/README.md)
- [Complete plugin development guide](plugin-development.md)
- [Plugin SDK README](../../plugin-sdk/README.md) **Chinese**

## Architecture Artifacts

- [System architecture diagram](../archify/xb-svcb-system.architecture.html): five lanes, isolation boundaries, and explanatory cards; the source data is `archify/xb-svcb-system.architecture.json`.
- [System architecture SVG](../archify/xb-svcb-system.architecture.svg): static version of the same diagram; the root README embeds this file.
- [Startup and inference sequence diagram](../archify/xb-svcb-startup-inference.sequence.html) ([static SVG](../archify/xb-svcb-startup-inference.sequence.svg)): startup, cover job, and editor / AI editing phases; the source data is `archify/xb-svcb-startup-inference.sequence.json`.
- After editing the JSON, run `python docs/archify/render.py` to regenerate both the HTML and the SVG. `python docs/archify/render.py --check` only validates the layout (overlapping nodes, edges crossing nodes, overflowing text) and works well as a pre-commit check.

## Release Notes

Release history is kept in [`docs/release-notes`](../release-notes/). Starting with v0.1.0, release notes are published in Simplified Chinese, English, and Japanese.

- [v1.0](../release-notes/release_notes_v1_0.en.md): AI audio editing assistant, VST3 parameter mapping, low-memory PyMSS separation, Audio Editor performance, single-window startup animation and API tray mode.
- [v0.1.2](../release-notes/release_notes_v0_1_2.en.md): workflow store with PyMSS sync, layered workflow previews, unified dialogs, downloaded-workflow connection fixes, and DDD boundary cleanup. Follow-up fixes: deleting a MIDI note now mutes it, pitch curves are split per stroke with a Continue option, and workflow edges follow node size changes.
- [v0.1.1](../release-notes/release_notes_v0_1_1.en.md): MIDI sub-editor and pitch curves, custom workflow, real-time conversion and RVC stack upgrade, installer encoding fix.
- [v0.1.0](../release-notes/release_notes_v0_1_0.en.md): creation and inference, audio editor, multilingual UI and installer, online setup, and model-repository changes.
- [v0.0.32](../release-notes/release_notes_v032.md): Python 3.12, ROCm 10, and DirectML inference fixes.
- [v0.0.31](../release-notes/release_notes_v031.md): shared runtimes, first-run onboarding, and high-note / belting stability.
