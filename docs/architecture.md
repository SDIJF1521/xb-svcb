[简体中文](architecture.md) | [English](en/architecture.md) | [日本語](ja/architecture.md)

# 系统架构

XB-SVCB 是一个本地优先的桌面应用。前端负责交互和状态展示，Python 负责业务编排，重型模型和音频工具通过隔离 Worker、子进程或原生进程执行。

## 总体结构

    入口
      桌面用户 ──▶ pywebview + Vue 3 ──▶ Bridge API
      外部客户端 ──▶ FastAPI（可选，复用同一个 Api）
            │
            ▼
    用例层 app/application（只依赖 application/ports.py 声明的端口）
      作品 / 转换 / 模型 · 编辑器 / 渲染 · AI 编辑助手 · 实时翻唱 · 商城 / 插件 / 媒体
            │                    │                      │
            ▼                    ▼                      ▼
    运行时（独立解释器、子进程或原生进程）
      串行推理队列 → EngineRegistry → 模型 Worker ×4（So-VITS-SVC / RVC / SeedVC / DDSP）
      分离 Worker（UVR / PyMSS，可常驻）· 增强与音高 Worker · FFmpeg（混音 / 转码 / 波形）
      插件运行时（受限 iframe + Python Worker）· JUCE VST3 Host（原生进程）
            │
            ▼
    数据与资产
      .xb_svcb 用户数据 · assets/models 离线模型 · engines/ 引擎源码 · runtimes/ 运行时 · runtime.json

也可以打开[带连接解释的系统架构图](archify/xb-svcb-system.architecture.html)查看完整布局和说明卡片，或查看[启动与推理时序图](archify/xb-svcb-startup-inference.sequence.html)。

## 连接说明

| 连接 | 作用 |
| --- | --- |
| 桌面用户 -> pywebview + Vue | 用户选择音频、模型、设备和推理参数，并查看任务状态。 |
| 外部客户端 -> FastAPI | 通过 HTTP 上传音频、创建任务、查询进度和下载成品。服务默认关闭。 |
| Vue -> Bridge API | 前端通过 window.pywebview.api 调用 Python 方法。 |
| FastAPI -> Bridge API | HTTP 层复用桌面桥接使用的同一个 Api，避免重复实现业务规则。 |
| Bridge API -> 用例服务 | 将界面或 HTTP 请求分发给作品、转换、模型、编辑器、AI 编辑、实时、商城与插件等用例服务。 |
| 用例服务 -> 串行推理队列 | 普通任务与编辑器局部重推理共用同一条队列，控制 GPU 显存峰值和任务状态。 |
| 串行推理队列 -> EngineRegistry | 根据模型的 framework 选择 So-VITS-SVC、RVC、SeedVC 或 DDSP-SVC 适配器。 |
| EngineRegistry -> 模型 Worker | 启动或复用隔离 Worker；真正的 checkpoint 加载发生在 Worker 内。 |
| 用例服务 -> 分离 Worker | 执行人声与伴奏分离、去混响等前置处理；实时模式保持常驻。 |
| 用例服务 -> 增强与音高 Worker | 按任务配置执行人声增强、F0、高音与 MIDI 音高处理。 |
| 用例服务 -> FFmpeg | 标准化、LUFS 平衡、混音、转码、波形生成与成品导出。 |
| 用例服务 -> 插件运行时 / VST3 Host | 插件页面运行在受限 iframe、Python 动作在独立 Worker；VST3 效果器经原生宿主进程加载。 |
| AI 编辑助手 -> AI Gateway | 经 AiGateway 调用 OpenAI 兼容 / Anthropic / Gemini，只产出领域命令，不直接改文件。 |
| 模型 Worker -> 离线模型资产 | 读取主模型、底模、F0、声码器和框架配置，并按 runtime.json 选择实际解释器。 |
| 用例服务 -> 本地用户数据 | 保存模型记录、作品、编辑工程、插件数据、设置、日志和缓存。 |

## 分层契约

