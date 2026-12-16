"""XB-SVCB 一键安装器（核心编排）。

为「AI 翻唱工具」搭建开箱即用的运行环境，全部组件落在项目目录内、互不污染：

  app/.venv      —— 主程序环境（pywebview，桌面壳）
  .venv-plugins/ —— Python 插件环境引导解释器（各插件 venv 在数据目录单独创建）
  .venv-uvr/     —— 人声分离环境（audio-separator）
  .venv-pymss/   —— 可选 PyMSS 人声分离环境
  .venv-svc/     —— so-vits-svc 4.1 推理环境（torch + fairseq 等）
  .venv-rvc/     —— 旧版 RVC/DirectML 推理环境（兼容旧安装目录）
  .venv-rvc-directml/ —— 独立 DirectML RVC 推理环境
  .venv-seedvc/  —— SeedVC 推理环境（官方 Seed-VC；推理时提供参考音频）
  .venv-ddsp/    —— DDSP-SVC 推理环境（yxlllc/DDSP-SVC Rectified Flow）
  .venv-vocal/   —— AI 歌声增强环境（DeepFilterNet + Pedalboard）
  .venv-hub/     —— 模型上传组件（modelscope）
  engines/so-vits-svc/          —— 安装分卷自带的 so-vits-svc 4.1 仓库
  engines/seed-vc/              —— 安装分卷自带的 Seed-VC 仓库
  engines/ddsp-svc/             —— 安装分卷自带的 DDSP-SVC 仓库
  engines/rvc/                  —— 内置官方 RVC 推理栈（RVC-Project 2.2.231006 推理子集）
  engines/so-vits-svc/pretrain —— 底模（contentvec / nsf_hifigan / rmvpe）
  engines/rvc/pretrain          —— RVC 底模（hubert_base / rmvpe）
  models/uvr/    —— UVR 分离模型（5_HP-Karaoke / DeEcho-DeReverb）
  web/dist/      —— 前端构建产物

图形安装包会自带三个歌声引擎源码、底模与 UVR 模型：检测到 engines/ 中的完整
源码时跳过仓库获取，assets/models/ 中的模型直接本地复制；仅源码安装缺失时才回退联网。

设计原则：
  - 幂等：每步都会先检测已完成的产物，可重复运行、可单步重试；
  - 解耦：不依赖用户机器上的任何绝对路径；
  - 健壮：单步失败不会中断整体，最后汇总结果并给出手动补救指引。

用法（建议用 install.ps1 一键调用，下面是直接调用方式）：
  python install/install.py                # 全自动（检测显卡决定 CUDA/CPU）
  python install/install.py --cpu          # 强制 CPU
  python install/install.py --gpu          # 强制 CUDA
  python install/install.py --skip-svc     # 跳过 so-vits-svc（仅装壳+分离+前端）
  python install/install.py --only rvc     # 只装 RVC 推理环境
  python install/install.py --only seedvc  # 只装 SeedVC 推理环境（.venv-seedvc）
  python install/install.py --only ddsp    # 只装 DDSP-SVC 推理环境（.venv-ddsp）
  python install/install.py --only vocal   # 只装 AI 歌声增强环境（.venv-vocal）
  python install/install.py --consolidated # NVIDIA 共享布局兼容入口
  python install/install.py --only models  # 只跑某一步：app/plugins/web/uvr/pymss/svc/rvc/seedvc/ddsp/vocal/hub/models
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import locale
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_HF_MIRROR = "https://hf-mirror.com"
DEFAULT_PYPI_MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"
PYPI_FALLBACK_INDEX = "https://mirrors.cloud.tencent.com/pypi/simple"


def _normalize_url(raw: str | None, default: str = "") -> str:
    val = (raw or "").strip().rstrip("/")
    return val or default


HF_MIRROR = _normalize_url(
    os.environ.get("XB_HF_MIRROR") or os.environ.get("HF_ENDPOINT"),
    DEFAULT_HF_MIRROR,
)
PYPI_MIRROR = _normalize_url(
    os.environ.get("XB_PYPI_MIRROR")
    or os.environ.get("UV_DEFAULT_INDEX")
    or os.environ.get("PIP_INDEX_URL"),
    DEFAULT_PYPI_MIRROR,
)
os.environ.setdefault("XB_HF_MIRROR", HF_MIRROR)
os.environ.setdefault("HF_ENDPOINT", HF_MIRROR)
os.environ.setdefault("HUGGINGFACE_HUB_ENDPOINT", HF_MIRROR)
os.environ.setdefault("XB_PYPI_MIRROR", PYPI_MIRROR)
os.environ.setdefault("PIP_INDEX_URL", PYPI_MIRROR)
os.environ.setdefault("UV_DEFAULT_INDEX", PYPI_MIRROR)
os.environ.setdefault("UV_LINK_MODE", "copy")
os.environ.setdefault("PIP_DISABLE_PIP_VERSION_CHECK", "1")
# Child interpreters (uv's pip bootstrap, engine probes, audit scripts) must
# write UTF-8: the launchers run at chcp 65001 and the graphical installer
# decodes their output as UTF-8, while Python defaults to the ANSI code page
# whenever stdout is redirected. A profile path such as
# ``C:\Users\端木雪堂\...`` would otherwise be mangled or kill a reader thread.
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("PYTHONUTF8", "1")


def _force_utf8_output() -> None:
    """Write UTF-8 even when stdout is redirected into the installer log.

    ``errors="replace"`` alone keeps printing Chinese on a console whose ANSI
    code page cannot encode it, but that code page is then also what lands in
    the log file (or ``?`` on cp1252).  Inno Setup decodes the step log as
    UTF-8, so pin the encoding and keep the replace fallback.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            try:
                reconfigure(errors="replace")
            except (OSError, ValueError):
                continue


_force_utf8_output()

# 所有产物（引擎/虚拟环境/模型）都落在 ROOT 下。默认取本脚本上级目录；
# 安装器会用 --root 显式指定为用户选择的安装目录，确保依赖装进该目录。
ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "app"
WEB_DIR = ROOT / "web"
ENGINES_DIR = ROOT / "engines"
SOVITS_DIR = ENGINES_DIR / "so-vits-svc"
SEEDVC_DIR = ENGINES_DIR / "seed-vc"
DDSP_DIR = ENGINES_DIR / "ddsp-svc"
RVC_DIR = ENGINES_DIR / "rvc"
PRETRAIN_DIR = SOVITS_DIR / "pretrain"
UVR_VENV = ROOT / ".venv-uvr"
PLUGIN_VENV = ROOT / ".venv-plugins"
PYMSS_VENV = ROOT / ".venv-pymss"
SVC_VENV = ROOT / ".venv-svc"
HUB_VENV = ROOT / ".venv-hub"
RVC_VENV = ROOT / ".venv-rvc"
# 官方推理栈的底模目录（hubert_base.pt / rmvpe.pt）：与 so-vits-svc 一致，
# 放在 engines/rvc/pretrain，由安装器从 assets/models 预置
RVC_BASE_MODEL_DIR = RVC_DIR / "pretrain"
SEEDVC_VENV = ROOT / ".venv-seedvc"
DDSP_VENV = ROOT / ".venv-ddsp"
VOCAL_VENV = ROOT / ".venv-vocal"
RUNTIMES_DIR = ROOT / "runtimes"
# Current consolidated NVIDIA runtime. The stack-specific path is selected by
# _configure_runtime_layout; this default keeps imported helpers meaningful.
CORE_VENV = RUNTIMES_DIR / "core-cu128"
RUNTIME_MANIFEST = ROOT / "runtime.json"
# The shared installer runs several component recipes against one SVC/RVC/Vocal
# environment. Their intermediate build pins are intentionally different, so
# shared-mode pip checks are deferred until the complete recipe is finished.
SHARED_INSTALL_IN_PROGRESS = False
UVR_MODELS_DIR = ROOT / "models" / "uvr"
VOCAL_MODELS_DIR = ROOT / "models" / "vocal-enhancement"

# 随安装包一起分发的离线载荷：安装时直接本地复制/安装，免用户机器联网慢下载。
# 始终相对本脚本位置（assets/* 与 install/ 同级），不随 --root 改变。
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
ASSETS_MODELS_DIR = ASSETS_DIR / "models"
ASSETS_WHEELS_DIR = ASSETS_DIR / "wheels"
# 可选引擎的 requirements 清单随安装器携带（上游源码随魔搭引擎包下载），
# 使共享运行环境可以在不放置引擎源码的情况下先构建出来。
BUNDLED_ENGINE_REQUIREMENTS_DIR = Path(__file__).resolve().parent / "engine-requirements"


def engine_payload_present(component: str) -> bool:
    """是否已经部署了该引擎的源码/权重（而非仅共享运行环境依赖）。"""
    if component == "svc":
        return (SOVITS_DIR / "inference" / "infer_tool.py").is_file()
    if component == "rvc":
        return (RVC_DIR / "rvc_session.py").is_file() and (
            RVC_DIR / "infer" / "modules" / "vc" / "pipeline.py"
        ).is_file()
    if component == "seedvc":
        return (SEEDVC_DIR / "inference.py").is_file()
    if component == "ddsp":
        return (DDSP_DIR / "main_reflow.py").is_file()
    return True


def engine_requirements_path(component: str) -> Path:
    """源仓库 requirements；源码未随安装器分发时回退到安装器自带清单。"""
    if component == "svc":
        source = SOVITS_DIR / "requirements_win.txt"
        if not source.is_file():
            source = SOVITS_DIR / "requirements.txt"
    elif component == "seedvc":
        source = SEEDVC_DIR / "requirements.txt"
    elif component == "ddsp":
        source = DDSP_DIR / "requirements.txt"
    else:
        raise ValueError(f"不支持的引擎依赖清单：{component}")
    if source.is_file():
        return source
    return BUNDLED_ENGINE_REQUIREMENTS_DIR / f"{component}.txt"

# 记录已经解析过的安装根目录。install_shared.py 会在调用组件实现前显式
# 解析路径；main() 只在尚未解析时补做，避免把测试/调用方选择的目录覆盖回
# 脚本所在目录。
_DERIVED_ROOT: Path | None = None

# uv 缓存在安装 CUDA 依赖栈时会增长到 10-20 GB。低于该阈值时只告警，
# 由用户改用 XB_UV_CACHE_DIR 指定空间更大的磁盘。
STORAGE_MIN_FREE_BYTES = 12 * 1024 ** 3

# 存储目录可用环境变量覆盖：默认全部落在安装盘，不使用系统盘的 %LOCALAPPDATA%。
STORAGE_ENV = {
    "uv_cache": "XB_UV_CACHE_DIR",
    "pip_cache": "XB_PIP_CACHE_DIR",
    "uv_python": "XB_UV_PYTHON_DIR",
    "runtime_temp": "XB_RUNTIME_TEMP",
}


def _derive_paths(root: Path) -> None:
    """以 root 为基准重新计算所有产物路径（供 --root 覆盖）。"""
    global _DERIVED_ROOT
    global ROOT, APP_DIR, WEB_DIR, ENGINES_DIR, SOVITS_DIR, SEEDVC_DIR, DDSP_DIR, PRETRAIN_DIR
    global RVC_DIR, RVC_BASE_MODEL_DIR
    global UVR_VENV, PLUGIN_VENV, PYMSS_VENV, SVC_VENV, HUB_VENV, RVC_VENV, SEEDVC_VENV, DDSP_VENV, VOCAL_VENV
    global RUNTIMES_DIR, CORE_VENV, RUNTIME_MANIFEST
    global UVR_MODELS_DIR, VOCAL_MODELS_DIR
    ROOT = root
    _DERIVED_ROOT = root
    APP_DIR = root / "app"
    WEB_DIR = root / "web"
    ENGINES_DIR = root / "engines"
    SOVITS_DIR = ENGINES_DIR / "so-vits-svc"
    SEEDVC_DIR = ENGINES_DIR / "seed-vc"
    DDSP_DIR = ENGINES_DIR / "ddsp-svc"
    RVC_DIR = ENGINES_DIR / "rvc"
    RVC_BASE_MODEL_DIR = RVC_DIR / "pretrain"
    PRETRAIN_DIR = SOVITS_DIR / "pretrain"
    UVR_VENV = root / ".venv-uvr"
    PLUGIN_VENV = root / ".venv-plugins"
    PYMSS_VENV = root / ".venv-pymss"
    SVC_VENV = root / ".venv-svc"
    HUB_VENV = root / ".venv-hub"
    RVC_VENV = root / ".venv-rvc"
    SEEDVC_VENV = root / ".venv-seedvc"
    DDSP_VENV = root / ".venv-ddsp"
    VOCAL_VENV = root / ".venv-vocal"
    RUNTIMES_DIR = root / "runtimes"
    CORE_VENV = RUNTIMES_DIR / "core-cu128"
    RUNTIME_MANIFEST = root / "runtime.json"
    UVR_MODELS_DIR = root / "models" / "uvr"
    VOCAL_MODELS_DIR = root / "models" / "vocal-enhancement"
    # Keep extraction and generic temporary traffic on the user-selected
    # installation drive. Global caches can be read-only, locked by security
    # software, or unexpectedly consume the system drive during large installs.
    storage = storage_paths(root)
    try:
        for directory in storage.values():
            directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RuntimeError(
            "无法创建安装缓存/临时目录，请确认安装目录可写；也可以先把缓存指向其他磁盘后重试：\n"
            '    set "XB_UV_CACHE_DIR=D:\\xb-cache\\uv"\n'
            f"    详细错误：{exc}"
        ) from exc
    os.environ["TEMP"] = str(storage["runtime_temp"])
    os.environ["TMP"] = str(storage["runtime_temp"])
    os.environ["UV_CACHE_DIR"] = str(storage["uv_cache"])
    # pip 仍用于引导 uv（以及少数兜底安装），它的缓存同样不能落在系统盘。
    os.environ["PIP_CACHE_DIR"] = str(storage["pip_cache"])
    # uv 托管的 Python（例如 legacy 3.9 环境）默认下载到 %LOCALAPPDATA%，
    # 固定到安装盘后系统盘不会被额外占用。
    os.environ["UV_PYTHON_INSTALL_DIR"] = str(storage["uv_python"])
    # tempfile caches its first selected directory. Reset it for repairs and
    # test processes that call _derive_paths more than once.
    tempfile.tempdir = str(storage["runtime_temp"])


def storage_paths(root: Path | None = None) -> dict[str, Path]:
    """Return cache/temp locations, honouring the XB_* overrides."""
    base = root or ROOT
    defaults = {
        "uv_cache": base / ".tmp" / "uv-cache",
        "pip_cache": base / ".tmp" / "pip-cache",
        "uv_python": base / ".tmp" / "uv-python",
        "runtime_temp": base / ".tmp" / "runtime-temp",
    }
    resolved: dict[str, Path] = {}
    for key, default in defaults.items():
        raw = os.environ.get(STORAGE_ENV[key])
        resolved[key] = Path(raw).expanduser().resolve() if raw else default.resolve()
    return resolved


def _free_space_bytes(path: Path) -> int | None:
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


def storage_warning(free_bytes: int | None, path: Path) -> str | None:
    """Return an actionable warning when the cache drive is nearly full."""
    if free_bytes is None or free_bytes >= STORAGE_MIN_FREE_BYTES:
        return None
    return (
        f"磁盘剩余空间不足：{path} 所在磁盘仅剩 {free_bytes / 1024 ** 3:.1f} GB，"
        "而 CUDA 依赖缓存通常需要 10-20 GB，安装可能中途失败。\n"
        "    请先清理磁盘，或在运行安装器前把缓存指向空间更大的磁盘，例如：\n"
        '    set "XB_UV_CACHE_DIR=D:\\xb-cache\\uv"\n'
        '    set "XB_PIP_CACHE_DIR=D:\\xb-cache\\pip"'
    )


def report_storage_layout() -> None:
    """Print where caches land so failures are diagnosable before uv runs."""
    storage = storage_paths()
    print(c("b", f"uv 缓存目录: {storage['uv_cache']}"))
    print(c("b", f"pip 缓存目录: {storage['pip_cache']}"))
    print(c("b", f"临时目录: {storage['runtime_temp']}"))
    warning = storage_warning(_free_space_bytes(storage["uv_cache"]), storage["uv_cache"])
    if warning:
        print(c("y", warning))


SOVITS_REPO_URL = "https://github.com/svc-develop-team/so-vits-svc.git"
SOVITS_BRANCH = "4.1-Stable"
# 无 git 时改用 GitHub 分支 ZIP（codeload 直链），免 git 也能获取仓库
SOVITS_ZIP_URL = (
    "https://github.com/svc-develop-team/so-vits-svc/archive/refs/heads/4.1-Stable.zip"
)
SEEDVC_REPO_URL = "https://github.com/Plachtaa/seed-vc.git"
SEEDVC_ZIP_URL = "https://github.com/Plachtaa/seed-vc/archive/refs/heads/main.zip"
DDSP_REPO_URL = "https://github.com/yxlllc/DDSP-SVC.git"
DDSP_BRANCH = "6.3"
DDSP_ZIP_URL = "https://github.com/yxlllc/DDSP-SVC/archive/refs/heads/6.3.zip"
DDSP_COMPAT_REVISIONS = {
    "legacy": "88f157c03dfea4855e9b7101897bac174fd9b53d",
    "6.2": "aeaba53f46fbb4e8177af444c5c56660f55b1787",
}
DDSP_CONTENTVEC_HF = "/lengyue233/content-vec-best/resolve/main/pytorch_model.bin"
DDSP_NSF_HIFIGAN_GH = (
    "https://github.com/openvpi/vocoders/releases/download/"
    "pc-nsf-hifigan-44.1k-hop512-128bin-2025.02/"
    "pc_nsf_hifigan_44.1k_hop512_128bin_2025.02.zip"
)

# CUDA wheel 源。40 系及以下 NVIDIA 的共享方案使用 cu126；旧隔离方案仍
# 项目当前所有非 Blackwell NVIDIA 使用 cu126。
# TORCH_CUDA_INDEX 保留变量名只是为了兼容旧函数调用，实际地址已经是 cu126。
TORCH_CUDA_INDEX = "https://download.pytorch.org/whl/cu126"
TORCH_PREBLACKWELL_INDEX = "https://download.pytorch.org/whl/cu126"
TORCH_CPU_INDEX = "https://download.pytorch.org/whl/cpu"
# AMD's Windows ROCm stack uses independently versioned audio/vision wheels.
ROCM_STACK = "rocm10"
TORCH_ROCM_INDEX = _normalize_url(
    os.environ.get("XB_TORCH_ROCM_INDEX"),
    "https://stable.repo.amd.com/rocm/whl-next/",
)
TORCH_ROCM_VER = os.environ.get("XB_ROCM_TORCH_VERSION", "2.13.0+rocm10.0.0").strip()
TORCHAUDIO_ROCM_VER = os.environ.get("XB_ROCM_TORCHAUDIO_VERSION", "2.11.0.2+rocm10.0.0").strip()
TORCHVISION_ROCM_VER = os.environ.get("XB_ROCM_TORCHVISION_VERSION", "0.28.0+rocm10.0.0").strip()
# RVC 旧路径仍保留目录兼容性，但 NVIDIA wheel 不再回退到更旧 CUDA 栈。
TORCH_RVC_CUDA_INDEX = TORCH_CUDA_INDEX

# ---- 50 系（Blackwell, sm_120）专用栈 ----
# 50 系必须用 cu128 + torch>=2.7；cu126 不覆盖 Blackwell 的 sm_120。
# 仅升级 torch/cuda 不够：旧 3.9 + 老 numpy/fairseq/torchaudio 在新 torch 上能加载却出哑音，
# 因此 Blackwell 使用 py3.12 + 新依赖栈（torchaudio I/O 改用 soundfile，fairseq 重装）。
TORCH_BLACKWELL_INDEX = "https://download.pytorch.org/whl/cu128"
TORCH_BLACKWELL_VER = "2.7.1"  # Provides Windows cp312 wheels.
TORCHAUDIO_BLACKWELL_VER = "2.7.1"
TORCHVISION_BLACKWELL_VER = "0.22.1"
# 40 系及以下 NVIDIA 的共享 cu126 方案使用与 Blackwell 相同的现代
# Python 3.12/Torch 2.7.1 组合，只替换 CUDA wheel 栈。
TORCH_PREBLACKWELL_VER = "2.7.1"
TORCHAUDIO_PREBLACKWELL_VER = "2.7.1"
TORCHVISION_PREBLACKWELL_VER = "0.22.1"
# PyMSS 2.0.x requires Torch 2.7.1. PyTorch publishes that pair on cu126 for
# pre-Blackwell NVIDIA cards and on cu128 for Blackwell, so keep the isolated
# PyMSS wheelhouse aligned to the actual runtime stack.
TORCH_PYMSS_CUDA_INDEX = "https://download.pytorch.org/whl/cu126"

# PyMSS supports AMD acceleration through HIP-enabled PyTorch. Its isolated
# environment follows CUDA/ROCm; a DirectML installation uses CPU Torch because
# the current PyMSS Torch requirement is incompatible with torch-directml.
PYMSS_VERSION = "2.0.18"
PYMSS_TORCH_VER = "2.7.1"
PYMSS_TORCHAUDIO_VER = "2.7.1"

# ---- AMD / Windows DirectML stack ----
# torch-directml 0.2.5 is the latest published Windows runtime and pins torch
# 2.4.1. Keep all isolated DirectML inference environments on this exact pair so a
# later dependency cannot silently replace the registered DirectML backend.
TORCH_DIRECTML_VER = "0.2.5.dev240914"
TORCH_DIRECTML_TORCH_VER = "2.4.1"
TORCHAUDIO_DIRECTML_VER = "2.4.1"
AUDIO_SEPARATOR_VER = "0.44.2"
# FCPE imports both modules at predictor startup. Pin local-attention before
# 1.11, whose hyper-connections dependency requires torch>=2.5 and conflicts
# with the validated DirectML torch 2.4.1 stack.
SVC_FCPE_RUNTIME_DEPS = (
    "einops==0.8.2",
    "local-attention==1.10.0",
)
# So-VITS-SVC imports matplotlib while loading its vocoder. The CPU compatibility stack
# installs matplotlib with --no-deps to preserve its validated NumPy pin, so
# keep matplotlib's remaining import-time dependencies explicit.
SVC_MATPLOTLIB_RUNTIME_DEPS = (
    "contourpy==1.2.1",
    "cycler>=0.10",
    "fonttools>=4.22.0",
    "kiwisolver>=1.0.1",
    "packaging>=20.0",
    "pillow>=6.2.0",
    "pyparsing>=2.3.1",
    "python-dateutil>=2.7",
    "importlib-resources>=3.2.0",
)

