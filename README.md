<div align="center">

**简体中文** | [English](README.en.md) | [日本語](README.ja.md)

<img src="assets/icon/xb-svcb.png" width="180" alt="XB-SVCB Logo" />

# 🎤 XB-SVCB · AI 翻唱工具

#### 开箱即用的桌面级 AI 翻唱工作站

**🎵 导入歌曲 ｜ 🎚️ 人声分离 ｜ 🌫️ 去混响 ｜ 🗣️ AI 歌声转换 ｜ 🎧 AI 歌声增强 ｜ 🎼 合并伴奏 ｜ 🎤 成品翻唱**

一条龙完成整首歌的 AI 翻唱 · 支持 **So-VITS-SVC / RVC 多框架推理** · **多人混合翻唱** · **实时系统音频变声** · **AI 歌声增强工程** · **在线曲库** · **模型站** · **工作流商城** · **音频编辑器**

<br/>

[![License](https://img.shields.io/badge/license-GPL--3.0--only-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/SDIJF1521/xb-svcb?include_prereleases&label=release&color=ff6b9d)](https://github.com/SDIJF1521/xb-svcb/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/SDIJF1521/xb-svcb/total?color=brightgreen&label=downloads)](https://github.com/SDIJF1521/xb-svcb/releases)
[![Stars](https://img.shields.io/github/stars/SDIJF1521/xb-svcb?style=flat&color=yellow)](https://github.com/SDIJF1521/xb-svcb/stargazers)

[![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)](#)
[![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)](#)
[![Vue](https://img.shields.io/badge/Vue%203-Element%20Plus-42b883?logo=vuedotjs&logoColor=white)](#)
[![Engines](https://img.shields.io/badge/engines-So--VITS--SVC%20·%20RVC%20·%20SeedVC%20·%20DDSP--SVC-8a2be2)](#architecture)
[![main](https://github.com/SDIJF1521/xb-svcb/actions/workflows/main.yml/badge.svg?branch=dev)](https://github.com/SDIJF1521/xb-svcb/actions/workflows/main.yml)

<br/>

### ⬇️ [**下载魔搭社区在线安装器 · 自动选择 CPU / AMD / NVIDIA 版本**](https://github.com/SDIJF1521/xb-svcb/releases/latest)

<sub>Windows 一键安装 · 内置前端与底模 · 无需手动配置 Python / Node</sub>

<sub>GitHub Releases 提供 `XB-SVCB-Online-Setup-ModelScope.exe`；备用版 `XB-SVCB-Online-Setup.exe` 不在 GitHub 公开发布，如有需要请联系开发者获取。</sub>

<sub>用户交流 / 反馈 QQ 群：**1038366109**</sub>

<sub>项目官网：**[https://xb-svcb.cn](https://xb-svcb.cn)**</sub>
<sub>项目文档：**[https://sdijf1521.github.io/xb-svcb/](https://sdijf1521.github.io/xb-svcb/)**</sub>
</div>

---

## 软件界面

<div align="center">
  <img src="docs/images/xb-svcb-app.png" width="100%" alt="XB-SVCB AI 翻唱工作台真实运行界面" />
  <br/>
  <sub>XB-SVCB 0.1.2 · AI 翻唱工作台实际运行界面</sub>
</div>

## 项目简介

XB-SVCB 是一个 Windows 本地优先的 AI 翻唱与音频创作工具。它以 Vue 3 作为界面，以 Python 作为业务核心，并将不同 AI 框架放在独立环境和 Worker 进程中运行。

项目目前支持 So-VITS-SVC、RVC、SeedVC 和 DDSP-SVC 四种歌声转换框架，同时提供 UVR / PyMSS 人声分离、AI 歌声增强、高音保护、在线曲库、模型站、工作流商城、实时系统音频变声和 Audio Editor Lite 音频编辑器。

## 移动端伴生应用

配套的独立 Android 手机端 **[XB-SVCB Mobile](https://github.com/SDIJF1521/XB-SVCB-Mobile)**（独立 Git 仓库，GPL-3.0-only）。

手机端用于查看作品与任务、创建和删除翻唱任务、管理声音模型与素材、下载成品；不包含音频编辑器、完整时间轴、自定义工作流与实时变声。它通过本项目的 FastAPI 服务连接，推理仍然在桌面端完成。

- 项目说明：[XB-SVCB-Mobile](https://github.com/SDIJF1521/XB-SVCB-Mobile)
- 接口契约：[docs/API.md](https://github.com/SDIJF1521/XB-SVCB-Mobile/blob/main/docs/API.md)
- 构建产物：在移动端项目执行 `pwsh -File build-apk.ps1`，生成 `dist/XB-SVCB-Mobile-0.1.2.apk`

## 主要功能

- 一键完成「人声分离 → 去混响 → F0 分析 → 歌声转换 → 增强 → 混音」。
- 统一管理 So-VITS-SVC、RVC、SeedVC、DDSP-SVC 模型，并按模型框架选择推理参数。
- 按模型音域自动进行高音保护，对掉音或错误音高区域局部降调重试并恢复原调；升回原调后再由 Snake-HiFiGAN / NSF-HiFiGAN 高音声码器重建已确认高音区的超高频带，弥补 PSOLA 在高音上的气声与谐波缺失。
- 通过歌词或静音检测切分歌曲，在可视化时间轴中分配模型，支持多人混唱和一句多模型合唱。
- 使用 Audio Editor Lite 进行多轨编辑、剪切、淡化、声道分配、效果处理和 WAV / MP3 / FLAC 导出；内置 MIDI 子编辑器（钢琴卷帘）可对片段做音符级音高编辑，播放与试听始终使用片段音频而非 MIDI 音源；删掉的音符会让对应演唱区间在试听和应用后静音，音高曲线按笔分段、可只改一小段或从端点续画。
- 音频编辑器内置 AI 编辑助手：支持 DeepSeek / Kimi / 硅基流动 / OpenRouter / OpenAI / Claude / Gemini 等多家模型，用户自填 API Key（Windows DPAPI 加密保存），保存连接后自动获取厂商可用模型列表（无需手填模型名），可查看余额或本地 token 用量；AI 通过工具调用直接编辑片段、音轨、角色、效果链与 VST3，VST3 保留为可继续调整的插件节点，一轮 AI 修改可撤销并可在其后继续手动编辑。
- 编辑器成品可一键保存到「我的作品」，与 AI 翻唱作品共用播放器、下载和二次编辑。
- 支持 TXT / LRC 歌词导入、角色管理和独唱、对唱、和声等时间轴模板。
- 通过 WASAPI 回环或 VB-CABLE 对播放器音频进行实时人声转换，伴奏保持原样。
- 通过 ModelScope 搜索、上传和下载模型，支持后台传输、断点续传和模型清单校验。
- 通过工作流商城上传、搜索、分页预览和下载 AI 翻唱工作流；下载时自动同步清单中的 PyMSS 模型，并可在 AI 翻唱工作台直接载入。
- 支持网易云、QQ 音乐、酷我音乐的搜索、试听、下载和歌词获取。
- 翻唱作品支持队列试听：单击默认只试听单曲，显式「队列播放 / 连续试听」才建立队列；支持顺序 / 列表循环 / 单曲循环 / 随机播放、无损直通与均衡器，作品试听页可查看歌词和 MV。
- 支持 GPU / CPU 切换：NVIDIA 使用 CUDA，Windows AMD 优先使用 ROCm 10，也可选择独立 DirectML 包；无兼容 GPU 时使用 CPU。
- 提供可选 FastAPI 服务，供外部程序创建任务、查询进度、管理模型和下载成品。
- 支持插件中心、自定义插件页面、Python 插件 Worker 和 C++ JUCE VST3 Host。

## 快速开始

### 系统要求

- Windows 10 1809 及以上或 Windows 11，64 位。
- **Microsoft Visual C++ 2015-2022 x64 运行库，必须是最新版本**：<https://aka.ms/vs/17/release/vc_redist.x64.exe>。以前装过也要再运行一次并选择「修复」。版本过旧、或被其它软件自带的旧 `msvcp140.dll` 覆盖时，`onnxruntime` 会在导入阶段直接崩溃（`0xC0000005`），安装会停在第 4/12 步或最后的共享运行时校验，详见[常见问题](#安装最后一步失败uvr-探针崩溃)。
- NVIDIA 40 系及以下用 CUDA126，RTX 50 系用 CUDA128，AMD 优先 ROCm 10、可选 DirectML，没有兼容显卡时用 CPU。
- 64 位 CPython 3.12.x 与 MinGit：安装包已内置，无需另装；源码运行需自行准备 Python 3.12.x，另需 Node.js 20.19+ 或 22.12+。

### 使用安装包

普通用户建议直接使用 GitHub Releases 中的魔搭社区版 `XB-SVCB-Online-Setup-ModelScope.exe`。该安装器从 ModelScope 的 `v0.1.2` 版本下载经过校验的离线安装包。备用版 `XB-SVCB-Online-Setup.exe` 不在 GitHub 公开发布，如有需要请联系开发者单独获取。

1. 运行在线安装器，使用自动检测或手动选择 CPU、ROCm 10、DirectML、CUDA126、CUDA128。
2. 等待对应的完整安装包下载并通过 SHA-256 校验，然后选择应用安装目录和用户数据目录。
3. 安装包会自动释放内置的 Python 3.12 与 MinGit，勾选「安装后立即搭建运行环境」即可，无需在本机选择 Python / Git。
4. 通过桌面或开始菜单中的 XB-SVCB 启动应用。

需要离线安装时，按硬件下载专用包的 EXE 和全部同名前缀 BIN 文件，并放在同一目录。安装包内已包含前端、内置 Python 3.12、内置 MinGit、FFmpeg、模型框架源码、关键底模和对应硬件栈的离线 Python 依赖。NVIDIA 40 系及以下选择 CUDA126，RTX 50 系选择 CUDA128；两种 CUDA 包默认创建两层共享运行时。Windows AMD 首选 ROCm 10，也可按需选择 DirectML；无兼容 GPU 时选择 CPU。DirectML 包中的 PyMSS 和 DDSP 自动模式使用 CPU 推理；PyMSS 不会使用 DirectML 加速。

### 从源码安装

源码运行需要 Windows、64 位 CPython 3.12.x、Node.js 20.19+ 或 22.12+。在项目根目录明确选择硬件栈：

Python 3.12 依赖迁移、ROCm 10 官方源和模型兼容范围见 [迁移说明](docs/python312-rocm10.md)。AMD 默认使用官方 `whl-next` 源及 `device-all` 套件，已验证 Windows cp312 wheel 与 PyMSS 的依赖解析；安装成功仍须通过 HIP/GPU 运算校验。

```bat
setup_env.bat --cu128
setup_env.bat --cu126
setup_env.bat --rocm10
setup_env.bat --directml
setup_env.bat --cpu
```

CUDA126/CUDA128 调用 <code>install/install_shared.py</code>，分别创建 <code>runtimes/core-</code> 与 <code>runtimes/svc-</code> 两层共享环境；CPU、ROCm 10 和 DirectML 走 <code>install/install.py</code>。ROCm 10 的 SVC/RVC/Vocal 共用 <code>runtimes/svc-rocm10</code>，其余组件仍隔离；CPU/DirectML 使用隔离布局。

常用的单组件安装命令：

```bat
setup_env.bat --only uvr seedvc ddsp
setup_env.bat --only svc rvc vocal
setup_env.bat --only models
```

CUDA core 的 UVR、SeedVC、DDSP 是原子组，修复时应一起选择。共享布局、固定配方、旧安装回退和清理边界见 [共享运行时与兼容布局](docs/runtime-consolidation.md)。

安装器部署大体积只读底模时优先尝试硬链接，跨卷时回退为复制；已有同尺寸权重只有 SHA-256 一致才会去重。硬链接共享内容，训练或修改权重前须另存副本。此机制不负责删除旧环境。

### 启动应用

生产模式会加载已构建的 <code>web/dist</code>：

```bat
run.bat
```

也可以直接运行：

```bat
app\.venv\Scripts\python.exe app\main.py
```

开发模式需要两个终端。第一个终端启动前端：

```bat
cd web
npm install
npm run dev
```

第二个终端启动 Python 后端：

```bat
app\.venv\Scripts\python.exe app\main.py --dev
```

开发模式默认连接 <code>http://localhost:5173</code>，也可以通过 <code>XB_DEV_URL</code> 指定前端地址。完整环境说明见[源码安装与启动](docs/getting-started.md)。

## 基本使用流程

1. 在「模型管理」中导入或下载声音模型。
2. 在创建页选择歌曲、人声分离方式、目标模型和设备。
3. 单模型翻唱直接提交任务；多人翻唱先导入歌词或使用静音检测生成时间轴。
4. 在时间轴上调整片段边界，为片段分配一个或多个模型。
5. 等待推理、增强和混音完成，在作品库试听或导出成品。
6. 需要进一步处理时，将作品送入 Audio Editor Lite，进行局部重推理、效果处理或多轨编辑。

系统音频实时模式只支持一个 RVC 或 SeedVC 模型，并提供两种直播配置：

- **混合音频（保留伴奏）**：采集播放器输出的混合音频，用 UVR 或 PyMSS 常驻分离人声，再将转换后的人声与原伴奏重新混音；默认 1.5 秒块，延迟约 2.5–4 秒。
- **纯人声（直播低延迟）**：跳过人声分离，直接对麦克风或虚拟音频线中的人声做 RVC；默认 0.5 秒块与单块缓冲，延迟约 0.6–1.2 秒，降到 0.25 秒块可进一步接近 0.5 秒。

处理速度不足时，实时管线会丢弃过期音频而不是让延迟无限累积；界面显示端到端延迟、处理负载和已丢弃时长。

输出设备支持直接选择 VB-CABLE 的 **CABLE Output**：应用会自动写入同一条虚拟线的 **CABLE Input**，OBS、游戏或语音软件仍选择 **CABLE Output** 作为麦克风接收变声结果。

## 系统架构

XB-SVCB 的核心原则是：桌面 UI 和 FastAPI 共用同一套 Python 业务核心，重型模型与音频工具通过隔离 Worker 执行。

```mermaid
flowchart LR
    USER[桌面用户] --> UI[Vue 3 + pywebview]
    CLIENT[外部客户端] --> HTTP[FastAPI]
    UI --> BRIDGE[Bridge API]
    HTTP --> FACADE[Api Facade]
    BRIDGE --> FACADE
    FACADE --> APP[Application Services]
    APP --> QUEUE[推理队列]
    QUEUE --> ROUTER[EngineRegistry]
    ROUTER --> SVC[So-VITS-SVC Worker]
    ROUTER --> RVC[RVC Worker]
    ROUTER --> SEED[SeedVC Worker]
    ROUTER --> DDSP[DDSP-SVC Worker]
    APP --> UVR[UVR Worker]
    APP --> VOCAL[Vocal Enhancement Worker]
    APP --> FFMPEG[FFmpeg]
    APP <--> DATA[.xb_svcb 用户数据]
    SVC -.-> ASSETS[随包模型资产]
    RVC -.-> ASSETS
    SEED -.-> ASSETS
    DDSP -.-> ASSETS
    UVR -.-> ASSETS
```

上图中各连接的含义：

| 连接                                         | 作用                                                          |
| -------------------------------------------- | ------------------------------------------------------------- |
| 桌面用户 → Vue + pywebview                  | 用户选择歌曲、模型、参数，并查看任务状态。                    |
| 外部客户端 → FastAPI                        | 通过 HTTP 上传文件、创建任务、查询进度和下载结果。            |
| Vue → Bridge API                            | 前端通过 pywebview 调用 Python 方法。                         |
| FastAPI → Api Facade                        | HTTP 层复用桌面入口使用的同一个业务契约。                     |
| Api Facade → Application Services           | 将请求分发到模型、作品、转换、编辑器和插件等业务服务。        |
| Application Services → 推理队列             | 统一管理普通任务，控制任务状态和 GPU 资源占用。               |
| 推理队列 → EngineRegistry                   | 根据模型的 framework 选择对应的引擎适配器。                   |
| EngineRegistry → 模型 Worker                | 启动独立 Python 环境中的实际推理进程。                        |
| Application Services → UVR / Vocal / FFmpeg | 执行分离、增强、转码、混音和导出等音频处理。                  |
| Worker → 随包模型资产                       | 优先读取本地 checkpoint、声码器和 F0 模型，缺失时才联网获取。 |
| Application Services ↔ .xb_svcb             | 保存模型记录、任务、作品、编辑工程、设置、日志和缓存。        |

主程序环境只负责桌面壳、API 和业务编排，不会把所有模型权重加载到同一个 Python 进程。模型 Worker 通过 <code>runtime.json</code> 路由到实际解释器：CUDA126/CUDA128 使用 <code>runtimes/core-</code> 与 <code>runtimes/svc-</code>；ROCm 10 的 SVC/RVC/Vocal 使用 <code>runtimes/svc-rocm10</code>，其余组件和 CPU/DirectML 采用隔离环境。详细的 Python 后端、启动链路和模型加载时机见：

- [系统架构说明](docs/architecture.md)
- [AI 音频编辑助手](docs/ai-editor.md)
- [启动与模型推理链路](docs/startup-chain.md)
- [系统架构图（含连接解释）](docs/archify/xb-svcb-system.architecture.html)
- [启动与推理时序图](docs/archify/xb-svcb-startup-inference.sequence.html)

## FastAPI 外部接入

FastAPI 默认关闭，不会在应用启动时自动监听端口。打开软件中的「资料库 → API 接入」，配置监听地址、端口和 API Key 后手动启动服务。

服务支持：

- 模型列表、导入和管理；
- 单模型、多模型和批量推理；
- 大音频流式上传；
- 任务进度、历史记录和预设；
- 作品查询与成品下载；
- Audio Editor Lite 的工程、音轨、片段、分离、局部重推理和渲染接口。

API 文档、鉴权方式和 Python / PowerShell 示例见 [FastAPI 接入文档](docs/api.md)。桌面 UI 和 HTTP 创建的任务共享同一个业务核心和任务队列。

## 插件系统

插件由 PluginService 负责安装、启停、配置和生命周期管理。插件前端运行在受限 iframe 中，通过 Client SDK 和宿主 Bridge 使用能力；Python 或混合插件的动作在独立 Worker 中执行。

插件可以包含：

- Vue / HTML / JavaScript 前端页面；
- Python Worker 和动作；
- TypeScript / Python SDK；
- 清单、权限、配置和资源文件。

开发入口：

- [插件开发总览](docs/plugins/README.md)
- [插件开发完整指南](docs/plugin-development.md)
- [插件清单规范](docs/plugins/manifest.md)

## 目录结构

```text
xb-svcb/
├─ app/                         Python 后端、业务服务、引擎适配和测试
│  ├─ api/                      pywebview Bridge 与 FastAPI
│  ├─ application/              用例和业务编排
│  ├─ domain/                   任务、模型、工程等领域对象
│  └─ infrastructure/           Worker、FFmpeg、仓储和引擎实现
├─ web/                         Vue 3 + Vite 前端
├─ engines/                     So-VITS-SVC、RVC（官方 infer 栈）、SeedVC、DDSP-SVC 等引擎源码
├─ assets/                      随包模型、工具和离线 wheelhouse
├─ install/                     环境搭建和模型部署脚本
├─ installer/                   PyInstaller / Inno Setup 安装器
├─ native/                      JUCE VST3 Host 工程
├─ plugin-sdk/                  插件 SDK
├─ docs/                        使用、架构、API、插件和发布文档
├─ run.bat / run.ps1            源码启动入口
└─ setup_env.bat                运行环境搭建入口
```

## 数据目录与配置

默认用户数据目录是 <code>.xb_svcb</code>，与程序文件分离，主要包含：

- <code>models</code>：用户导入和下载的声音模型；
- <code>works</code>：作品、伴奏、人声和导出文件；
- <code>editor_projects</code>：音频编辑工程；
- <code>uploads</code>、<code>cache</code>、<code>logs</code>、<code>settings</code>：API 上传、缓存、日志和设置；
- <code>plugins</code>、<code>plugin-data</code>、<code>theme/media</code>：插件数据和主题媒体。

数据目录可以在软件内迁移，也可以通过 <code>XB_DATA_DIR</code> 指定。安装包升级通常不会覆盖该目录。

常用环境变量：

| 变量                                                 | 用途                                   |
| ---------------------------------------------------- | -------------------------------------- |
| <code>XB_DATA_DIR</code>                             | 自定义用户数据目录。                   |
| <code>XB_DEV</code>                                  | 设置为 <code>1</code> 时启用开发模式。 |
| <code>XB_DEV_URL</code>                              | 指定开发模式使用的前端地址。           |
| <code>XB_HF_MIRROR</code> / <code>HF_ENDPOINT</code> | 指定 Hugging Face 镜像。               |
| <code>XB_PYPI_MIRROR</code>                          | 指定 Python 包镜像。                   |
| <code>XB_GH_MIRROR</code>                            | 指定 GitHub 资源镜像。                 |

## 测试与开发

后端测试（项目根目录）：

```bat
uv run --project app --with pytest --with scipy==1.13.1 pytest app/tests -q -rs
```

运行时、安装器、离线打包和真实推理的分组与前置条件见 [测试说明](docs/testing.md)。

前端检查和测试：

```bat
cd web
npm run type-check
npm run test:unit -- --run
npm run build
```

修改 Python 后端时，建议从 <code>app/api/bridge.py</code>、<code>app/application/</code> 开始，再阅读 <code>app/infrastructure/</code> 中的引擎和 Worker。发布校验与安装包构建命令见[开发与发布](docs/development.md)和[安装器说明](installer/README.md)。

## 常见问题

### 生产模式提示找不到前端

生产模式要求 <code>web/dist/index.html</code> 存在。进入 <code>web</code> 执行 <code>npm install</code> 和 <code>npm run build</code>，或者使用 <code>--dev</code> 连接 Vite。

### AI 环境搭建失败

确认 Python 已加入 PATH，并按组件重新执行 <code>install/install.py --only COMPONENT</code>。网络不稳定时可设置镜像：

```bat
set XB_HF_MIRROR=https://hf-mirror.com
set XB_PYPI_MIRROR=https://pypi.tuna.tsinghua.edu.cn/simple
set XB_GH_MIRROR=https://ghfast.top
```

v0.0.32 CUDA128 安装若在 <code>torch-2.7.1+cu128</code> 处提示 <code>Missing .dist-info directory</code>，或组件安装成功后最终校验提示缺少 <code>exceptiongroup</code>，请按[源码安装与启动中的 CUDA128 离线安装修复](docs/getting-started.md#v0032-cuda128-离线安装修复)核对 wheel 哈希、刷新 <code>uv</code> 缓存并补齐依赖。不要切换到旧隔离环境，也不需要重新安装 CUDA Toolkit。

### 安装最后一步失败：UVR 探针崩溃

日志里 `uvr_mdx`、`uvr_vr` 两个探针的退出码是 `3221225477`（即 `0xC0000005`），但前面的 `pip check` 显示 `All installed packages are compatible`。这不是依赖冲突，而是 `onnxruntime` 依赖的系统 C++ 运行库有问题——Windows 事件查看器（应用程序日志，事件 ID 1000）里会看到错误模块是 `MSVCP140.dll`。

1. 安装最新版 [Microsoft Visual C++ 2015-2022 x64 运行库](https://aka.ms/vs/17/release/vc_redist.x64.exe)；即使以前装过，也要再运行一次并选择「修复」。
2. 修复后仍崩溃，说明有软件把自带的旧 `msvcp140.dll` 覆盖进了 `C:\Windows\System32`：在「应用和功能」中卸载旧的 `Microsoft Visual C++ 2015 Redistributable (x64) - 14.0.x`，再修复 2015-2022 运行库。
3. 确认四个运行库文件版本一致且不低于 14.38：

```powershell
foreach ($n in 'msvcp140.dll','msvcp140_1.dll','vcruntime140.dll','vcruntime140_1.dll') {
  "{0} {1}" -f $n, [System.Diagnostics.FileVersionInfo]::GetVersionInfo("$env:SystemRoot\System32\$n").FileVersion
}
```

4. 复验并继续安装：

```bat
runtimes\core-cu126\Scripts\python.exe -c "import onnxruntime; print('ORT_OK')"
setup_env.bat --cu126 --only uvr seedvc ddsp
```

重装应用、更换安装目录或重装 Python 都不能绕过这个崩溃，因为问题出在系统运行库而不是安装目录。

### 推理提示缺少 pkg_resources

SVC 环境可能缺少兼容版本的 setuptools。RTX 50 系 cu128 安装可执行：

```bat
uv pip install --python <安装目录>\runtimes\svc-cu128\Scripts\python.exe "setuptools<81" wheel
```

### 推理提示缺少 faiss / numpy（RVC 环境未随程序更新）

日志里出现 `No module named 'faiss'`、`No module named 'numpy'`（torch 还可能打印 `Failed to initialize NumPy`），说明升级程序后 RVC 运行环境没有重新安装；此时人声分离通常已经白跑了几分钟。

1. 关闭应用，在**安装目录**（`XB-SVCB.exe` 所在目录）打开命令提示符；
2. 执行 `setup_env.bat --only rvc`，等待 `faiss-cpu`、`numpy`、`fairseq-fixed` 等依赖装完（CPU 安装对应 `.venv-rvc`，NVIDIA 共享安装对应 `runtimes\svc-cu126/128`）；
3. 验证依赖（CPU 安装）：

```bat
.venv-rvc\Scripts\python.exe -c "import numpy, faiss, fairseq; print('RVC_DEPS_OK')"
```

4. 重新启动应用并重跑任务。

如果安装脚本也失败，可以先给 RVC 环境补 pip，再单独安装缺的两个包：

```bat
.venv-rvc\Scripts\python.exe -m ensurepip --upgrade
.venv-rvc\Scripts\python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple "numpy>=1.26.4,<2" "faiss-cpu>=1.8.0,<2"
```

现在任务开始时、系统状态页和推理错误信息都会直接提示缺少的包与修复命令，不再只在推理子进程里报一句 `No module named ...`。

### 修复 RVC 环境提示 No solution found（离线 whl 缺包）

执行 `setup_env.bat --only rvc` 时日志出现：

```
error: No solution found when resolving dependencies
cause: Because there is no version of omegaconf==2.3.0 and all versions of
       fairseq-fixed depend on omegaconf==2.3.0 ...
```

说明安装包自带的 `assets\wheels` 离线 whl 不完整（fairseq-fixed 的 `omegaconf`、`hydra-core`、`antlr4-python3-runtime` 等传递依赖没进离线包）。能联网时直接改走在线 PyPI 安装：

```bat
cd /d <安装目录>
set XB_WHEELHOUSE_STRICT=0
setup_env.bat --only rvc
```

安装器会先试离线包，失败后自动回退清华镜像 → 腾讯镜像 → 官方 PyPI。完全离线的机器需要更新到修复后的安装包：新包已在 RVC 离线组里补齐 fairseq 的运行时依赖（`antlr4` 只有 sdist，构建离线包时会现场打成 wheel）。

### PyMSS 分离失败：not enough memory

日志里出现：

```
Cannot separate track: ... error: [enforce fail at alloc_cpu.cpp:116] data.
DefaultCPUAllocator: not enough memory: you tried to allocate 1429241856 bytes.
```

不是模型损坏，而是 PyMSS 默认 `chunk_size: 960000`（约 21.8 秒一块）在 CPU 上会一次性申请约 1.4GB 内存，低内存机器放不下。处理方式：

- **必须继续用 PyMSS 时**：安装新版（会自动降分块重试），或在旧版里手动改模型配置（见下）；
- **加大系统虚拟内存（实测有效）**：Windows「设置 → 系统 → 关于 → 高级系统设置 → 性能设置 → 高级 → 虚拟内存 → 更改」，取消「自动管理所有驱动器的分页文件大小」，给系统盘（最好是 SSD）设置「初始大小 8192 MB、最大值 16384 MB」（8–16GB 内存的机器；也可按内存的 1.5 倍 / 3 倍设置），确定后重启。PyTorch 的 CPU 分配走的是系统提交内存，页面文件设得太小或关闭时，即使物理内存还有空余也会报 `DefaultCPUAllocator: not enough memory`；
- **临时绕过**：把人声分离引擎切换为 **UVR**（速度快、占用低），或关闭其它占内存的程序后重试；
- **新版自动降级**：分离失败时会按 `485100 → 264600 → 176400` 逐级降低分块并自动重试，日志里会打印 `XB: PyMSS 内存不足，降低分块后重试`；
- 也可以换更轻的 PyMSS 模型（如 `mel_band_roformer_vocals_v2_gabox`，`chunk_size=352800 / batch_size=1`），或在启动前固定低内存参数（新版支持）：

```bat
set XB_PYMSS_CHUNK_SIZE=485100
set XB_PYMSS_BATCH_SIZE=1
```

旧版（没有自动降级）可以手动改模型 YAML，让 PyMSS 直接用小分块。以日志里的默认模型为例，编辑：

```text
<安装目录>\models\pymss\vocal\vocal_extraction\bs_roformer_voc_hyperacev2.yaml
```

先把原文件备份，然后改这三处（只改数值，保留缩进）：

```yaml
audio:
  chunk_size: 485100      # 原来是 960000
...
inference:
  batch_size: 1           # 原来是 2
  overlap_size: 24000     # 原来是 48000
```

重启应用后日志里应显示 `MSS model params: chunk_size: 485100, overlap_size: 24000` 和 `batch_size: 1`。仍然内存不足就继续降到 `264600`（`overlap_size: 22050`）或 `176400`（`overlap_size: 14700`）。模型重新下载会覆盖该文件，需要重新改。

CPU 分离本身较慢（40 秒音频约 2 分钟），整首 4 分钟歌曲通常需要 10 分钟以上。

### 分离或推理速度很慢

确认安装器选择的设备与本机硬件一致。NVIDIA 40 系及以下使用共享 cu126，RTX 50 系使用共享 cu128，AMD Radeon 优先使用 ROCm 10，也可选择 DirectML；没有兼容 GPU 时使用 CPU。

### 任务失败如何排查

在作品库中打开失败任务的日志，先查看 <code>run.log</code> 和对应 Worker 的输出。启动链路、环境路径和常见错误见[源码安装与启动](docs/getting-started.md)。

## Roadmap

当前版本：**v0.1.2**

完整版本历史见 [docs/release-notes/](docs/release-notes/)，当前版本说明见 [v0.1.2 更新说明](docs/release-notes/release_notes_v0_1_2.md)。

## 🤝 贡献者

感谢每一位参与 XB-SVCB 开发和维护的贡献者。
> <a href="https://github.com/SDIJF1521" title="SDIJF1521 · YGXB"><img src="https://images.weserv.nl/?url=github.com/SDIJF1521.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="SDIJF1521" /></a>&nbsp;&nbsp;<a href="https://github.com/emptyelse" title="emptyelse"><img src="https://images.weserv.nl/?url=github.com/emptyelse.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="emptyelse" /></a>&nbsp;&nbsp;<a href="https://github.com/GFMAA" title="GFMAA"><img src="https://images.weserv.nl/?url=github.com/GFMAA.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="GFMAA" /></a>&nbsp;&nbsp;<a href="https://github.com/SugarCatCat" title="SugarCatCat · 糖猫猫"><img src="https://images.weserv.nl/?url=github.com/SugarCatCat.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="SugarCatCat" /></a>

贡献者：**SDIJF1521（YGXB） · emptyelse · GFMAA · SugarCatCat（糖猫猫）**。点击头像可查看个人主页；完整记录见[贡献者页面](https://github.com/SDIJF1521/xb-svcb/graphs/contributors)。欢迎阅读 [贡献指南](CONTRIBUTING.md) 并参与项目。

## 进一步阅读

- [文档总目录](docs/README.md)
- [源码安装与启动](docs/getting-started.md)
- [系统架构](docs/architecture.md)
- [启动与推理链路](docs/startup-chain.md)
- [FastAPI 接入](docs/api.md)
- [开发与发布](docs/development.md)
- [插件开发](docs/plugins/README.md)

---

<a id="thanks"></a>

## 🙏 致谢

- 🧁 **模型来源** —— 目前软件内可用 / 演示的**绝大部分声音模型，均由「白菜工厂1145号员工」提供**。在此特别致谢 🙏，正是这些模型让本工具能开箱即用地体验完整翻唱流程。
- 📌 模型版权归原作者所有，请在其授权范围内使用；如有侵权或需要下架，请联系作者处理。
- 🛠️ 同时感谢上游开源项目：[so-vits-svc](https://github.com/svc-develop-team/so-vits-svc)、[RVC / Retrieval-based-Voice-Conversion-WebUI](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI)、[Seed-VC](https://github.com/Plachtaa/seed-vc)、[DDSP-SVC](https://github.com/yxlllc/DDSP-SVC)、[Ultimate Vocal Remover](https://github.com/Anjok07/ultimatevocalremovergui)、[DeepFilterNet](https://github.com/Rikorose/DeepFilterNet)、[Pedalboard](https://github.com/spotify/pedalboard)、[ModelScope 魔搭社区](https://www.modelscope.cn/)、[pymss](https://github.com/pymss-project/pymss)等。
- 🚀 后续会把更多模型逐一上传到「模型站」，方便在软件内直接搜索下载。

---

## 📄 许可

本项目自身代码采用 **[GNU General Public License v3.0 only（GPL-3.0-only）](LICENSE)**。Copyright © 2026 SDIJF1521。

> ⚠️ 本项目依赖/附带的第三方组件各自遵循其原始协议，使用与再分发时请遵守：
>
> - **so-vits-svc 4.1**（`svc-develop-team/so-vits-svc`）：源码随安装分卷携带，遵循上游 **AGPL-3.0**。
> - **DDSP-SVC 6.3**（`yxlllc/DDSP-SVC`）：源码随安装分卷携带，遵循上游 **MIT License**。
> - **RVC 推理栈**（`RVC-Project/Retrieval-based-Voice-Conversion-WebUI` 2.2.231006）：内置在 `engines/rvc`，遵循上游 **MIT License**。
> - **底模**：ContentVec、NSF-HiFiGAN、RMVPE、FCPE 等各有其许可。
> - **UVR 模型**：`5_HP-Karaoke-UVR`、`UVR-DeEcho-DeReverb` 等遵循 Ultimate Vocal Remover 项目相应许可。
>
> GPL-3.0-only 仅覆盖本仓库自有代码，不改变上述第三方组件、模型和资源的原始授权条款。

## Star History

<a href="https://www.star-history.com/?repos=sdijf1521%2Fxb-svcb&type=date&legend=bottom-right">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=sdijf1521/xb-svcb&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=sdijf1521/xb-svcb&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=sdijf1521/xb-svcb&type=date&legend=top-left" />
 </picture>
</a>