`app/api`（表现层）→ `app/application`（用例层）→ `app/domain`（领域层），
`app/infrastructure`（适配层）实现用例层声明的端口，唯一装配点是 `app/composition.py`。
依赖方向、端口约定、新增功能的放置规则和迁移台账见
[分层架构约束（DDD）](ddd-architecture.md)；这套规则由
`app/tests/test_architecture.py` 自动校验。

## 主要模块

### app/main.py

桌面入口。负责单实例控制、解析开发/生产模式、创建 pywebview 窗口、绑定 Api，并在退出时停止后台服务和清理临时文件。

### app/api/

表现层：

- bridge.py 定义暴露给 Vue 的 Api；组合根在 `app/composition.py` 的 build_api()，负责装配基础设施与应用服务。
- http_server.py 创建可手动启停的 FastAPI/Uvicorn 服务。

### app/composition.py

组合根：创建基础设施适配器与仓储，注入用例服务，装成表现层 `Api`；`main.py` 只调用它的 `build_api()`。

### app/application/

用例和业务编排层，包含模型管理、工作流商城（`workflow_hub_service` 负责分页搜索、预览、上传、下载与 PyMSS 依赖同步）、作品管理、音乐资源、音频编辑（`audio_editor_service` 负责工程/片段/插件会话，`editor_render_service` 负责渲染与波形）、AI 编辑助手（`ai_editor_service` 负责连接/额度/会话与工具循环）、媒体试听导出、拖拽音频导入、主题媒体、数据目录维护、实时翻唱、插件（`plugin_service` 与 `plugin_market`）和转换任务等服务。

普通推理任务在 conversion_service.py 中进入串行队列；成品混音按测量到的 LUFS 平衡人声与伴奏。
本层只依赖 `application/ports.py` 声明的端口，不 import 基础设施。

### app/domain/

保存编辑工程、任务、模型等领域对象和枚举，工作流商城清单规则（`workflow_manifest.py`：清单校验、节点图收敛、PyMSS 依赖与来源信息），AI 厂商目录与可调用的工程命令（`ai_providers.py`、`ai_editor_commands.py`），尽量不依赖 pywebview、FastAPI 或具体 AI 框架。

### app/infrastructure/

负责文件存储、路径、FFmpeg、系统音频、UVR、F0、模型引擎适配和 Worker 进程。svc_engine.py、rvc_engine.py、seedvc_engine.py、ddsp_engine.py 是框架适配入口；RVC 适配器加载 `engines/rvc` 内置的官方推理栈，不再依赖第三方 `rvc-python`。工作流商城的 ModelScope 搜索、清单读取与子进程上传位于 `workflow_hub_client.py`，实现 `WorkflowHubGateway` 端口；AI 厂商线协议与余额解析在 `ai_gateway.py`，API Key 保护在 `secret_codec.py`，VST3 宿主在 `juce_vst3_host.py`。

### web/

Vue 3 + Vite 前端。views/ 组织页面（含 `views/workflows/market.vue` 工作流商城），stores/ 管理跨页面状态，components/workflow 提供只读工作流预览，src/api/ 对接 pywebview Bridge 和 HTTP 类型。

## 运行边界

- 主程序环境只承载桌面壳、API 和业务服务。
- NVIDIA CUDA126/CUDA128 默认使用两层共享环境：UVR、SeedVC、DDSP 位于 `runtimes/core-*`，So-VITS-SVC、RVC、Vocal 位于 `runtimes/svc-*`。ROCm 10 的 SVC/RVC/Vocal 共用 `runtimes/svc-rocm10`，其余 ROCm 组件及 CPU/DirectML 使用隔离环境；旧安装仍可回退 `.venv-*`。安装器只有在依赖、Torch/设备和关键模块校验通过后才把解释器写入 `runtime.json`。详见[共享运行时与兼容布局](runtime-consolidation.md)。
- Worker 隔离进程；只有使用独立 Python 环境时才隔离依赖。共享解释器不会因为 Worker 分进程就消除包版本冲突，也不是操作系统权限沙箱。
- FastAPI 与桌面 UI 共享任务队列，因此两种入口创建的任务在同一个应用中可见。
- 普通任务通常按队列串行运行；实时模式使用常驻 UVR 与模型 Worker，减少重复加载。