# 底模下载清单（见 README 与 so-vits-svc 官方说明）
# HuggingFace 在国内常连不上，统一走「镜像优先 + 官方回退」。
HF_PATH_CONTENTVEC = "/lj1995/VoiceConversionWebUI/resolve/main/hubert_base.pt"
# GitHub Release 直链（在国内也常超时，故附带 ghproxy 镜像回退）
NSF_HIFIGAN_GH = (
    "https://github.com/openvpi/vocoders/releases/download/"
    "nsf-hifigan-v1/nsf_hifigan_20221211.zip"
)
RMVPE_GH = "https://github.com/yxlllc/RMVPE/releases/download/230917/rmvpe.zip"

# 镜像主机（按顺序尝试；可用 XB_HF_MIRROR / HF_ENDPOINT / XB_GH_MIRROR 覆盖）
HF_HOSTS = [
    HF_MIRROR,
    "https://huggingface.co",
]
GH_PROXIES = [
    "",  # 直连优先
    os.environ.get("XB_GH_MIRROR", "https://ghfast.top").rstrip("/") + "/",
    "https://mirror.ghproxy.com/",
]

UVR_MODEL_NAMES = ["5_HP-Karaoke-UVR.pth", "UVR-DeEcho-DeReverb.pth"]

# audio-separator 启动加载模型前会联网拉取这几个 JSON（模型清单与按哈希匹配的参数表），
# 国内访问 raw.githubusercontent.com 常超时。预先放进模型目录即可完全离线
# （audio-separator 的 download_file_if_not_exists 检测到本地已存在就跳过下载）。
UVR_SUPPORT_FILES = [
    "download_checks.json",
    "vr_model_data.json",
    "mdx_model_data.json",
]
# 这些 JSON 在 GitHub 上的相对路径（自带缺失时回退联网下载，走镜像优先）
UVR_SUPPORT_GH = {
    "download_checks.json": "filelists/download_checks.json",
    "vr_model_data.json": "vr_model_data/model_data_new.json",
    "mdx_model_data.json": "mdx_model_data/model_data_new.json",
}
UVR_DATA_RAW_PREFIX = "https://raw.githubusercontent.com/TRvlvr/application_data/main/"

# All application, engine and plugin environments use CPython 3.12.
PYTHON_FOR_ENGINES = "3.12"
PYTHON_FOR_SVC = "3.12"
PYTHON_FOR_RVC = "3.12"
# CUDA126/CUDA128 同样使用 3.12；现代 torch 有完整 cp312 wheels。
PYTHON_FOR_SVC_BLACKWELL = "3.12"
PYTHON_FOR_RVC_BLACKWELL = "3.12"

# 官方 RVC 推理栈（内置 engines/rvc）在独立环境里只缺这些运行时依赖。
# 不再安装第三方 rvc-python：模型代码已随程序分发，这里只装 fairseq HuBERT、
# RMVPE、FAISS 检索和 F0 提取所需的库。
RVC_INFERENCE_DEPS = (
    "fairseq-fixed==0.12.3.1",
    "faiss-cpu>=1.8.0,<2",
    "pyworld>=0.3.4,<0.4",
    "torchcrepe>=0.0.20,<0.1",
    "praat-parselmouth>=0.4.2",
    "av>=12,<20",
    "librosa>=0.10.2,<0.11",
    "soundfile>=0.12.1",
    "numpy>=1.26.4,<2",
    "scipy>=1.13,<2",
)

# The core UVR/SeedVC/DDSP consolidation remains opt-in because their pinned
# NumPy/protobuf sets can conflict.  ROCm SVC/RVC/Vocal use one compatible
# Torch 2.13/ROCm 10 stack, so that smaller shared environment is enabled by
# default for the ROCm installer.
CONSOLIDATED_RUNTIME = False
ROCM_SHARED_RUNTIME = False
CONSOLIDATED_STACK = ""
CORE_COMPONENTS = {"uvr", "seedvc", "ddsp"}
SVC_COMPONENTS = {"svc", "rvc", "vocal"}
CORE_VENV_REUSED = False
CORE_CONSTRAINTS: Path | None = None
CORE_COMPAT_WHEEL: Path | None = None
CORE_PROFILE: dict | None = None
CORE_PROFILE_PINS: dict[str, str] = {}
CORE_PROFILE_WHEEL_DIRS: tuple[Path, ...] = ()
CORE_COMPAT_WHEEL_DIRS: tuple[Path, ...] = ()
# Experimental, locally tested candidate. Never applied to isolated runtimes.
CORE_COMPAT_PACKAGES = (
    "numpy==2.2.6", "protobuf==7.36.0", "tensorboardX==2.6.5",
    "tensorboard==2.20.0", "onnx-weekly==1.23.0.dev20260831",
)


def _core_requirement_overrides(component: str) -> dict[str, str]:
    overrides = dict(DDSP_REQ_OVERRIDES) if component == "ddsp" else {}
    if CONSOLIDATED_RUNTIME and CORE_COMPAT_WHEEL is not None:
        overrides["numpy"] = "numpy==2.2.6"
    return overrides


def _recipe_module():
    # Load the sibling file even when embedded/imported outside the repo root.
    # Do not rely on another test or caller having modified sys.path.
    spec = importlib.util.spec_from_file_location("xb_installer_core_recipe", Path(__file__).with_name("core_recipe.py"))
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载安装配方 core_recipe.py")
    recipe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recipe)
    return recipe


def _configure_core_profile(name: str | None) -> None:
    global CORE_PROFILE, CORE_PROFILE_PINS, CORE_COMPAT_WHEEL, CORE_PROFILE_WHEEL_DIRS
    global CORE_COMPAT_WHEEL_DIRS
    CORE_PROFILE, CORE_PROFILE_PINS = None, {}
    CORE_PROFILE_WHEEL_DIRS = ()
    CORE_COMPAT_WHEEL_DIRS = ()
    if name is None:
        return
    recipe = _recipe_module()
    profile, pins = recipe.load_profile()
    if name != profile["id"]:
        raise ValueError("Unknown core profile")
    artifacts = recipe.verify_artifacts(ROOT, profile, {"candidate", "compat"})
    CORE_COMPAT_WHEEL = recipe.contained(ROOT, profile["compatibility_wheel"])
    CORE_PROFILE_WHEEL_DIRS = tuple(dict.fromkeys(path.parent for path in artifacts))
    CORE_PROFILE, CORE_PROFILE_PINS = profile, pins


def _validate_core_compat_wheel(path: Path) -> None:
    from email.parser import Parser

    with zipfile.ZipFile(path) as wheel:
        metadata = Parser().parsestr(wheel.read(
            "descript_audiotools-0.7.2+xb1.dist-info/METADATA").decode("utf-8"))
    required = metadata.get_all("Requires-Dist", [])
    if (metadata.get("Name") != "descript-audiotools" or metadata.get("Version") != "0.7.2+xb1"
            or "protobuf ==7.36.0" not in required or "tensorboard ==2.20.0" not in required):
        raise ValueError("AudioTools 兼容 wheel 不匹配已验证的实验配方")


def _configure_core_compatibility_materials() -> None:
    """Verify and activate candidate/compat wheels without claiming a cu128 profile."""
    global CORE_COMPAT_WHEEL, CORE_COMPAT_WHEEL_DIRS

    recipe = _recipe_module()
    profile, pins = recipe.load_profile()
    expected = {
        name.lower().replace("_", "-"): version
        for requirement in CORE_COMPAT_PACKAGES
        for name, version in (requirement.split("==", 1),)
    }
    drifted = sorted(
        name for name, version in expected.items() if pins.get(name) != version
    )
    if drifted:
        raise ValueError("共享兼容材料与固定配方版本不一致：" + ", ".join(drifted))

    artifacts = recipe.verify_artifacts(ROOT, profile, {"candidate", "compat"})
    compatibility_wheel = recipe.contained(ROOT, profile["compatibility_wheel"])
    try:
        _validate_core_compat_wheel(compatibility_wheel)
    except zipfile.BadZipFile as exc:
        raise ValueError(f"AudioTools 兼容 wheel 已损坏：{compatibility_wheel}") from exc
    CORE_COMPAT_WHEEL = compatibility_wheel
    CORE_COMPAT_WHEEL_DIRS = tuple(dict.fromkeys(path.parent for path in artifacts))


def _core_recipe_find_links() -> list[Path]:
    """Return verified local candidate/compat directories for shared core installs."""
    directories = [*CORE_PROFILE_WHEEL_DIRS, *CORE_COMPAT_WHEEL_DIRS]
    if CORE_COMPAT_WHEEL is not None:
        directories.append(CORE_COMPAT_WHEEL.parent)
    return list(dict.fromkeys(directories))


def _configure_runtime_layout(*, consolidated: bool, gpu_stack: str) -> None:
    """Select the environment layout used by installation steps."""
    global CONSOLIDATED_RUNTIME, CONSOLIDATED_STACK, CORE_VENV, CORE_VENV_REUSED, ROCM_SHARED_RUNTIME
    global SVC_VENV, RVC_VENV, VOCAL_VENV
    ROCM_SHARED_RUNTIME = gpu_stack == ROCM_STACK
    CONSOLIDATED_RUNTIME = bool(consolidated and gpu_stack in {"cpu", "cu126", "cu128"})
    CONSOLIDATED_STACK = gpu_stack if CONSOLIDATED_RUNTIME else ""
    CORE_VENV_REUSED = False
    # NVIDIA modern stacks use two shared environments.  The legacy paths are
    # retained for the non-consolidated CPU/DirectML compatibility mode.
    if (CONSOLIDATED_RUNTIME and gpu_stack in {"cu126", "cu128"}) or ROCM_SHARED_RUNTIME:
        SVC_VENV = RUNTIMES_DIR / f"svc-{gpu_stack}"
        RVC_VENV = SVC_VENV
        VOCAL_VENV = SVC_VENV
    else:
        SVC_VENV = ROOT / ".venv-svc"
        RVC_VENV = ROOT / (".venv-rvc-directml" if gpu_stack == "directml" else ".venv-rvc")
        VOCAL_VENV = ROOT / ".venv-vocal"
    if CONSOLIDATED_RUNTIME:
        # Candidate only: the preflight and post-install checks below must pass
        # before this directory can be advertised as a shared runtime.
        existing_uvr = venv_python(UVR_VENV)
        if _path_exists(existing_uvr) and _python_minor_version(existing_uvr) == PYTHON_FOR_ENGINES:
            CORE_VENV = UVR_VENV
            CORE_VENV_REUSED = True
        else:
            CORE_VENV = RUNTIMES_DIR / f"core-{gpu_stack}"


def runtime_venv(component: str, legacy: Path) -> Path:
    """Return the selected venv path for an installer component."""
    if CONSOLIDATED_RUNTIME and component in CORE_COMPONENTS:
        return CORE_VENV
    if (CONSOLIDATED_RUNTIME or ROCM_SHARED_RUNTIME) and component in SVC_COMPONENTS:
        return SVC_VENV
    return legacy


def update_runtime_manifest_routes(
    gpu_stack: str,
    routes: dict[str, Path],
    *,
    layout: str | None = None,
) -> None:
    """Atomically merge validated interpreter routes into ``runtime.json``."""
    relative_routes: dict[str, str] = {}
    for component, python in routes.items():
        if not python.is_file():
            raise RuntimeError(f"{component} 运行时缺少 Python，未更新 runtime.json")
        try:
            relative = python.relative_to(ROOT)
        except ValueError as exc:
            raise RuntimeError(f"{component} 运行时不在安装目录内，拒绝写入 runtime.json") from exc
        relative_routes[component] = str(relative).replace("\\", "/")

    payload = {}
    if RUNTIME_MANIFEST.exists():
        payload = json.loads(RUNTIME_MANIFEST.read_text(encoding="utf-8-sig"))
        if not isinstance(payload, dict) or payload.get("version") != 1 or not isinstance(payload.get("python", {}), dict):
            raise RuntimeError("runtime.json 格式无效，拒绝覆盖")
    payload["version"] = 1
    payload["stack"] = gpu_stack
    payload["layout"] = layout or payload.get("layout") or "routed"
    payload["python"] = {**payload.get("python", {}), **relative_routes}
    if CORE_COMPAT_WHEEL is not None:
        payload["compatibility"] = {"experimental": True, "profile": "numpy2-protobuf7-xb1"}
    if CORE_PROFILE is not None:
        payload["compatibility"].update({"profile": CORE_PROFILE["id"],
                                         "lock_sha256": CORE_PROFILE["lock_sha256"]})
    RUNTIME_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=RUNTIME_MANIFEST.parent,
                                     prefix="runtime-", suffix=".json.tmp", delete=False) as handle:
        temporary = Path(handle.name)
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    try:
        temporary.replace(RUNTIME_MANIFEST)
    finally:
        temporary.unlink(missing_ok=True)


def write_runtime_manifest(gpu_stack: str, installed: set[str]) -> None:
    """Persist relative interpreter paths so the app can discover shared envs."""
    if not CONSOLIDATED_RUNTIME:
        return
    ready = set()
    for group in (CORE_COMPONENTS, SVC_COMPONENTS):
        if group.issubset(installed):
            ready.update(group)
    if not ready:
        return
    components = {
        component: venv_python(runtime_venv(component, Path(f".venv-{component}")))
        for component in sorted(ready)
    }
    update_runtime_manifest_routes(gpu_stack, components, layout="consolidated")


def write_rocm_shared_runtime_manifest(gpu_stack: str, installed: set[str]) -> None:
    """Persist the compact ROCm SVC/RVC/Vocal shared environment routes."""
    if not ROCM_SHARED_RUNTIME or not SVC_COMPONENTS.issubset(installed):
        return
    components = {
        component: venv_python(runtime_venv(component, Path(f".venv-{component}")))
        for component in sorted(SVC_COMPONENTS)
    }
    update_runtime_manifest_routes(gpu_stack, components, layout="rocm-shared")


def cleanup_rocm_legacy_runtimes(installed: set[str]) -> None:
    """Remove superseded ROCm per-component environments after migration.

    The cleanup is deliberately gated on all three compatible components being
    installed in the shared environment.  It only touches the exact legacy
    directories under the selected installation root and never removes the
    shared runtime itself.
    """
    if not ROCM_SHARED_RUNTIME or not SVC_COMPONENTS.issubset(installed):
        return
    shared = SVC_VENV.resolve()
    for component in sorted(SVC_COMPONENTS):
        legacy = (ROOT / f".venv-{component}").resolve()
        if legacy == shared or legacy.parent != ROOT.resolve():
            continue
        # ``.venv-rvc`` is also the legacy location of the independent
        # torch-directml build. Never remove it during a ROCm migration; the
        # primary ROCm route lives under runtimes/svc-rocm10 now.
        if component == "rvc":
            continue
        if not legacy.exists():
            continue
        try:
            shutil.rmtree(legacy)
            print(c("g", f"已清理旧 ROCm 环境：{legacy.name}"))
        except OSError as exc:
            # A locked file should not invalidate an otherwise usable install.
            print(c("y", f"旧 ROCm 环境未能完全清理（可手动删除 {legacy}）：{exc}"))


def _shared_torch_specs(gpu_stack: str) -> list[str]:
    if gpu_stack == "cu128":
        versions = (TORCH_BLACKWELL_VER, TORCHAUDIO_BLACKWELL_VER, TORCHVISION_BLACKWELL_VER)
        suffix = "cu128"
    elif gpu_stack == "cu126":
        versions = (TORCH_PREBLACKWELL_VER, TORCHAUDIO_PREBLACKWELL_VER, TORCHVISION_PREBLACKWELL_VER)
        suffix = "cu126"
    elif gpu_stack == "cpu":
        versions = ("2.5.1", "2.5.1", "0.20.1")
        suffix = "cpu"
    else:
        raise RuntimeError("共享环境暂不支持此设备栈")
    if suffix == "cpu":
        return [f"{name}=={version}" for name, version in
                zip(("torch", "torchaudio", "torchvision"), versions)]
    return [f"{name}=={version}+{suffix}" for name, version in
            zip(("torch", "torchaudio", "torchvision"), versions)]


def _modern_cuda_stack(gpu_stack: str) -> bool:
    return gpu_stack in {"cu126", "cu128"}


def _modern_torch_specs(gpu_stack: str, *, include_vision: bool = False) -> list[str]:
    if gpu_stack == ROCM_STACK:
        values = [f"torch[device-all]=={TORCH_ROCM_VER}", f"torchaudio=={TORCHAUDIO_ROCM_VER}"]
        if include_vision:
            values.append(f"torchvision[device-all]=={TORCHVISION_ROCM_VER}")
        return values
    if gpu_stack == "cu128":
        values = [f"torch=={TORCH_BLACKWELL_VER}", f"torchaudio=={TORCHAUDIO_BLACKWELL_VER}"]
        vision = f"torchvision=={TORCHVISION_BLACKWELL_VER}"
    elif gpu_stack == "cu126":
        values = [f"torch=={TORCH_PREBLACKWELL_VER}", f"torchaudio=={TORCHAUDIO_PREBLACKWELL_VER}"]
        vision = f"torchvision=={TORCHVISION_PREBLACKWELL_VER}"
    else:
        raise RuntimeError(f"不是现代 CUDA 栈：{gpu_stack}")
    if include_vision:
        values.append(vision)
    return values


def _modern_torch_index(gpu_stack: str) -> str:
    if gpu_stack == ROCM_STACK:
        return TORCH_ROCM_INDEX
    if gpu_stack == "cu128":
        return TORCH_BLACKWELL_INDEX
    if gpu_stack == "cu126":
        return TORCH_PREBLACKWELL_INDEX
    raise RuntimeError(f"不是现代 CUDA 栈：{gpu_stack}")


def _rocm_constraints() -> tuple[str, ...]:
    # pip constraints cannot contain extras; the installation specs retain them.
    return (f"torch=={TORCH_ROCM_VER}", f"torchaudio=={TORCHAUDIO_ROCM_VER}",
            f"torchvision=={TORCHVISION_ROCM_VER}")


def _preflight_consolidated_runtime(uv: str, selected: set[str], gpu_stack: str) -> None:
    """Resolve the entire group without installing anything or fetching models."""
    global CORE_CONSTRAINTS
    CORE_CONSTRAINTS = None
    if not CONSOLIDATED_RUNTIME or not selected.intersection(CORE_COMPONENTS):
        return
    if not CORE_COMPONENTS.issubset(selected):
        raise RuntimeError("共享环境必须一起验证：--only uvr seedvc ddsp；不允许部分安装后切换路由")
    sources = (engine_requirements_path("seedvc"), engine_requirements_path("ddsp"))
    if any(not source.is_file() for source in sources):
        raise RuntimeError("缺少 SeedVC/DDSP 依赖清单；请确认安装器携带 install/engine-requirements")
    compatibility = []
    if CORE_COMPAT_WHEEL is not None:
        if gpu_stack not in {"cu126", "cu128"}:
            raise RuntimeError("NumPy 2/protobuf 7 共享配方目前仅用于 NVIDIA cu126/cu128")
        _validate_core_compat_wheel(CORE_COMPAT_WHEEL)
        compatibility = [*CORE_COMPAT_PACKAGES, f"descript-audiotools @ {CORE_COMPAT_WHEEL.resolve().as_uri()}"]
    scratch = ROOT / ".tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    # Stage inputs separately and adopt only a successfully compiled lock.
    with tempfile.TemporaryDirectory(prefix="core-preflight-", dir=scratch) as work:
        stage = Path(work)
        seed_req = _filter_requirements(sources[0], extra_deny=SEEDVC_REQ_DENY,
                                       overrides=_core_requirement_overrides("seedvc"),
                                       output=stage / "seedvc.txt")
        ddsp_req = _filter_requirements(sources[1], extra_deny=DDSP_REQ_DENY,
                                       overrides=_core_requirement_overrides("ddsp"), output=stage / "ddsp.txt")
        extra = "cpu" if gpu_stack == "cpu" else "gpu"
        requirements = stage / "core.in"
        requirements.write_text("\n".join([
            f"audio-separator[{extra}]=={AUDIO_SEPARATOR_VER}",
            "setuptools<81", "wheel", *_shared_torch_specs(gpu_stack),
            *compatibility,
            *[f"{name}=={version}" for name, version in CORE_PROFILE_PINS.items()
              if name != "descript-audiotools"],
            seed_req.read_text(encoding="utf-8"), ddsp_req.read_text(encoding="utf-8"),
        ]) + "\n", encoding="utf-8")
        locked = stage / "core.txt"
        index = {
            "cpu": TORCH_CPU_INDEX,
            "cu126": TORCH_PREBLACKWELL_INDEX,
            "cu128": TORCH_BLACKWELL_INDEX,
        }[gpu_stack]
        directories = []
        for component in sorted(CORE_COMPONENTS):
            directories.extend(_wheelhouse_dirs(component=component, gpu_stack=gpu_stack, python_version="3.12"))
        # Do not let the Torch index shadow unrelated PyPI packages (e.g.
        # setuptools/packaging). uv's backend routing is package-specific.
        indices = (pypi_index_args(use_mirror=False) + ["--torch-backend", "cu128"]
                   if CORE_PROFILE is not None else pypi_index_args(index, use_mirror=False))
        if directories and _wheelhouse_strict():
            indices = ["--no-index"]
            for directory in dict.fromkeys(directories):
                indices.extend(["--find-links", str(directory)])
        # The fixed profile keeps its candidate pins and compatibility wheels
        # outside the generated component wheelhouse. Include both verified
        # directories without allowing source builds or network fallback.
        for directory in _core_recipe_find_links():
            indices.extend(["--find-links", str(directory)])
        resolver_python = python_spec_for_venv(uv, "3.12")
        if resolver_python == "3.12":
            raise RuntimeError("共享依赖预检未找到可验证的 Python 3.12 真实路径；拒绝让 uv 扫描托管 Junction")
        command = uv_cmd(uv, "pip", "compile", str(requirements), "--python", resolver_python,
                         "--python-version", "3.12",
                         "--python-platform", "windows", "--no-python-downloads", "--no-build",
                         "--output-file", str(locked), *indices)
        # Compilation may retrieve package metadata, but never installs into
        # the venv. Do not retry resolution failures using --reinstall.
        try:
            run(command)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError("共享依赖整体解析失败，未安装任何包，请查看上方解析/网络错误；不会通过重装或忽略约束继续") from exc
        if CORE_PROFILE is not None:
            _recipe_module().verify_resolution(locked, CORE_PROFILE_PINS)
        destination = scratch / f"core-{gpu_stack}.constraints.txt"
        shutil.copyfile(locked, destination)
        CORE_CONSTRAINTS = destination


