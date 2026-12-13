<div align="center">

[简体中文](release_notes_v1_0.md) | **English** | [日本語](release_notes_v1_0.ja.md)

<img src="../../assets/icon/xb-svcb.png" width="96" alt="XB-SVCB" />

# 🎉 XB-SVCB v1.0 Release Notes

#### Stable release: AI editing assistant, isolated plugin environments and desktop polish

[![release](https://img.shields.io/badge/release-v1.0-ff6b9d?style=flat)](../../README.en.md)
[![date](https://img.shields.io/badge/date-2026--12--05-informational?style=flat)](#)

</div>

> **In one line:** v1.0 adds a built-in AI audio editing assistant (multi-provider, tool calls, undoable, VST3 stays adjustable), an upgraded plugin system with automatically managed per-plugin environments and a theme-aware SDK, plus a marketplace-driven Plugin Center (default index, search and paging, mirror fallback, download progress), low-memory PyMSS separation, Audio Editor timeline performance with safer project storage, a same-window startup animation, API tray mode and RVC environment checks.

## ✨ Highlights

| Area | What changed |
| :--- | :--- |
| 🤖 **AI editing assistant** | New: conversational editing of clips/tracks/roles/effect chains • multiple providers and API keys • task stream • choice cards • per-turn undo • human/AI conflict protection |
| 🛠️ **Robust tool calls** | Argument repair (code fences, trailing commas, units, booleans) • target lookup by name • command aliases • new loudness-normalize, ducking and vocal-preset tools |
| 🎛️ **VST3 parameter mapping** | The host samples 9 normalized points per parameter; AI uses `map_vst3_parameters` to map Hz/dB/Q/enum labels instead of calculating normalized values |
| 🛒 **Plugin Center** | Default marketplace works out of the box • search and paging for both marketplace and installed lists • three-tab layout • drag-and-drop bundle install • automatic mirror fallback on unreliable networks • download progress in Transfers |
| 🧩 **Plugin system and SDK** | Per-plugin venvs for Python/hybrid plugins • automatic dependency installation and checks • rollback on upgrade failure and environment cleanup on uninstall • live host theme variables |
| 🧠 **Low-memory separation** | PyMSS automatically retries with smaller chunks when memory is short (485100 → 264600 → 176400); chunk/batch size can be pinned with environment variables |
| ⚡ **Editor performance** | One SVG waveform per clip, playhead outside Vue reactivity, pointer events coalesced per frame, undo snapshots without waveform-cache copies |
| 🪟 **Desktop experience** | Startup animation and main UI share **one window**, theme/locale aware; while the API runs, closing the window only hides it to the tray — exit from the tray to quit |
| 📦 **Installer reliability** | RVC dependency probes, completed offline wheels, CPU installer fix, plugin Worker/SDK hash checks, and automatic retries for locked ISCC resources |

## 🧩 Addendum (2026-12-11)

- **AI spectrum tool**: The AI editing assistant gains `analyze_spectrum`, returning log-band energy, spectral centroid, high-frequency ratio, and silence detection. Results are cached per source so the assistant can inspect the audio before choosing denoise, EQ, or a re-inference scope.
- **Clip / track / role re-inference**: Re-inference targets now include the current clip, a whole track, and a specific role. Batch runs skip gaps between clips, silent clips, locked clips, and clips that are too short; leading/trailing silence is trimmed before inference and padded back to the original timeline.
- **Volume and smart defaults**: Roles and tracks have independent volume controls wired into the project and playback graph. Effect scope and re-inference target now follow the current selection (clip / track / role) instead of always defaulting to the whole track.
- **Selection and localization**: The re-inference panel stays on its current tab while switching clips or tracks instead of jumping back to Effects. The target selector, scope counts, and status copy now have English / Japanese translations.

## 📌 Scope

v1.0 starts at commit `4761e79c27137377526033489315d588156db597` ("删除片段的快捷键被焦点残留吞掉导致删除快捷键无效bug修复", 2026-11-28) and includes that commit. Use this range to generate the commit list or audit the diff:

```text
4761e79c27137377526033489315d588156db597^..HEAD
```

## 🤖 AI Audio Editing Assistant

A new **AI Assistant** entry in the editor toolbar opens a non-modal drawer on the right. The timeline remains usable while the panel is open.

### Providers and key security

- Supports DeepSeek, Kimi (Moonshot), SiliconFlow, OpenRouter, OpenAI, Claude, Gemini, Zhipu GLM, Qwen, Groq, xAI, MiniMax, Ollama, LM Studio and custom relays.
- API keys stay local; on Windows they are encrypted with DPAPI for the current user. The UI only receives `has_key` and a masked hint, and the model never sees the key.
- Saving a connection automatically fetches the provider's model list, so model names do not have to be typed. Provider balance or local token usage is refreshed when the panel opens, when the model/connection changes, after each turn, and every 60 seconds while open.
- `Auto / Low / High / Max` reasoning levels are stored per connection and mapped to `reasoning_effort`, extended-thinking budgets or Gemini `thinkingBudget`; `Auto` uses the provider default.

### Tool calls, not generated code

AI can only call a fixed tool set. Every change lands in `AudioEditorService` and the domain command layer, sharing the same project structure, validation and save path as manual editing. Tools cover:

- reading the project, clips, tracks, roles and effect chains;
- editing clip timing, gain, fades, pitch, mute, lock and adding/removing/moving clips;
- editing track names, gain, mute, lock and effect chains;
- adding/updating roles, assigning roles and setting role pitch;
- adding built-in effects and VST3 nodes with normalized parameters;
- analyzing loudness, true peak, LRA, RMS, crest factor, DC offset, noise floor, clipping, silence and vocal F0 (min/median/P95/max, note names, range, high-frequency ratio/centroid);
- splitting, merging, vocal separation, AI enhancement, local re-inference, rendering and export.

### Task stream, choice cards and conflict protection

- **Task stream**: each turn shows understand → plan → think → tool execution → save → summarize. Thinking and failed steps expand automatically; tool steps expose parameters and result JSON.
- **Choice cards**: when a decision is required, the model calls `ask_user` with 2–4 options; the turn pauses and shows a card. History keeps the question and chosen option.
- **Typing reveal**: replies render in blocks and respect reduced-motion settings; progress is polled and snapshots are kept in conversation history.
- **Human/AI conflict protection**: pending manual saves are flushed first; backend saves use `updated_at` atomic checks. If the project changed while AI was thinking, the user chooses **Apply AI result** or **Keep my changes** — no silent overwrite.
- **Undoable**: one AI turn is one save/undo step (long tasks are reported by stage). The frontend also pushes history before applying results.
- **Non-destructive**: only the current editor project JSON changes. VST3 stays an effect node and is never baked into source audio. Deleting clips/tracks only removes project references.
- **Improved intent recognition**: requests to listen, keep the current project, pause or make no changes are recognized as analysis-only/no-edit intent, reducing accidental project changes when the user only wants an explanation or preview.

### Tool-call robustness

- **Argument cleanup**: ` ```json ` fences, surrounding prose and trailing commas returned by models are repaired in the gateway first; the OpenAI-compatible and Gemini paths share the same logic, so a valid action is no longer lost to a formatting slip.
- **Command tolerance**: numbers accept unit suffixes such as `"1.5 s"`, `"-1.5 dB"` or `"250 Hz"`; booleans accept `"true" / "否" / "开"`; `clip_ids` accepts a comma-separated string.
- **Target lookup**: `track_id`, `clip_id`, `role_id` and `effect_id` may be plain names (for example “伴奏” or “主歌”), matched by ID → exact name → unique substring; ambiguous matches return a candidate list so the model can correct itself in one step.
- **Command aliases**: intuitive spellings such as `set_volume`, `mute_track`, `rename_clip`, `fade` or `trim_clip` are mapped to the canonical commands, cutting “unknown action” round trips.
- **Actionable errors**: every error carries a `hint` and candidate targets, so the model can recover instead of failing the whole turn.

### One-call mixing tools

- **`normalize_loudness`**: measures EBU R128 integrated loudness and adds/updates a `gain` effect toward the target (default -14 LUFS, max ±12 dB per call), returning before/after values; an existing `gain` effect is updated instead of stacked.
- **`duck_music`**: writes a volume envelope on the backing track over vocal regions (default -6 dB, adjustable attack/release); boundary duplicates are resolved in favour of ducking so the duck actually takes effect.
- **`apply_vocal_preset`**: one call applies a full vocal chain (high-pass → EQ → compressor → limiter, plus reverb for ballads) with pop / rap / ballad / podcast presets; existing effects of the same type are skipped instead of stacked.
- The system prompt now routes “loudness imbalance → normalize”, “vocal buried → duck”, “vocal needs polish → preset”, so the model no longer hand-builds long command lists.

## 🎛️ VST3 Parameters and Fallback

- The native JUCE host `inspect` now returns 9 normalized samples (0, 1/8 … 1) plus display text for each parameter.
- New `map_vst3_parameters` maps display values such as `250 Hz`, `-1.5 dB`, `Q=1.0` and `Bell` to normalized values.
- If mapping fails or the plugin exposes no readable samples, the node is added with defaults and can be adjusted in the native plugin GUI.
- If AI inspected a plugin but did not add it, the backend still mounts the inspected plugin with defaults on the current clip/track, so the effect panel shows the node.
- Plugin load failures keep their specific error instead of silently replacing the plugin with a built-in effect.
- Enum parameters accept common aliases such as High Pass ↔ Low Cut. Forced refresh re-samples stale inspect caches, and mapping failures list the plugin's actual supported enum values.
- The VST3 effect panel adds parameter sliders, display values and an expandable raw JSON editor. `inspect` no longer returns bulky full `state` / `parameter_values` fields; parameter reads are deduplicated and serialized to reduce UI and host pressure.
- Source builds must rebuild `native/juce-vst3-host` after changing parameter sampling; installer users need no extra step.

## 🧠 Low-Memory PyMSS Separation

- Out-of-memory failures are detected and retried with smaller chunks: `485100 → 264600 → 176400`. Logs show `XB: PyMSS 内存不足，降低分块后重试`.
- Chunk/batch size can be pinned before launch:

```bat
set XB_PYMSS_CHUNK_SIZE=485100
set XB_PYMSS_BATCH_SIZE=1
```

- Low-memory machines can switch to a lighter PyMSS model or temporarily use UVR. A small Windows page file can also make CPU allocation fail; see the README section for the recommended 8–16 GB page file.
- The README now documents this recovery path under "PyMSS separation fails: not enough memory".

## ⚡ Audio Editor Timeline Performance

- **One SVG waveform per clip**: peaks are merged into one `<path>` (near-silent bars stay a separate path). Node counts drop from hundreds/thousands to one SVG per clip and no longer depend on clip width or zoom.
- **Playhead outside Vue reactivity**: updated with `transform: translate3d` and direct `textContent` writes, so playback no longer re-renders the entire timeline every frame.
- **Pointer events coalesced per frame**: clip dragging and playhead dragging use `requestAnimationFrame`; high-polling mice and high-refresh displays no longer render multiple times per frame.
- **Lean undo stack**: history snapshots skip deep-copying `waveform_cache`; restoring reattaches the current cache, so undo + save does not wipe backend waveform data.
- Render-time caches remain: `WeakMap` waveform keys, fallback waveforms cached by bar count, and O(1) waveform-cache lookup.
- The benchmark in `web/src/views/editor/__tests__/editor.perf.test.ts` records: playhead update 83.55 ms → 1.70 ms; mounting 20 clips 1114 ms → 535 ms; 120 drag pointer events 1871 ms → 53 ms (jsdom; relative ratios are the useful signal).

## 🪟 Startup Animation, Theme and API Tray Mode

- The startup animation and main UI share **one window**: the window loads `splash.html`, builds services in the background, then injects the JS API and navigates to the app in the same window.
- The splash reads the persisted theme (`xb-theme` / `xb-custom-theme`) and locale (`xb-locale`): brand, cyber, anime and custom colors/backgrounds, with Chinese, English and Japanese copy. Light themes use a light background and dark text.
- The native title bar and window background use the last theme before the page loads, avoiding a dark flash for light-theme users; the animation plays for a minimum duration and fades into the app.
- **Tray mode while the API runs**: closing the window / Alt+F4 only hides it to the system tray while the process and API keep running. Choose **Exit XB-SVCB** from the tray menu to really quit and stop the service.
- Tray menu, tooltip and notification balloon follow the UI language; stopping the API restores a hidden window; the API page shows a tray-mode hint while running.
- If the tray icon cannot be created (for example, Explorer is unavailable), normal close is restored so the window cannot get stuck hidden.

## 🛒 Plugin Center and Marketplace

- **Default marketplace out of the box**: the default index is `https://raw.githubusercontent.com/SDIJF1521/xb-svcb-mall-index/master/market.json`; leaving the field empty uses it, and a custom address or **Restore default marketplace** is one click away.
- **Works on unreliable networks**: index fetches and bundle downloads retry in order — direct → `ghproxy.net` / `gh-proxy.com` / `ghfast.top` → jsDelivr (index only). Mirrors only change the transport path; content still comes from the same GitHub URL, and hosts outside the allow-list are rejected. Self-hosted proxies can be added with `XB_GITHUB_PROXY`.
- **Search and paging**: both the marketplace and the installed list support keyword search (name / ID / author / version / tag), 12/24/48 items per page and independent pagination; changing the query or page size returns to page 1, and shrinking lists clamp the page number.
- **Tabbed layout**: the Plugin Center is split into Marketplace / Installed / Install from bundle tabs, so each screen does one thing; the index address lives in a collapsible **Marketplace settings** panel that opens automatically and shows the failure reason plus attempted addresses when a refresh fails.
- **Bundle install**: a dedicated drop zone and file picker for `.xbplugin` / `.zip` (≤ 20 MB per bundle), refreshing the list after install.
- **Download progress**: marketplace plugins download as background jobs with an inline progress bar on the card (size and percentage), and the same job appears in the header **Transfers** panel; the installed list refreshes on completion or failure.
- **No stale results**: a failed marketplace refresh clears the list and shows the error instead of presenting the previous result as the new one.

## 🧩 Plugin System and SDK

- **Independent environment per plugin**: the Python 3.12 bootstrap creates a dedicated venv for every Python/hybrid plugin, installs its requirements and runs `pip check`. Plugins do not share `site-packages` with other plugins or the AI environment.
- **Two dependency delivery modes**: `isolated` (the default) ships a requirements file and may need network access during installation; `bundled` uses vendor for offline deployment and compatibility with older packages. Both modes receive their own venv in the new host. The host supplies the SDK, so it must not be listed in requirements.
- **Transactional installation and upgrades**: plugin files and environments are updated as a transaction, restoring the previous plugin on failure. Changed dependency declarations prompt the user to reinstall.
- **Complete lifecycle**: enabling runs `on_enable` and leaves the plugin disabled if that fails; disabling runs `on_disable`. Uninstall removes the plugin's environment, code and data.
- **Theme synchronization**: custom iframe pages receive the host theme ID and allowlisted CSS variables, with live updates on theme changes. The SDK provides `host.onThemeChange()` and Vue `theme` / `themeVariables` bindings.
- **Python SDK paths**: `PluginContext.environment_dir` and `python_executable` expose the current plugin environment and interpreter; plugin subprocesses should use the latter.
- **Validation and packaging**: validates the environment declaration, requirements size and duplicate host-SDK declarations; `isolated` packages exclude vendor; Windows packaging preserves hidden files and handles paths containing spaces or quotes safely.

## 📦 Installer and Runtime

- **RVC dependency probes** check `numpy`, `faiss`, `fairseq`, `pyworld`, `torchcrepe`, `parselmouth`, `librosa`, `soundfile`, `av` and `scipy` after installation and report missing package names instead of treating a half-built environment as ready.
- **Offline wheel completion** adds `omegaconf`, `hydra-core`, `antlr4-python3-runtime`, `sacrebleu`, `bitarray`, `regex`, `cython` and `PyYAML` for RVC, preventing `No solution found` after upgrades.
- **CPU installer fix**: when offline wheels cannot satisfy a dependency, networked machines can set `XB_WHEELHOUSE_STRICT=0` to fall back to online PyPI, with clear log guidance.
- **Early engine readiness**: before heavy work such as vocal separation, RVC and other engines are checked via `readiness_issue`, so missing dependencies fail fast with a repair command instead of after minutes of work; the system status page reports the same issue.
- **Packaging guards**: the build checks `web/dist/splash.html`, `log.png` and `favicon.ico` before and after PyInstaller, and compares web asset timestamps with the EXE when `-SkipWebBuild` / `-SkipAppBuild` is used, preventing releases without the splash or tray icon.
- **Plugin payload and bootstrap checks**: verify the source and SHA-256 of `plugin_worker.py` and the SDK's `__init__.py` / `api.py`; check SDK freshness when reusing an older app build; check `venv` / `ensurepip` and the bundled pip wheel. SDK packages do not carry developer-machine `__pycache__`.
- **Resilient installer compilation**: when ISCC reports `EndUpdateResource failed (110)`, it waits for the file lock to clear and retries 3 times by default, with guidance for Defender exclusions and a recovery build command. Offline and online installers share this logic.

## 🔧 Notable Fixes

- Fixed clip deletion shortcuts being swallowed by stale focus: unified keyboard handling so Delete/Backspace in the editor no longer depends on focus remnants.
- Fixed editor saves failing when `_save_lock` is missing on partially constructed objects; the lock is now created lazily.
- Fixed `set_ui_locale()` raising `AttributeError` on partially constructed `Api` instances without a locale listener.
- Fixed inspected-but-not-added VST3 plugins not appearing in the effect panel; they are now mounted with defaults.
- The AI panel no longer passes a reactive playhead into the timeline, renders only comment nodes while closed, and loads models/balance only when opened.
- The VST3 host cleans up stale plugin-window sessions on startup and exit, synchronizes old window state and prevents duplicate opens, fixing plugin windows stuck behind old sessions.
- VST3 state synchronization merges only the matching effect's parameters instead of replacing the whole project, preserving other effects and manual edits while reusing the save lock.
- Fixed a hazard that could wipe the whole editor project list: write paths no longer treat a temporarily unreadable file as an empty table, `ListRepository.update()` no longer rewrites the table when the target record is missing, and every write keeps a `.bak` copy. Concurrent AI and manual saves no longer overwrite each other.
- Deleting an editor project now removes the render caches it produced (including content-hash-named `bus_*` effect buses and their `.juce-request.json` sidecars); deleting the last project clears `editor/cache` entirely instead of leaving gigabytes of orphaned stems.

## 🧱 Architecture and Docs

- New `domain/ai_editor_commands.py`, `domain/ai_providers.py` and `domain/audio_effect_catalog.py` keep tool validation, provider protocols and the effect catalog in the domain layer.
- New `infrastructure/ai_gateway.py` and `secret_codec.py` are injected through ports; the application service only orchestrates.
- New [AI audio editing assistant guide](../ai-editor.md) and [editor performance notes](../editor-performance.md).
- Refreshed system architecture diagrams, startup/inference sequence diagrams, architecture docs and development docs; the v1.0 commit range is recorded in the [development guide](../en/development.md).
- New `app/infrastructure/plugin_environment.py` connects environment management to the application layer through ports. The plugin guides ([中文](../plugins/README.md) / [English](../en/plugins/README.md) / [日本語](../ja/plugins/README.md)) now cover isolated environments, theme subscriptions, dependency publishing and packaging boundaries.

## 📌 Upgrade Notes

- The version is now `1.0`; existing data directories, models, works and editor projects remain compatible.
- The AI assistant requires your own provider API key. Keys stay local and are DPAPI-encrypted on Windows; they are not uploaded to project servers.
- On low-memory machines the automatic chunk fallback is slower than default settings but more reliable; if it still fails, increase the page file or use UVR / a lighter model.
- While the API runs, closing the window does not quit the app. Use **Exit XB-SVCB** in the tray menu, or click **Stop service** to stop only the service.
- Source builds need to rebuild `native/juce-vst3-host` for the VST3 parameter mapping; installer users need no extra step.
- If the installer reports incomplete RVC dependencies, run `setup_env.bat --only rvc`; if the log shows missing offline wheels, set `XB_WHEELHOUSE_STRICT=0` to fall back to online PyPI.
- Installing dependencies for Python/hybrid plugins may require network access. If an existing plugin reports a missing environment or changed dependencies, reinstall the same plugin ID to rebuild its environment. To repair the host bootstrap environment, run `setup_env.bat --only plugins`.
- Uninstalling removes the plugin's code, configuration data and dedicated environment, so back up important data first. An isolated venv separates dependencies, not security boundaries: Python plugins still run with the current user's permissions. Only install plugins from sources you trust.


