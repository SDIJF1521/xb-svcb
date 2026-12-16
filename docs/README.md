[简体中文](README.md) | [English](en/README.md) | [日本語](ja/README.md)

# XB-SVCB 文档

这里按使用者、开发者和插件作者整理项目文档。根目录 README 只保留项目概览和入口，具体内容从下面选择。

## 使用者

- [源码安装与启动](getting-started.md)：环境要求、安装脚本、运行模式、数据目录和常见排障。
- [Python 3.12 与 ROCm 10 迁移](python312-rocm10.md)：AMD 安装、模型兼容和依赖迁移。
- [FastAPI 接入](api.md)：服务启动、鉴权、任务接口、上传下载和调用示例。
- [AI 音频编辑助手](ai-editor.md)：多厂商模型、API Key 与余额、片段/音轨/角色命令、VST3 挂载与可撤销编辑。
- [API 管理变更说明](api-management.md)：域名绑定和多密钥管理的实现背景。
- 模型权重、清单与配置由外部模型社区维护；发布构建前需完整同步到本地 `assets/models/`。

## 开发者

- [系统架构](architecture.md)：Python 后端、Vue 前端、Worker、队列、模型和音频工具的职责与连接。
- [分层架构约束（DDD）](ddd-architecture.md)：分层依赖红线、端口与适配器、组合根和新增功能的放置规则，由 `app/tests/test_architecture.py` 校验。
- [模型站 / 工作流商城性能](hub-performance.md)：搜索与下载的并发模型、GIL 分析、配置项与实测数据。
- [主音频编辑器前端性能](editor-performance.md)：时间轴渲染瓶颈、波形改为单 SVG、播放线脱离响应式渲染与实测数据。
- [启动与推理链路](startup-chain.md)：从 app/main.py 启动到一次普通任务和实时任务完成的过程。
- [开发与发布](development.md)：代码结构、测试、前端构建、JUCE Host 和安装包构建。
- [安装器说明](../installer/README.md)：PyInstaller、运行环境、离线 wheelhouse 和 Inno Setup 分卷。
- [共享运行时与兼容布局](runtime-consolidation.md)：CUDA 两层共享环境、ROCm 10 的 SVC 共享层、CPU/DirectML 兼容布局及修复边界。
- [引擎管理](engine-management.md)：只管理四个歌声转换引擎；UVR / PyMSS / 歌声增强保持原安装方式。首页只检测已选转换引擎，共享运行环境的释放与重新安装从魔搭仓库配置。

## 插件作者

- [插件开发总览](plugins/README.md)
- [插件开发完整指南](plugin-development.md)
- [Plugin SDK README](../plugin-sdk/README.md)

## 架构图与生成产物

- [系统架构图](archify/xb-svcb-system.architecture.html)：五层布局、隔离边界和连接说明卡片；源数据是 `archify/xb-svcb-system.architecture.json`。
- [系统架构图 SVG](archify/xb-svcb-system.architecture.svg)：同一张图的静态版本，根目录 README 直接内嵌这一份。
- [启动与推理时序图](archify/xb-svcb-startup-inference.sequence.html)（[SVG 静态版](archify/xb-svcb-startup-inference.sequence.svg)）：启动装配、翻唱任务、编辑器与 AI 编辑三段时序；源数据是 `archify/xb-svcb-startup-inference.sequence.json`。
- 改完 JSON 后运行 `python docs/archify/render.py` 重新生成 HTML 与 SVG；`python docs/archify/render.py --check` 只做布局校验（节点重叠、连线穿过节点、文字溢出），可放进提交前自检。

## 版本记录

历史更新说明集中在 [release-notes/](release-notes/)。新增版本建议继续使用 release_notes_vXYZ.md 命名，并在根 README 只链接当前版本。

- [v1.0 更新说明](release-notes/release_notes_v1_0.md)（[English](release-notes/release_notes_v1_0.en.md) / [日本語](release-notes/release_notes_v1_0.ja.md)）：AI 音频编辑助手、VST3 参数映射、PyMSS 低内存分离、音频编辑器性能、同窗口启动动画与 API 托盘模式。
- [v0.1.2 更新说明](release-notes/release_notes_v0_1_2.md)（[English](release-notes/release_notes_v0_1_2.en.md) / [日本語](release-notes/release_notes_v0_1_2.ja.md)）：工作流商城与 PyMSS 联动、分层工作流预览、全站弹窗统一、下载工作流连线修复与 DDD 分层收束；后续修复：MIDI 删除音符即静音、音高曲线按笔分段与「续画」、工作流画布连线跟随节点尺寸。
- [v0.1.1 更新说明](release-notes/release_notes_v0_1_1.md)（[English](release-notes/release_notes_v0_1_1.en.md) / [日本語](release-notes/release_notes_v0_1_1.ja.md)）：MIDI 子编辑器与音高曲线、自定义工作流、实时翻唱与 RVC 技术栈升级、安装器编码修复。
- [v0.1.0 更新说明](release-notes/release_notes_v0_1_0.md)（[English](release-notes/release_notes_v0_1_0.en.md) / [日本語](release-notes/release_notes_v0_1_0.ja.md)）：创建与推理、音频编辑器、三语界面与安装器、在线安装及模型仓库调整。
- [v0.0.32 更新说明](release-notes/release_notes_v032.md)：Python 3.12、ROCm 10 与 DirectML 推理修复。
- [v0.0.31 更新说明](release-notes/release_notes_v031.md)：共享运行时、首次引导与高音/美声稳定性。
