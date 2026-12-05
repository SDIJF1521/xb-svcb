<div align="center">

**简体中文** | [English](release_notes_v1_0.en.md) | [日本語](release_notes_v1_0.ja.md)

<img src="../../assets/icon/xb-svcb.png" width="96" alt="XB-SVCB" />

# 🎉 XB-SVCB v1.0 更新说明

#### 正式版：AI 音频编辑助手、插件独立环境与桌面体验升级

[![release](https://img.shields.io/badge/release-v1.0-ff6b9d?style=flat)](../../README.md)
[![date](https://img.shields.io/badge/date-2026--12--05-informational?style=flat)](#)

</div>

> **一句话概括：** v1.0 带来内置的 AI 音频编辑助手（多厂商、工具调用、可撤销、VST3 可继续调整），新增可自动配置、随卸载清理的插件独立环境与主题联动 SDK，同时完成 PyMSS 低内存分离、音频编辑器时间轴性能、启动动画与 API 托盘模式、RVC 安装环境自检等一批体验与可靠性升级。

## ✨ 亮点速览

| 方向 | 本版变化 |
| :--- | :--- |
| 🤖 **AI 编辑助手** | 全新：对话式编辑片段/音轨/角色/效果链 • 多厂商模型与 API Key • 任务流水 • 选择卡片 • 单轮撤销 • 人工/AI 冲突保护 |
| 🎛️ **VST3 参数映射** | Host 提供 9 点参数显示值采样；AI 用 `map_vst3_parameters` 把 Hz/dB/Q/枚举值映射为归一化参数，不再手算 |
| 🧩 **插件系统与 SDK** | Python/混合插件独立 venv • 自动安装与检查依赖 • 升级失败回滚、卸载清理环境 • 宿主主题变量与实时切换同步 |
| 🧠 **低内存分离** | PyMSS 内存不足时自动降低分块并重试（485100 → 264600 → 176400），支持环境变量固定分块/批大小 |
| ⚡ **编辑器性能** | 每片段单个 SVG 波形、播放线脱离响应式渲染、指针事件按帧合并、撤销栈不再复制波形缓存 |
| 🪟 **桌面体验** | 启动动画与主界面**同一个窗口**，适配主题与三语；API 服务运行时关闭窗口只进托盘，托盘退出才结束软件 |
| 📦 **安装可靠性** | RVC 依赖自检、离线 wheel 补齐、CPU 安装包缺包修复、插件 Worker/SDK 哈希校验、ISCC 资源占用失败自动重试 |

## 📌 本版范围

v1.0 从提交 `4761e79c27137377526033489315d588156db597`（“删除片段的快捷键被焦点残留吞掉导致删除快捷键无效bug修复”，2026-11-28）开始，并包含该提交。生成提交列表或审计差异时使用：

```text
4761e79c27137377526033489315d588156db597^..HEAD
```

## 🤖 AI 音频编辑助手

编辑器顶部工具栏新增「AI 助手」入口，从右侧打开非模态抽屉；打开面板时仍可查看、选择片段和拖动播放头。

### 多厂商与密钥安全

- 支持 DeepSeek / Kimi（Moonshot）/ 硅基流动 / OpenRouter / OpenAI / Claude / Gemini / 智谱 GLM / 通义千问 / Groq / xAI / MiniMax / Ollama / LM Studio 及自定义中转等连接。
- API Key 只保存在本机；Windows 下使用当前用户作用域的 DPAPI 加密。前端只显示 `has_key` 与掩码，AI 模型本身也看不到密钥。
- 保存连接后自动拉取厂商可用模型列表，无需手填模型名；可查看厂商余额或本地 token 用量，打开面板、切换模型/连接、每轮完成后以及面板打开期间每 60 秒自动刷新。
- 模型选择旁提供 `Auto / Low / High / Max` 推理等级，按连接保存，并按不同厂商映射为 `reasoning_effort`、extended thinking budget 或 Gemini thinkingBudget；`Auto` 使用厂商默认行为。

### 工具调用而不是“写代码”

AI 只能调用固定工具集，所有修改最终落到 `AudioEditorService` 与领域命令层，和用户手动操作共用同一套工程结构、校验与保存逻辑。工具覆盖：

- 读取工程、片段、音轨、角色与效果链；
- 修改片段时间、音量、淡化、变调、静音、锁定，新增/删除/移动片段；
- 修改音轨名称、音量、静音、锁定与效果链；
- 新增/修改角色、分配角色、设置角色音高；
- 添加内置效果与 VST3 插件节点，调整归一化参数；
- 分析响度、真峰值、LRA、RMS、波峰因数、DC 偏置、噪声底、削波、静音区间与人声 F0（最低/中位/P95/最高、音名、音域、高频比例/频谱质心）；
- 切分、合并、分离人声、AI 增强、局部重推理、渲染与导出。

### 任务流水、选择卡片与冲突保护

- **任务流水**：每轮对话在消息流中显示「理解需求 → 规划编辑 → 思考 → 工具执行 → 保存修改 → 整理回复」；思考与失败步骤自动展开，工具步骤可查看参数与结果 JSON。
- **选择卡片**：需要用户决策时，模型调用 `ask_user` 返回 2–4 个选项，本轮暂停并展示卡片；历史记录保留问题与已选项。
- **逐字呈现**：回复按块渲染，尊重系统「减少动态效果」设置；后端把进度写入内存，前端轮询后在会话历史中保留任务快照。
- **人工/AI 并发保护**：发送前刷新手动保存队列；后端保存时用 `updated_at` 基准做原子校验；AI 返回时若用户期间改过工程，会弹出「应用 AI 结果 / 保留我的修改」，绝不静默覆盖。
- **可撤销**：同一轮 AI 修改作为一个保存/撤销步骤（长任务按阶段回显）；前端在应用结果前也会压入历史，本地撤销与后端撤销都能恢复。
- **非破坏性**：只修改当前编辑工程 JSON；VST3 只作为效果节点保存，不烘焙、不覆盖原始音频；删除片段/音轨只删除工程引用。
- **意图识别优化**：补充“试听”“保持现状”“暂停”“不用修改”等仅分析/不修改语义，降低只需解释或试听时继续修改工程的概率。

## 🎛️ VST3 参数与默认兜底

- 原生 JUCE Host 的 `inspect` 现在为每个参数返回 9 个归一化采样点（0、1/8 … 1）及对应显示文本。
- 新增 `map_vst3_parameters`：把 `250 Hz`、`-1.5 dB`、`Q=1.0`、`Bell` 等显示值映射为插件归一化参数，AI 不再手算映射。
- 映射失败或插件没有可读采样时，先用默认参数添加插件节点，用户可再打开原生插件 GUI 细调。
- AI 检查过插件、但最终未实际添加 VST3 时，后端会把已检查的插件按默认参数挂载到当前片段/音轨，保证效果器面板能看到节点。
- 插件加载失败会保留具体错误，不会静默替换成内置效果。
- 枚举参数支持常见别名（如 High Pass ↔ Low Cut）；强制刷新时会重新采样旧 inspect 缓存，映射失败时列出插件实际支持的枚举值。
- VST3 效果面板新增参数滑块、显示值与可展开的原始 JSON 编辑器；`inspect` 移除完整 `state`、`parameter_values` 等大字段，参数读取去重并串行执行，降低界面与 Host 压力。
- 开发者从源码构建时，修改参数采样后需重新构建 `native/juce-vst3-host` 并替换 `engines/juce-vst3-host/xb-juce-vst3-host.exe`。

## 🧠 PyMSS 低内存人声分离

- 分离失败时识别 PyMSS 的内存不足错误，按 `485100 → 264600 → 176400` 逐级降低分块并自动重试；日志会打印 `XB: PyMSS 内存不足，降低分块后重试`。
- 支持在启动前固定低内存参数：

```bat
set XB_PYMSS_CHUNK_SIZE=485100
set XB_PYMSS_BATCH_SIZE=1
```

- 低内存机器可改用更轻的 PyMSS 模型，或临时切换到 UVR；Windows 虚拟内存过小也会触发 CPU 分配失败，建议按文档设置 8–16 GB 页面文件。
- 详细处理方式见 README 的「PyMSS 分离失败：not enough memory」章节。

## ⚡ 音频编辑器时间轴性能

- **波形改为每片段一个 SVG**：整段峰值合并为 1 条 `<path>`（接近静音的柱子单独一条），节点数从数百~数千降到 1 个 SVG，且与片段宽度/缩放无关。
- **播放线脱离 Vue 响应式渲染**：播放头改为 `transform: translate3d` + 直接写 `textContent`，播放时不再每帧重渲染整个时间轴。
- **指针事件按帧合并**：拖片段、拖播放头使用 `requestAnimationFrame` 合并，高回报率鼠标/高刷屏不再一帧渲染多次。
- **撤销栈瘦身**：历史点不再深拷贝 `waveform_cache`，还原时接回当前缓存，避免撤销后保存把服务端波形缓存清空。
- 渲染期缓存（`WeakMap` 波形键、按柱数缓存 fallback 波形、O(1) 波形缓存索引）与可见优先加载继续保留。
- 基准脚本 `web/src/views/editor/__tests__/editor.perf.test.ts` 记录：播放线单次更新 83.55 ms → 1.70 ms；挂载 20 个片段 1114 ms → 535 ms；拖拽 120 个指针事件 1871 ms → 53 ms（jsdom，相对比例可参考）。

## 🪟 启动动画、主题与 API 托盘模式

- 启动动画和主界面共用**同一个窗口**：窗口先加载 `splash.html`，后端服务在后台构建，完成后在同一窗口注入 JS API 并导航到主界面，不再弹出单独的启动小窗。
- 启动页读取持久化主题（`xb-theme` / `xb-custom-theme`）和界面语言（`xb-locale`）：支持品牌、赛博、二次元与自定义主题的配色/背景，中文、English、日本語三语文案；亮色主题使用浅色背景与深色文字。
- 原生标题栏与窗口底色在页面加载前就使用上次主题，避免亮色用户先看到深色闪屏；启动动画至少完整播放后再切换，并有淡出过渡。
- **API 服务运行期间进入托盘模式**：关闭窗口/Alt+F4 只隐藏到系统托盘，进程与 API 继续工作；只有从托盘菜单选择「退出 XB-SVCB」才真正结束软件并停止服务。
- 托盘菜单、Tooltip、隐藏提示气泡随界面语言切换；API 停止后自动把隐藏的窗口恢复出来；API 页面在服务运行时显示托盘模式提示。
- 如果系统托盘图标创建失败（例如资源管理器异常），自动退回普通关闭，避免窗口藏起来后无法退出。

## 🧩 插件系统与 SDK

- **每插件独立环境**：通过 Python 3.12 引导，为每个 Python/混合插件创建独立 venv，安装 requirements 并执行 `pip check`，不与其他插件或 AI 环境共享 `site-packages`。
- **两种依赖交付方式**：默认 `isolated` 随包携带 requirements，安装时可能需要联网；`bundled` 使用 vendor，适合离线部署与旧包兼容，两种模式在新宿主中都有独立 venv。SDK 由宿主提供，不应写入 requirements。
- **可回滚安装与升级**：插件文件与环境按事务更新，失败时恢复旧插件；依赖声明变化时提示重新安装。
- **完整生命周期**：启用时执行 `on_enable`，失败保持禁用；禁用时执行 `on_disable`；卸载删除插件环境、代码和数据。
- **主题联动**：向自定义 iframe 页面提供宿主主题 ID 和白名单 CSS 变量，主题变化时实时推送；提供 `host.onThemeChange()` 与 Vue `theme` / `themeVariables` 绑定。
- **Python SDK 路径信息**：`PluginContext.environment_dir`、`python_executable` 提供当前插件环境及解释器路径，插件子进程应使用后者。
- **校验与打包完善**：校验 environment 声明、requirements 大小及宿主 SDK 重复声明；`isolated` 包排除 vendor；Windows 打包保留隐藏文件，并安全处理包含空格或引号的路径。

## 📦 安装器与运行环境

- **RVC 依赖自检**：安装 RVC 后实际探测 `numpy`、`faiss`、`fairseq`、`pyworld`、`torchcrepe`、`parselmouth`、`librosa`、`soundfile`、`av`、`scipy`，缺失时立即报出包名，不再把半成品环境当成可用。
- **离线 wheel 补齐**：RVC 离线组新增 `omegaconf`、`hydra-core`、`antlr4-python3-runtime`、`sacrebleu`、`bitarray`、`regex`、`cython`、`PyYAML`，避免升级后离线安装报 `No solution found`。
- **CPU 安装包缺包修复**：离线 whl 与依赖组合不匹配时，联网机器可设置 `XB_WHEELHOUSE_STRICT=0` 回退在线 PyPI，并在安装日志中给出明确提示。
- **提前检查推理环境**：开始人声分离等重活前检查 RVC 等引擎的 `readiness_issue`，缺依赖时立刻提示修复命令，避免白跑几分钟后才在推理子进程失败；系统状态页同步显示 RVC 依赖问题。
- **打包防漏**：构建脚本在 PyInstaller 前后强制校验 `web/dist/splash.html`、`log.png`、`favicon.ico`，并在 `-SkipWebBuild` / `-SkipAppBuild` 时比较前端资源与 EXE 时间戳，防止打出没有启动动画/托盘图标的旧包。
- **插件载荷与引导环境检查**：校验 `plugin_worker.py`、SDK `__init__.py` / `api.py` 的源文件与 SHA-256；复用旧应用时检查 SDK 时效；检查 `venv` / `ensurepip` 与内置 pip wheel，SDK 不携带开发机 `__pycache__`。
- **安装包编译抗占用**：ISCC 出现 `EndUpdateResource failed (110)` 时等待文件解锁并默认重试 3 次，提供 Defender 排除项与恢复构建命令提示；离线和在线安装器共用该逻辑。

## 🔧 重要修复

- 修复删除片段的快捷键被焦点残留吞掉的问题：统一键盘事件判定，编辑区内的 Delete/Backspace 不再因为焦点停在按钮/输入框残影而失效。
- 修复精简构造/测试环境缺少 `_save_lock` 时编辑器保存抛错：保存锁按需惰性创建。
- 修复部分构造的 `Api` 实例没有语言监听器时 `set_ui_locale()` 抛 `AttributeError`。
- 修复 AI 检查过 VST3 但未实际添加时效果器面板看不到插件节点的问题（改为默认参数兜底挂载）。
- AI 编辑面板不再向时间轴传递响应式播放头，关闭时只渲染注释节点，打开时才加载模型/额度，避免影响编辑器性能。
- VST3 Host 在启动和退出时清理旧插件窗口会话，同步旧窗口状态并防止重复打开，修复插件窗口被旧会话卡住的问题。
- VST3 状态同步只合并匹配效果的参数，不再替换整个工程，保留其他效果与手动修改，并复用保存锁。

## 🧱 架构与文档

- 新增 `domain/ai_editor_commands.py`、`domain/ai_providers.py`、`domain/audio_effect_catalog.py`：工具命令校验、厂商协议与效果目录下沉领域层。
- 新增 `infrastructure/ai_gateway.py`、`secret_codec.py`，通过端口注入用例层；AI 服务只负责编排。
- 新增 [AI 音频编辑助手文档](../ai-editor.md) 与 [编辑器性能说明](../editor-performance.md)。
- 更新系统架构图、启动/推理时序图、架构文档与开发文档；v1.0 提交范围记录在 [开发文档](../development.md)。
- 新增 `app/infrastructure/plugin_environment.py`，通过端口接入应用层；[插件开发文档](../plugins/README.md)（[English](../en/plugins/README.md) / [日本語](../ja/plugins/README.md)）补充独立环境、主题订阅、依赖发布与打包边界。

## 📌 升级注意

- 本版版本号统一为 `1.0`；数据目录、已有模型、作品和编辑器工程保持兼容。
- 使用 AI 编辑助手需要自行填写厂商 API Key；密钥只保存在本机并由 Windows DPAPI 加密，不会上传到项目服务器。
- 低内存机器首次自动降分块重试会比默认设置更慢，但比直接失败更稳；仍失败时请设置虚拟内存或改用 UVR / 更轻模型。
- API 服务运行时关闭窗口不会退出软件，请从系统托盘菜单选择「退出 XB-SVCB」；只停止服务则点击页面上的「停止服务」。
- 从源码构建 VST3 参数映射功能时，需要重新构建 `native/juce-vst3-host`；安装包用户无需额外操作。
- 如果安装器提示 RVC 依赖不完整，请运行 `setup_env.bat --only rvc`；安装日志缺包时按提示设置 `XB_WHEELHOUSE_STRICT=0` 回退在线源。
- Python/混合插件安装依赖时可能需要联网；已有插件提示环境缺失或依赖变化时，重新安装同 ID 插件即可重建环境。宿主引导环境可运行 `setup_env.bat --only plugins` 修复。
- 卸载会删除插件代码、配置数据与独立环境，重要数据请先备份。独立 venv 只隔离依赖，不是安全沙箱；Python 插件仍以当前用户权限运行，请只安装可信来源的插件。