def _guard_shared_runtime_repair(selected: set[str]) -> None:
    """Don't repair one legacy path that currently hosts several components."""
    if CONSOLIDATED_RUNTIME or not selected.intersection(CORE_COMPONENTS) or not RUNTIME_MANIFEST.exists():
        return
    payload = json.loads(RUNTIME_MANIFEST.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict) or payload.get("version") != 1:
        raise RuntimeError("runtime.json 格式无效，拒绝修改运行时")
    mapping = payload.get("python", {})
    if not isinstance(mapping, dict):
        raise RuntimeError("runtime.json 格式无效，拒绝修改运行时")
    targets: dict[Path, set[str]] = {}
    for component, raw in mapping.items():
        if not isinstance(raw, str):
            continue
        path = Path(raw)
        path = path if path.is_absolute() else ROOT / path
        targets.setdefault(path.resolve(), set()).add(component)
    for component in selected.intersection(CORE_COMPONENTS):
        path = venv_python(ROOT / f".venv-{component}").resolve()
        shares_route = any(component in components and len(components) > 1
                           for components in targets.values())
        if shares_route or len(targets.get(path, set())) > 1:
            raise RuntimeError(f"{component} 的解释器路由与其他组件共用；不能单独修复 {component}，请先检查/拆分 runtime.json 路由")


def _runtime_lockers(venv: Path) -> list[str]:
    """Return Windows processes currently loading binaries from a runtime.

    Reinstalling Torch while a worker still has HIP/MIOpen DLLs loaded leaves
    a half-uninstalled environment. ``uv`` cannot repair that state because
    Windows refuses to remove the locked DLL. Report the owning process before
    any package mutation so the user can close the app and retry.
    """
    if os.name != "nt":
        return []
    site = venv / "Lib" / "site-packages"
    if not site.exists():
        return []
    modules = {
        "torch.dll",
        "torch_hip.dll",
        "amdhip64_7.dll",
        "amd_comgr.dll",
        "MIOpen.dll",
    }
    found: dict[str, set[str]] = {}
    for module in sorted(modules):
        try:
            result = subprocess.run(
                ["tasklist", "/m", module, "/fo", "csv", "/nh"],
                capture_output=True,
                text=True,
                encoding="mbcs",
                errors="replace",
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        for raw in result.stdout.splitlines():
            fields = re.findall(r'"([^"]*)"', raw)
            if len(fields) >= 2 and fields[1].isdigit():
                found.setdefault(fields[1], set()).add(module)
    return [
        f"PID {pid} ({', '.join(sorted(modules_used))})"
        for pid, modules_used in sorted(found.items())
        if int(pid) != os.getpid()
    ]


def _guard_runtime_mutation(venv: Path, selected: set[str], gpu_stack: str) -> None:
    """Refuse shared-runtime mutation while its GPU DLLs are in use."""
    if gpu_stack != ROCM_STACK or not selected.intersection(SVC_COMPONENTS):
        return
    lockers = _runtime_lockers(venv)
    if lockers:
        joined = "; ".join(lockers[:8])
        suffix = "；其余进程已省略" if len(lockers) > 8 else ""
        raise RuntimeError(
            f"ROCm 共享环境正在被运行中的进程使用（{joined}{suffix}）。"
            "请先完全退出 XB-SVCB、RVC/SVC worker 和 Python 进程，再重试安装；"
            "安装器不会在 DLL 被占用时强制覆盖环境。"
        )


def _svc_python_for_stack(gpu_stack: str) -> str:
    if gpu_stack == "directml":
        return PYTHON_FOR_ENGINES
    if gpu_stack in {"cu126", "cu128"}:
        return PYTHON_FOR_SVC_BLACKWELL
    return PYTHON_FOR_SVC


def _rvc_python_for_stack(gpu_stack: str) -> str:
    if gpu_stack == "directml":
        return PYTHON_FOR_ENGINES
    if gpu_stack in {"cu126", "cu128"}:
        return PYTHON_FOR_RVC_BLACKWELL
    return PYTHON_FOR_RVC

# so-vits-svc requirements 里只服务 WebUI / 实时变声 / ONNX 导出、推理用不到，
# 且在 Windows 上常因缺少预编译包而现场编译失败的包，安装时一并剔除：
#   playsound 1.3.0 ── 新版 pip 构建取不到源码而失败（仅播放用）
#   gradio          ── 自带 WebUI，本应用有自己的界面
#   pyaudio/sounddevice ── 实时麦克风/扬声器 I/O，文件翻唱用不到，且常需 PortAudio 编译
#   onnxsim/onnxoptimizer ── 仅 ONNX 模型导出用，需 C++ 编译
REQ_DENYLIST = {
    "playsound",
    "gradio",
    "pyaudio",
    "sounddevice",
    "onnxsim",
    "onnxoptimizer",
}

# ---- 终端着色（Windows 终端默认支持 ANSI）----
_C = {"g": "\033[32m", "y": "\033[33m", "r": "\033[31m", "b": "\033[36m", "0": "\033[0m"}
_COLOR_ENABLED = os.environ.get("XB_FROM_INSTALLER") != "1" and os.environ.get("NO_COLOR") is None


def c(tag: str, text: str) -> str:
    if not _COLOR_ENABLED:
        return text
    return f"{_C.get(tag, '')}{text}{_C['0']}"


def hr(title: str) -> None:
    print("\n" + c("b", "=" * 64))
    print(c("b", f"  {title}"))
    print(c("b", "=" * 64))


def run(cmd: list[str], cwd: Path | None = None, env: dict | None = None) -> None:
    """执行子命令并把输出实时打印；失败抛出 CalledProcessError。"""
    print(c("y", "$ " + " ".join(str(x) for x in cmd)))
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=full_env, check=True)


def check_runtime_dependencies(uv: str, py: str) -> None:
    """Keep uv's dependency conflicts in the installer's failure message."""
    cmd = uv_cmd(uv, "pip", "check", "--python", py)
    print(c("y", "$ " + " ".join(cmd)))
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    details = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    if result.returncode:
        raise RuntimeError(f"运行时依赖检查失败：\n{details or f'uv pip check exit {result.returncode}'}")
    if details:
        print(details)


def pypi_index_args(
    index: str | None = None,
    *,
    use_mirror: bool = True,
) -> list[str]:
    """Return uv index args. Torch installs pass their own PyTorch index."""
    args: list[str] = []
    if index:
        args += ["--index", index]
    if use_mirror and PYPI_MIRROR and PYPI_MIRROR != PYPI_FALLBACK_INDEX:
        args += ["--index", PYPI_MIRROR]
    args += ["--default-index", PYPI_FALLBACK_INDEX]
    return args


def _truthy_env(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"", "0", "false", "no", "off"}


def _wheelhouse_root() -> Path | None:
    raw = os.environ.get("XB_WHEELHOUSE")
    root = Path(raw).expanduser() if raw else ASSETS_WHEELS_DIR
    return root if root.exists() else None


def _dir_has_wheels(path: Path) -> bool:
    try:
        return path.is_dir() and any(path.glob("*.whl"))
    except OSError:
        return False


def _wheel_py_tag(python_version: str | None) -> str | None:
    if not python_version:
        return None
    m = re.match(r"^\s*(\d+)\.(\d+)", python_version)
    if not m:
        return None
    return f"py{m.group(1)}{m.group(2)}"


def _wheelhouse_strict() -> bool:
    # 安装包内已有 wheelhouse 时默认走离线 whl；源码开发环境未准备 wheelhouse 时仍可联网。
    return _truthy_env("XB_WHEELHOUSE_STRICT", default=True)


def _wheelhouse_dirs(
    *,
    component: str | None = None,
    gpu_stack: str | None = None,
    python_version: str | None = None,
) -> list[Path]:
    root = _wheelhouse_root()
    py_tag = _wheel_py_tag(python_version)
    stack = (gpu_stack or "").strip().lower()
    comp = (component or "").strip().lower()
    if root is None:
        return []

    candidates: list[Path] = []
    if comp:
        candidates += [root / comp / "common"]
        if py_tag:
            candidates += [root / comp / py_tag / "common"]
            if stack:
                candidates.append(root / comp / py_tag / stack)
        if stack:
            candidates.append(root / comp / stack)
            if py_tag:
                candidates.append(root / comp / stack / py_tag)
        if py_tag:
            candidates.append(root / comp / py_tag)
        candidates.append(root / comp)
    if py_tag:
        candidates += [root / py_tag / "common"]
        if stack:
            candidates.append(root / py_tag / stack)
    if stack:
        candidates.append(root / stack)
    candidates.append(root / "common")

    found: list[Path] = []
    seen: set[Path] = set()
    for path in candidates:
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path
        if resolved in seen or not _dir_has_wheels(path):
            continue
        seen.add(resolved)
        found.append(path)
    return found


def _wheelhouse_args(
    *,
    component: str | None = None,
    gpu_stack: str | None = None,
    python_version: str | None = None,
) -> list[str]:
    dirs = _wheelhouse_dirs(
        component=component,
        gpu_stack=gpu_stack,
        python_version=python_version,
    )
    if not dirs:
        return []
    args = ["--no-index", "--no-build"]
    for directory in dirs:
        args += ["--find-links", str(directory)]
    return args


def _normalized_dist_name(name: str) -> str:
    """Normalize a distribution name as specified by the wheel metadata rules."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _find_wheel_for_package(package: str, directories: list[Path]) -> Path | None:
    normalized = _normalized_dist_name(package)
    for directory in directories:
        try:
            wheels = sorted(directory.glob("*.whl"), key=lambda item: item.name.lower())
        except OSError:
            continue
        for wheel in wheels:
            prefix = wheel.name.split("-", 1)[0]
            if _normalized_dist_name(prefix) == normalized:
                return wheel
    return None


def _repair_broken_wheel_metadata(
    venv_dir: Path,
    packages: tuple[str, ...],
    *,
    component: str,
    gpu_stack: str,
    python_version: str,
) -> list[str]:
    """Restore interrupted wheel installs without replacing locked binaries.

    uv reads every installed ``*.dist-info/METADATA`` before resolving a new
    request. An interrupted install can leave the package files intact while
    that metadata file is absent, causing uv to enter a reinstall path which
    may fail to replace a DLL still loaded by the running application.
    """
    site_packages = venv_dir / "Lib" / "site-packages"
    if not site_packages.is_dir():
        candidates = sorted(venv_dir.glob("lib/python*/site-packages"))
        site_packages = candidates[0] if candidates else site_packages
    if not site_packages.is_dir():
        return []

    directories = _wheelhouse_dirs(
        component=component,
        gpu_stack=gpu_stack,
        python_version=python_version,
    )
    repaired: list[str] = []
    for package in packages:
        normalized = _normalized_dist_name(package)
        try:
            dist_infos = sorted(
                (
                    path
                    for path in site_packages.glob("*.dist-info")
                    if _normalized_dist_name(
                        path.name.removesuffix(".dist-info").rsplit("-", 1)[0]
                    )
                    == normalized
                ),
                key=lambda item: item.name.lower(),
            )
        except OSError:
            continue
        for dist_info in dist_infos:
            try:
                missing = []
                for filename in ("METADATA", "WHEEL", "RECORD"):
                    target = dist_info / filename
                    if not target.is_file() or target.stat().st_size == 0:
                        missing.append(filename)
                if not missing:
                    continue
            except OSError:
                continue

            wheel = _find_wheel_for_package(package, directories)
            if wheel is None:
                print(c("y", f"    {package} 元数据损坏且 wheelhouse 中无匹配轮子，将重新安装 …"))
                shutil.rmtree(dist_info, ignore_errors=True)
                continue

            try:
                with zipfile.ZipFile(wheel) as archive:
                    members = {
                        Path(member).name.upper(): member
                        for member in archive.namelist()
                        if ".dist-info/" in member
                    }
                    for filename in ("METADATA", "WHEEL", "RECORD", "INSTALLER"):
                        target = dist_info / filename
                        if (
                            filename not in members
                            or (target.is_file() and target.stat().st_size > 0)
                        ):
                            continue
                        target.write_bytes(archive.read(members[filename]))
            except (OSError, KeyError, zipfile.BadZipFile) as exc:
                print(c("y", f"    {package} wheel 元数据修复失败：{exc}"))
                continue

            metadata = dist_info / "METADATA"
            if metadata.is_file() and metadata.stat().st_size > 0:
                repaired.append(package)
                print(c("y", f"    已修复 {package} 的中断安装元数据，跳过 DLL 重装"))
    return repaired


def _uv_bootstrap_wheelhouse_args() -> list[str]:
    root = _wheelhouse_root()
    if root is None:
        return []
    dirs = [root / "bootstrap", root / "common"]
    found = [path for path in dirs if _dir_has_wheels(path)]
    if not found:
        return []
    args = ["--no-index"]
    for directory in found:
        args += ["--find-links", str(directory)]
    return args


def warn_pypi_fallback() -> None:
    print(c("y", f"    PyPI mirror failed; retrying with fallback PyPI mirror: {PYPI_FALLBACK_INDEX}"))


def venv_python(venv_dir: Path) -> Path:
    return (
        venv_dir / "Scripts" / "python.exe"
        if os.name == "nt"
        else venv_dir / "bin" / "python"
    )


def _decode_console_output(raw: bytes | None) -> str:
    """Decode a console tool's output without trusting the process locale.

    The launchers switch the console to UTF-8 (``chcp 65001``), so tools such as
    ``where``/``py``/``nvidia-smi`` emit UTF-8 bytes while ``text=True`` would
    decode them with the ANSI code page.  On Chinese Windows that code page is
    GBK, and a profile path like ``C:\\Users\\端木雪堂\\...`` cannot be decoded:
    subprocess' reader thread dies, ``stdout`` silently becomes ``None`` and the
    caller then crashes on ``None.splitlines()``.  Prefer UTF-8, keep the locale
    and ``mbcs`` as fallbacks, and never raise on undecodable bytes.
    """
    if not raw:
        return ""
    if isinstance(raw, str):
        # Some callers (and tests) run subprocess in text mode.
        return raw
    candidates = ("utf-8", locale.getpreferredencoding(False), "mbcs")
    for encoding in dict.fromkeys(candidates):
        try:
            return raw.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def _run_capture(
    cmd: list[str],
    *,
    timeout: float | None,
    env: dict | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a helper and decode its output with :func:`_decode_console_output`."""
    completed = subprocess.run(cmd, capture_output=True, timeout=timeout, env=env)
    return subprocess.CompletedProcess(
        completed.args,
        completed.returncode,
        _decode_console_output(completed.stdout),
        _decode_console_output(completed.stderr),
    )


