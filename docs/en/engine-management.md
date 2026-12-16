[简体中文](../engine-management.md) | [English](engine-management.md) | [日本語](../ja/engine-management.md)

# Engine Manager (keep runtimes only when needed)

Engine Manager only controls the four singing-voice conversion engines: So-VITS-SVC, RVC, SeedVC, and DDSP-SVC. UVR, PyMSS, and AI Vocal Enhancement are not part of Engine Manager and keep the installer's original installation and detection behavior. The page lets you choose which conversion engines to keep, like a component installer: deselected conversion engines are no longer probed on the home/system page, and a shared runtime is released only when no selected conversion engine or unmanaged UVR / PyMSS / AI Vocal Enhancement user needs it.

## Entry points

- Top navigation: Library → Engine Manager
- Home → Integrated Tools → Manage Engines
- On first start, the default selection is derived from the conversion engines actually installed on this machine. A legacy install without the setting selects its installed conversion engines; deselect what you do not use.

## Components

| Group | Components | Runtime |
| --- | --- | --- |
| Voice conversion | So-VITS-SVC, RVC, SeedVC, DDSP-SVC | Routed by the current hardware stack |

`ffmpeg` is a required base tool and is always detected/displayed; it is not selectable. UVR, PyMSS, and AI Vocal Enhancement are not listed in Engine Manager and always remain installed as before; they still appear on Home and may keep using the shared runtimes.

## Selection and application

- **Apply changes** saves your selection to the user setting `engine_components` and starts a background job:
  1. For selected conversion engines whose runtime is not ready, the bundled installer is invoked to restore the environment.
  2. After all installs finish, runtime directories that are no longer used by any selected conversion engine (or by an unmanaged `runtime.json` route such as UVR / PyMSS / AI Vocal Enhancement) are removed.
- A shared runtime is released only after all managed conversion engines in its group are deselected and no unmanaged route uses it. For example, in the CUDA shared layout UVR / SeedVC / DDSP share `runtimes/core-*`; while UVR keeps its original installation, this environment is kept. The same applies to `runtimes/svc-*`, which AI Vocal Enhancement holds.
- Therefore, in CUDA / ROCm shared layouts, deselecting every conversion engine usually does not release these UVR/Vocal-pinned shared environments. On isolated layouts such as CPU / DirectML, conversion-engine runtimes can be released; re-enabling downloads the current stack's offline dependencies from ModelScope and configures them again.
- Deselecting a conversion engine removes its own source and weights (`engines/so-vits-svc`, `engines/rvc`, `engines/seed-vc`, `engines/ddsp-svc`); selecting it again downloads the engine package from the ModelScope repository. Shared base models under `assets/models` and the UVR / PyMSS / vocal-enhancement models remain installer-managed.
- The installer's repair/update entry points still follow the package contents: an overwrite install restores the bundled SVC files, after which Engine Manager marks the unselected SVC as “engine files pending cleanup” so applying the selection removes them again. The Start-menu runtime repair does not fetch deleted SVC source.
- Re-installing an engine strictly uses the stack recorded by the installed package (`XB_GPU_STACK` / `XB_RUNTIME_LAYOUT` in `installer_env.cmd`): a CPU package keeps installing CPU engines even on a machine with an NVIDIA/AMD GPU, and ROCm, DirectML, and CUDA packages behave the same way instead of auto-detecting different dependencies. `setup_env.bat` also maps `XB_GPU_STACK=cpu` to `--cpu`, so the launch-menu repair entry point stays on the installed version.
- If a directory is locked by a running process, the job keeps it and reports the reason. Close running inference jobs or restart the app, then apply again.

## Home/system detection

`SystemService.status()` reads the user's selection only for conversion engines; UVR, PyMSS, and AI Vocal Enhancement keep their original always-on detection:

- Device probes cover the selected conversion frameworks plus the always-probed UVR / PyMSS frameworks;
- the `tools` list contains `ffmpeg`, UVR, PyMSS, AI Vocal Enhancement (when installed), and selected conversion engines; uninstalled conversion engines are omitted;
- when no voice-conversion engine is selected, `ready=false` and Home shows “No inference engine selected”; UVR / PyMSS / enhancement tools remain visible.

Models in your library are kept; re-enable the matching component in Engine Manager to use them again. So-VITS-SVC also provides the F0 runtime used by the editor's MIDI note analysis; disabling it degrades F0/MIDI analysis, which is expected.

## ModelScope engine repository

The default installer ships the complete SVC engine files on a fresh or overwrite install. The source and weights of all four singing conversion engines (`svc`, `rvc`, `seedvc`, `ddsp`) are published in the public repository `lkpp233/xb_svcb_engine` so an engine can be restored after it is deselected. The per-stack offline Python dependencies (offline wheelhouses) required by the shared runtimes are uploaded to the same repository. Shared layouts still build the runtime environments of the components in each group; UVR, PyMSS, and AI Vocal Enhancement keep their existing installation behavior.

The manifest at the repository root, `xb-svcb-engine.json`, contains:

- `components.<id>.file/sha256/size/markers`: engine payload archives;
- `wheels.<stack>.file/sha256/size`: offline wheelhouses for CPU, ROCm 10, DirectML, CUDA 12.6, and CUDA 12.8.

Build and upload:

```bat
python installer/build_engine_packages.py --output .tmp/engine-packages --wheels
python installer/build_engine_packages.py --output .tmp/engine-packages --upload --token <ModelScope token>
```

`--upload` can also be added to the first command. When a conversion engine is selected, Engine Manager reads the manifest, downloads and SHA-256-verifies the archive, and extracts it. If the current shared runtime is missing, it downloads the matching per-stack wheelhouse and asks the installer to configure the runtime again. Downloaded archives and wheelhouses are staged under `engine-packages/` in the user data directory and removed when the apply job finishes; enabled engine files and runtimes remain, while deselecting an engine removes its source/weights and releases any runtime that is no longer used.

**Until the manifest and packages are uploaded, selecting a missing conversion engine (including reselecting SVC after it was removed) reports the missing manifest/package explicitly; it never falls back to a different hardware stack.**

## Relation to the installer

The installer remains the only builder of runtime environments. Engine Manager only selects/detects/releases; it does not rewrite the installer's validated shared layout. `runtime.json` keeps its format, and the app reloads it at runtime (`config.refresh_runtime_paths()`), so newly installed/released environments are visible without restarting.
