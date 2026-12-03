[简体中文](../development.md) | **English** | [日本語](../ja/development.md)

# Development and Release

## Recommended Workflow

    Install the source environment
      -> Modify app / web
      -> Run Python and frontend tests
      -> Build web/dist
      -> Start the desktop application and verify the bridge
      -> Verify FastAPI, models, and workers
      -> Build the JUCE host when required
      -> Run release validation
      -> Build the Inno Setup installer

## Backend Development

Main-application dependencies are declared in `app/pyproject.toml`; the runtime entry point is `app/main.py`. Suggested reading order: `app/composition.py` (the single wiring point listing every adapter and use-case service), then the use-case services in `app/application/` and the port contracts in `app/application/ports.py`, and finally the concrete engines and workers in `app/infrastructure/`. Framework-free rules live in `app/domain/`; `app/api/` only adapts parameters and protocols.

The dependency direction is a hard constraint enforced by `app/tests/test_architecture.py`; see [Layering Constraints (DDD)](../ddd-architecture.md).

Run tests:

    cd app
    uv run pytest

Important coverage includes model services, inference regressions, device detection, HTTP APIs, real-time conversion, the editor, plugins, and installer runtimes.

## Frontend Development

    cd web
    npm install
    npm run dev
    npm run type-check
    npm run build
    npm run test:unit -- --run

The frontend build is written to `web/dist`, which the production desktop application loads as a bundled resource.

## JUCE VST3 Host

Set the JUCE path and build:

    $env:XB_JUCE_DIR="C:\path\to\JUCE"
    .\native\juce-vst3-host\build.ps1

The output should be `engines/juce-vst3-host/xb-juce-vst3-host.exe`. See the installer documentation for limitations and plugin compatibility.

## Building Installers

Build scripts support `-Help` or `--help` without running preflight checks or packaging.

The v1.0 history starts at commit `4761e79c27137377526033489315d588156db597` ("删除片段的快捷键被焦点残留吞掉导致删除快捷键无效bug修复", 2026-11-28), and that commit is included in v1.0. Generate the release commit list with:

    git log --reverse 4761e79c27137377526033489315d588156db597^..HEAD

Use the same inclusive range for audits. Do not use `4761e79c27137377526033489315d588156db597..HEAD`, which omits the starting commit.

Lightweight validation:

    .\installer\build.ps1 -ValidateOnly

Build the default CUDA128 shared-runtime package:

    .\installer\build.ps1

Build the CPU, ROCm 10, DirectML, CUDA126, and CUDA128 packages in sequence:

    .\installer\build-all-packages.ps1 -Python C:\path\to\python.exe

Before packaging, this command checks each stack's shared and required component groups and prepares only missing stacks. Complete caches are not downloaded again.

On the first build, after dependency changes, or after an interrupted download, incrementally complete all wheel stacks:

    .\installer\build-all-packages.ps1 -Python C:\path\to\python.exe -RebuildWheelhouse

`-RebuildWheelhouse` reuses existing wheels. Add `-CleanWheelhouse` only for a confirmed corrupt cache; it deletes every stack and downloads from scratch. If CPU and ROCm are complete and only later stacks are missing, run:

    C:\path\to\python.exe .\install\prepare_wheelhouse.py --root . --stack directml --stack cu126 --stack cu128

CPU SVC/RVC groups are prepared before ROCm, and ROCm component groups reuse the shared ROCm wheels. If a log shows `ProxyError` or a TLS handshake timeout before `ResolutionImpossible`, investigate the proxy or package source rather than deleting completed caches. See the installer guide for exact resume commands.

When CUDA shared-core assets are stored outside Git, provide their directory:

    .\installer\build-all-packages.ps1 -Python C:\path\to\python.exe -RuntimeAssets D:\XB-SVCB\assets\runtime\core-cu128

The build process:

1. Validates the application, frontend, version, and critical runtime payloads.
2. Builds the Vue frontend once and reuses it across all five packages.
3. Builds the desktop application and bundled resources with PyInstaller once and reuses them.
4. Builds or reuses the JUCE VST3 host.
5. Filters the offline wheelhouse for the target stack and verifies CUDA candidate/compat assets and runtime payloads.

`assets/wheels/wheelhouse.json` records a completion profile for each stack, including the dependency-plan signature, wheel paths, and sizes. Packaging verifies every recorded file; stale manifests and interrupted downloads are rejected instead of producing a smaller installer. Do not bypass this with `-SkipWheelhouse`. Check one stack with:

    C:\python3.12.9\python.exe .\install\prepare_wheelhouse.py --root . --check --stack directml
6. Uses Inno Setup to create a hardware-specific EXE and matching `.bin` parts smaller than 2 GB.

Upload the EXE and every BIN part for a release. See `installer/README.md` for runtime contents and split-archive rules.

## Documentation Conventions

- Keep only the project overview, quick start, and documentation links in the root README.
- Maintain API details only in `docs/api.md` and its translations.
- Prefer `docs/plugins/` for plugin documentation; the legacy single-file guide remains for compatibility and full-text search.
- Store architecture source data in `docs/archify/*.json` (edited by hand). The HTML (interactive) and SVG (static, embedded in the README) files are rendered from it, so do not edit them directly. Regenerate and validate after changing the source:

      python docs/archify/render.py
      python docs/archify/render.py --check

  `--check` reports overlapping nodes, edges crossing nodes, and overflowing text; `render.py` only needs the standard library and works offline.
- Keep version notes in `docs/release-notes/`; the README links only the current version. Starting with v0.1.0, maintain matching Simplified Chinese, `.en.md`, and `.ja.md` release notes for every release.
- Update the corresponding documents when startup behavior, directories, environment names, or API contracts change.
