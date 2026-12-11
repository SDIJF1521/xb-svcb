# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包规格：把 XB-SVCB 桌面壳（app/main.py）打成单个 onedir 应用。

产物：dist/XB-SVCB/XB-SVCB.exe（+ _internal/）。其中：
  - 前端 web/dist 内置进 _internal/web/dist，应用自带界面、无需外置；
  - worker 脚本（svc/f0/tuning/uvr/rvc/seedvc/ddsp/vocal/hub/plugin）以「真实磁盘文件」形式放进
    _internal/infrastructure，供外部 .venv-* 的 Python 以子进程读取执行；
  - Python 插件 SDK 只携带 __init__.py 和 api.py，避免混入开发机字节码；
  - 重负载 AI 环境的 Python venv 仍在安装目录旁按机器搭建；So-VITS-SVC、SeedVC、DDSP-SVC
    引擎源码和离线模型由 Inno Setup 分卷携带，安装后不再下载这三套仓库。
编译：在仓库根执行  pyinstaller installer/xb-svcb-app.spec  （用 app/.venv 的 Python）。
"""

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent          # 仓库根（spec 位于 installer/）
APP = ROOT / "app"

# 应用图标（嵌入 exe；快捷方式会继承）
ICON = ROOT / "web" / "public" / "favicon.ico"
ICON_PATH = str(ICON) if ICON.exists() else None
VERSION_INFO = str(ROOT / "installer" / "xb-svcb-version.txt")

# 调试开关：设环境变量 XB_BUILD_CONSOLE=1 时构建带控制台版本以便看报错。
XB_CONSOLE = os.environ.get("XB_BUILD_CONSOLE") == "1"

datas = []
binaries = []
hiddenimports = [
    "webview.platforms.winforms",
    "webview.platforms.edgechromium",
    "clr",
    # 音乐资源服务的 httpx 在函数内惰性 import，PyInstaller 静态分析会漏掉，
    # 这里显式声明 httpx 及其传递依赖，确保打包进 exe（否则在线曲库报缺依赖）。
    "httpx",
    "httpcore",
    "h11",
    "anyio",
    "sniffio",
    "idna",
    "certifi",
    # FastAPI 服务在函数/后台线程内启动，Uvicorn 的协议与 lifespan 模块均为动态加载。
    "fastapi",
    "starlette",
    "pydantic",
    "multipart",
    "uvicorn",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    # 系统音频变声使用 soundcard 的 WASAPI 后端；system_audio.py 采用
    # 延迟导入，必须显式收集 Windows 后端及其 numpy 运行时依赖。
    "soundcard",
    "soundcard.mediafoundation",
    "soundcard.coreaudioconstants",
    "numpy",
    "yaml",
    # AI 编辑器的频谱分析工具由 ai_editor_service 静态导入；显式声明，
    # 避免以后改成惰性导入或重构时漏打包（否则 analyze_spectrum 工具会缺失）。
    "application.audio_spectrum",
]

# pywebview（Windows EdgeChromium 后端）+ 其 http server 依赖一并收集；
# httpx / certifi 一并 collect_all，确保模块与 certifi 的 CA 证书数据都打进 exe。
for pkg in (
    "webview",
    "clr_loader",
    "pythonnet",
    "bottle",
    "proxy_tools",
    "httpx",
    "certifi",
    "fastapi",
    "starlette",
    "pydantic",
    "multipart",
    "uvicorn",
):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# 内置前端构建产物
datas += [(str(APP.parent / "web" / "dist"), "web/dist")]
for sdk_file in ("__init__.py", "api.py"):
    datas += [(
        str(APP.parent / "plugin-sdk" / "python" / "xb_svcb_plugin" / sdk_file),
        "plugin_sdk_python/xb_svcb_plugin",
    )]

# worker 脚本：必须是磁盘上的真实 .py，供外部环境的 Python 读取执行
for w in ("inference_device.py", "inference_naturalizer.py", "formant_shift.py", "svc_worker.py", "f0_worker.py", "vocal_tuning_worker.py", "formant_pitch_worker.py", "high_note_vocoder_worker.py", "midi_pitch_worker.py", "uvr_worker.py", "pymss_worker.py", "pymss_catalog_meta.py", "hub_worker.py", "rvc_worker.py", "seedvc_worker.py", "ddsp_worker.py", "vocal_enhancement_worker.py", "plugin_worker.py"):
    datas += [(str(APP / "infrastructure" / w), "infrastructure")]


a = Analysis(
    [str(APP / "main.py")],
    pathex=[str(APP)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # AI worker 在安装目录的隔离环境中运行，但桌面进程的系统音频路径
    # 需要 numpy；不能把 numpy 排除，否则打包版设备枚举会静默返回空列表。
    excludes=["torch", "librosa", "audio_separator", "fairseq"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="XB-SVCB",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=XB_CONSOLE,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON_PATH,
    version=VERSION_INFO,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="XB-SVCB",
)