def _python_minor_version(py: Path) -> str | None:
    """Return a Python executable's major.minor version, or None if unusable."""
    try:
        out = _run_capture(
            [str(py), "-c", "import sys;print('%d.%d'%sys.version_info[:2])"],
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    ver = (out.stdout or "").strip()
    return ver if re.match(r"^\d+\.\d+$", ver) else None


def _path_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _resolved_file_path(path: Path) -> Path | None:
    """Return a concrete file path with Windows Junctions/symlinks expanded."""
    try:
        resolved = path.resolve(strict=True)
    except OSError:
        return None
    return resolved if resolved.is_file() else None


def _path_exists(path: Path) -> bool:
    try:
        return path.exists()
    except OSError:
        return False


def _python_launcher_path(python_version: str) -> str | None:
    if os.name != "nt":
        return None
    try:
        out = _run_capture(
            [
                "py",
                f"-{python_version}",
                "-c",
                "import sys;print(sys.executable)",
            ],
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return (out.stdout or "").strip() or None


def _where_python_paths() -> list[str]:
    found = shutil.which("python")
    try:
        out = _run_capture(
            ["where", "python"] if os.name == "nt" else ["which", "-a", "python"],
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return [found] if found else []
    values = [
        line.strip()
        for line in (out.stdout or "").splitlines()
        if out.returncode == 0 and line.strip()
    ]
    if found:
        values.insert(0, found)
    return values


def _candidate_python_paths(python_version: str | None = None) -> list[Path]:
    launcher = _python_launcher_path(python_version) if python_version else None
    raw_candidates = [
        os.environ.get("XB_PYTHON_312_EXE"),
        os.environ.get("XB_PYTHON_EXE"),
        (
            str(Path(os.environ["XB_PYTHON_DIR"]) / "python.exe")
            if os.environ.get("XB_PYTHON_DIR")
            else None
        ),
        launcher,
        os.environ.get("LocalAppData") and str(
            Path(os.environ["LocalAppData"]) / "Programs" / "Python" / "Python312" / "python.exe"
        ),
        sys.executable,
        *_where_python_paths(),
    ]
    paths: list[Path] = []
    seen: set[str] = set()
    for raw in raw_candidates:
        if not raw:
            continue
        path = Path(raw).expanduser()
        key = os.path.normcase(str(path))
        if key in seen:
            continue
        seen.add(key)
        paths.append(path)
    return paths


def python_spec_for_venv(uv: str, python_version: str) -> str:
    """Resolve a real interpreter path before asking uv to create a venv.

    Passing ``3.12`` directly to uv can select a stale generic Junction on
    Windows. Resolve the managed interpreter first and pass its concrete path
    to ``uv venv`` instead.
    """
    requested = _wheel_py_tag(python_version)
    if requested != "py312":
        return python_version
    for path in _candidate_python_paths(python_version):
        resolved = _resolved_file_path(path)
        if resolved is not None and _python_minor_version(resolved) == "3.12":
            return str(resolved)

    find_args = [
        uv,
        "python",
        "find",
        python_version,
        "--managed-python",
        "--no-project",
        "--resolve-links",
    ]
    try:
        found = subprocess.run(
            find_args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if found.returncode == 0:
            path = _resolved_file_path(Path(found.stdout.strip()).expanduser())
            if path is not None and _python_minor_version(path) == "3.12":
                return str(path)
    except (OSError, subprocess.SubprocessError):
        pass
    return python_version


def ensure_venv(uv: str, venv_dir: Path, python_version: str) -> None:
    """Create a venv, rebuilding stale or unreadable environments."""
    py_path = venv_python(venv_dir)
    if _path_exists(py_path):
        ver = _python_minor_version(py_path)
        if ver == python_version:
            return
        print(
            c(
                "y",
                f"    现有 {venv_dir.name} 为 Python {ver or '不可运行/未知'}，需要 {python_version}，重建中 …",
            )
        )
        shutil.rmtree(venv_dir, ignore_errors=True)
    elif _path_exists(venv_dir):
        print(c("y", f"    现有 {venv_dir.name} 不完整，重建中 …"))
        shutil.rmtree(venv_dir, ignore_errors=True)

    spec = python_spec_for_venv(uv, python_version)
    if spec != python_version:
        print(c("g", f"    使用已验证 Python {python_version}: {spec}"))
    run(uv_cmd(uv, "venv", "--python", spec, str(venv_dir)))


# ---------- 环境/前置检查 ----------
def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def _npm_executable() -> str:
    """Resolve npm to an image CreateProcess can launch.

    Windows npm is a ``.cmd`` shim. ``shutil.which("npm")`` finds it, but
    ``subprocess.run(["npm", ...])`` makes CreateProcess append only ``.exe``
    and fails with WinError 2, so always pass the resolved shim path.
    """
    for name in ("npm.cmd", "npm.exe", "npm"):
        found = shutil.which(name)
        if found:
            return found
    return "npm"


def find_nvidia_smi() -> str | None:
    """Locate nvidia-smi even when it is not exposed through PATH."""
    found = shutil.which("nvidia-smi")
    if found:
        return found

    candidates: list[Path] = []
    windir = os.environ.get("SystemRoot") or os.environ.get("WINDIR")
    if windir:
        win = Path(windir)
        candidates += [
            win / "System32" / "nvidia-smi.exe",
            win / "Sysnative" / "nvidia-smi.exe",
        ]
    for root in {os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")}:
        if root:
            candidates.append(Path(root) / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe")

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def detect_gpu_stack() -> str:
    """Return the requested installation stack; runtime probes check usability."""
    smi = find_nvidia_smi()
    caps: list[float] = []
    names = ""
    if smi:
        try:
            subprocess.run([smi], capture_output=True, check=True, timeout=15)
            out = _run_capture(
                [smi, "--query-gpu=compute_cap", "--format=csv,noheader"],
                timeout=15,
            )
            for line in (out.stdout or "").splitlines():
                try:
                    caps.append(float(line.strip()))
                except ValueError:
                    continue
            if any(cap >= 12.0 for cap in caps):
                return "cu128"
        except (OSError, subprocess.SubprocessError):
            pass

        # Some driver versions report an older/placeholder compute capability
        # for Blackwell.  Always query the adapter name as a second signal so
        # an RTX 50xx card cannot accidentally enter the cu126 stack.
        try:
            out = _run_capture(
                [smi, "--query-gpu=name", "--format=csv,noheader"],
                timeout=15,
            )
            names = (out.stdout or "").strip()
            if re.search(r"RTX\s*50\d0", names, flags=re.IGNORECASE):
                return "cu128"
            if names and any(cap >= 5.0 for cap in caps):
                return "cu126"
        except (OSError, subprocess.SubprocessError):
            pass

        if any(cap >= 5.0 for cap in caps):
            return "cu126"

    if os.name == "nt":
        try:
            out = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-Command",
                    "Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=20,
            )
            if re.search(r"\bAMD\b|Radeon", out.stdout, flags=re.IGNORECASE):
                return ROCM_STACK
        except (OSError, subprocess.SubprocessError):
            pass
    return "cpu"


def detect_gpu() -> bool:
    return detect_gpu_stack() != "cpu"


def detect_blackwell() -> bool:
    return detect_gpu_stack() == "cu128"


def _uv_exe_name() -> str:
    return "uv.exe" if os.name == "nt" else "uv"


def _python_script_dirs() -> list[Path]:
    """Return likely script dirs for the Python running this installer."""
    dirs: list[Path] = []
    candidates = [
        Path(sys.executable).parent,
        Path(sys.executable).parent / "Scripts",
    ]
    for scheme in ("nt_user", "posix_user", None):
        try:
            value = sysconfig.get_path("scripts", scheme=scheme) if scheme else sysconfig.get_path("scripts")
        except (KeyError, ValueError):
            continue
        if value:
            candidates.append(Path(value))
    for path in candidates:
        if path not in dirs:
            dirs.append(path)
    return dirs


def _find_local_uv() -> Path | None:
    for scripts in _python_script_dirs():
        exe = scripts / _uv_exe_name()
        if exe.exists():
            return exe
    return None


def _bundled_uv() -> Path | None:
    """Extract the pinned wheelhouse uv executable into this install root."""
    destination = ROOT / ".tmp" / "uv-tools" / _uv_exe_name()
    try:
        if destination.is_file() and destination.stat().st_size > 0:
            return destination
    except OSError:
        pass
    root = _wheelhouse_root()
    if root is None:
        return None
    wheels = sorted((root / "bootstrap").glob("uv-*.whl"), reverse=True)
    if not wheels:
        return None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(wheels[0]) as archive:
            members = [
                name for name in archive.namelist()
                if name.lower().endswith(".data/scripts/" + _uv_exe_name())
            ]
            if len(members) != 1:
                raise RuntimeError(
                    f"uv wheel does not contain exactly one {_uv_exe_name()}: {wheels[0]}"
                )
            temporary = destination.with_suffix(destination.suffix + ".tmp")
            temporary.write_bytes(archive.read(members[0]))
            temporary.replace(destination)
    except (OSError, RuntimeError, zipfile.BadZipFile, KeyError) as exc:
        if _wheelhouse_strict():
            raise RuntimeError(f"无法从安装包准备受控 uv：{exc}") from exc
        print(c("y", f"    无法从 wheelhouse 准备 uv，将检查本机 uv：{exc}"))
        return None
    return destination


def _pip_install_uv(use_mirror: bool = True) -> None:
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--user",
        "--upgrade",
        "uv",
        "--disable-pip-version-check",
    ]
    local_args = _uv_bootstrap_wheelhouse_args()
    if local_args:
        try:
            run(cmd + local_args)
            return
        except subprocess.CalledProcessError:
            if _wheelhouse_strict():
                raise
            print(c("y", "    自带 uv wheel 安装失败，回退在线 PyPI 安装 …"))
    if use_mirror and PYPI_MIRROR:
        cmd += ["--index-url", PYPI_MIRROR]
    elif not use_mirror:
        cmd += ["--index-url", PYPI_FALLBACK_INDEX]
    run(cmd)


def ensure_uv() -> str:
    """确保 uv 可用；Python 已安装时自动把 uv 装到用户 Scripts 目录。"""
    # Release packages carry a pinned uv wheel. Prefer it over PATH so a
    # user's unrelated Python/uv installation cannot control setup behavior.
    bundled = _bundled_uv()
    if bundled:
        return str(bundled)
    local = _find_local_uv()
    if local:
        os.environ["PATH"] = str(local.parent) + os.pathsep + os.environ.get("PATH", "")
        return str(local)
    found = shutil.which("uv")
    if found:
        return found

    print(c("y", "    未检测到 uv，正在通过当前 Python 自动安装到用户目录 …"))
    try:
        run([sys.executable, "-m", "ensurepip", "--upgrade"])
    except subprocess.CalledProcessError:
        print(c("y", "    ensurepip 未完成，继续尝试使用现有 pip 安装 uv …"))
    try:
        _pip_install_uv(use_mirror=True)
    except subprocess.CalledProcessError:
        if _uv_bootstrap_wheelhouse_args() and _wheelhouse_strict():
            raise
        warn_pypi_fallback()
        _pip_install_uv(use_mirror=False)

    local = _find_local_uv()
    if local:
        os.environ["PATH"] = str(local.parent) + os.pathsep + os.environ.get("PATH", "")
        return str(local)
    found = shutil.which("uv")
    if found:
        return found
    raise RuntimeError("uv 已尝试自动安装，但没有找到 uv 可执行文件。请查看上方 pip 输出并重试。")


def uv_cmd(uv: str, *args: str) -> list[str]:
    return [uv, *args]


def uv_pip_install(
    uv: str,
    py: str,
    *args: str,
    index: str | None = None,
    component: str | None = None,
    gpu_stack: str | None = None,
    python_version: str | None = None,
) -> None:
    """`uv pip install`；失败时自动换源/加 --reinstall 重试。

    用于自愈被中断的半成品安装：典型表现是 site-packages 里留下空的
    `*.dist-info` 目录（缺 METADATA），再次安装会报
    `failed to open file ... METADATA (os error 2)`。--reinstall 会强制
    重新下载并覆盖，绕过损坏的旧元数据。国内镜像偶发 403/残缺 wheel 时
    先切官方 PyPI，避免重复撞同一个失效镜像。
    """
    shared = CONSOLIDATED_RUNTIME and component in CORE_COMPONENTS
    if gpu_stack == ROCM_STACK:
        constraints = ROOT / ".tmp" / "runtime-constraints" / "rocm10.txt"
        constraints.parent.mkdir(parents=True, exist_ok=True)
        constraints.write_text("\n".join(_rocm_constraints()) + "\n", encoding="utf-8")
        args = ("-c", str(constraints), *args)
        index = index or TORCH_ROCM_INDEX
    if shared:
        if CORE_CONSTRAINTS is None or not CORE_CONSTRAINTS.is_file():
            raise RuntimeError("共享依赖尚未通过整体解析，拒绝修改环境")
        args = ("-c", str(CORE_CONSTRAINTS), *args)
    local_args = _wheelhouse_args(
        component=component,
        gpu_stack=gpu_stack,
        python_version=python_version,
    )

    def build(
        reinstall: bool,
        use_mirror: bool = True,
        use_wheelhouse: bool = False,
    ) -> list[str]:
        extra = ["--reinstall"] if reinstall else []
        cmd = uv_cmd(uv, "pip", "install", *extra, "--python", py)
        if use_wheelhouse:
            cmd += local_args
        cmd += list(args)
        if not use_wheelhouse:
            if shared and CORE_PROFILE is not None:
                cmd += pypi_index_args(use_mirror=use_mirror) + ["--torch-backend", "cu128"]
            else:
                index_args = pypi_index_args(index, use_mirror=use_mirror)
                if gpu_stack == ROCM_STACK and index == TORCH_ROCM_INDEX:
                    # AMD's wheel index also publishes a newer setuptools
                    # than the <81 pin required by audio-separator. Let uv
                    # consider the fallback PyPI indexes for general packages
                    # while retaining the vendor index for ROCm Torch wheels.
                    index_args = ["--index-strategy", "unsafe-best-match", *index_args]
                cmd += index_args
        if shared:
            for directory in _core_recipe_find_links():
                cmd += ["--find-links", str(directory)]
        return cmd

    if local_args:
        try:
            run(build(reinstall=False, use_wheelhouse=True))
            return
        except subprocess.CalledProcessError as exc:
            if shared:
                raise
            print(c("y", "    自带 whl 安装失败，尝试 --reinstall 修复旧环境 …"))
            try:
                run(build(reinstall=True, use_wheelhouse=True))
                return
            except subprocess.CalledProcessError as reinstall_exc:
                exc = reinstall_exc
            if _wheelhouse_strict():
                # 离线包与当前依赖组合不匹配时（典型：新增/升级了 fairseq 等
                # 传递依赖，但安装包的 assets\wheels 还没补齐），联网机器可以
                # 直接改用在线索引完成修复；不要只丢一句 uv 的 "No solution found"。
                print(c("y", "    自带离线 whl 缺少该依赖组合需要的包，无法在 --no-index 下求解。"))
                print(c("y", "    如果本机可联网：先执行 `set XB_WHEELHOUSE_STRICT=0`，再重跑当前命令即可回退在线 PyPI 安装。"))
                raise exc
            print(c("y", "    自带 whl 安装失败，回退在线 PyPI 安装 …"))

    try:
        run(build(reinstall=False))
    except subprocess.CalledProcessError:
        if shared:
            # A conflict is not fixed by replacing the entire environment.
            # Retry the same locked set on the fallback index only once.
            if PYPI_MIRROR == PYPI_FALLBACK_INDEX:
                raise
            warn_pypi_fallback()
            run(build(reinstall=False, use_mirror=False))
            return
        if PYPI_MIRROR != PYPI_FALLBACK_INDEX:
            warn_pypi_fallback()
            try:
                run(build(reinstall=False, use_mirror=False))
                return
            except subprocess.CalledProcessError:
                print(c("y", "    Fallback PyPI mirror retry failed; trying --reinstall once..."))
                run(build(reinstall=True, use_mirror=False))
                return
        print(c("y", "    安装失败，尝试 --reinstall 重装以修复损坏/残缺的旧安装 …"))
        run(build(reinstall=True))


def make_pip(
    uv: str,
    py: str,
    *,
    component: str,
    gpu_stack: str,
    python_version: str,
):
    def pip(*args: str, index: str | None = None) -> None:
        uv_pip_install(
            uv,
            py,
            *args,
            index=index,
            component=component,
            gpu_stack=gpu_stack,
            python_version=python_version,
        )

    return pip


# ---------- 下载工具 ----------
def uv_sync(uv: str, cwd: Path) -> None:
    try:
        run(uv_cmd(uv, "sync", *pypi_index_args()), cwd=cwd)
    except subprocess.CalledProcessError:
        if PYPI_MIRROR == PYPI_FALLBACK_INDEX:
            raise
        warn_pypi_fallback()
        run(uv_cmd(uv, "sync", *pypi_index_args(use_mirror=False)), cwd=cwd)


def _progress(blocks: int, bs: int, total: int) -> None:
    if total <= 0:
        return
    done = min(blocks * bs, total)
    pct = done * 100 // total
    bar = "#" * (pct // 4)
    print(f"\r    [{bar:<25}] {pct:3d}%  {done // 1048576}/{total // 1048576} MB", end="")
    # \r 进度不会产生新行，安装器读不到；额外上报一行进度标记。
    _download_progress(
        done,
        total,
        f"Downloading {done // 1048576}/{total // 1048576} MB ({pct}%)",
    )


def hf_urls(path: str) -> list[str]:
    """HuggingFace 资源的镜像 URL 列表（镜像优先）。path 以 / 开头。"""
    return [host + path for host in HF_HOSTS]


def gh_urls(url: str) -> list[str]:
    """GitHub Release 资源的镜像 URL 列表（直连优先，再走 ghproxy）。"""
    return [prefix + url for prefix in GH_PROXIES]


def _download_one(url: str, tmp: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp, open(tmp, "wb") as f:
        total = int(resp.headers.get("Content-Length", 0))
        downloaded = 0
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            f.write(chunk)
            downloaded += len(chunk)
            _progress(downloaded // (1024 * 256), 1024 * 256, total)
    print()


def download(urls: "str | list[str]", dest: Path) -> None:
    """从一个或多个候选 URL 下载（逐个回退），任一成功即可。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        print(c("g", f"    已存在，跳过：{dest.name}"))
        return
    candidates = [urls] if isinstance(urls, str) else list(urls)
    tmp = dest.with_suffix(dest.suffix + ".part")
    last_err: Exception | None = None
    for i, url in enumerate(candidates, 1):
        tag = "" if len(candidates) == 1 else f"[源 {i}/{len(candidates)}] "
        print(f"    {tag}下载 {url}")
        try:
            _download_one(url, tmp)
            tmp.replace(dest)
            return
        except Exception as exc:  # noqa: BLE001 - 换下一个镜像继续
            last_err = exc
            print(c("y", f"    此源失败（{exc}），尝试下一个镜像 …"))
            tmp.unlink(missing_ok=True)
    raise RuntimeError(f"所有下载源均失败：{last_err}")


def extract_zip(zip_path: Path, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest_dir)


def copy_bundled(rel: str, dest: Path) -> bool:
    """若自带模型目录里有该资源（文件或目录），就部署到 dest。

    复制成功返回 True；自带目录缺失该资源返回 False（交由调用方回退联网下载）。
    """
    src = ASSETS_MODELS_DIR / rel

    # Runtime logs are not bundled model resources.  The bundled snapshot is
    # nested under DeepFilterNet/Cache, so inspect all path components rather
    # than relying on the immediate parent directory.
    rel_parts = {part.casefold() for part in Path(rel).parts}
    if "deepfilternet3" in rel_parts and src.name.casefold() == "enhance.log":
        print(f"    Skipping model runtime log: {src.name}")
        return True

    if not src.exists():
        return False
    if src.is_dir():
        # 目录：始终合并复制（dirs_exist_ok）。不能因为目标目录已存在就跳过——
        # so-vits-svc 仓库克隆后 pretrain/nsf_hifigan 已存在但只含占位文件，
        # 若跳过会导致真正的 model/config.json 不被放入，推理时报 FileNotFoundError。
        dest.mkdir(parents=True, exist_ok=True)
        print(f"    自带模型，本地复制目录 {src.name}/ …")
        # Use the same atomic file deployment below. copytree overwrites files
        # in place, which would also modify the source of an existing hardlink.
        for child in src.iterdir():
            copy_bundled(str(Path(rel) / child.name), dest / child.name)
        print(c("g", f"    复制完成：{dest.name}/"))
        return True
    # 文件：大小相同时先保留；只有内容也一致的大权重才允许去重。
    # 这能自愈旧安装器下载到的残缺底模（如 16.5MB 的 ContentVec 应为 1268MB）。
    if _same_size_file(src, dest) and _is_readable_file(dest):
        if _is_large_model_file(src):
            try:
                already_linked = os.path.samefile(src, dest)
            except OSError:
                already_linked = False
            if not already_linked:
                if _file_sha256(src) != _file_sha256(dest):
                    print(c("y", f"    同名权重内容不同，保留现有文件且不去重：{dest.name}"))
                    return True
                _link_or_copy_model(src, dest)
                print(c("g", f"    已复用自带权重存储：{dest.name}"))
                return True
        print(c("g", f"    已存在且大小一致，跳过：{dest.name}"))
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"    自带模型，本地部署 {src.name} …")
    # Large immutable weights can share storage with the installer payload on
    # the same volume.  Fall back to a normal copy for cross-volume installs.
    if _is_large_model_file(src):
        _link_or_copy_model(src, dest)
    else:
        _atomic_copy_model(src, dest)
    print(c("g", f"    部署完成：{dest.name}"))
    return True


def _is_large_model_file(path: Path) -> bool:
    try:
        return (path.suffix.lower() in {".pt", ".pth", ".ckpt", ".onnx", ".safetensors", ".bin"}
                and path.is_file() and path.stat().st_size >= 32 * 1024 * 1024)
    except OSError:
        return False


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_readable_file(path: Path) -> bool:
    """Check that the current user can actually open a deployed file.

    ``Path.stat`` can succeed for a file whose ACL denies read access on
    Windows, so size-only idempotence checks are insufficient after an
    install performed with elevated permissions.
    """
    try:
        with path.open("rb") as handle:
            handle.read(1)
        return True
    except OSError:
        return False


def _same_size_file(source: Path, destination: Path) -> bool:
    try:
        return (
            destination.is_file()
            and destination.stat().st_size == source.stat().st_size
        )
    except OSError:
        return False


def _atomic_copy_model(src: Path, dest: Path, *, link: bool = False) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Create the staging file directly in the destination directory.  A
    # TemporaryDirectory on Windows may receive a restrictive ACL; replacing
    # the final file with a child of that directory would preserve the bad ACL
    # and make config.ini/weights unreadable to the normal user.
    fd, temporary_name = tempfile.mkstemp(prefix=".xb-model-", dir=dest.parent)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        if link:
            try:
                temporary.unlink()
                os.link(src, temporary)
            except OSError:
                shutil.copy2(src, temporary)
        else:
            shutil.copy2(src, temporary)
        os.replace(temporary, dest)
    finally:
        temporary.unlink(missing_ok=True)


def _link_or_copy_model(src: Path, dest: Path) -> None:
    _atomic_copy_model(src, dest, link=True)


def _normalize_rvc_rmvpe_checkpoint(py: Path, src: Path, dest: Path) -> bool:
    script = r"""
import pathlib
import sys

import torch

src = pathlib.Path(sys.argv[1])
dest = pathlib.Path(sys.argv[2])

def load_checkpoint(path):
    try:
        return torch.load(path, map_location="cpu", weights_only=False)
    except TypeError:
        return torch.load(path, map_location="cpu")

obj = load_checkpoint(src)
wrapped = False
state = obj.get("model") if isinstance(obj, dict) else None
if isinstance(state, dict):
    obj = state
    wrapped = True
if isinstance(obj, dict):
    cleaned = {key: val for key, val in obj.items() if not key.startswith("unet.tf.")}
    if len(cleaned) != len(obj):
        obj = cleaned
        wrapped = True
expected = ("unet.encoder.bn.weight", "cnn.weight", "fc.1.bias")
if not isinstance(obj, dict) or not any(key in obj for key in expected):
    raise SystemExit("incompatible RMVPE checkpoint")
if src.resolve() == dest.resolve() and not wrapped:
    raise SystemExit(0)
dest.parent.mkdir(parents=True, exist_ok=True)
tmp = dest.with_name(dest.name + ".xbtmp")
torch.save(obj, tmp)
tmp.replace(dest)
"""
    try:
        out = _run_capture(
            [str(py), "-c", script, str(src), str(dest)],
            timeout=180,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print(c("y", f"    RMVPE 底模格式修复失败：{exc}"))
        return False
    if out.returncode == 0:
        return True
    tail = (out.stderr or out.stdout or "").strip().splitlines()[-1:]
    print(c("y", f"    RMVPE 底模格式不兼容，跳过：{src} {' '.join(tail)}"))
    return False


def _find_rvc_base_source(*rels: str) -> Path | None:
    roots = [ASSETS_MODELS_DIR, RVC_BASE_MODEL_DIR, PRETRAIN_DIR]
    for root in roots:
        for rel in rels:
            rel_path = Path(rel)
            for candidate in (root / rel_path, root / rel_path.name):
                if _is_large_model_file(candidate):
                    return candidate
    return None


def seed_rvc_base_models(py: Path) -> None:
    """把官方推理栈需要的底模预置到 engines/rvc/pretrain，避免首次推理再连 HuggingFace。"""
    base_dir = RVC_BASE_MODEL_DIR
    base_dir.mkdir(parents=True, exist_ok=True)
    mapping = {
        "hubert_base.pt": (
            "rvc/hubert_base.pt",
            "pretrain/hubert_base.pt",
            "pretrain/checkpoint_best_legacy_500.pt",
            "checkpoint_best_legacy_500.pt",
        ),
        "rmvpe.pt": (
            "rvc/rmvpe.pt",
            "pretrain/rmvpe.pt",
            "rmvpe.pt",
        ),
    }
    for name, rels in mapping.items():
        dest = base_dir / name
        src = _find_rvc_base_source(*rels)
        if name == "rmvpe.pt":
            if _is_large_model_file(dest) and _normalize_rvc_rmvpe_checkpoint(py, dest, dest):
                print(c("g", f"    RVC 底模已存在/已修复：{name}"))
                continue
            if src is None:
                print(c("y", f"    未找到自带 RVC 底模 {name}，运行时将尝试镜像下载"))
                continue
            if _normalize_rvc_rmvpe_checkpoint(py, src, dest):
                print(c("g", f"    RVC 底模已预置：{name}"))
            continue
        if _is_large_model_file(dest):
            try:
                if src is None or dest.stat().st_size == src.stat().st_size:
                    print(c("g", f"    RVC 底模已存在，跳过：{name}"))
                    continue
            except OSError:
                pass
        if src is None:
            print(c("y", f"    未找到自带 RVC 底模 {name}，运行时将尝试镜像下载"))
            continue
        _link_or_copy_model(src, dest)
        print(c("g", f"    RVC 底模已预置：{name}"))



# ---------- 各安装步骤 ----------
def step_app(uv: str) -> None:
    hr("1/12 主程序环境 app/.venv")
    uv_sync(uv, APP_DIR)
    print(c("g", "主程序环境就绪"))


def step_plugins(uv: str) -> None:
    """Create the bootstrap interpreter for per-plugin virtual environments.

    The host installs each plugin's dependencies into its own venv under the
    user data directory. This interpreter stays dependency-free and does not
    depend on whichever AI environment happens to be installed.
    """
    hr("2/12 Python 插件运行环境 .venv-plugins")
    ensure_venv(uv, PLUGIN_VENV, PYTHON_FOR_ENGINES)
    py = venv_python(PLUGIN_VENV)
    if not py.exists():
        raise RuntimeError(f"插件 Python 环境创建失败：{py}")
    run([str(py), "-I", "-c", "import ensurepip, venv"])
    print(c("g", "Python 插件运行环境就绪（venv/ensurepip 可用）"))


def step_web() -> None:
    hr("3/12 前端构建 web/dist")
    npm = _npm_executable()
    if not have("npm"):
        raise RuntimeError("未检测到 npm，请先安装 Node.js LTS 后重试（或 --skip-web）")
    # 优先 npm ci（依赖 lock）；无 lock 时回退 npm install
    if (WEB_DIR / "package-lock.json").exists():
        run([npm, "ci"], cwd=WEB_DIR)
    else:
        run([npm, "install"], cwd=WEB_DIR)
    run([npm, "run", "build"], cwd=WEB_DIR)
    print(c("g", "前端构建完成"))


def step_uvr(uv: str, gpu_stack: str) -> None:
    hr("4/12 共享人声分离环境 runtimes/core-*（audio-separator）")
    use_blackwell = gpu_stack == "cu128"
    use_modern_cuda = gpu_stack in {"cu126", "cu128"}
    use_cuda = gpu_stack in {"cu126", "cu128"}
    use_directml = gpu_stack == "directml"
    use_rocm = gpu_stack == ROCM_STACK
    venv = runtime_venv("uvr", UVR_VENV)
    ensure_venv(uv, venv, PYTHON_FOR_ENGINES)
    py = str(venv_python(venv))
    pip = make_pip(
        uv,
        py,
        component="uvr",
        gpu_stack=gpu_stack,
        python_version=PYTHON_FOR_ENGINES,
    )
    _repair_broken_wheel_metadata(
        venv,
        ("torch", "torchaudio", "torchvision", "torch-directml"),
        component="uvr",
        gpu_stack=gpu_stack,
        python_version=PYTHON_FOR_ENGINES,
    )

    # uv venv 默认不含 setuptools，部分库运行时需要 pkg_resources，先补齐
    # （setuptools 81+ 已移除 pkg_resources，钉 <81）
    pip("setuptools<81", "wheel")
    if not use_directml:
        # Switching an existing installation back to CUDA/CPU must also remove
        # the old provider; otherwise auto detection would keep selecting DML.
        run(uv_cmd(uv, "pip", "uninstall", "--python", py, "torch-directml"))
    # Follow the selected Torch backend. Windows ROCm uses CPU ONNX Runtime.
    if use_modern_cuda or use_rocm:
        torch_specs = _modern_torch_specs(gpu_stack, include_vision=True)
        torch_index = _modern_torch_index(gpu_stack)
        torch_label = gpu_stack
        pip(*torch_specs, index=torch_index)
    elif use_cuda:
        torch_specs = ["torch==2.5.1", "torchaudio==2.5.1", "torchvision==0.20.1"]
        torch_index = TORCH_CUDA_INDEX
        torch_label = "cu126"
        pip(*torch_specs, index=torch_index)
    elif use_directml:
        torch_specs = []
        torch_index = None
        torch_label = "DirectML"
        _install_directml_runtime(pip)
    else:
        torch_specs = ["torch", "torchaudio"]
        torch_index = TORCH_CPU_INDEX
        torch_label = "CPU"
        pip(*torch_specs, index=torch_index)
    # audio-separator 0.44.2 imports audioread from its shared UVR helpers,
    # but newer librosa releases no longer pull it in transitively. It also
    # calls librosa.get_duration(filename=...), which librosa 1.0 removed.
    # Install both parts of that undeclared runtime contract explicitly.
    pip("audioread>=3.0,<4", "librosa==0.10.2")
    # ORT 的不同发行包共享同一个 onnxruntime 命名空间。切换显卡栈时先移除
    # 冲突发行包，避免旧 CUDA/CPU provider 覆盖 DirectML provider（反之亦然）。
    if use_directml:
        run(uv_cmd(uv, "pip", "uninstall", "--python", py, "onnxruntime", "onnxruntime-gpu"))
    elif use_cuda:
        run(uv_cmd(uv, "pip", "uninstall", "--python", py, "onnxruntime", "onnxruntime-directml"))
    else:
        run(uv_cmd(uv, "pip", "uninstall", "--python", py, "onnxruntime-gpu", "onnxruntime-directml"))

    # audio-separator 的不同 extra 分别部署 CUDA / DirectML / CPU provider。
    if use_cuda:
        assert torch_index is not None
        # 安装 audio-separator 时也带上 PyTorch wheel 源，避免依赖解析把 CUDA torch 换成 PyPI CPU 版。
        # onnx2torch-py313 declares a broad torchvision range; without constraints
        # uv may select a newer torchvision whose metadata forces a newer,
        # multi-gigabyte Torch download. Pin the already validated local wheels.
        constraint_file = ROOT / ".tmp" / f"uvr-torch-{gpu_stack}.constraints.txt"
        constraint_file.parent.mkdir(parents=True, exist_ok=True)
        local_suffix = "+" + gpu_stack if use_modern_cuda else "+cu126"
        constraint_file.write_text(
            "\n".join(
                (
                    *([f"{spec}{local_suffix}" for spec in _modern_torch_specs(gpu_stack, include_vision=True)]
                      if use_modern_cuda else
                      ["torch==2.5.1+cu126", "torchaudio==2.5.1+cu126", "torchvision==0.20.1+cu126"]),
                )
            )
            + "\n",
            encoding="ascii",
        )
        try:
            pip(
                "-c",
                str(constraint_file),
                f"audio-separator[gpu]=={AUDIO_SEPARATOR_VER}",
                index=torch_index,
            )
        finally:
            constraint_file.unlink(missing_ok=True)
        _reaffirm_torch_wheels(
            uv,
            py,
            torch_specs,
            torch_index,
            torch_label,
            component="uvr",
            gpu_stack=gpu_stack,
            python_version=PYTHON_FOR_ENGINES,
        )
        _verify_cuda_torch(py, "UVR")
    elif use_directml:
        pip(f"audio-separator[dml]=={AUDIO_SEPARATOR_VER}")
        _reaffirm_directml_runtime(
            uv,
            py,
            component="uvr",
            python_version=PYTHON_FOR_ENGINES,
        )
        _verify_directml_torch(py, "UVR")
        _verify_uvr_directml(py)
    else:
        pip(f"audio-separator[cpu]=={AUDIO_SEPARATOR_VER}")
        if use_rocm:
            _reaffirm_rocm_runtime(uv, py, component="uvr", include_vision=True)
    print(c("g", "分离环境就绪"))


def step_pymss(uv: str, gpu_stack: str) -> None:
    """Install optional PyMSS in its own environment.

    PyMSS models are intentionally downloaded later from the model page so the
    user can choose a catalog model instead of consuming disk space up front.
    """
    hr("5/12 可选 PyMSS 分离环境 .venv-pymss")
    ensure_venv(uv, PYMSS_VENV, PYTHON_FOR_ENGINES)
    py = str(venv_python(PYMSS_VENV))
    # PyMSS 2.0.x requires Torch 2.7.1. Pre-Blackwell NVIDIA uses cu126 and
    # Blackwell uses cu128; keep the component wheelhouse aligned with the
    # actual runtime stack so offline installs stay deterministic.
    if gpu_stack == "cu128":
        pymss_stack = "cu128"
    elif gpu_stack == "cu126":
        pymss_stack = "cu126"
    elif gpu_stack == "directml":
        pymss_stack = "cpu"
    else:
        pymss_stack = gpu_stack
    pip = make_pip(
        uv,
        py,
        component="pymss",
        gpu_stack=pymss_stack,
        python_version=PYTHON_FOR_ENGINES,
    )
    if pymss_stack == "cu128":
        torch_index = TORCH_BLACKWELL_INDEX
    elif pymss_stack == "cu126":
        torch_index = TORCH_PYMSS_CUDA_INDEX
    elif pymss_stack == ROCM_STACK:
        torch_index = TORCH_ROCM_INDEX
    else:
        torch_index = TORCH_CPU_INDEX
    # A CPU build with the same Torch version satisfies ``torch==...`` in uv
    # and would otherwise be kept when switching an existing PyMSS venv to CUDA.
    # Remove the provider first so the selected cu126/cu128 wheel is installed.
    if Path(py).is_file():
        run(uv_cmd(uv, "pip", "uninstall", "--python", py, "torch", "torchaudio", "torchvision"))
    specs = (_modern_torch_specs(ROCM_STACK, include_vision=True) if pymss_stack == ROCM_STACK else
             [f"torch=={PYMSS_TORCH_VER}", f"torchaudio=={PYMSS_TORCHAUDIO_VER}"])
    pip(*specs, index=torch_index)
    pip(f"pymss=={PYMSS_VERSION}")
    if pymss_stack == ROCM_STACK:
        _reaffirm_rocm_runtime(uv, py, component="pymss", include_vision=True)
        run(uv_cmd(uv, "pip", "check", "--python", py))
        run([py, "-c", "from pymss import MSSeparator; print('PyMSS', MSSeparator.__name__)"])
    print(c("g", "PyMSS 环境就绪；请在模型管理页选择并下载分离模型"))


def fetch_sovits() -> None:
    """获取 so-vits-svc 4.1 仓库：优先 git clone，无 git 时下载分支 ZIP 解压。"""
    if (SOVITS_DIR / "inference" / "infer_tool.py").exists():
        print(c("g", "    so-vits-svc 仓库已存在，跳过获取"))
        return
    ENGINES_DIR.mkdir(parents=True, exist_ok=True)
    # Stage source first and merge it only after validation.  In particular,
    # preserve an existing ``pretrain`` directory containing large model files.
    with tempfile.TemporaryDirectory() as td:
        staging = Path(td) / "so-vits-svc"
        if have("git"):
            run(
                [
                    "git", "clone", "--depth", "1", "-b", SOVITS_BRANCH,
                    SOVITS_REPO_URL, str(staging),
                ]
            )
        else:
            # 没有 git：下载 GitHub 分支 ZIP 解压（无需安装任何额外工具）
            print(c("y", "    未检测到 git，改用下载 ZIP 方式获取仓库 …"))
            zp = Path(td) / "so-vits-svc.zip"
            download(gh_urls(SOVITS_ZIP_URL), zp)
            extract_zip(zp, Path(td))
            marker = next(Path(td).rglob("inference/infer_tool.py"), None)
            if marker is not None:
                staging = marker.parent.parent

        marker = staging / "inference" / "infer_tool.py"
        if not marker.is_file():
            raise RuntimeError("获取的 so-vits-svc 仓库结构异常，未找到 inference/infer_tool.py")
        if SOVITS_DIR.exists():
            shutil.copytree(staging, SOVITS_DIR, dirs_exist_ok=True)
            print(c("g", "    已补全 so-vits-svc 源码，并保留现有 pretrain 模型"))
        else:
            shutil.move(str(staging), str(SOVITS_DIR))


def fetch_seedvc() -> None:
    """获取 Seed-VC 仓库：优先 git clone，无 git 时下载 main 分支 ZIP。"""
    if all((SEEDVC_DIR / name).is_file() for name in ("inference.py", "inference_v2.py", "configs/v2/vc_wrapper.yaml")):
        print(c("g", "    Seed-VC 仓库已存在，跳过获取"))
        return
    ENGINES_DIR.mkdir(parents=True, exist_ok=True)
    if not SEEDVC_DIR.exists() and have("git"):
        run(["git", "clone", "--depth", "1", SEEDVC_REPO_URL, str(SEEDVC_DIR)])
        return

    print(c("y", "    正在用 ZIP 方式获取/补全 Seed-VC V1/V2 源码 …"))
    with tempfile.TemporaryDirectory() as td:
        zp = Path(td) / "seed-vc.zip"
        download(gh_urls(SEEDVC_ZIP_URL), zp)
        extract_zip(zp, Path(td))
        marker = next(Path(td).rglob("inference.py"), None)
        if marker is None:
            raise RuntimeError("下载的 Seed-VC 压缩包结构异常，未找到 inference.py")
        repo_root = marker.parent
        shutil.copytree(repo_root, SEEDVC_DIR, dirs_exist_ok=True)


def fetch_ddsp_compat() -> None:
    """Stage official loaders for classic DDSP, Diffusion and older Reflow models."""
    for family, revision in DDSP_COMPAT_REVISIONS.items():
        destination = DDSP_DIR / family
        scripts = ("main.py", "main_diff.py", "main_reflow.py") if family == "legacy" else ("main_reflow.py",)
        if all((destination / name).is_file() for name in scripts):
            continue
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "ddsp.zip"
            download(gh_urls(f"https://github.com/yxlllc/DDSP-SVC/archive/{revision}.zip"), archive)
            extracted = Path(td) / "source"
            extract_zip(archive, extracted)
            source = extracted / f"DDSP-SVC-{revision}"
            if not all((source / name).is_file() for name in scripts):
                raise RuntimeError(f"DDSP-SVC {family} 源码不完整")
            # Preserve existing model assets when repairing an incomplete snapshot.
            shutil.copytree(source, destination, dirs_exist_ok=True)
            (destination / ".xb-revision").write_text(revision + "\n", encoding="ascii")


def fetch_ddsp() -> None:
    """获取 DDSP-SVC 6.3 仓库：优先 git clone，无 git 时下载分支 ZIP。"""
    if (DDSP_DIR / "main_reflow.py").exists():
        print(c("g", "    DDSP-SVC 仓库已存在，跳过获取"))
        fetch_ddsp_compat()
        return
    ENGINES_DIR.mkdir(parents=True, exist_ok=True)
    if DDSP_DIR.exists():
        shutil.rmtree(DDSP_DIR, ignore_errors=True)
    if have("git"):
        try:
            run(["git", "clone", "--depth", "1", "-b", DDSP_BRANCH, DDSP_REPO_URL, str(DDSP_DIR)])
            fetch_ddsp_compat()
            return
        except subprocess.CalledProcessError:
            print(c("y", "    git clone 失败，改用分支 ZIP 下载 …"))
            shutil.rmtree(DDSP_DIR, ignore_errors=True)

    print(c("y", "    正在用 ZIP 方式获取 DDSP-SVC 仓库 …"))
    with tempfile.TemporaryDirectory() as td:
        archive = Path(td) / "ddsp-svc.zip"
        download(gh_urls(DDSP_ZIP_URL), archive)
        extract_zip(archive, Path(td))
        marker = next(Path(td).rglob("main_reflow.py"), None)
        if marker is None:
            raise RuntimeError("下载的 DDSP-SVC 压缩包结构异常，未找到 main_reflow.py")
        shutil.move(str(marker.parent), str(DDSP_DIR))
    fetch_ddsp_compat()


def seed_ddsp_base_models() -> None:
    """部署 DDSP-SVC 推理需要的 ContentVec、RMVPE 与 NSF-HiFiGAN。"""
    contentvec = DDSP_DIR / "pretrain" / "contentvec" / "pytorch_model.bin"
    if not _is_large_model_file(contentvec):
        contentvec.unlink(missing_ok=True)
        download(hf_urls(DDSP_CONTENTVEC_HF), contentvec)

    rmvpe = DDSP_DIR / "pretrain" / "rmvpe" / "model.pt"
    bundled_rmvpe = ASSETS_MODELS_DIR / "pretrain" / "rmvpe.pt"
    if _is_large_model_file(bundled_rmvpe):
        if not _is_large_model_file(rmvpe) or rmvpe.stat().st_size != bundled_rmvpe.stat().st_size:
            _link_or_copy_model(bundled_rmvpe, rmvpe)
            print(c("g", "    DDSP-SVC RMVPE 已预置"))
    else:
        print(c("y", "    未找到完整的 RMVPE 自带模型，请改用 harvest/dio 或手动部署"))

    vocoder = DDSP_DIR / "pretrain" / "nsf_hifigan"

    def pc_vocoder_ready(path: Path) -> bool:
        try:
            cfg = json.loads((path / "config.json").read_text(encoding="utf-8"))
            return bool(cfg.get("pc_aug")) and _is_large_model_file(path / "model")
        except (OSError, json.JSONDecodeError):
            return False

    if pc_vocoder_ready(vocoder):
        print(c("g", "    DDSP-SVC PC-NSF-HiFiGAN 已预置"))
        return

    bundled_vocoder = ASSETS_MODELS_DIR / "pretrain" / "pc_nsf_hifigan"
    bundled_vocoder_config = bundled_vocoder / "config.json"
    bundled_vocoder_model = bundled_vocoder / "model.ckpt"
    try:
        bundled_config = json.loads(bundled_vocoder_config.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        bundled_config = {}
    if bool(bundled_config.get("pc_aug")) and _is_large_model_file(bundled_vocoder_model):
        vocoder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bundled_vocoder_config, vocoder / "config.json")
        _link_or_copy_model(bundled_vocoder_model, vocoder / "model")
        for notice_name in ("NOTICE.txt", "NOTICE.zh-CN.txt", "STATEMENTS.txt"):
            notice = bundled_vocoder / notice_name
            if notice.is_file():
                shutil.copy2(notice, vocoder / notice_name)
        print(c("g", "    DDSP-SVC PC-NSF-HiFiGAN 2025.02 已从安装包部署"))
        return

    try:
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "pc-nsf-hifigan.zip"
            unpacked = Path(td) / "unpacked"
            download(gh_urls(DDSP_NSF_HIFIGAN_GH), archive)
            extract_zip(archive, unpacked)
            config_file = next(
                (
                    item
                    for item in unpacked.rglob("config.json")
                    if json.loads(item.read_text(encoding="utf-8")).get("pc_aug")
                ),
                None,
            )
            if config_file is None:
                raise RuntimeError("PC-NSF-HiFiGAN 压缩包缺少有效 config.json")
            weights = next(
                (
                    item
                    for item in config_file.parent.iterdir()
                    if item.is_file()
                    and item.name != "config.json"
                    and item.stat().st_size >= 32 * 1024 * 1024
                ),
                None,
            )
            if weights is None:
                raise RuntimeError("PC-NSF-HiFiGAN 压缩包缺少模型权重")
            vocoder.mkdir(parents=True, exist_ok=True)
            shutil.copy2(config_file, vocoder / "config.json")
            _link_or_copy_model(weights, vocoder / "model")
            print(c("g", "    DDSP-SVC PC-NSF-HiFiGAN 2025.02 已预置"))
    except Exception as exc:  # noqa: BLE001 - offline installer keeps a compatible fallback
        print(c("y", f"    PC-NSF-HiFiGAN 下载失败（{exc}），回退到自带 NSF-HiFiGAN"))
        if not copy_bundled("pretrain/nsf_hifigan", vocoder):
            raise RuntimeError("DDSP-SVC 缺少 NSF-HiFiGAN model/config.json") from exc


def seed_seedvc_base_models(py: Path) -> None:
    """Prestage SeedVC checkpoints and verify the bundled offline snapshots."""
    checkpoints = SEEDVC_DIR / "checkpoints"
    checkpoints.mkdir(parents=True, exist_ok=True)
    rmvpe_src = ASSETS_MODELS_DIR / "pretrain" / "rmvpe.pt"
    rmvpe_dest = checkpoints / "rmvpe.pt"
    rmvpe_marker = rmvpe_dest.with_name(rmvpe_dest.name + ".xb-normalized")
    if not _is_large_model_file(rmvpe_src):
        print(c("y", "    未找到完整的 SeedVC RMVPE 自带模型，运行时将尝试联网下载"))
    elif _is_large_model_file(rmvpe_dest) and rmvpe_marker.is_file():
        print(c("g", "    SeedVC RMVPE 已预置，跳过"))
    elif _normalize_rvc_rmvpe_checkpoint(py, rmvpe_src, rmvpe_dest):
        rmvpe_marker.write_text("xb-svcb seedvc rmvpe v1\n", encoding="ascii")
        print(c("g", "    SeedVC RMVPE 已转换并预置"))

    campplus_src = ASSETS_MODELS_DIR / "seedvc" / "campplus_cn_common.bin"
    campplus_dest = checkpoints / "campplus_cn_common.bin"
    if not campplus_src.is_file() or campplus_src.stat().st_size < 20 * 1024 * 1024:
        print(c("y", "    未找到完整的 SeedVC CampPlus 自带模型，运行时将尝试联网下载"))
    elif campplus_dest.is_file() and campplus_dest.stat().st_size == campplus_src.stat().st_size:
        print(c("g", "    SeedVC CampPlus 已预置，跳过"))
    else:
        _link_or_copy_model(campplus_src, campplus_dest)
        print(c("g", "    SeedVC CampPlus 已预置"))

    snapshots = (
        (
            ASSETS_MODELS_DIR / "seedvc" / "whisper-small",
            ("config.json", "preprocessor_config.json", "model.safetensors"),
            "Whisper Small",
        ),
        (
            ASSETS_MODELS_DIR / "seedvc" / "bigvgan_v2_44khz_128band_512x",
            ("config.json", "bigvgan_generator.pt"),
            "BigVGAN",
        ),
    )
    for folder, required, label in snapshots:
        missing = [name for name in required if not (folder / name).is_file()]
        if missing:
            print(c("y", f"    SeedVC {label} 本地快照不完整（缺少 {', '.join(missing)}），运行时将尝试联网下载"))
        else:
            print(c("g", f"    SeedVC {label} 本地快照就绪"))


def _venv_pyver(py: Path) -> str | None:
    """返回 venv 内 Python 的 '主.次' 版本号（如 '3.9'）；失败返回 None。"""
    return _python_minor_version(py)


def step_svc(uv: str, gpu_stack: str) -> None:
    hr(f"6/12 推理引擎 so-vits-svc + {SVC_VENV.name}")
    payload_ready = engine_payload_present("svc")
    if payload_ready:
        fetch_sovits()
    else:
        print(
            c(
                "y",
                "    So-VITS-SVC 引擎文件未安装，仅安装共享运行环境依赖；请在软件内选择 So-VITS-SVC 从魔搭下载引擎文件",
            )
        )

    use_blackwell = gpu_stack == "cu128"
    use_modern_cuda = gpu_stack in {"cu126", "cu128", ROCM_STACK}
    use_gpu = gpu_stack in {"cu126", "cu128"}
    use_directml = gpu_stack == "directml"

    # Keep interpreter selection identical across accelerator stacks.
    target_py = _svc_python_for_stack(gpu_stack)
    venv = runtime_venv("svc", SVC_VENV)
    ensure_venv(uv, venv, target_py)
    py = str(venv_python(venv))
    pip = make_pip(
        uv,
        py,
        component="svc",
        gpu_stack=gpu_stack,
        python_version=target_py,
    )

    # uv venv 默认不含 setuptools/pip，而 librosa 运行时要 `from pkg_resources import ...`
    # （pkg_resources 属于 setuptools），缺失会导致推理一加载 librosa 就 ModuleNotFoundError。
    # 注意：setuptools 81+ 已移除 pkg_resources，必须钉 <81 才仍带该模块。
    pip("setuptools<81", "wheel")
    req_file = engine_requirements_path("svc")

    if use_directml:
        _install_directml_runtime(pip)
        if req_file.exists():
            filtered = _filter_requirements(
                req_file,
                extra_deny=DIRECTML_EXTRA_DENY,
                overrides=PYTHON312_REQ_OVERRIDES,
            )
            pip("-r", str(filtered))
            pip("matplotlib==3.8.4", "soundfile")
            pip(*SVC_FCPE_RUNTIME_DEPS)
        else:
            print(c("r", "    未找到 requirements，跳过依赖安装（请检查仓库）"))
        _reaffirm_directml_runtime(
            uv,
            py,
            component="svc",
            python_version=target_py,
        )
        _verify_directml_torch(py, "So-VITS-SVC")
        _verify_svc_fcpe_runtime(py)
        _verify_svc_matplotlib_runtime(py)
        print(
            c(
                "g",
                "推理环境就绪（AMD DirectML；checkpoint 先在 CPU 加载，RMVPE 使用 CPU 稳定路径）",
            )
        )
        return

    if use_modern_cuda:
        # CUDA and ROCm use Python 3.12 with modern Torch. torch.load 的
        # weights_only 由 svc_worker 在导入前还原；
        # torchaudio I/O 在 2.7 改走 torchcodec，svc_worker 用 soundfile 垫片规避哑音。
        pip(*_modern_torch_specs(gpu_stack), index=_modern_torch_index(gpu_stack))
        if req_file.exists():
            # 自管 torch/torchaudio/torchvision/fairseq；numpy/pyworld 覆盖到 3.12 兼容版
            filtered = _filter_requirements(
                req_file,
                extra_deny=BLACKWELL_EXTRA_DENY,
                overrides=SVC_SHARED_REQ_OVERRIDES,
            )
            pip("-r", str(filtered))
            # 显式确保读写音频用的 soundfile 在位（svc_worker 的 torchaudio 垫片依赖它）
            pip("soundfile")
            pip(*SVC_FCPE_RUNTIME_DEPS)
            # Matplotlib 3.8.4 provides Windows cp312 wheels.
            pip("matplotlib==3.8.4")
            # Use the fairseq fork that provides Windows cp312 wheels.
            _install_fairseq_blackwell(pip)
            # 兜底：fairseq 可能把 CUDA torch 换成同号 CPU 版 → 强制校正回当前栈
            _reaffirm_modern_torch(
                uv,
                py,
                component="svc",
                python_version=target_py,
                gpu_stack=gpu_stack,
            )
            # 修复早期错误补丁（weights_only 误插进 torch.device）；weights_only 兼容由
            # svc_worker 运行时 monkey-patch torch.load 处理
            _patch_fairseq_weights_only(venv_python(SVC_VENV))
        else:
            print(c("r", "    未找到 requirements，跳过依赖安装（请检查仓库）"))
        _verify_svc_fcpe_runtime(py)
        _verify_svc_matplotlib_runtime(py)
        _activate_shared_cuda_runtime(
            uv,
            component="svc",
            venv=venv,
            imports=("inference.infer_tool",) if payload_ready else (),
            gpu_stack=gpu_stack,
            cwd=SOVITS_DIR if payload_ready else None,
        )
        print(c("g", f"推理环境就绪（{gpu_stack}）"))
        return

    # CPU 兼容栈：保持旧 Torch 组合，但统一使用用户锁定的 Python 3.12。
    # 先装 torch（决定 CUDA/CPU），再装仓库其余依赖。
    # 钉 <2.6：torch>=2.6 起 torch.load 默认 weights_only=True，会拒绝反序列化
    # so-vits checkpoint 里的非张量对象（argparse.Namespace / numpy 标量），导致
    # 加载模型时报 "Weights only load failed"。2.5.1 在 py3.12 中仍默认
    # weights_only=False 的稳定版，避免新装用户拉到不兼容的最新版。
    torch_specs = ["torch==2.5.1", "torchaudio==2.5.1"]
    torch_index = TORCH_CUDA_INDEX if use_gpu else TORCH_CPU_INDEX
    pip(*torch_specs, index=torch_index)
    # 优先 requirements_win.txt（仓库为 Windows 提供的更易装版本）
    if req_file.exists():
        filtered = _filter_requirements(req_file, extra_deny=DIRECTML_EXTRA_DENY,
                                        overrides=PYTHON312_REQ_OVERRIDES)
        pip("-r", str(filtered))
    # so-vits-svc 的 vdecoder 代码里 `import matplotlib`，但官方 requirements 漏列了它，
    # 不补会在推理加载模型时报 No module named 'matplotlib'。钉 3.8.4，
    # 避免最新 matplotlib 强行升级 NumPy 而破坏 so-vits-svc 依赖。
        # 仍使用 --no-deps 防止修复旧环境时升级 NumPy，但显式补齐 Matplotlib
        # 的其余导入依赖（尤其 pyparsing；缺失时扩散模型加载会直接失败）。
        pip("--no-deps", *SVC_MATPLOTLIB_RUNTIME_DEPS)
        pip("--no-deps", "matplotlib==3.8.4")
        pip(*SVC_FCPE_RUNTIME_DEPS)
    else:
        print(c("r", "    未找到 requirements，跳过依赖安装（请检查仓库）"))
    if use_gpu:
        _reaffirm_torch_wheels(
            uv,
            py,
            torch_specs,
            torch_index,
            "cu126",
            component="svc",
            gpu_stack=gpu_stack,
            python_version=target_py,
        )
    _verify_svc_fcpe_runtime(py)
    _verify_svc_matplotlib_runtime(py)
    print(c("g", "推理环境就绪"))


def _filter_requirements(
    src: Path,
    extra_deny: set[str] | None = None,
    overrides: dict[str, str] | None = None,
    *,
    output: Path | None = None,
) -> Path:
    """剔除推理用不到/装不上的包（见 REQ_DENYLIST），生成精简 requirements。

    extra_deny：额外剔除的包名（小写、连字符）；用于 Blackwell 下自行管理的 torch/fairseq 等。
    overrides：包名 -> 整行 requirement 覆盖（如 numpy 升到 3.12 兼容版本）；命中即替换原行，
               未在原文件出现的覆盖项会在末尾追加。
    """
    out = output if output is not None else src.parent / "requirements_xb.txt"
    deny = set(REQ_DENYLIST)
    if extra_deny:
        deny |= {d.replace("_", "-").lower() for d in extra_deny}
    ov = {k.replace("_", "-").lower(): v for k, v in (overrides or {}).items()}
    seen_ov: set[str] = set()
    kept: list[str] = []
    for raw in src.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            kept.append(raw)
            continue
        name = re.split(r"[<>=!~;\[\s]", line, maxsplit=1)[0].strip().lower()
        name = name.replace("_", "-")
        if name in deny:
            print(c("y", f"    跳过不需要的包：{line}"))
            continue
        if name in ov:
            print(c("y", f"    覆盖版本：{line} -> {ov[name]}"))
            kept.append(ov[name])
            seen_ov.add(name)
            continue
        kept.append(raw)
    for name, spec in ov.items():
        if name not in seen_ov:
            print(c("y", f"    追加依赖：{spec}"))
            kept.append(spec)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(kept) + "\n", encoding="utf-8")
    return out


# These releases publish CPython 3.12 wheels. Older NumPy/SciPy pins do not.
PYTHON312_REQ_OVERRIDES = {
    "numpy": "numpy==1.26.4",
    "pyworld": "pyworld==0.3.5",
    "scipy": "scipy==1.13.1",
    "librosa": "librosa==0.10.2",
    # librosa 0.10.2 needs soundfile>=0.12.1; the upstream SVC requirements
    # still pin the Python 3.10-era 0.10.3.post1 release.
    "soundfile": "soundfile>=0.12.1,<0.15",
    "numba": "numba==0.60.0",
    "fairseq": "fairseq-fixed==0.12.3.1",
}
SVC_SHARED_REQ_OVERRIDES = {
    **PYTHON312_REQ_OVERRIDES,
    # RVC's FastAPI requires Starlette >=0.46 in the shared runtime.
    "starlette": "starlette>=0.46,<2",
}
# Blackwell 下由我们自行装的包：不让 requirements 里的旧钉死把它们覆盖回去。
BLACKWELL_EXTRA_DENY = {"torch", "torchaudio", "torchvision", "fairseq"}
DIRECTML_EXTRA_DENY = {"torch", "torchaudio", "torchvision"}


def _install_directml_runtime(pip) -> None:  # noqa: ANN001
    pip(
        f"torch-directml=={TORCH_DIRECTML_VER}",
        f"torchaudio=={TORCHAUDIO_DIRECTML_VER}",
    )


def _install_selected_torch_runtime(
    pip,  # noqa: ANN001
    *,
    use_directml: bool,
    torch_specs: list[str],
    torch_index: str,
) -> None:
    if use_directml:
        _install_directml_runtime(pip)
        return
    if not torch_specs:
        raise RuntimeError("Torch package list is empty for the selected runtime")
    pip(*torch_specs, index=torch_index)


def _reaffirm_directml_runtime(
    uv: str,
    py: str,
    *,
    component: str,
    python_version: str,
) -> None:
    uv_pip_install(
        uv,
        py,
        "--reinstall-package",
        "torch-directml",
        f"torch-directml=={TORCH_DIRECTML_VER}",
        f"torchaudio=={TORCHAUDIO_DIRECTML_VER}",
        component=component,
        gpu_stack="directml",
        python_version=python_version,
    )


def _verify_directml_torch(py: str, component: str) -> None:
    check = (
        "import torch,torch_directml; "
        "assert torch_directml.is_available(), 'DirectML unavailable'; "
        "d=torch_directml.device(); "
        "x=torch.ones(1,device=d); "
        "print(torch.__version__,torch_directml.device_name(torch_directml.default_device()),x.cpu().item())"
    )
    try:
        run([py, "-c", check])
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"{component} AMD 环境校验失败：DirectML 导入、设备初始化或张量执行失败；"
            "请查看上方原始错误并检查 Python 3.12、Torch/DirectML 版本与 AMD 驱动"
        ) from exc


def _verify_uvr_directml(py: str) -> None:
    check = (
        "import tempfile,onnxruntime as ort; "
        "from audio_separator.separator import Separator; "
        "assert 'DmlExecutionProvider' in ort.get_available_providers(), "
        "'DmlExecutionProvider unavailable'; "
        "td=tempfile.TemporaryDirectory(prefix='xb-uvr-dml-'); "
        "s=Separator(model_file_dir=td.name,use_directml=True); "
        "assert str(s.torch_device).startswith('privateuseone'), "
        "f'Unexpected UVR device: {s.torch_device}'; "
        "assert 'DmlExecutionProvider' in (s.onnx_execution_provider or []), "
        "f'Unexpected UVR provider: {s.onnx_execution_provider}'; "
        "print('UVR DirectML',s.torch_device,s.onnx_execution_provider); "
        "td.cleanup()"
    )
    try:
        run([py, "-c", check])
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            "UVR AMD 环境校验失败：audio-separator 无法初始化 DirectML 设备或 DmlExecutionProvider"
        ) from exc


def _verify_svc_fcpe_runtime(py: str) -> None:
    """Fail environment setup when FCPE's Python runtime is incomplete."""
    source_ready = engine_payload_present("svc")
    check = (
        "import einops,local_attention; "
        + (
            "from modules.F0Predictor.fcpe.pcmer import PCmer; "
            "print('FCPE runtime',einops.__version__,local_attention.__name__,PCmer.__name__)"
            if source_ready
            else "print('FCPE runtime',einops.__version__,local_attention.__name__)"
        )
    )
    try:
        run([py, "-c", check], cwd=SOVITS_DIR if source_ready else None)
    except subprocess.CalledProcessError as exc:
        if source_ready:
            raise RuntimeError(
                "So-VITS-SVC FCPE 依赖校验失败：einops/local-attention 或 FCPE 模块无法导入"
            ) from exc
        raise RuntimeError(
            "So-VITS-SVC FCPE 依赖校验失败：einops/local-attention 无法导入"
        ) from exc


def _verify_svc_matplotlib_runtime(py: str) -> None:
    """Verify the vocoder's matplotlib import chain before marking SVC ready."""
    check = (
        "import matplotlib,contourpy,cycler,fontTools,kiwisolver,packaging,PIL,pyparsing; "
        "print('Matplotlib runtime',matplotlib.__version__,pyparsing.__version__)"
    )
    try:
        run([py, "-c", check])
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            "So-VITS-SVC Matplotlib 依赖校验失败："
            "contourpy/cycler/fonttools/kiwisolver/packaging/Pillow/pyparsing 未完整安装"
        ) from exc


def _verify_ddsp_hubert(py: str) -> None:
    """Verify the exact Transformers entry point used by DDSP inference."""
    check = (
        "import transformers; "
        "from transformers import HubertModel,HubertConfig,Wav2Vec2FeatureExtractor; "
        "print('DDSP Transformers',transformers.__version__,"
        "HubertModel.__name__,HubertConfig.__name__,Wav2Vec2FeatureExtractor.__name__)"
    )
    try:
        run([py, "-c", check])
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            "DDSP-SVC 依赖校验失败：Transformers/HuBERT 无法与当前 Torch 一起导入；"
            "请确认已安装 transformers==4.46.3"
        ) from exc


def _torch_runtime_matches(py: str, torch_specs: list[str], label: str) -> bool:
    """Check imported binary versions, not just dist-info, without reinstalling."""
    expected = {}
    for spec in torch_specs:
        name, separator, version = spec.partition("==")
        if not separator or name not in {"torch", "torchaudio", "torchvision"}:
            return False
        expected[name] = version if "+" in version else f"{version}+{label}"
    if not expected:
        return False
    code = (
        "import importlib,json,sys; expected=json.loads(sys.argv[1]); "
        "actual={name:importlib.import_module(name).__version__ for name in expected}; "
        "assert actual == expected, (actual,expected)"
    )
    try:
        proc = subprocess.run([py, "-c", code, json.dumps(expected)],
                              capture_output=True, timeout=45,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _reaffirm_torch_wheels(
    uv: str,
    py: str,
    torch_specs: list[str],
    index: str,
    label: str,
    *,
    component: str,
    gpu_stack: str,
    python_version: str,
) -> None:
    """保留可导入且匹配的 PyTorch；仅修复损坏或错误构建。

    audio-separator / fairseq 等依赖在解析时可能把 CUDA torch 换成
    PyPI 默认的「同版本号 CPU 版」，导致 torch.cuda.is_available()=False，
    推理时报 "Attempting to deserialize object on a CUDA device but
    torch.cuda.is_available() is False"。普通 install 因版本号相同会判定已满足而不覆盖，
    这里用 --reinstall-package 只强制重装 torch/torchaudio（不动其它包）。
    """
    if _torch_runtime_matches(py, torch_specs, label):
        print(c("g", f"    {label} Torch 版本匹配且可导入，跳过重装"))
        return
    # Include the local CUDA version: public-version equality also accepts CPU
    # wheels and is not sufficient for deterministic provider selection.
    exact_specs = [spec if "+" in spec else f"{spec}+{label}" for spec in torch_specs]
    try:
        uv_pip_install(
            uv,
            py,
            "--reinstall-package", "torch", "--reinstall-package", "torchaudio",
            *exact_specs,
            index=index,
            component=component,
            gpu_stack=gpu_stack,
            python_version=python_version,
        )
        print(c("g", f"    已校正 {label} torch（防止被依赖替换成 CPU 版）"))
    except subprocess.CalledProcessError:
        print(c("y", f"    {label} torch 校正失败，请检查网络/驱动后重跑该步"))
        raise


def _reaffirm_modern_torch(
    uv: str,
    py: str,
    *,
    component: str,
    python_version: str,
    gpu_stack: str,
) -> None:
    if gpu_stack == ROCM_STACK:
        _reaffirm_rocm_runtime(uv, py, component=component)
        return
    _reaffirm_torch_wheels(
        uv,
        py,
        _modern_torch_specs(gpu_stack),
        _modern_torch_index(gpu_stack),
        gpu_stack,
        component=component,
        gpu_stack=gpu_stack,
        python_version=python_version,
    )


def _reaffirm_blackwell_torch(
    uv: str,
    py: str,
    *,
    component: str,
    python_version: str,
) -> None:
    """Backward-compatible wrapper for callers outside the shared path."""
    _reaffirm_modern_torch(
        uv,
        py,
        component=component,
        python_version=python_version,
        gpu_stack="cu128",
    )


def _verify_cuda_torch(py: str, component: str) -> None:
    """Fail installation instead of leaving a requested GPU runtime on CPU Torch."""
    check = (
        "import torch; "
        "assert torch.cuda.is_available(), "
        "f'CUDA unavailable in torch {torch.__version__}'; "
        "print(torch.__version__, torch.cuda.get_device_name(0))"
    )
    try:
        run([py, "-c", check])
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"{component} GPU 环境校验失败：CUDA Torch 不可用，请检查驱动或重新安装"
        ) from exc


def _verify_rocm_torch(py: str, component: str) -> None:
    check = (
        "import torch; "
        "hip=str(getattr(torch.version,'hip',None) or ''); "
        "rocm=str(getattr(torch.version,'rocm',None) or ''); "
        "assert hip and rocm.split('.')[0] == '10', f'Expected ROCm 10, got ROCm {rocm!r}, HIP {hip!r}'; "
        "assert torch.cuda.is_available(), 'ROCm GPU unavailable'; "
        "x=torch.ones(4,device='cuda'); "
        "assert (x+x).sum().cpu().item() == 8; "
        "print(torch.__version__, rocm, hip, torch.cuda.get_device_name(0))"
    )
    try:
        run([py, "-c", check])
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"{component} ROCm 10 校验失败：需要支持当前显卡及 Python 3.12 的 HIP Torch；"
            "请检查驱动、XB_TORCH_ROCM_INDEX 和 XB_ROCM_TORCH_VERSION。"
            "不会将 CPU/CUDA Torch 标记为 AMD 可用。"
        ) from exc


def _verify_rvc_runtime_imports(py: str) -> None:
    """安装后确认官方 RVC 推理栈的依赖真的存在。

    ``uv pip install`` 返回成功不代表环境完整（旧环境被中断、误删 site-packages
    等）。缺 ``faiss`` / ``numpy`` 时推理子进程只会报 ``No module named ...``，
    这里提前失败并列出缺失的包名，避免把半成品环境当成可用。
    """
    names = [
        "numpy",
        "faiss",
        "fairseq",
        "pyworld",
        "torchcrepe",
        "parselmouth",
        "librosa",
        "soundfile",
        "av",
        "scipy",
    ]
    probe = (
        "import importlib.util, json\n"
        f"names = {names!r}\n"
        "missing = [name for name in names if importlib.util.find_spec(name) is None]\n"
        "print(json.dumps(missing))\n"
    )
    print(c("y", f"$ {py} -c <RVC dependency probe>"))
    result = subprocess.run(
        [py, "-c", probe],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            "RVC 依赖自检失败：无法在 RVC 解释器中执行探测脚本。"
            "请重试 setup_env.bat --only rvc"
        )
    try:
        missing = json.loads((result.stdout or "").strip().splitlines()[-1])
    except (IndexError, ValueError) as exc:
        raise RuntimeError("RVC 依赖自检失败：探测脚本输出无法解析") from exc
    if missing:
        raise RuntimeError(
            "RVC 依赖安装不完整，缺少："
            + "、".join(str(item) for item in missing)
            + "。请检查上方 pip/uv 日志后重试 setup_env.bat --only rvc"
        )
    print(c("g", "    RVC 推理依赖自检通过"))


def _reaffirm_rocm_runtime(uv: str, py: str, *, component: str, include_vision: bool = False) -> None:
    # Dependency resolution can replace a vendor build with a public CPU build.
    # Reinstall only the selected binary pair, then execute a real HIP tensor op.
    run(uv_cmd(uv, "pip", "uninstall", "--python", py, "torch-directml"))
    uv_pip_install(
        uv, py, "--reinstall-package", "torch", "--reinstall-package", "torchaudio",
        *(["--reinstall-package", "torchvision"] if include_vision else []),
        *_modern_torch_specs(ROCM_STACK, include_vision=include_vision),
        index=TORCH_ROCM_INDEX, component=component,
        gpu_stack=ROCM_STACK, python_version=PYTHON_FOR_ENGINES,
    )
    _verify_rocm_torch(py, component)


def _activate_shared_cuda_runtime(
    uv: str,
    *,
    component: str,
    venv: Path,
    imports: tuple[str, ...],
    gpu_stack: str,
    cwd: Path | None = None,
) -> None:
    """Validate a modern GPU runtime before advertising it to the app."""
    py = venv_python(venv)
    shared_pending = SHARED_INSTALL_IN_PROGRESS or ROCM_SHARED_RUNTIME
    if not shared_pending:
        check_runtime_dependencies(uv, str(py))
    if gpu_stack == ROCM_STACK:
        _verify_rocm_torch(str(py), component)
    else:
        _verify_cuda_torch(str(py), component)
    modules = repr(imports)
    # DeepFilterNet 0.5.6 imports the removed torchaudio backend module
    # directly. Install the same compatibility shim used by model setup so
    # the import probe cannot reject an otherwise working runtime.
    probe_prefix = ""
    if "df.enhance" in imports:
        probe_prefix = (
            "import sys, types; "
            "import torchaudio; "
            "from collections import namedtuple; "
            "backend=sys.modules.setdefault('torchaudio.backend', types.ModuleType('torchaudio.backend')); "
            "common=sys.modules.setdefault('torchaudio.backend.common', types.ModuleType('torchaudio.backend.common')); "
            "common.AudioMetaData=getattr(common, 'AudioMetaData', namedtuple('AudioMetaData', 'sample_rate num_frames num_channels bits_per_sample encoding')); "
            "backend.common=common; torchaudio.backend=backend; "
        )
    probe = (
        probe_prefix
        + "import importlib; "
        + f"mods={modules}; "
        + "[importlib.import_module(name) for name in mods]; "
        + "print('imports_ok:', ', '.join(mods))"
    )
    try:
        run([str(py), "-c", probe], cwd=cwd)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"{component} 模块导入校验失败，未更新 runtime.json") from exc
    if not shared_pending:
        update_runtime_manifest_routes(gpu_stack, {component: py})
        print(c("g", f"    已启用 {component} 路由: {py}"))


def _activate_isolated_cu128_runtime(
    uv: str,
    *,
    component: str,
    venv: Path,
    imports: tuple[str, ...],
    cwd: Path | None = None,
) -> None:
    """Backward-compatible cu128 wrapper for older callers."""
    _activate_shared_cuda_runtime(
        uv,
        component=component,
        venv=venv,
        imports=imports,
        gpu_stack="cu128",
        cwd=cwd,
    )


def _install_fairseq_blackwell(pip) -> None:  # noqa: ANN001
    """Install the maintained fairseq fork with Windows CPython 3.12 wheels."""
    pip("fairseq-fixed==0.12.3.1")


def _patch_fairseq_weights_only(py: Path) -> None:
    """修复 fairseq 的 checkpoint_utils.py（仅在 Blackwell/新 torch 下调用）。

    torch>=2.6 默认 weights_only=True 会让 fairseq 加载 hubert/字典等 checkpoint 失败。
    该兼容现已统一由 worker 在「导入前 monkey-patch torch.load 设 weights_only=False」处理
    （见 rvc_worker / svc_worker），不再改写源码里的 torch.load。

    本函数只负责「修复」早期版本的错误补丁：当时用的正则无法处理嵌套括号，会把
    weights_only=False 误插进 torch.device(...)，得到
        torch.load(f, map_location=torch.device("cpu", weights_only=False))
    在 torch.device() 阶段即抛 TypeError，连带 hubert 加载失败、RVC 报
    'tuple' object has no attribute 'dtype'。这里把它还原回 torch.device("cpu")。
    幂等：无损坏时不改动。
    """
    try:
        out = _run_capture(
            [str(py), "-c", "import os,fairseq;print(os.path.dirname(fairseq.__file__))"],
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print(c("y", f"    定位 fairseq 失败，跳过修复：{exc}"))
        return
    base = (out.stdout or "").strip()
    if not base:
        print(c("y", "    未找到 fairseq 安装路径，跳过修复"))
        return
    cu = Path(base) / "checkpoint_utils.py"
    if not cu.exists():
        print(c("y", f"    未找到 {cu}，跳过修复"))
        return
    text = cu.read_text(encoding="utf-8", errors="replace")
    # 还原早期错误补丁：把误插进 torch.device(...) 的 weights_only 去掉（兼容单双引号/空格）
    fixed = re.sub(
        r"""torch\.device\(\s*(['"])cpu\1\s*,\s*weights_only\s*=\s*False\s*\)""",
        lambda m: f"torch.device({m.group(1)}cpu{m.group(1)})",
        text,
    )
    if fixed != text:
        cu.write_text(fixed, encoding="utf-8")
        print(c("g", "    已修复 fairseq checkpoint_utils 的 torch.device 误插补丁"))
    else:
        print(c("g", "    fairseq checkpoint_utils 无需修复（weights_only 由 worker 运行时处理）"))


def _require_rvc_engine_source() -> None:
    """Ensure the bundled official RVC engine is present (like so-vits-svc)."""
    pipeline = RVC_DIR / "infer" / "modules" / "vc" / "pipeline.py"
    session = RVC_DIR / "rvc_session.py"
    if pipeline.is_file() and session.is_file():
        return
    raise RuntimeError(
        "engines/rvc 官方推理代码缺失。请用完整安装包安装，"
        "或从仓库/分卷补齐 engines/rvc 后重试。"
    )


def step_rvc(uv: str, gpu_stack: str) -> None:
    hr(f"7/12 RVC 推理环境 {RVC_VENV.name}（官方 infer 栈）")
    payload_ready = engine_payload_present("rvc")
    if payload_ready:
        _require_rvc_engine_source()
    else:
        print(
            c(
                "y",
                "    RVC 引擎文件未安装，仅安装共享运行环境依赖；请在软件内选择 RVC 从魔搭下载引擎文件",
            )
        )
    use_blackwell = gpu_stack == "cu128"
    use_modern_cuda = gpu_stack in {"cu126", "cu128", ROCM_STACK}
    use_gpu = gpu_stack in {"cu126", "cu128"}
    use_directml = gpu_stack == "directml"
    # RVC 推理在独立环境运行（内置官方 infer 栈），与 so-vits 栈隔离。
    # 官方代码随程序分发，这里只装 fairseq/faiss/pyworld 等推理依赖，并在安装后
    # 立即预置 hubert / rmvpe 底模，避免首次推理因 HuggingFace 连接失败而报错。
    target_py = _rvc_python_for_stack(gpu_stack)
    venv = runtime_venv("rvc", RVC_VENV)
    ensure_venv(uv, venv, target_py)
    py = str(venv_python(venv))
    pip = make_pip(
        uv,
        py,
        component="rvc",
        gpu_stack=gpu_stack,
        python_version=target_py,
    )

    # uv venv 默认不含 setuptools；fairseq 运行时可能用到 pkg_resources，先补齐
    pip("setuptools<81", "wheel")
    if use_directml:
        _install_directml_runtime(pip)
        pip(*RVC_INFERENCE_DEPS)
        _reaffirm_directml_runtime(
            uv,
            py,
            component="rvc",
            python_version=target_py,
        )
        _verify_rvc_runtime_imports(py)
        if payload_ready:
            seed_rvc_base_models(venv_python(RVC_VENV))
        _verify_directml_torch(py, "RVC")
        # Keep DirectML as an independent route. A ROCm/CUDA installation may
        # already own the primary ``rvc`` route, so never overwrite it with
        # the incompatible torch-directml environment.
        update_runtime_manifest_routes(
            gpu_stack,
            {"rvc-directml": Path(py)},
            layout="routed",
        )
        print(c("g", "RVC 推理环境就绪（AMD DirectML；RMVPE 使用 CPU 稳定路径）"))
        return
    if use_modern_cuda:
        # CUDA and ROCm use Python 3.12 with modern Torch.
        # fairseq 会带回 hydra/omegaconf，装完再就地打 weights_only 补丁，
        # 否则新 torch 加载 hubert/字典会报 "Weights only load failed"。
        pip(*_modern_torch_specs(gpu_stack), index=_modern_torch_index(gpu_stack))
        pip(*RVC_INFERENCE_DEPS)
        _verify_rvc_runtime_imports(py)
        if payload_ready:
            seed_rvc_base_models(venv_python(RVC_VENV))
        # 兜底：fairseq 可能把 CUDA torch 换成同号 CPU 版 → 强制校正回当前栈
        _reaffirm_modern_torch(
            uv,
            py,
            component="rvc",
            python_version=target_py,
            gpu_stack=gpu_stack,
        )
        _patch_fairseq_weights_only(venv_python(RVC_VENV))
        _activate_shared_cuda_runtime(
            uv,
            component="rvc",
            venv=venv,
            imports=("faiss", "fairseq", "pyworld", "torchcrepe"),
            gpu_stack=gpu_stack,
        )
        print(c("g", f"RVC 推理环境就绪（共享 {gpu_stack}）"))
        return

    # 兼容旧目录的 RVC 路径；当前 NVIDIA 仍使用 cu126。
    torch_specs = ["torch==2.5.1", "torchaudio==2.5.1"]
    torch_index = TORCH_RVC_CUDA_INDEX if use_gpu else TORCH_CPU_INDEX
    pip(*torch_specs, index=torch_index)
    # 官方 RVC 推理栈依赖（fairseq / faiss / F0 提取等）
    pip(*RVC_INFERENCE_DEPS)
    if use_gpu:
        _reaffirm_torch_wheels(
            uv,
            py,
            torch_specs,
            torch_index,
            "cu126",
            component="rvc",
            gpu_stack=gpu_stack,
            python_version=target_py,
        )
    _verify_rvc_runtime_imports(py)
    if payload_ready:
        seed_rvc_base_models(venv_python(RVC_VENV))
    print(c("g", "RVC 推理环境就绪"))


SEEDVC_REQ_DENY = {
    "torch",
    "torchvision",
    "torchaudio",
    "gradio",
    "sounddevice",
    "freesimplegui",
    # resemblyzer is only imported by Seed-VC's eval.py. Its unmaintained
    # webrtcvad dependency has no Windows cp312 wheel and otherwise forces a
    # local MSVC build, which is unnecessary for XB-SVCB file inference.
    "resemblyzer",
    "webrtcvad",
}

DDSP_REQ_DENY = {
    "freesimplegui",
    "sounddevice",
    # Upstream lists both `gin` and `gin_config`. The `gin` project on PyPI is
    # unrelated and only publishes legacy, non-PEP 625 source archives; the
    # required `import gin` module is provided by the retained gin_config line.
    "gin",
}

# DDSP 6.3 leaves Transformers unpinned. Transformers 5.x imports the public
# torch.distributed.tensor.DTensor API during every HuBERT import, but the
# torch 2.4.1 runtime required by torch-directml does not export that API.
# SeedVC already validates 4.46.3 with the same HuBERT/Whisper generation, so
# keep DDSP on that compatible 4.x release across all accelerator stacks.
DDSP_REQ_OVERRIDES = {
    "transformers": "transformers==4.46.3",
}

# The bundled DeepFilterNet3 checkpoint is intentionally much smaller than
# the SVC base models checked by _is_large_model_file().
DEEPFILTER_CHECKPOINT_MIN_BYTES = 8 * 1024 * 1024


def step_seedvc(uv: str, gpu_stack: str) -> None:
    hr("8/12 SeedVC 推理环境 engines/seed-vc + .venv-seedvc")
    payload_ready = engine_payload_present("seedvc")
    if payload_ready:
        fetch_seedvc()

    use_blackwell = gpu_stack == "cu128"
    use_modern_cuda = gpu_stack in {"cu126", "cu128", ROCM_STACK}
    use_gpu = gpu_stack in {"cu126", "cu128"}
    use_directml = gpu_stack == "directml"

    target_py = PYTHON_FOR_ENGINES
    venv = runtime_venv("seedvc", SEEDVC_VENV)
    ensure_venv(uv, venv, target_py)
    py = str(venv_python(venv))
    pip = make_pip(
        uv,
        py,
        component="seedvc",
        gpu_stack=gpu_stack,
        python_version=target_py,
    )

    pip("setuptools<81", "wheel")
    if use_directml:
        torch_specs: list[str] = []
        torch_index = ""
    elif use_modern_cuda:
        torch_specs = _modern_torch_specs(gpu_stack)
        torch_index = _modern_torch_index(gpu_stack)
    else:
        torch_specs = ["torch==2.5.1", "torchaudio==2.5.1"]
        torch_index = TORCH_CUDA_INDEX if use_gpu else TORCH_CPU_INDEX
    _install_selected_torch_runtime(
        pip,
        use_directml=use_directml,
        torch_specs=torch_specs,
        torch_index=torch_index,
    )

    req = engine_requirements_path("seedvc")
    if req.is_file():
        filtered = _filter_requirements(req, extra_deny=SEEDVC_REQ_DENY,
                                        overrides=_core_requirement_overrides("seedvc"))
        pip("-r", str(filtered))
    else:
        print(c("r", "    未找到 SeedVC requirements.txt，跳过依赖安装（请检查仓库）"))

    if payload_ready:
        seed_seedvc_base_models(venv_python(venv))
    else:
        print(
            c(
                "y",
                "    SeedVC 引擎文件未安装，仅安装共享运行环境依赖；请在软件内选择 SeedVC 从魔搭下载引擎文件",
            )
        )

    if use_directml:
        _reaffirm_directml_runtime(
            uv,
            py,
            component="seedvc",
            python_version=target_py,
        )
        _verify_directml_torch(py, "SeedVC")
        print(c("g", "SeedVC 推理环境就绪（AMD DirectML；RMVPE 使用 CPU 稳定路径）"))
    elif use_modern_cuda:
        _reaffirm_modern_torch(
            uv,
            py,
            component="seedvc",
            python_version=target_py,
            gpu_stack=gpu_stack,
        )
        print(c("g", f"SeedVC 推理环境就绪（{gpu_stack}）"))
    elif use_gpu:
        _reaffirm_torch_wheels(
            uv,
            py,
            torch_specs,
            torch_index,
            "cu126",
            component="seedvc",
            gpu_stack=gpu_stack,
            python_version=target_py,
        )
        print(c("g", "SeedVC 推理环境就绪（cu126）"))
    else:
        print(c("g", "SeedVC 推理环境就绪（CPU）"))


def _install_ddsp_legacy_runtime(uv: str, gpu_stack: str) -> None:
    stack = "cpu" if gpu_stack == "directml" else gpu_stack
    venv = ROOT / ".venv-ddsp-legacy"
    ensure_venv(uv, venv, PYTHON_FOR_ENGINES)
    py = str(venv_python(venv))
    pip = make_pip(uv, py, component="ddsp-legacy", gpu_stack=stack, python_version=PYTHON_FOR_ENGINES)
    pip("setuptools<81", "wheel")
    modern = stack in {"cu126", "cu128", ROCM_STACK}
    specs = _modern_torch_specs(stack) if modern else ["torch==2.5.1", "torchaudio==2.5.1"]
    index = _modern_torch_index(stack) if modern else TORCH_CPU_INDEX
    pip(*specs, index=index)
    requirements = _filter_requirements(
        engine_requirements_path("ddsp"), extra_deny=DDSP_REQ_DENY,
        overrides={**PYTHON312_REQ_OVERRIDES, **DDSP_REQ_OVERRIDES},
        output=ROOT / ".tmp" / "ddsp-legacy-requirements.txt",
    )
    pip("-r", str(requirements), "fairseq-fixed==0.12.3.1", "einops", "local-attention")
    if modern:
        _reaffirm_modern_torch(uv, py, component="ddsp-legacy", python_version=PYTHON_FOR_ENGINES, gpu_stack=stack)
    run(uv_cmd(uv, "pip", "check", "--python", py))
    if engine_payload_present("ddsp"):
        for folder in ("legacy", "6.2"):
            modules = "ddsp.vocoder,reflow.vocoder" + (",diffusion.vocoder" if folder == "legacy" else "")
            run([py, "-c", f"import sys; sys.path.insert(0,sys.argv[1]); import {modules}; print('DDSP {folder} imports OK')", str(DDSP_DIR / folder)])


def step_ddsp(uv: str, gpu_stack: str) -> None:
    hr("9/12 DDSP-SVC 推理环境 engines/ddsp-svc + .venv-ddsp")
    payload_ready = engine_payload_present("ddsp")
    if payload_ready:
        fetch_ddsp()

    use_blackwell = gpu_stack == "cu128"
    use_modern_cuda = gpu_stack in {"cu126", "cu128", ROCM_STACK}
    use_gpu = gpu_stack in {"cu126", "cu128"}
    # DirectML is installed for explicit DDSP experiments. The worker keeps
    # auto inference on CPU because a successful GPU render may be distorted.
    use_directml = gpu_stack == "directml"

    target_py = PYTHON_FOR_ENGINES
    venv = runtime_venv("ddsp", DDSP_VENV)
    ensure_venv(uv, venv, target_py)
    py = str(venv_python(venv))
    pip = make_pip(
        uv,
        py,
        component="ddsp",
        gpu_stack=gpu_stack,
        python_version=target_py,
    )

    pip("setuptools<81", "wheel")
    if use_directml:
        torch_specs: list[str] = []
        torch_index = ""
    elif use_modern_cuda:
        torch_specs = _modern_torch_specs(gpu_stack)
        torch_index = _modern_torch_index(gpu_stack)
    else:
        torch_specs = ["torch==2.5.1", "torchaudio==2.5.1"]
        torch_index = TORCH_CUDA_INDEX if use_gpu else TORCH_CPU_INDEX
    _install_selected_torch_runtime(
        pip,
        use_directml=use_directml,
        torch_specs=torch_specs,
        torch_index=torch_index,
    )

    requirements = engine_requirements_path("ddsp")
    if requirements.is_file():
        filtered = _filter_requirements(
            requirements,
            extra_deny=DDSP_REQ_DENY | (DIRECTML_EXTRA_DENY if use_directml else set()),
            overrides=_core_requirement_overrides("ddsp"),
        )
        pip("-r", str(filtered))
    else:
        raise RuntimeError("未找到 DDSP-SVC requirements.txt")
    if payload_ready:
        seed_ddsp_base_models()
    else:
        print(
            c(
                "y",
                "    DDSP-SVC 引擎文件未安装，仅安装共享运行环境依赖；请在软件内选择 DDSP-SVC 从魔搭下载引擎文件",
            )
        )

    if use_directml:
        _reaffirm_directml_runtime(
            uv,
            py,
            component="ddsp",
            python_version=target_py,
        )
        _verify_directml_torch(py, "DDSP-SVC")
        _verify_ddsp_hubert(py)
        print(c("g", "DDSP-SVC 推理环境就绪（自动使用 CPU；显式选择 DirectML 可尝试实验推理）"))
    elif use_modern_cuda:
        _reaffirm_modern_torch(
            uv,
            py,
            component="ddsp",
            python_version=target_py,
            gpu_stack=gpu_stack,
        )
        _verify_cuda_torch(py, "DDSP-SVC")
        _verify_ddsp_hubert(py)
        print(c("g", f"DDSP-SVC 推理环境就绪（{gpu_stack}）"))
    elif use_gpu:
        _reaffirm_torch_wheels(
            uv,
            py,
            torch_specs,
            torch_index,
            "cu126",
            component="ddsp",
            gpu_stack=gpu_stack,
            python_version=target_py,
        )
        _verify_cuda_torch(py, "DDSP-SVC")
        _verify_ddsp_hubert(py)
        print(c("g", "DDSP-SVC 推理环境就绪（cu126）"))
    else:
        _verify_ddsp_hubert(py)
        print(c("g", "DDSP-SVC 推理环境就绪（CPU）"))
    _install_ddsp_legacy_runtime(uv, gpu_stack)


def _prepare_vocal_deepfilter_model(py: str) -> Path:
    """Deploy and validate the bundled model without consulting the user cache."""
    model_dir = VOCAL_MODELS_DIR / "DeepFilterNet3"
    bundled_rel = (
        "vocal-enhancement/DeepFilterNet/DeepFilterNet/Cache/DeepFilterNet3"
    )
    if not copy_bundled(bundled_rel, model_dir):
        raise RuntimeError("安装包缺少 DeepFilterNet3 自带模型")

    config_file = model_dir / "config.ini"
    checkpoint = model_dir / "checkpoints" / "model_120.ckpt.best"
    try:
        checkpoint_ready = (
            checkpoint.is_file()
            and checkpoint.stat().st_size >= DEEPFILTER_CHECKPOINT_MIN_BYTES
        )
    except OSError:
        checkpoint_ready = False
    if not config_file.is_file() or not checkpoint_ready:
        raise RuntimeError(
            "DeepFilterNet3 自带模型不完整：需要 config.ini 与完整的 model_120.ckpt.best"
        )

    # appdirs uses the Windows known-folder API and ignores a LOCALAPPDATA
    # override. Passing the model directory explicitly keeps install and runtime
    # fully offline and independent of the current user's cache.
    check = r"""
import sys, types
from collections import namedtuple
import soundfile as sf
import torchaudio
try:
    from torchaudio.backend.common import AudioMetaData
except ImportError:
    AudioMetaData = namedtuple("AudioMetaData", "sample_rate num_frames num_channels bits_per_sample encoding")
    backend = sys.modules.setdefault("torchaudio.backend", types.ModuleType("torchaudio.backend"))
    common = types.ModuleType("torchaudio.backend.common")
    common.AudioMetaData = AudioMetaData
    backend.common = common
    sys.modules["torchaudio.backend.common"] = common
if not hasattr(torchaudio, "info"):
    def info(uri, **kwargs):
        item = sf.info(str(uri))
        subtype = str(item.subtype or "")
        digits = "".join(ch for ch in subtype if ch.isdigit())
        return AudioMetaData(int(item.samplerate), int(item.frames), int(item.channels), int(digits) if digits else 0, subtype)
    torchaudio.info = info
from df.enhance import init_df
init_df(sys.argv[1], log_file=None)
"""
    compatibility_env = {"TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD": "1"}
    try:
        run([py, "-c", check, str(model_dir)], env=compatibility_env)
    except subprocess.CalledProcessError as exc:
        # Preserve the original Python traceback; ``run`` otherwise exposes
        # only the unhelpful Windows exit code and hides model incompatibility
        # or missing DLL details from the installer log.
        print(c("r", f"DeepFilterNet3 模型初始化失败（exit {exc.returncode}）："))
        try:
            probe = _run_capture(
                [py, "-c", check, str(model_dir)],
                timeout=None,
                env={**os.environ, **compatibility_env},
            )
            if probe.stdout:
                print(probe.stdout.rstrip())
            if probe.stderr:
                print(probe.stderr.rstrip(), file=sys.stderr)
        except OSError as probe_exc:
            print(c("r", f"无法重新获取 DeepFilterNet traceback：{probe_exc}"))
        raise
    return model_dir


def step_vocal(uv: str, gpu_stack: str) -> None:
    hr(f"10/12 AI 歌声增强环境 {VOCAL_VENV.name}")
    venv = runtime_venv("vocal", VOCAL_VENV)
    ensure_venv(uv, venv, PYTHON_FOR_ENGINES)
    py = str(venv_python(venv))
    pip = make_pip(
        uv,
        py,
        component="vocal",
        gpu_stack=gpu_stack,
        python_version=PYTHON_FOR_ENGINES,
    )

    # Vocal's deepfilternet==0.5.6 requires packaging<24, while wheel>=0.47
    # requires packaging>=24. Vocal installs only prebuilt wheels, so it does
    # not need wheel at runtime; keeping it out avoids an impossible resolver.
    pip("setuptools<81")
    if gpu_stack in {"cu126", "cu128", ROCM_STACK}:
        torch_specs = _modern_torch_specs(gpu_stack)
        torch_index = _modern_torch_index(gpu_stack)
    else:
        # Explicit CPU and legacy DirectML use CPU for this component.
        torch_specs = ["torch==2.5.1", "torchaudio==2.5.1"]
        torch_index = TORCH_CPU_INDEX
    pip(*torch_specs, index=torch_index)
    if gpu_stack in {"cu126", "cu128", ROCM_STACK}:
        # deepfilternet==0.5.6 requires packaging<24, while wheel>=0.47
        # requires packaging>=24. Remove the SVC/RVC build wheel before
        # resolving Vocal's runtime dependencies.
        run(uv_cmd(uv, "pip", "uninstall", "--python", py, "wheel"))
    pip(
        "numpy==1.26.4",
        "scipy<1.15",
        "librosa==0.10.2",
        "matplotlib<3.9",
        "torchlibrosa==0.1.0",
        "PyYAML",
        "packaging==23.2",
        "deepfilternet[soundfile]==0.5.6",
        "pedalboard==0.9.24",
        "praat-parselmouth==0.4.6",
    )
    if gpu_stack == ROCM_STACK:
        _reaffirm_rocm_runtime(uv, py, component="vocal")
    elif gpu_stack in {"cu126", "cu128"}:
        _reaffirm_torch_wheels(
            uv,
            py,
            torch_specs,
            torch_index,
            gpu_stack,
            component="vocal",
            gpu_stack=gpu_stack,
            python_version=PYTHON_FOR_ENGINES,
        )

    _prepare_vocal_deepfilter_model(py)
    (VOCAL_MODELS_DIR / "runtime.ready").write_text(
        "deepfilternet=0.5.6\npedalboard=0.9.24\npraat-parselmouth=0.4.6\n",
        encoding="ascii",
    )
    if gpu_stack in {"cu126", "cu128", ROCM_STACK}:
        _activate_shared_cuda_runtime(
            uv,
            component="vocal",
            venv=venv,
            imports=("df.enhance", "pedalboard"),
            gpu_stack=gpu_stack,
        )
    print(c("g", "AI 歌声增强环境与模型就绪"))


def step_hub(uv: str, gpu_stack: str) -> None:
    hr("11/12 模型上传组件 .venv-hub（modelscope）")
    # 仅「分享到模型站（上传）」需要 modelscope SDK；搜索 / 下载走纯 HTTP，不依赖本环境。
    # 用 3.12（与 UVR 一致），装 modelscope hub 能力即可（上传用 upload_folder，无需本地 git）。
    ensure_venv(uv, HUB_VENV, PYTHON_FOR_ENGINES)
    py = str(venv_python(HUB_VENV))
    pip = make_pip(
        uv,
        py,
        component="hub",
        gpu_stack=gpu_stack,
        python_version=PYTHON_FOR_ENGINES,
    )

    # uv venv 默认不含 setuptools，modelscope 运行时可能用到 pkg_resources，先补齐
    pip("setuptools<81", "wheel")
    # modelscope SDK（含 hub 上传能力）+ 依赖
    pip("modelscope", "requests", "tqdm")
    print(c("g", "模型上传组件就绪"))


def step_models(uv: str) -> None:
    hr("12/12 底模 + UVR 模型（自带优先，缺失才联网下载）")
    if ASSETS_MODELS_DIR.exists():
        print(c("g", f"  检测到自带模型目录：{ASSETS_MODELS_DIR}"))
    else:
        print(c("y", "  未发现自带模型目录，全部走联网下载"))

    if engine_payload_present("svc"):
        PRETRAIN_DIR.mkdir(parents=True, exist_ok=True)
        # 1) ContentVec —— so-vits-svc 4.1 默认语音编码器（vec768l12）所需的真正模型
        print(c("b", "  · ContentVec (checkpoint_best_legacy_500.pt)"))
        cv_dest = PRETRAIN_DIR / "checkpoint_best_legacy_500.pt"
        if not copy_bundled("pretrain/checkpoint_best_legacy_500.pt", cv_dest):
            download(hf_urls(HF_PATH_CONTENTVEC), cv_dest)

        # 2) NSF-HiFiGAN（pretrain/nsf_hifigan 目录）
        print(c("b", "  · NSF-HiFiGAN"))
        nsf_dest = PRETRAIN_DIR / "nsf_hifigan"
        if not (nsf_dest / "model").exists():
            if not copy_bundled("pretrain/nsf_hifigan", nsf_dest):
                with tempfile.TemporaryDirectory() as td:
                    zp = Path(td) / "nsf_hifigan.zip"
                    download(gh_urls(NSF_HIFIGAN_GH), zp)
                    extract_zip(zp, PRETRAIN_DIR)  # 压缩包内含 nsf_hifigan/ 目录
                if not nsf_dest.exists():
                    print(c("r", "    解压后未见 nsf_hifigan 目录，请手动检查"))
        else:
            print(c("g", "    已存在，跳过"))

        # 3) RMVPE（F0 预测器）
        print(c("b", "  · RMVPE"))
        rmvpe_dest = PRETRAIN_DIR / "rmvpe.pt"
        if not rmvpe_dest.exists():
            if not copy_bundled("pretrain/rmvpe.pt", rmvpe_dest):
                with tempfile.TemporaryDirectory() as td:
                    zp = Path(td) / "rmvpe.zip"
                    download(gh_urls(RMVPE_GH), zp)
                    extract_zip(zp, Path(td))
                    found = next(Path(td).rglob("model.pt"), None) or next(
                        Path(td).rglob("rmvpe.pt"), None
                    )
                    if found:
                        shutil.copyfile(found, rmvpe_dest)
                    else:
                        print(c("r", "    解压后未找到 model.pt，请手动放置 rmvpe.pt"))
        else:
            print(c("g", "    已存在，跳过"))

        # 3b) FCPE：高音域素材自动切换，发布安装包必须离线携带。
        print(c("b", "  · FCPE（高音域自适应）"))
        if not copy_bundled("pretrain/fcpe.pt", PRETRAIN_DIR / "fcpe.pt"):
            raise RuntimeError("安装包缺少高音域 FCPE 模型：assets/models/pretrain/fcpe.pt")
    else:
        print(c("y", "  So-VITS-SVC 引擎文件未安装，跳过 SVC 底模预置（UVR 模型仍会准备）"))

    # 4) UVR 分离模型：自带优先，缺失再用 audio-separator 联网下载
    print(c("b", "  · UVR 分离模型（5_HP-Karaoke / DeEcho-DeReverb）"))
    UVR_MODELS_DIR.mkdir(parents=True, exist_ok=True)

    # 4a) audio-separator 模型数据 JSON（清单 + 参数表）：放进模型目录即可离线，
    #     避免运行时去 raw.githubusercontent.com 拉取而超时报错。
    print(c("b", "  · UVR 模型数据（download_checks / vr / mdx）"))
    for name in UVR_SUPPORT_FILES:
        dest = UVR_MODELS_DIR / name
        if dest.exists() and dest.stat().st_size > 0:
            print(c("g", f"    已存在，跳过：{name}"))
            continue
        if copy_bundled(f"uvr/{name}", dest):
            continue
        try:
            download(gh_urls(UVR_DATA_RAW_PREFIX + UVR_SUPPORT_GH[name]), dest)
        except Exception as exc:  # noqa: BLE001 - 非致命：运行时仍会尝试联网拉取
            print(c("y", f"    {name} 下载失败（{exc}）；首次分离时将尝试联网获取"))

    missing: list[str] = []
    for name in UVR_MODEL_NAMES:
        if not copy_bundled(f"uvr/{name}", UVR_MODELS_DIR / name):
            missing.append(name)

    if missing:
        uvr_py = venv_python(runtime_venv("uvr", UVR_VENV))
        if uvr_py.exists():
            print(c("y", f"    以下模型无自带，联网下载：{', '.join(missing)}"))
            dl = (
                "from audio_separator.separator import Separator;"
                "import sys;"
                "s=Separator(model_file_dir=sys.argv[1]);"
                "[s.download_model_files(m) for m in sys.argv[2:]]"
            )
            try:
                run([str(uvr_py), "-c", dl, str(UVR_MODELS_DIR), *missing])
            except subprocess.CalledProcessError:
                # 旧版本无 download_model_files，则用 load_model 触发下载
                dl2 = (
                    "from audio_separator.separator import Separator;"
                    "import sys;"
                    "s=Separator(model_file_dir=sys.argv[1]);"
                    "[s.load_model(model_filename=m) for m in sys.argv[2:]]"
                )
                run([str(uvr_py), "-c", dl2, str(UVR_MODELS_DIR), *missing])
        else:
            print(c("r", "    共享 UVR 环境不存在且无自带模型，跳过（请先跑 uvr 步骤或放置自带模型）"))
    print(c("g", "模型就绪"))


STEPS = {
    "app": lambda uv, stack: step_app(uv),
    "plugins": lambda uv, stack: step_plugins(uv),
    "web": lambda uv, stack: step_web(),
    "uvr": lambda uv, stack: step_uvr(uv, stack),
    "pymss": lambda uv, stack: step_pymss(uv, stack),
    "svc": lambda uv, stack: step_svc(uv, stack),
    "rvc": lambda uv, stack: step_rvc(uv, stack),
    "seedvc": lambda uv, stack: step_seedvc(uv, stack),
    "ddsp": lambda uv, stack: step_ddsp(uv, stack),
    "vocal": lambda uv, stack: step_vocal(uv, stack),
    "hub": lambda uv, stack: step_hub(uv, stack),
    "models": lambda uv, stack: step_models(uv),
}
ORDER = ["app", "plugins", "web", "uvr", "pymss", "svc", "rvc", "seedvc", "ddsp", "vocal", "hub", "models"]


_PROGRESS_LOCK = threading.Lock()
_PROGRESS_VALUE = 0
_PROGRESS_SPAN = (0, 100)
_PROGRESS_DOWNLOAD_LAST = -1


def _current_progress() -> int:
    with _PROGRESS_LOCK:
        return _PROGRESS_VALUE


def set_progress_span(start: int, end: int) -> None:
    """当前步骤占用的进度区间（0-100），供下载/安装期间细粒度上报。"""
    global _PROGRESS_SPAN
    start = max(0, min(100, int(start)))
    end = max(start, min(100, int(end)))
    _PROGRESS_SPAN = (start, end)


def installer_progress(percent: int, message: str) -> None:
    """Emit progress markers consumed by the Inno installer."""
    global _PROGRESS_VALUE
    if os.environ.get("XB_FROM_INSTALLER") != "1":
        return
    percent = max(0, min(100, int(percent)))
    with _PROGRESS_LOCK:
        if percent <= _PROGRESS_VALUE:
            return
        _PROGRESS_VALUE = percent
    print(f"[XB-PROGRESS] {percent} {message}", flush=True)


def _download_progress(done: int, total: int, message: str) -> None:
    """把单个文件的下载进度映射进当前步骤区间，避免长下载期间进度条停住。"""
    global _PROGRESS_DOWNLOAD_LAST
    if total <= 0:
        return
    span_start, span_end = _PROGRESS_SPAN
    current = _current_progress()
    low = max(span_start, current)
    high = max(low + 1, span_end - 1)
    percent = low + int((high - low) * min(1.0, done / total))
    if percent == _PROGRESS_DOWNLOAD_LAST:
        return
    _PROGRESS_DOWNLOAD_LAST = percent
    installer_progress(min(high, percent), message)


def main() -> int:
    global CORE_COMPAT_WHEEL
    p = argparse.ArgumentParser(description="XB-SVCB 一键安装器")
    p.add_argument(
        "--root",
        default=None,
        help="安装根目录（引擎/虚拟环境/模型都装到此处）；默认取脚本上级目录",
    )
    p.add_argument("--cpu", action="store_true", help="安装 CPU 版")
    p.add_argument("--gpu", action="store_true", help="请求安装 GPU 版；自动选择 NVIDIA CUDA 或 AMD ROCm 10")
    p.add_argument("--rocm10", "--rocm", dest="rocm10", action="store_true", help="安装 AMD ROCm 10 推理环境")
    p.add_argument("--directml", action="store_true", help="强制安装 AMD/Windows DirectML 推理环境")
    p.add_argument(
        "--cu128",
        action="store_true",
        help="请求按 50 系（Blackwell, cu128 + torch2.7）安装；会复核实际显卡",
    )
    p.add_argument(
        "--cu126",
        action="store_true",
        help="请求按 40 系及以下 NVIDIA（cu126 + torch2.7）安装",
    )
    p.add_argument(
        "--no-cu128",
        dest="no_cu128",
        action="store_true",
        help="兼容旧参数：等价于请求使用 40 系及以下的 cu126 栈",
    )
    p.add_argument(
        "--consolidated",
        action="store_true",
        help="使用 NVIDIA 两层共享布局；发布流程优先调用 install_shared.py",
    )
    p.add_argument("--core-compat-wheel", type=Path,
                   help="共享核心兼容配方使用的本地 AudioTools 0.7.2+xb1 wheel；必须与 --consolidated 一起使用")
    p.add_argument("--core-profile", choices=["core-cu128"],
                   help="使用已固定版本和本地 wheel 哈希的 core-cu128 配方；与 --core-compat-wheel 互斥")
    p.add_argument("--preflight-only", action="store_true",
                   help="仅解析共享依赖并生成约束，不安装包/模型或更新路由；可用 UV_OFFLINE=1 禁止联网")
    p.add_argument(
        "--only",
        choices=ORDER,
        nargs="+",
        help="只执行指定步骤（可多选）：app plugins web uvr pymss svc rvc seedvc ddsp vocal hub models",
    )
    for s in ORDER:
        p.add_argument(f"--skip-{s}", action="store_true", help=f"跳过 {s} 步骤")
    args = p.parse_args()
    if (args.core_compat_wheel or args.core_profile or args.preflight_only) and not args.consolidated:
        p.error("--core-compat-wheel / --core-profile / --preflight-only 必须与 --consolidated 一起使用")
    if args.core_profile and args.core_compat_wheel:
        p.error("--core-profile 与 --core-compat-wheel 不能同时使用")
    CORE_COMPAT_WHEEL = args.core_compat_wheel.expanduser().resolve() if args.core_compat_wheel else None
    selected = args.only if args.only else [s for s in ORDER if not getattr(args, f"skip_{s}")]

    installer_progress(2, "Resolving runtime root")
    try:
        if args.root:
            _derive_paths(Path(args.root).expanduser().resolve())
        elif _DERIVED_ROOT is None:
            # 直接运行 python install/install.py（install.ps1 与 README 的用
            # 法）时也必须把 uv/pip 缓存固定到安装目录；否则 uv 默认把几 GB
            # 缓存写进系统盘的 %LOCALAPPDATA%，小容量 C: 会中途装失败。
            _derive_paths(ROOT)
    except (OSError, RuntimeError) as exc:
        print(c("r", str(exc)))
        return 1
    try:
        _configure_core_profile(args.core_profile)
    except (OSError, ValueError, KeyError) as exc:
        print(c("r", str(exc)))
        return 1

    hr("XB-SVCB 安装器")
    print(f"安装根目录: {ROOT}")
    report_storage_layout()

    if args.rocm10 and (args.cpu or args.directml or args.cu126 or args.cu128 or args.no_cu128):
        p.error("--rocm10 不能与 CPU/DirectML/CUDA 栈参数同时使用")
    if args.cpu and (args.gpu or args.directml or args.cu126 or args.cu128 or args.no_cu128):
        print(c("r", "--cpu 不能与 GPU/CUDA 参数同时使用"))
        return 2
    if args.directml and (args.cu128 or args.cu126 or args.no_cu128):
        print(c("r", "--directml 不能与 CUDA 栈参数同时使用"))
        return 2
    if args.cu128 and (args.cu126 or args.no_cu128):
        print(c("r", "--cu128 不能与 --cu126/--no-cu128 同时使用"))
        return 2
    if args.cu126 and args.no_cu128:
        print(c("r", "--cu126 与 --no-cu128 不能同时使用"))
        return 2
    detected_stack = (
        "cpu" if args.cpu else
        ROCM_STACK if args.rocm10 else
        "directml" if args.directml else
        "cu126" if (args.cu126 or args.no_cu128) else
        detect_gpu_stack()
    )
    if (args.cu126 or args.no_cu128) and detect_gpu_stack() == "cu128":
        print(c("y", "检测到 Blackwell 显卡，忽略 cu126 请求并改用 cu128。"))
        detected_stack = "cu128"
    if args.gpu and detected_stack == "cpu":
        print(c("y", "未检测到兼容 NVIDIA/AMD 显卡，已改用 CPU 版 torch。"))
    if args.no_cu128 and detected_stack == "cu128":
        print(c("y", "检测到 NVIDIA 显卡，忽略旧 CUDA 栈请求，统一改用 cu128。"))
    installer_progress(8, "Checking GPU runtime")
    if detected_stack == "cu128":
        mode = c("g", "CUDA · Blackwell/50系 (cu128 + torch" + TORCH_BLACKWELL_VER + ")")
    elif detected_stack == "cu126":
        mode = c("g", "CUDA · 40系及以下 (cu126 + torch2.7.1)")
    elif detected_stack == ROCM_STACK:
        mode = c("g", f"AMD · ROCm 10 ({TORCH_ROCM_INDEX})")
    elif detected_stack == "directml":
        mode = c("g", "AMD · DirectML (torch " + TORCH_DIRECTML_TORCH_VER + ")")
    else:
        mode = c("y", "CPU")
    print(f"安装模式: {mode}")
    if detected_stack == "directml" and not args.directml:
        print("（检测到 AMD Radeon，自动选择 DirectML；如需 CPU 请加 --cpu）")
    elif detected_stack in {"cu126", "cu128"} and not args.gpu:
        print("（检测到 NVIDIA 显卡，自动选择 CUDA；如需 CPU 请加 --cpu）")
    if detected_stack == "cu128" and not args.cu128:
        print("（检测到 NVIDIA 显卡，自动使用统一 cu128 栈）")
    _configure_runtime_layout(consolidated=args.consolidated, gpu_stack=detected_stack)
    if not args.only:
        # 默认安装只把 svc 作为完整歌声引擎；rvc/seedvc/ddsp 的源码与权重
        # 由魔搭引擎仓库按需下载。共享布局仍会为同组组件构建运行环境，
        # 而隔离布局只在本地已经存在引擎文件时才把对应环境纳入默认修复。
        conversion_present = {
            name
            for name in ("svc", "rvc", "seedvc", "ddsp")
            if engine_payload_present(name)
        }
        if CONSOLIDATED_RUNTIME:
            excluded: set[str] = set()
        elif ROCM_SHARED_RUNTIME:
            # SVC/RVC/Vocal must stay together for the shared layout; the SVC
            # step becomes environment-only when its payload was removed.
            excluded = {"seedvc", "ddsp"} - conversion_present
        else:
            # On isolated CPU/DirectML layouts a conversion engine whose
            # payload was removed by Engine Manager should not be resurrected
            # by a repair run.
            excluded = {"svc", "rvc", "seedvc", "ddsp"} - conversion_present
        selected = [
            component
            for component in ORDER
            if component not in excluded
            and not getattr(args, f"skip_{component}")
        ]
    if ROCM_SHARED_RUNTIME and SVC_COMPONENTS.intersection(selected) and not SVC_COMPONENTS.issubset(selected):
        print(c("r", "ROCm 共享环境需要一起安装 svc、rvc、vocal；请使用 --only svc rvc vocal"))
        return 2
    if args.consolidated and not CONSOLIDATED_RUNTIME:
        print(c("r", "DirectML 不支持此共享运行时；未修改环境。"))
        return 2
    elif CONSOLIDATED_RUNTIME:
        if detected_stack == "cu126" and CORE_COMPAT_WHEEL is None:
            try:
                _configure_core_compatibility_materials()
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                print(c("r", f"cu126 共享兼容材料不可用：{exc}"))
                return 1
        if CORE_VENV_REUSED:
            print(c("y", f"待验证的共享运行时候选（现有 UVR）：{CORE_VENV}"))
        else:
            print(c("y", f"待验证的共享运行时候选：{CORE_VENV}"))
    wheelhouse = _wheelhouse_root()
    if wheelhouse:
        print(c("g", f"自带 whl 目录: {wheelhouse}"))
    else:
        print(c("y", "未检测到自带 whl 目录，依赖安装将使用在线 PyPI/torch 源。"))

    try:
        _guard_shared_runtime_repair(set(selected))
        _guard_runtime_mutation(SVC_VENV, set(selected), detected_stack)
    except (OSError, ValueError, RuntimeError) as exc:
        print(c("r", str(exc)))
        return 1
    installer_progress(12, "Preparing uv package manager")
    uv = ensure_uv()
    print(f"uv: {uv}")
    installer_progress(18, "uv package manager is ready")

    try:
        _preflight_consolidated_runtime(uv, set(selected), detected_stack)
    except (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile) as exc:
        print(c("r", str(exc)))
        installer_progress(100, "Shared runtime preflight failed; environment unchanged")
        return 1
    if args.preflight_only:
        if CORE_CONSTRAINTS is None:
            print(c("r", "未选择共享组件，未执行共享依赖预检"))
            return 2
        print(c("g", f"共享依赖预检通过；未安装环境、下载模型或更新路由。约束：{CORE_CONSTRAINTS}"))
        return 0
    selected_count = max(1, len(selected))
    completed_count = 0

    results: list[tuple[str, str]] = []
    blocked_rocm_shared_svc = False
    for s in ORDER:
        if s not in selected:
            results.append((s, "skip"))
            continue
        if blocked_rocm_shared_svc and ROCM_SHARED_RUNTIME and s in SVC_COMPONENTS:
            print(c("y", f"[{s}] 跳过：ROCm 共享环境前一步已失败，避免重复覆盖损坏环境"))
            results.append((s, "skip"))
            continue
        step_start = 18 + (completed_count * 76) // selected_count
        step_end = 18 + ((completed_count + 1) * 76) // selected_count
        set_progress_span(step_start, step_end)
        installer_progress(step_start, f"Running runtime step: {s}")
        try:
            STEPS[s](uv, detected_stack)
            results.append((s, "ok"))
        except Exception as exc:  # noqa: BLE001 - 单步失败不阻断其余步骤
            print(c("r", f"[{s}] 失败: {exc}"))
            results.append((s, "fail"))
            if ROCM_SHARED_RUNTIME and s in SVC_COMPONENTS:
                blocked_rocm_shared_svc = True
            if CONSOLIDATED_RUNTIME and s in CORE_COMPONENTS:
                # One failure can affect every component sharing this venv.
                break
        completed_count += 1
        set_progress_span(step_start, step_end)
        installer_progress(18 + (completed_count * 76) // selected_count, f"Finished runtime step: {s}")

    hr("安装结果汇总")
    label = {"ok": c("g", "成功"), "fail": c("r", "失败"), "skip": c("y", "跳过")}
    for s, st in results:
        print(f"  {s:<8} {label[st]}")

    if any(st == "fail" for _, st in results):
        if CONSOLIDATED_RUNTIME and CORE_COMPONENTS.intersection(selected):
            print(c("y", "\n共享环境可能已部分修改；不要单独修复组件。请用原 GPU 参数、同一配方一起重试 UVR/SeedVC/DDSP。"))
        elif ROCM_SHARED_RUNTIME and SVC_COMPONENTS.intersection(selected):
            print(c("y", "\nROCm 共享环境未完成；先关闭 XB-SVCB、RVC/SVC worker 和 Python 进程，再运行："))
            print(c("y", "  setup_env.bat --rocm10 --only svc rvc vocal"))
        elif detected_stack == "directml" and SVC_COMPONENTS.intersection(selected):
            print(c("y", "\nDirectML 环境未完成；请运行：setup_env.bat --directml --only svc rvc vocal"))
        else:
            print(c("y", "\n有步骤失败。可单独重试，例如: python install/install.py --only svc"))
        if _wheelhouse_root() is not None and _wheelhouse_strict():
            print(c("y", "如果日志里有 “No solution found” 或“没有某个版本”，说明自带离线 whl 缺包；"))
            print(c("y", "可联网时先执行 `set XB_WHEELHOUSE_STRICT=0` 再重试，安装会改用在线 PyPI。"))
        print(c("y", "详细说明见 docs/getting-started.md 或项目根 README。"))
        installer_progress(100, "Runtime environment finished with errors")
        return 1

    if CONSOLIDATED_RUNTIME and CORE_COMPONENTS.intersection(selected):
        try:
            run(uv_cmd(uv, "pip", "check", "--python", str(venv_python(CORE_VENV))))
            if CORE_PROFILE is not None:
                recipe_check = _recipe_module().check_environment(
                    venv_python(CORE_VENV), CORE_PROFILE, CORE_PROFILE_PINS)
                if not recipe_check["ok"]:
                    raise RuntimeError("共享环境偏离固定配方：" + json.dumps(recipe_check, ensure_ascii=False))
            run([str(venv_python(CORE_VENV)), str(Path(__file__).with_name("audit_runtime.py")),
                 "--root", str(ROOT), "--timeout", "90", "--ddsp-timeout", "180",
                 *(["--require-cuda"] if detected_stack != "cpu" else [])])
            if CORE_COMPAT_WHEEL is not None:
                run([str(venv_python(CORE_VENV)), str(Path(__file__).with_name("probe_core_compat.py")),
                     "--root", str(ROOT), "--output", str(ROOT / ".tmp" / "core-compat-installed-probes.json")])
            installed = {name for name, status in results if status == "ok"}
            write_runtime_manifest(detected_stack, installed)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            print(c("r", f"共享运行时最终校验失败，未更新 runtime.json：{exc}"))
            installer_progress(100, "Shared runtime validation failed")
            return 1

    if ROCM_SHARED_RUNTIME and SVC_COMPONENTS.intersection(selected):
        try:
            check_runtime_dependencies(uv, str(venv_python(SVC_VENV)))
            installed = {name for name, status in results if status == "ok"}
            write_rocm_shared_runtime_manifest(detected_stack, installed)
            cleanup_rocm_legacy_runtimes(installed)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            print(c("r", f"ROCm 共享运行时最终校验失败，未更新完整路由：{exc}"))
            installer_progress(100, "ROCm shared runtime validation failed")
            return 1

    installer_progress(100, "Runtime environment complete")
    hr("全部完成")
    app_exe = ROOT / "XB-SVCB.exe"
    if app_exe.exists():
        # 安装版：应用本体为打包好的 exe
        print("启动应用：双击 " + c("g", str(app_exe)) + " 或使用开始菜单/桌面快捷方式。")
    else:
        # 源码版：用 app/.venv 运行 main.py
        print("启动应用：")
        print(c("g", f'  {venv_python(APP_DIR / ".venv")} {APP_DIR / "main.py"}'))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
