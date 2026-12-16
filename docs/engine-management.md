[简体中文](engine-management.md) | [English](en/engine-management.md) | [日本語](ja/engine-management.md)

# 引擎管理（按需保留运行环境）

XB-SVCB 的引擎管理只控制四个歌声转换引擎：So-VITS-SVC、RVC、SeedVC、DDSP-SVC。UVR、PyMSS 与 AI 歌声增强不属于引擎管理，继续按安装包原有方式安装和检测。引擎管理页允许用户像组件安装器一样勾选要保留/启用的转换引擎；未选中的转换引擎不再参与首页/系统状态检测，并且共享运行环境在不再被任何已选转换引擎或未管理的 UVR / PyMSS / AI 歌声增强使用时才会释放。

## 入口

- 顶部导航「资料库 → 引擎管理」
- 首页「集成工具」右上角的「管理引擎」
- 首次启动会根据本机已安装的转换引擎写入默认选择；旧版本没有该设置时，已安装的转换引擎会被选中。用户可以按需取消。

## 组件

| 分组 | 组件 | 运行环境 |
| --- | --- | --- |
| 歌声转换 | So-VITS-SVC、RVC、SeedVC、DDSP-SVC | 按当前硬件栈路由 |

`ffmpeg` 是基础工具，始终检测并显示，不在可选组件中。UVR、PyMSS 与 AI 歌声增强不在引擎管理页中，始终按安装包的安装方式保留；它们仍会显示在首页工具中，并可能继续使用共享运行环境。

## 选择与实际安装

- 「应用更改」会把选择写入用户设置 `engine_components`，并启动后台任务：
  1. 为已选但运行环境未就绪的转换引擎调用随包安装器补齐环境；
  2. 在本轮安装结束后，删除没有被任何已选转换引擎（也没有被 `runtime.json` 中未管理路由，如 UVR / PyMSS / AI 歌声增强）使用的运行环境目录。
- 共享运行环境只有在其受管理的转换引擎都取消选择，且没有未管理路由使用时才会删除。例如 CUDA 共享布局中，`runtimes/core-*` 由 UVR / SeedVC / DDSP 共用；只要 UVR 仍按原方式安装，这个环境就会被保留。`runtimes/svc-*` 同理，AI 歌声增强会持有它。
- 因此 CUDA / ROCm 共享布局下取消全部转换引擎通常不会释放这些被 UVR / Vocal 持有的共享环境；CPU / DirectML 等隔离布局下，转换引擎的运行环境可以释放，重新启用时会从魔搭仓库拉取当前硬件栈的离线依赖并重新配置。
- 取消选择一个转换引擎会移除它自己的源码和权重（`engines/so-vits-svc`、`engines/rvc`、`engines/seed-vc`、`engines/ddsp-svc`）；重新勾选时从魔搭仓库下载对应引擎包。`assets/models` 下的共享底模与 UVR / PyMSS / 歌声增强模型仍按安装包管理保留。
- 安装器的修复/升级入口仍以安装包内容为准：覆盖安装会重新放入 SVC 安装包文件，之后引擎管理页会把未选中的 SVC 标为“引擎文件待清理”，点击应用即可再次移除；开始菜单的运行环境修复不会重新拉取已删除的 SVC 源码。
- 重新安装引擎时严格沿用安装包记录的硬件栈（`installer_env.cmd` 的 `XB_GPU_STACK` / `XB_RUNTIME_LAYOUT`）：CPU 包即使机器上有 NVIDIA/AMD 显卡，也会继续安装 CPU 引擎；ROCm、DirectML、CUDA 包同理，不会因为硬件自动探测而换成另一套依赖。`setup_env.bat` 现在也会把 `XB_GPU_STACK=cpu` 转成 `--cpu`，保证修复入口与安装版本一致。
- 卸载遇到被占用的文件时会保留目录并在任务结果里报告；关闭正在运行的推理任务或重启后再应用即可重试。

## 首页检测

`SystemService.status()` 的转换引擎部分只读取用户选中的四个组件；UVR、PyMSS 与 AI 歌声增强仍按原方式始终检测：

- 设备探测包含已选转换引擎的框架，以及始终检测的 UVR / PyMSS；
- `tools` 列表包含 `ffmpeg`、UVR、PyMSS、AI 歌声增强（已安装时）和已选转换引擎；未安装的转换引擎不显示；
- 未选中任何歌声转换引擎时，系统状态 `ready=false`，首页显示「未选择推理引擎」；UVR / PyMSS / 歌声增强工具仍会显示。

模型库中的模型仍然保留，重新在引擎管理中启用对应转换引擎即可继续使用。`So-VITS-SVC` 同时为编辑器 MIDI 音符分析提供 F0 环境；取消该组件后 F0/MIDI 分析会降级，这是预期行为。

## 魔搭引擎仓库

安装器默认只携带 `svc` 的完整引擎文件（首次安装和覆盖安装都会放入 SVC）。四个歌声转换引擎（`svc`、`rvc`、`seedvc`、`ddsp`）的源码、权重都上传到公开仓库 `lkpp233/xb_svcb_engine`，用于取消选择后重新下载；共享运行环境所需的各硬件栈离线 Python 依赖（offline wheelhouse）也上传到同一仓库。共享布局下安装器仍会构建同组组件的运行环境，UVR、PyMSS 和 AI 歌声增强保持原有安装方式。

仓库根目录的 `xb-svcb-engine.json` 是清单：

- `components.<id>.file/sha256/size/markers`：引擎文件包；
- `wheels.<stack>.file/sha256/size`：CPU、ROCm 10、DirectML、CUDA 12.6、CUDA 12.8 的离线 wheelhouse。

构建并上传：

```bat
python installer/build_engine_packages.py --output .tmp/engine-packages --wheels
python installer/build_engine_packages.py --output .tmp/engine-packages --upload --token <魔搭令牌>
```

也可以把 `--upload` 直接加在构建命令后，构建完成后立即上传。引擎管理选中转换引擎时会先读取清单，下载对应包、校验 SHA-256 后解压到安装目录；如果当前共享运行环境不存在，就下载同一硬件栈的离线 wheelhouse 并交给安装器重新配置。下载中的压缩包与 wheelhouse 暂存在用户数据目录的 `engine-packages/`，配置任务结束后自动清理；已启用的引擎文件和运行环境保留，取消该引擎时移除它的源码/权重并释放不再使用的运行环境。

**在清单和包上传到仓库之前，选中缺失的转换引擎（包括取消后重新选中 SVC）会明确提示缺少清单或文件包**，不会退回下载别的硬件栈依赖。

## 与安装器的关系

安装器仍是运行环境的唯一构建者：引擎管理只负责选择、检测和释放，不重写安装器已验证的共享布局。`runtime.json` 的格式保持不变，应用在运行期重新加载它（`config.refresh_runtime_paths()`），无需重启即可反映刚安装或释放的环境。
