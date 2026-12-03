<div align="center">

[简体中文](release_notes_v1_0.md) | **English** | [日本語](release_notes_v1_0.ja.md)

<img src="../../assets/icon/xb-svcb.png" width="96" alt="XB-SVCB" />

# 🎉 XB-SVCB v1.0 Release Notes

#### Stable release: AI editing assistant, low-memory separation and desktop polish

[![release](https://img.shields.io/badge/release-v1.0-ff6b9d?style=flat)](../../README.en.md)
[![date](https://img.shields.io/badge/date-2026--12--03-informational?style=flat)](#)

</div>

> **In one line:** v1.0 adds a built-in AI audio editing assistant (multi-provider, tool calls, undoable, VST3 stays adjustable), plus low-memory PyMSS separation, Audio Editor timeline performance, a same-window startup animation, API tray mode and RVC environment checks.

## ✨ Highlights

| Area | What changed |
| :--- | :--- |
| 🤖 **AI editing assistant** | New: conversational editing of clips/tracks/roles/effect chains • multiple providers and API keys • task stream • choice cards • per-turn undo • human/AI conflict protection |
| 🎛️ **VST3 parameter mapping** | The host samples 9 normalized points per parameter; AI uses `map_vst3_parameters` to map Hz/dB/Q/enum labels instead of calculating normalized values |
| 🧠 **Low-memory separation** | PyMSS automatically retries with smaller chunks when memory is short (485100 → 264600 → 176400); chunk/batch size can be pinned with environment variables |
| ⚡ **Editor performance** | One SVG waveform per clip, playhead outside Vue reactivity, pointer events coalesced per frame, undo snapshots without waveform-cache copies |
| 🪟 **Desktop experience** | Startup animation and main UI share **one window**, theme/locale aware; while the API runs, closing the window only hides it to the tray — exit from the tray to quit |
| 📦 **Installer reliability** | RVC dependency probes, offline wheels for fairseq runtime, CPU installer fix, and packaging checks for splash/tray assets |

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

## 🎛️ VST3 Parameters and Fallback

- The native JUCE host `inspect` now returns 9 normalized samples (0, 1/8 … 1) plus display text for each parameter.
- New `map_vst3_parameters` maps display values such as `250 Hz`, `-1.5 dB`, `Q=1.0` and `Bell` to normalized values.
- If mapping fails or the plugin exposes no readable samples, the node is added with defaults and can be adjusted in the native plugin GUI.
- If AI inspected a plugin but did not add it, the backend still mounts the inspected plugin with defaults on the current clip/track, so the effect panel shows the node.
- Plugin load failures keep their specific error instead of silently replacing the plugin with a built-in effect.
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

## 📦 Installer and Runtime

- **RVC dependency probes** check `numpy`, `faiss`, `fairseq`, `pyworld`, `torchcrepe`, `parselmouth`, `librosa`, `soundfile`, `av` and `scipy` after installation and report missing package names instead of treating a half-built environment as ready.
- **Offline wheel completion** adds `omegaconf`, `hydra-core`, `antlr4-python3-runtime`, `sacrebleu`, `bitarray`, `regex`, `cython` and `PyYAML` for RVC, preventing `No solution found` after upgrades.
- **CPU installer fix**: when offline wheels cannot satisfy a dependency, networked machines can set `XB_WHEELHOUSE_STRICT=0` to fall back to online PyPI, with clear log guidance.
- **Early engine readiness**: before heavy work such as vocal separation, RVC and other engines are checked via `readiness_issue`, so missing dependencies fail fast with a repair command instead of after minutes of work; the system status page reports the same issue.
- **Packaging guards**: the build checks `web/dist/splash.html`, `log.png` and `favicon.ico` before and after PyInstaller, and compares web asset timestamps with the EXE when `-SkipWebBuild` / `-SkipAppBuild` is used, preventing releases without the splash or tray icon.

## 🔧 Notable Fixes

- Fixed clip deletion shortcuts being swallowed by stale focus: unified keyboard handling so Delete/Backspace in the editor no longer depends on focus remnants.
- Fixed editor saves failing when `_save_lock` is missing on partially constructed objects; the lock is now created lazily.
- Fixed `set_ui_locale()` raising `AttributeError` on partially constructed `Api` instances without a locale listener.
- Fixed inspected-but-not-added VST3 plugins not appearing in the effect panel; they are now mounted with defaults.
- The AI panel no longer passes a reactive playhead into the timeline, renders only comment nodes while closed, and loads models/balance only when opened.

## 🧱 Architecture and Docs

- New `domain/ai_editor_commands.py`, `domain/ai_providers.py` and `domain/audio_effect_catalog.py` keep tool validation, provider protocols and the effect catalog in the domain layer.
- New `infrastructure/ai_gateway.py` and `secret_codec.py` are injected through ports; the application service only orchestrates.
- New [AI audio editing assistant guide](../ai-editor.md) and [editor performance notes](../editor-performance.md).
- Refreshed system architecture diagrams, startup/inference sequence diagrams, architecture docs and development docs; the v1.0 commit range is recorded in the [development guide](../en/development.md).

## 📌 Upgrade Notes

- The version is now `1.0`; existing data directories, models, works and editor projects remain compatible.
- The AI assistant requires your own provider API key. Keys stay local and are DPAPI-encrypted on Windows; they are not uploaded to project servers.
- On low-memory machines the automatic chunk fallback is slower than default settings but more reliable; if it still fails, increase the page file or use UVR / a lighter model.
- While the API runs, closing the window does not quit the app. Use **Exit XB-SVCB** in the tray menu, or click **Stop service** to stop only the service.
- Source builds need to rebuild `native/juce-vst3-host` for the VST3 parameter mapping; installer users need no extra step.
- If the installer reports incomplete RVC dependencies, run `setup_env.bat --only rvc`; if the log shows missing offline wheels, set `XB_WHEELHOUSE_STRICT=0` to fall back to online PyPI.
