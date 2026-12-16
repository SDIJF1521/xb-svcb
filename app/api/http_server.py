"""可由桌面端手动启停的 FastAPI 外部接入服务。"""

from __future__ import annotations

import copy
from collections.abc import Callable
from datetime import datetime, timezone
import re
import secrets
import shutil
import socket
import threading
import time
import uuid
import webbrowser
from pathlib import Path
from typing import Any, Literal, TYPE_CHECKING

import httpx
import uvicorn
from fastapi import (
    APIRouter,
    Body,
    Depends,
    FastAPI,
    File,
    HTTPException,
    Path as ApiPath,
    Query,
    Security,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field

import config
from application.ports import SettingsRepository
from domain.work_request import WorkRequestError

if TYPE_CHECKING:
    from .bridge import Api


UPLOAD_CHUNK_BYTES = 1024 * 1024
DEFAULT_HTTP_PORT = 8760
API_KEY_PREFIX = "XB-SVCB-"
SUPPORTED_MEDIA_SUFFIXES = {
    ".aac",
    ".flac",
    ".m4a",
    ".mkv",
    ".mov",
    ".mp3",
    ".mp4",
    ".ogg",
    ".opus",
    ".wav",
    ".webm",
    ".wma",
}


API_OVERVIEW_DESCRIPTION = r"""
服务由 XB-SVCB 软件内手动启动。除健康检查和接口文档外，所有 `/api/v1` 接口都需要
`X-API-Key` 请求头。API Key 可在软件的“资料库 -> API 接入”页面查看。

## 公共请求头

| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `X-API-Key` | string | 是 | API 接入页显示的密钥；`GET /health` 不需要 |

## 移动端素材与歌词

移动伴生客户端通过以下接口复用电脑端「资源获取」素材与曲库：

- `GET /api/v1/music/downloaded`：列出电脑端已下载素材（只返回文件名、显示名、大小）。
- `POST /api/v1/music/downloads`：按曲库搜索结果在电脑端下载新素材。
- `POST /api/v1/music/downloaded/use`：把已下载素材复制成新的 `upload_id`。
- `GET /api/v1/music/downloaded/{name}/audio`：下载电脑端素材原文件。
- `DELETE /api/v1/music/downloaded/{name}`：删除电脑端已下载素材。
- `GET /api/v1/music/sources`、`GET /api/v1/music/search`、`GET /api/v1/music/lyrics`：
  歌词曲库、候选搜索与时间轴歌词。
- `GET /api/v1/uploads/{upload_id}/duration`：读取上传音频时长，供多模型分段使用。

## 完整示例：生成一首 AI 翻唱

下面的程序会依次完成：检查服务、上传歌曲、读取模型、按当前环境创建任务、轮询进度、
下载最终混音并清理上传文件。若选择到的唯一模型是 SeedVC，还会自动上传 `reference.wav`。

高音保护默认开启。普通翻唱在开启全参数时，如果 `high_pitch_guard_rounds` 设为 `0`，
仍由系统自动使用默认保护轮次；实时翻唱沿用 `0` 表示不进行保护重试的现有语义。

先安装依赖：`pip install requests`

```python
import time
from pathlib import Path

import requests

BASE_URL = "http://127.0.0.1:8760"
API_KEY = "替换为软件 API 接入页显示的密钥"
SOURCE_AUDIO = Path("song.wav")
REFERENCE_AUDIO = Path("reference.wav")  # 只有 SeedVC 需要
OUTPUT_AUDIO = Path("cover.wav")
HEADERS = {"X-API-Key": API_KEY}


def upload(path: Path) -> str:
    with path.open("rb") as audio:
        response = requests.post(
            f"{BASE_URL}/api/v1/uploads",
            headers=HEADERS,
            files={"file": (path.name, audio)},
            timeout=None,
        )
    response.raise_for_status()
    return response.json()["upload_id"]


requests.get(f"{BASE_URL}/health", timeout=10).raise_for_status()
source_upload_id = upload(SOURCE_AUDIO)
reference_upload_id = None

try:
    response = requests.get(f"{BASE_URL}/api/v1/models", headers=HEADERS, timeout=30)
    response.raise_for_status()
    model_data = response.json()
    if not model_data["items"]:
        raise RuntimeError("软件内还没有导入声音模型")

    # 优先选择不需要参考音频的模型；只有 SeedVC 时再上传 reference.wav。
    model = next(
        (item for item in model_data["items"] if item["framework"] != "seed-vc"),
        model_data["items"][0],
    )
    payload = {
        "source_upload_id": source_upload_id,
        "model_id": model["id"],
        "title": "API 翻唱示例",
        "workflow": "auto_mix",
        "params": {
            "pitch": 0,
            "f0_method": "rmvpe",
            "device": "auto",
            "manual_params_enabled": True,
            "auto_high_pitch_guard": True,
            "high_pitch_guard_rounds": 0,
        },
    }
    if model["framework"] == "seed-vc":
        reference_upload_id = upload(REFERENCE_AUDIO)
        payload["reference_upload_id"] = reference_upload_id

    response = requests.post(
        f"{BASE_URL}/api/v1/jobs",
        headers=HEADERS,
        json=payload,
        timeout=30,
    )
    response.raise_for_status()
    job_id = response.json()["id"]

    while True:
        response = requests.get(
            f"{BASE_URL}/api/v1/jobs/{job_id}", headers=HEADERS, timeout=30
        )
        response.raise_for_status()
        job = response.json()
        print(f"{job['status']}: {job['progress']}%")
        if job["status"] in {"done", "failed"}:
            break
        time.sleep(2)

    if job["status"] == "failed":
        raise RuntimeError(job.get("error") or "翻唱任务失败")

    with requests.get(
        f"{BASE_URL}{job['result_url']}", headers=HEADERS, stream=True, timeout=None
    ) as response:
        response.raise_for_status()
        with OUTPUT_AUDIO.open("wb") as output:
            for chunk in response.iter_content(1024 * 1024):
                if chunk:
                    output.write(chunk)
    print(f"生成完成：{OUTPUT_AUDIO.resolve()}")
finally:
    for upload_id in (source_upload_id, reference_upload_id):
        if upload_id:
            requests.delete(
                f"{BASE_URL}/api/v1/uploads/{upload_id}",
                headers=HEADERS,
                timeout=30,
            )
```

## 状态码

| 状态码 | 说明 |
| --- | --- |
| `200` | 请求成功 |
| `201` | 文件上传成功 |
| `202` | 任务已进入队列 |
| `401` | API Key 缺失或不正确 |
| `404` | 文件、模型或任务不存在 |
| `409` | 资源当前状态不允许操作 |
| `415` | 上传格式不受支持 |
| `422` | 请求参数或参数组合无效 |
"""


def _api_operation_description(
    summary: str,
    method: str,
    path: str,
    parameters: list[tuple[str, str, str, str, str]],
    response_fields: list[tuple[str, str, str]],
    response_example: str,
    *,
    auth: bool = True,
    request_example: str = "",
    request_example_language: str = "json",
    response_example_language: str = "json",
    note: str = "",
) -> str:
    """生成与 go-cqhttp 接口页一致的参数表和返回示例结构。"""

    lines = [
        f"> {summary}",
        "",
        f"method: `{method}`",
        "",
        f"path: `{path}`",
        "",
        f"鉴权: `{'X-API-Key' if auth else '无需鉴权'}`",
        "",
        "参数:",
        "",
        "| 参数名 | 类型 | 必填 | 默认值 | 说明 |",
        "| --- | --- | --- | --- | --- |",
    ]
    lines.extend(f"| `{name}` | {kind} | {required} | {default} | {desc} |" for name, kind, required, default, desc in parameters)
    if request_example:
        lines.extend(
            [
                "",
                "请求示例:",
                "",
                f"```{request_example_language}",
                request_example.strip(),
                "```",
            ]
        )
    if note:
        lines.extend(["", f"> 注意：{note}"])
    lines.extend(
        [
            "",
            "返回:",
            "",
            f"```{response_example_language}",
            response_example.strip(),
            "```",
            "",
            "响应数据:",
            "",
            "| 字段名 | 类型 | 说明 |",
            "| --- | --- | --- |",
        ]
    )
    lines.extend(f"| `{name}` | {kind} | {desc} |" for name, kind, desc in response_fields)
    return "\n".join(lines)


NO_PARAMETERS = [("无", "-", "-", "-", "-")]

HEALTH_API_DOC = _api_operation_description(
    "检查 HTTP API 是否已经启动，并读取软件和接口版本。",
    "GET",
    "/health",
    NO_PARAMETERS,
    [
        ("ok", "boolean", "服务是否正常响应"),
        ("app", "string", "应用名称"),
        ("version", "string", "XB-SVCB 软件版本"),
        ("api_version", "string", "HTTP API 主版本"),
    ],
    '{"ok": true, "app": "XB-SVCB", "version": "0.0.23", "api_version": "v1"}',
    auth=False,
)

SYSTEM_API_DOC = _api_operation_description(
    "读取集成工具状态，以及五个隔离环境实际可使用的 GPU/CPU 推理后端。",
    "GET",
    "/api/v1/system",
    NO_PARAMETERS,
    [
        ("ready", "boolean", "系统状态是否完成读取"),
        ("tools", "array", "ffmpeg、固定的 UVR/PyMSS/歌声增强及用户所选歌声转换引擎的状态"),
        ("tools[].key", "string", "工具标识"),
        ("selected_components", "array", "用户在引擎管理中保留的四个歌声转换引擎 id"),
        ("selected_conversion_engines", "array", "用户选中的歌声转换引擎 id"),
        ("tools[].status", "string", "运行环境和当前设备说明"),
        ("tools[].ok", "boolean", "工具是否可正常使用"),
        ("inference_devices.preferred", "string", "综合首选后端"),
        ("inference_devices.options", "array", "API 可选择的设备选项"),
        ("inference_devices.frameworks", "object", "按框架列出的环境探测结果"),
    ],
    """
{
  "ready": true,
  "tools": [
    {
      "key": "uvr",
      "name": "Ultimate Vocal Remover",
      "desc": "人声 / 伴奏分离引擎",
      "version": "0.44.2",
      "status": "DirectML · AMD Radeon",
      "ok": true
    }
  ],
  "inference_devices": {
    "preferred": "directml",
    "options": [
      {"value": "auto", "label": "自动选择", "backend": "auto", "frameworks": ["uvr", "rvc"]}
    ],
    "frameworks": {
      "rvc": {
        "ok": true,
        "torch_version": "2.4.1+cpu",
        "backends": ["directml", "cpu"],
        "devices": [{"backend": "directml", "name": "AMD Radeon", "index": 0}],
        "preferred": "directml"
      }
    }
  }
}
""",
)

MUSIC_SOURCE_API_DOC = _api_operation_description(
    "列出歌词搜索可使用的曲库，以及软件当前默认曲库。",
    "GET",
    "/api/v1/music/sources",
    NO_PARAMETERS,
    [
        ("items", "array", "可选曲库列表"),
        ("items[].id", "string", "曲库标识：wy、qq 或 kuwo"),
        ("items[].name", "string", "曲库显示名称"),
        ("items[].cookie", "boolean", "该曲库是否支持配置会员 Cookie"),
        ("total", "integer", "曲库数量"),
        ("default_id", "string", "软件当前默认曲库标识"),
    ],
    """
{
  "items": [
    {"id": "wy", "name": "网易云音乐", "cookie": false},
    {"id": "qq", "name": "QQ音乐", "cookie": true},
    {"id": "kuwo", "name": "酷我音乐", "cookie": false}
  ],
  "total": 3,
  "default_id": "wy"
}
""",
)

MUSIC_SEARCH_API_DOC = _api_operation_description(
    "按关键词搜索歌词候选歌曲；返回多条结果，由调用方按 n 选择具体版本。",
    "GET",
    "/api/v1/music/search",
    [
        ("query", "string", "是", "-", "歌名、歌手或两者组合"),
        ("source", "string", "否", "wy", "曲库：wy、qq 或 kuwo"),
        ("limit", "integer", "否", "15", "返回数量，范围 1~50"),
    ],
    [
        ("ok", "boolean", "搜索是否成功"),
        ("error", "string|null", "失败原因"),
        ("keyword", "string|null", "本次搜索关键词；取歌词时应原样传回 query"),
        ("source", "string|null", "实际使用的曲库"),
        ("songs", "array", "候选歌曲列表，不会自动选择第一条"),
        ("songs[].n", "integer", "候选序号；取歌词时传入 n"),
        ("songs[].name", "string", "歌曲名"),
        ("songs[].singer", "string", "歌手"),
        ("songs[].album", "string", "专辑"),
        ("songs[].rid", "string|null", "歌曲 ID；酷我歌词仍以同次搜索的 query+n 定位"),
    ],
    """
{
  "ok": true,
  "keyword": "雨爱 杨丞琳",
  "source": "kuwo",
  "songs": [
    {"n": 1, "name": "雨爱", "singer": "杨丞琳", "album": "雨爱", "rid": "123456"},
    {"n": 2, "name": "雨爱 (Live)", "singer": "杨丞琳", "album": "演唱会", "rid": "654321"}
  ]
}
""",
    note="搜索只返回候选列表。用户选择后，请把同一次搜索的 query、source 和 songs[].n 传给歌词接口；酷我不要用 RID 替代 query+n。",
)

MUSIC_LYRICS_API_DOC = _api_operation_description(
    "获取用户从搜索结果中选定歌曲的时间轴歌词。",
    "GET",
    "/api/v1/music/lyrics",
    [
        ("query", "string", "是", "-", "搜索接口使用的原始关键词"),
        ("n", "integer", "是", "-", "用户选中的 songs[].n，最小为 1"),
        ("source", "string", "否", "wy", "用户搜索时选择的曲库"),
        ("song_id", "string|null", "否", "null", "可选歌曲 ID；酷我来源会忽略此值并使用 query+n"),
    ],
    [
        ("ok", "boolean", "歌词获取是否成功"),
        ("error", "string|null", "失败原因"),
        ("name", "string|null", "匹配到的歌曲名"),
        ("singer", "string|null", "匹配到的歌手"),
        ("lines", "array", "按时间排序的歌词句子"),
        ("lines[].time", "number", "歌词时间，单位秒"),
        ("lines[].text", "string", "歌词文本"),
    ],
    """
{
  "ok": true,
  "name": "雨爱",
  "singer": "杨丞琳",
  "lines": [
    {"time": 16.64, "text": "窗外的天气"},
    {"time": 20.18, "text": "就像是你多变的表情"}
  ]
}
""",
    note="不要把选择后的歌名重新作为 query 搜索；query 必须与产生该序号的搜索请求一致。",
)

MODEL_LIST_API_DOC = _api_operation_description(
    "列出软件内已经导入的声音模型；不会返回模型文件的本机路径。",
    "GET",
    "/api/v1/models",
    NO_PARAMETERS,
    [
        ("items", "array", "声音模型列表"),
        ("items[].id", "string", "创建任务时使用的模型 ID"),
        ("items[].name", "string", "模型显示名称"),
        ("items[].framework", "string", "so-vits-svc、rvc、seed-vc 或 ddsp-svc"),
        ("items[].sample_rate", "string|null", "模型采样率显示值"),
        ("items[].size", "string|null", "模型文件总大小显示值"),
        ("items[].favorite", "boolean|null", "是否在软件内收藏"),
        ("items[].tags", "array|null", "模型标签"),
        ("total", "integer", "模型总数"),
        ("default_id", "string|null", "软件当前默认模型 ID"),
    ],
    """
{
  "items": [
    {
      "id": "model_rvc_demo",
      "name": "示例 RVC",
      "type": "RVC",
      "framework": "rvc",
      "sample_rate": "40 kHz",
      "size": "92 MB",
      "favorite": true,
      "tags": ["中文"]
    }
  ],
  "total": 1,
  "default_id": "model_rvc_demo"
}
""",
)

MODEL_GET_API_DOC = _api_operation_description(
    "按模型 ID 读取单个声音模型的公开信息。",
    "GET",
    "/api/v1/models/{model_id}",
    [("model_id", "string", "是", "-", "由模型列表接口的 items[].id 返回")],
    [
        ("id", "string", "模型 ID"),
        ("name", "string", "模型显示名称"),
        ("type", "string|null", "模型类型标签"),
        ("framework", "string|null", "模型推理框架"),
        ("sample_rate", "string|null", "模型采样率显示值"),
        ("size", "string|null", "模型文件总大小显示值"),
        ("favorite", "boolean|null", "是否收藏"),
        ("tags", "array|null", "模型标签"),
    ],
    """
{
  "id": "model_rvc_demo",
  "name": "示例 RVC",
  "type": "RVC",
  "framework": "rvc",
  "sample_rate": "40 kHz",
  "size": "92 MB",
  "favorite": true,
  "tags": ["中文"]
}
""",
)

UPLOAD_API_DOC = _api_operation_description(
    "以 multipart/form-data 流式上传源歌曲或 SeedVC 参考音频。",
    "POST",
    "/api/v1/uploads",
    [
        (
            "file",
            "file",
            "是",
            "-",
            "音频或媒体文件；支持 AAC、FLAC、M4A、MKV、MOV、MP3、MP4、OGG、OPUS、WAV、WEBM、WMA",
        )
    ],
    [
        ("upload_id", "string", "上传文件 ID，创建任务和清理文件时使用"),
        ("filename", "string", "原始文件名"),
        ("size", "integer", "已接收的文件字节数"),
    ],
    '{"upload_id": "0123456789abcdef0123456789abcdef", "filename": "song.wav", "size": 48203144}',
    request_example='curl -X POST "http://127.0.0.1:8760/api/v1/uploads" -H "X-API-Key: YOUR_KEY" -F "file=@song.wav"',
    request_example_language="bash",
    note="接口没有固定文件大小上限，实际容量取决于磁盘剩余空间；调用方应关闭请求超时或设置足够长的超时。",
)

UPLOAD_DELETE_API_DOC = _api_operation_description(
    "删除上传接口保存的临时文件。",
    "DELETE",
    "/api/v1/uploads/{upload_id}",
    [("upload_id", "string", "是", "-", "上传接口返回的 32 位文件 ID")],
    [("ok", "boolean", "是否删除成功"), ("upload_id", "string", "已删除的上传 ID")],
    '{"ok": true, "upload_id": "0123456789abcdef0123456789abcdef"}',
    note="任务完成前不要删除它正在使用的源音频或 SeedVC 参考音频。",
)

JOB_LIST_API_DOC = _api_operation_description(
    "读取最近的翻唱任务、处理状态、进度和结果下载地址。",
    "GET",
    "/api/v1/jobs",
    [("limit", "integer", "否", "50", "最多返回多少条任务，允许范围 1~200")],
    [
        ("items", "array", "任务列表"),
        ("items[].id", "string", "任务 ID"),
        ("items[].status", "string", "queue、running、done 或 failed"),
        ("items[].progress", "integer", "整体进度，范围 0~100"),
        ("items[].result_url", "string|null", "成品下载路径，任务完成前为 null"),
        ("total", "integer", "本次响应包含的任务数量"),
    ],
    """
{
  "items": [
    {
      "id": "wrk_demo",
      "title": "API 翻唱示例 (AI 翻唱)",
      "model": "示例 RVC",
      "model_id": "model_rvc_demo",
      "framework": "rvc",
      "status": "done",
      "progress": 100,
      "duration": "03:42",
      "format": "WAV",
      "size": "38 MB",
      "created_at": "2026-07-23T12:00:00",
      "error": null,
      "steps": [],
      "workflow": "auto_mix",
      "queue_position": null,
      "result_url": "/api/v1/jobs/wrk_demo/audio"
    }
  ],
  "total": 1
}
""",
)

JOB_CREATE_API_DOC = _api_operation_description(
    "使用已上传文件或运行软件电脑上的绝对路径创建单模型或多模型 AI 翻唱任务。",
    "POST",
    "/api/v1/jobs",
    [
        ("source_upload_id", "string|null", "条件必填", "null", "上传接口返回的源歌曲 ID；与 source_path 二选一"),
        ("source_path", "string|null", "条件必填", "null", "运行 XB-SVCB 电脑上的绝对路径；与 source_upload_id 二选一"),
        ("model_id", "string|null", "否", "null", "模型 ID；省略时使用 default_id"),
        ("title", "string|null", "否", "源文件名", "作品标题，最长 120 个字符"),
        ("mode", "string", "否", "single", "single 或 multi"),
        ("workflow", "string", "否", "auto_mix", "自动混音、人声合并或编辑器工作流"),
        ("reference_upload_id", "string|null", "SeedVC 必填", "null", "SeedVC 目标音色参考音频的上传 ID"),
        ("models", "array", "multi 必填", "[]", "多模型及各自 params/reference_upload_id"),
        ("segments", "array", "multi 必填", "[]", "时间区间和 model_ids；多个 ID 表示合唱"),
        ("params.pitch", "integer", "否", "0", "四种框架；半音偏移，范围 -12~12"),
        ("params.f0_method", "string", "否", "rmvpe", "SVC/RVC/DDSP；基频算法，SeedVC 忽略"),
        ("params.device", "string", "否", "auto", "auto、cuda、rocm、directml 或 cpu"),
        ("params.uvr_model", "string", "否", "软件默认值", "四种框架；UVR 分离模型文件名"),
        ("params.diffusion_ratio", "number", "否", "0.5", "SVC/SeedVC；范围 0~1，越大质量越高、速度越慢"),
        ("params.speaker", "string", "否", '""', "SVC/DDSP；目标说话人名称或 ID"),
        ("params.index_rate", "number", "否", "0.75", "仅 RVC；索引检索占比，范围 0~1"),
        ("params.rms_mix", "number", "否", "0.25", "仅 RVC；响度包络融合，范围 0~1"),
        ("params.protect", "number", "否", "0.33", "仅 RVC；清辅音保护，范围 0~0.5"),
        ("params.filter_radius", "integer", "否", "3", "仅 RVC；F0 中值滤波半径，范围 0~7"),
        ("params.rvc_version", "string", "否", "v2", "仅 RVC；v1/v2/v3，必须与模型训练版本一致；v3 与 v2 网络结构一致，按 v2 兼容路径推理"),
        ("params.rvc_formant", "number", "否", "0", "仅 RVC；性别因子/声线粗细（与 RVC 实时变声器一致），范围 -2~2，只改变音色不改变音高"),
        ("params.reference_audio", "string", "否", '""', "仅 SeedVC；本机参考音频绝对路径"),
        ("params.ddsp_infer_steps", "integer", "否", "50", "仅 DDSP；采样步数，最小 1，推荐 50~100"),
        ("params.ddsp_formant_shift", "number", "否", "0", "仅 DDSP；共振峰半音偏移，范围 -2~2"),
        ("params.auto_high_pitch_guard", "boolean", "否", "true", "开启高音保护；极高音先保共振峰降调，翻唱后升回原调并补偿响度"),
        ("params.high_pitch_guard_rounds", "integer", "否", "3", "高音保护重试轮次，范围 0~8；普通翻唱全参数模式下设为 0 时由系统自动接管，实时翻唱保持 0 表示不重试"),
        ("params.f0_filter_threshold", "number", "否", "0.05", "全参数模式下的 F0 过滤阈值，范围 0~1"),
        ("params.manual_params_enabled", "boolean", "否", "false", "是否启用全参数手动调整；关闭时使用软件默认高级参数"),
        ("vocal_enhancement.enabled", "boolean", "否", "false", "启用自然修音、AI 角色共振峰与歌声增强"),
        ("vocal_enhancement.level", "string", "否", "basic", "basic 或 advanced"),
        ("vocal_enhancement.pitch_correction", "number", "否", "0.45", "自然修音强度，范围 0~1"),
        ("vocal_enhancement.timing_alignment", "number", "否", "0.45", "AI 对齐强度，范围 0~1"),
        ("vocal_enhancement.timbre_focus", "number", "否", "0.60", "AI 角色共振峰强度，范围 0~1"),
        ("vocal_enhancement.ai_eq", "number", "否", "0.55", "AI EQ 自适应宽带校正强度，范围 0~1"),
        ("vocal_enhancement.ai_compressor", "number", "否", "0.45", "AI Compressor 自适应动态控制强度，范围 0~1"),
        ("vocal_enhancement.ai_exciter", "number", "否", "0.25", "AI Exciter 高频谐波增强强度，范围 0~1"),
        ("vocal_enhancement.stereo_width", "number", "否", "0.30", "Stereo 单声道兼容的立体声宽度，范围 0~1"),
        ("vocal_enhancement.loudness_envelope", "number", "否", "0.58", "AI 响度包络强度，按局部响度恢复自然起伏，范围 0~1"),
    ],
    [
        ("id", "string", "任务 ID，用于查询、重试和下载"),
        ("title", "string", "作品标题"),
        ("model", "string", "模型显示名称"),
        ("model_id", "string", "实际使用的模型 ID"),
        ("framework", "string|null", "实际推理框架"),
        ("status", "string", "新任务通常为 queue"),
        ("progress", "integer", "整体进度，范围 0~100"),
        ("steps", "array", "各处理步骤及状态"),
        ("queue_position", "integer|null", "排队位置"),
        ("result_url", "string|null", "任务完成前为 null"),
    ],
    """
{
  "id": "wrk_demo",
  "title": "API 翻唱示例 (AI 翻唱)",
  "model": "示例 RVC",
  "model_id": "model_rvc_demo",
  "framework": "rvc",
  "status": "queue",
  "progress": 0,
  "duration": null,
  "format": null,
  "size": null,
  "created_at": "2026-07-23T12:00:00",
  "error": null,
  "steps": [],
  "workflow": "auto_mix",
  "queue_position": 1,
  "result_url": null
}
""",
    request_example="""
{
  "source_upload_id": "0123456789abcdef0123456789abcdef",
  "model_id": "model_rvc_demo",
  "title": "API 翻唱示例",
  "workflow": "auto_mix",
  "params": {
    "pitch": 0,
    "f0_method": "rmvpe",
    "device": "auto",
    "manual_params_enabled": true,
    "auto_high_pitch_guard": true,
    "high_pitch_guard_rounds": 0,
    "index_rate": 0.75,
    "rms_mix": 0.25,
    "protect": 0.33,
    "filter_radius": 3,
    "rvc_version": "v2",
    "rvc_formant": 0
  }
}
""",
    note="source_upload_id 与 source_path 必须且只能提供一个。params 中不适用于所选框架的字段会被忽略。",
)

QUEUE_API_DOC = _api_operation_description(
    "读取当前推理队列。",
    "GET",
    "/api/v1/jobs/queue",
    NO_PARAMETERS,
    [
        ("running", "boolean", "当前是否有任务正在执行"),
        ("pending", "array", "等待执行的任务 ID 列表"),
        ("size", "integer", "等待任务数量，不包含正在执行的任务"),
    ],
    '{"running": true, "pending": ["wrk_next"], "size": 1}',
)

JOB_GET_API_DOC = _api_operation_description(
    "按任务 ID 查询排队位置、处理步骤、进度、错误和下载地址。",
    "GET",
    "/api/v1/jobs/{job_id}",
    [("job_id", "string", "是", "-", "创建任务接口返回的任务 ID")],
    [
        ("id", "string", "任务 ID"),
        ("status", "string", "queue、running、done 或 failed"),
        ("progress", "integer", "整体进度，范围 0~100"),
        ("error", "string|null", "任务失败原因"),
        ("steps", "array", "各处理步骤及状态"),
        ("queue_position", "integer|null", "排队位置"),
        ("result_url", "string|null", "成品下载路径，完成前为 null"),
    ],
    """
{
  "id": "wrk_demo",
  "title": "API 翻唱示例 (AI 翻唱)",
  "model": "示例 RVC",
  "model_id": "model_rvc_demo",
  "framework": "rvc",
  "status": "running",
  "progress": 52,
  "duration": null,
  "format": null,
  "size": null,
  "created_at": "2026-07-23T12:00:00",
  "error": null,
  "steps": [{"key": "convert", "label": "声音转换", "status": "active"}],
  "workflow": "auto_mix",
  "queue_position": null,
  "result_url": null
}
""",
)

JOB_RETRY_API_DOC = _api_operation_description(
    "将允许重试的失败任务重新加入推理队列；任务 ID 不变。",
    "POST",
    "/api/v1/jobs/{job_id}/retry",
    [("job_id", "string", "是", "-", "需要重新执行的失败任务 ID")],
    [("ok", "boolean", "是否已重新加入队列"), ("job_id", "string", "被重试的任务 ID")],
    '{"ok": true, "job_id": "wrk_demo"}',
)

JOB_AUDIO_API_DOC = _api_operation_description(
    "下载最终成品、UVR 伴奏或转换后人声。",
    "GET",
    "/api/v1/jobs/{job_id}/audio",
    [
        ("job_id", "string", "是", "-", "已创建的翻唱任务 ID"),
        ("stem", "string", "否", "output", "output、instrumental 或 vocals"),
    ],
    [
        ("响应体", "binary", "音频文件二进制内容"),
        ("Content-Type", "header", "audio/wav、audio/mpeg、audio/flac 等实际格式"),
        ("Content-Disposition", "header", "建议的下载文件名"),
    ],
    "<binary audio data>",
    response_example_language="text",
    note="output 是最终伴奏混音，instrumental 是 UVR 分离出的伴奏，vocals 是模型转换后、尚未混音的人声。",
)


class InferenceParamsRequest(BaseModel):
    """四种歌声模型共用的推理参数；各框架只读取自己的字段。"""

    model_config = ConfigDict(extra="forbid")

    pitch: int = Field(
        default=0,
        ge=-12,
        le=12,
        description=(
            "整体音高偏移，单位为半音，四种框架均适用。正数升调、负数降调；"
            "常用范围 -12~12，例如男声转女声可尝试 +12，女声转男声可尝试 -12。"
        ),
        examples=[0, 12, -12],
    )
    f0_method: Literal[
        "rmvpe", "crepe", "harvest", "pm", "fcpe", "dio", "parselmouth"
    ] = Field(
        default="rmvpe",
        description=(
            "基频/F0 提取算法，适用于 So-VITS-SVC、RVC 和 DDSP-SVC，SeedVC 忽略。"
            "推荐 rmvpe；还可使用 crepe、harvest、pm。DDSP-SVC 另支持 fcpe、dio、"
            "parselmouth，其中 pm 会自动转换为 parselmouth。算法必须已被对应隔离环境支持。"
        ),
        examples=["rmvpe"],
    )
    device: Literal["auto", "cuda", "rocm", "directml", "cpu"] = Field(
        default="auto",
        description=(
            "UVR 分离与歌声模型使用的推理设备。auto 按当前隔离环境自动选择；"
            "cuda 为 NVIDIA，rocm 为 AMD ROCm，directml 为 Windows AMD，cpu 为处理器。"
            "显式选择不可用后端时任务会失败，不会静默回退。DDSP-SVC 在 Windows AMD "
            "环境会使用 CPU 稳定路径。"
        ),
    )
    uvr_model: str = Field(
        default=config.UVR_SEP_MODEL,
        description=(
            "UVR 人声/伴奏分离模型文件名，文件应位于软件的 models/uvr 目录。"
            "名称不存在时回退到软件默认分离模型。该参数影响所有框架推理前的分离阶段。"
        ),
        examples=[config.UVR_SEP_MODEL],
    )
    diffusion_ratio: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description=(
            "扩散强度/质量比例，范围 0~1。So-VITS-SVC 映射为 1~200 个浅扩散步骤；"
            "SeedVC 映射为 10~50 个扩散步骤，值越大通常质量更高、速度更慢。"
            "RVC 和 DDSP-SVC 忽略此字段。"
        ),
    )
    speaker: str = Field(
        default="",
        description=(
            "目标说话人名称或 ID。So-VITS-SVC 留空时使用模型配置中的第一个说话人；"
            "DDSP-SVC 留空时使用说话人 1。RVC 和 SeedVC 忽略。"
        ),
        examples=["1"],
    )
    index_rate: float = Field(
        default=0.75,
        ge=0.0,
        le=1.0,
        description=(
            "RVC 特征索引检索占比，范围 0~1，仅在模型带 .index 文件时有效。"
            "0 禁用索引，值越大越贴近目标音色，但过高可能增加金属感或检索噪声。"
        ),
    )
    rms_mix: float = Field(
        default=0.25,
        ge=0.0,
        le=1.0,
        description=(
            "RVC 输出与原始人声音量包络的融合比例，范围 0~1。较小值更多保留原歌曲"
            "的响度起伏，较大值更多保留转换结果自身的响度；默认 0.25。"
        ),
    )
    protect: float = Field(
        default=0.33,
        ge=0.0,
        le=0.5,
        description=(
            "RVC 清辅音和呼吸保护强度，范围 0~0.5。较小值更贴近目标音色；"
            "较大值更多保留原声辅音、齿音和呼吸，通常可减少破音。"
        ),
    )
    filter_radius: int = Field(
        default=3,
        ge=0,
        le=7,
        description=(
            "RVC F0 中值滤波半径，范围 0~7。0 表示不滤波；3 或更高可降低 harvest "
            "等算法产生的呼吸杂音，对部分 F0 算法可能没有明显影响。"
        ),
    )
    rvc_version: Literal["v1", "v2", "v3"] = Field(
        default="v2",
        description=(
            "RVC 网络版本，必须与导入的模型训练版本一致。当前大多数新模型使用 v2；"
            "v3 微调模型沿用 v2 网络结构，按 v2 兼容路径推理。版本选错可能导致维度"
            "不匹配或音质异常。"
        ),
    )
    rvc_formant: float = Field(
        default=0.0,
        ge=-2.0,
        le=2.0,
        description=(
            "RVC 性别因子/声线粗细，与 RVC 实时变声器的 formant 滑块一致。单位为半音，"
            "范围 -2~2：负值更低沉浑厚，正值更明亮纤细；只移动共振峰（音色），不改变音高，"
            "也不会改变音频时长。0 表示关闭。"
        ),
    )
    reference_audio: str = Field(
        default="",
        description=(
            "SeedVC 目标音色参考音频在运行 XB-SVCB 电脑上的绝对路径。远程调用推荐"
            "先上传参考音频并使用外层 reference_upload_id；提供 reference_upload_id 时会"
            "覆盖本字段。其他框架忽略。"
        ),
        examples=[r"D:\voice\reference.wav"],
    )
    ddsp_infer_steps: int = Field(
        default=50,
        ge=1,
        description=(
            "DDSP-SVC Rectified Flow 采样步数，仅 DDSP-SVC 使用。推荐 50~100；"
            "值越大通常更细致但推理更慢。若低于模型配置的推荐步数，运行时会自动提升。"
        ),
    )
    ddsp_formant_shift: float = Field(
        default=0.0,
        ge=-2.0,
        le=2.0,
        description=(
            "DDSP-SVC 共振峰偏移，单位为半音，范围 -2~2。负值通常更厚、更暗，"
            "正值通常更薄、更亮；只对使用 pitch augmentation 训练的模型有效。"
        ),
    )
    auto_high_pitch_guard: bool = Field(
        default=True,
        description=(
            "高音保护：极高音先保共振峰降调，经过模型翻唱后再升回原调并补偿高音响度。"
            "普通翻唱和编辑器重推理默认开启；实时翻唱保持实时模式的独立处理策略。"
        ),
        examples=[True, False],
    )
    high_pitch_guard_rounds: int = Field(
        default=3,
        ge=0,
        le=8,
        description=(
            "高音保护重试轮次，范围 0~8；普通翻唱在全参数模式下设为 0 时由系统接管并使用默认保护轮次，"
            "实时翻唱保持 0 表示不进行保护重试。"
        ),
        examples=[0, 3],
    )
    high_pitch_threshold: float = Field(
        default=0.0,
        ge=0.0,
        le=2000.0,
        description="兼容旧客户端的高音保护起点；0 表示自动。",
        deprecated=True,
    )
    f0_filter_threshold: float = Field(
        default=0.05,
        ge=0.0,
        le=1.0,
        description="F0 过滤阈值，范围 0~1。",
    )
    manual_params_enabled: bool = Field(
        default=False,
        description=(
            "是否启用全参数手动调整。关闭时使用软件默认高级参数；开启后可设置高音保护轮次、"
            "F0 过滤阈值和目标说话人等高级字段。"
        ),
        examples=[False, True],
    )


class VocalEnhancementRequest(BaseModel):
    """模型推理完成后的可选 AI 歌声增强设置。"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(default=False, description="是否执行 AI 歌声增强流程")
    level: Literal["basic", "advanced"] = Field(
        default="basic",
        description=(
            "basic：自然停顿扩展 + 限量降噪 + 并行轻母带；advanced：额外保护原始人声的高频辅音/呼吸细节并做保守宽带校正"
        ),
    )
    pitch_correction: float = Field(
        default=0.45,
        ge=0.0,
        le=1.0,
        description="自然修音强度，0~1；保留颤音和滑音，只收敛音高漂移与持续音音准。",
    )
    timing_alignment: float = Field(
        default=0.45,
        ge=0.0,
        le=1.0,
        description=(
            "AI 对齐强度，0~1；先按停顿匹配句段，再用声学音素 DTW 生成时间锚点，"
            "通过受限拉伸校正抢拍和拖拍并保持整轨时长。"
        ),
    )
    timbre_focus: float = Field(
        default=0.60,
        ge=0.0,
        le=1.0,
        description="AI 角色共振峰强度，0~1；仅强化转换声音自身的稳定共振峰。",
    )
    ai_eq: float = Field(
        default=0.55,
        ge=0.0,
        le=1.0,
        description="AI EQ 强度，0~1；按人声频谱自适应做保守宽带校正。",
    )
    ai_compressor: float = Field(
        default=0.45,
        ge=0.0,
        le=1.0,
        description="AI Compressor 强度，0~1；按人声动态自动设定阈值并补偿响度。",
    )
    ai_exciter: float = Field(
        default=0.25,
        ge=0.0,
        le=1.0,
        description="AI Exciter 强度，0~1；抑制齿音后生成少量高频谐波。",
    )
    stereo_width: float = Field(
        default=0.30,
        ge=0.0,
        le=1.0,
        description="Stereo 强度，0~1；低频保持居中并保证单声道折叠兼容。",
    )
    loudness_envelope: float = Field(
        default=0.58,
        ge=0.0,
        le=1.0,
        description="AI 响度包络强度，0~1；按 AI 人声局部响度恢复自然起伏，避开停顿与噪声。",
    )


class PreprocessRequest(BaseModel):
    """翻唱前期人声分离设置。"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(default=True, description="是否执行前期人声分离")
    engine: Literal["uvr", "pymss"] = Field(default="uvr", description="前期处理引擎")
    pymss_model: str = Field(default=config.PYMSS_DEFAULT_MODEL, description="PyMSS 模型名")
    harmony_removal_enabled: bool = Field(
        default=False,
        description="兼容旧字段：在人声分离后启用 PyMSS 去混响/人声净化",
    )
    harmony_model: str = Field(
        default=config.PYMSS_DEFAULT_HARMONY_MODEL,
        description="PyMSS 去混响/人声净化模型名",
    )


class JobCreateRequest(BaseModel):
    """创建单模型或多模型翻唱任务。"""

    model_config = ConfigDict(extra="forbid")

    source_upload_id: str | None = Field(
        default=None,
        description=(
            "源歌曲的上传 ID，由 POST /api/v1/uploads 返回。适合外部或局域网调用；"
            "与 source_path 必须且只能提供一个。"
        ),
        examples=["0123456789abcdef0123456789abcdef"],
    )
    source_path: str | None = Field(
        default=None,
        description=(
            "源歌曲在运行 XB-SVCB 电脑上的绝对路径，只适合同机程序或共享磁盘；"
            "与 source_upload_id 必须且只能提供一个。"
        ),
        examples=[r"D:\music\song.wav"],
    )
    model_id: str | None = Field(
        default=None,
        description=(
            "声音模型 ID，可从 GET /api/v1/models 获取。省略或为 null 时使用"
            "该接口返回的 default_id；没有默认模型时请求失败。"
        ),
    )
    title: str | None = Field(
        default=None,
        max_length=120,
        description="作品标题，最长 120 个字符。省略时使用源文件名，软件会追加“(AI 翻唱)”。",
    )
    mode: Literal["single", "multi"] = Field(
        default="single",
        description="翻唱模式。single 使用 model_id；multi 使用 models 和 segments。",
    )
    workflow: Literal[
        "auto_mix",
        "auto_vocal_merge",
        "manual_vocal_merge",
        "auto_then_editor",
        "full_manual_editor",
    ] = Field(
        default="auto_mix",
        description=(
            "生成后处理流程：auto_mix 完成分离、转换和伴奏混音；auto_then_editor "
            "完成自动生成后可进入编辑器；full_manual_editor 创建全手动编辑流程；"
            "auto_vocal_merge 和 manual_vocal_merge 仅用于 multi。"
        ),
    )
    reference_upload_id: str | None = Field(
        default=None,
        description=(
            "SeedVC 目标音色参考音频的 upload_id，同样由上传接口取得。SeedVC 必填；"
            "其他框架忽略。提供后会覆盖 params.reference_audio。"
        ),
    )
    params: InferenceParamsRequest = Field(
        default_factory=InferenceParamsRequest,
        description="推理参数。展开此对象可查看每个字段的作用、范围、默认值和适用框架。",
    )
    preprocess: PreprocessRequest = Field(
        default_factory=PreprocessRequest,
        description="可选的前期人声分离设置。",
    )
    vocal_enhancement: VocalEnhancementRequest = Field(
        default_factory=VocalEnhancementRequest,
        description="可选 AI 美声自动后期与神经网络增强设置。",
    )
    models: list["BlendModelRequest"] = Field(
        default_factory=list,
        description="多模型模式使用的模型及各自推理参数。",
    )
    segments: list["BlendSegmentRequest"] = Field(
        default_factory=list,
        description="多模型模式的时间轴分配；同一片段可传多个 model_ids 组成合唱。",
    )


class BlendModelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str = Field(description="声音模型 ID")
    params: InferenceParamsRequest = Field(
        default_factory=InferenceParamsRequest,
        description="该模型独立使用的推理参数",
    )
    reference_upload_id: str | None = Field(
        default=None,
        description="该模型为 SeedVC 时使用的目标音色参考音频上传 ID",
    )


class BlendSegmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: float = Field(ge=0, description="片段在整首歌中的开始秒数")
    end: float = Field(gt=0, description="片段在整首歌中的结束秒数")
    model_id: str | None = Field(default=None, description="单人演唱时的模型 ID")
    model_ids: list[str] = Field(
        default_factory=list,
        description="参与该片段演唱的模型 ID；多个 ID 表示合唱",
    )


class JobBatchCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jobs: list[JobCreateRequest] = Field(
        min_length=1,
        max_length=50,
        description="需要批量创建的任务，最多 50 个",
    )


class RenameJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120, description="新的作品标题")


class PresetCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80, description="预设名称")
    params: InferenceParamsRequest = Field(
        default_factory=InferenceParamsRequest,
        description="需要保存的推理参数",
    )


class ModelDefaultRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str = Field(description="设为默认项的声音模型 ID")


class ModelRenameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120, description="新的模型显示名称")


class HubDownloadRequest(BaseModel):
    """请求从模型站下载并导入一个声音模型。"""

    model_config = ConfigDict(extra="forbid")

    repo_id: str = Field(
        min_length=1,
        max_length=255,
        description="模型站仓库 ID，形如 用户名/模型名，可从模型站搜索结果获取",
    )


class MusicLibraryUseRequest(BaseModel):
    """选择一首已下载素材作为翻唱源文件。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=1,
        max_length=255,
        description="已下载素材的文件名（从 GET /api/v1/music/downloaded 获取的 id）",
    )


class MusicDownloadRequest(BaseModel):
    """从在线曲库下载一首新素材到电脑端资源库。"""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=200, description="搜索关键词")
    n: int = Field(ge=1, description="搜索结果中的 songs[].n")
    source: str | None = Field(default=None, description="曲库：wy、qq 或 kuwo")
    song_id: str | None = Field(default=None, description="可选歌曲 ID；酷我忽略")


class MusicDownloadResponse(BaseModel):
    ok: bool = Field(description="是否已下载成功")
    name: str = Field(description="下载后的素材显示名")
    message: str = Field(description="结果说明")


class MusicLibraryItem(BaseModel):
    id: str = Field(description="素材文件名，用于选用、下载和删除")
    name: str = Field(description="素材显示名")
    size: str = Field(description="人类可读大小")


class MusicLibraryListResponse(BaseModel):
    items: list[MusicLibraryItem] = Field(description="已下载素材列表")
    total: int = Field(ge=0, description="素材总数")


class UploadDurationResponse(BaseModel):
    upload_id: str = Field(description="上传文件 ID")
    duration: float = Field(ge=0, description="时长（秒），无法探测时为 0")


class EditorProjectCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_upload_id: str | None = Field(
        default=None,
        description="通过上传接口取得的音频 ID；与 work_id 必须且只能提供一个",
    )
    work_id: str | None = Field(
        default=None,
        description="已有翻唱任务 ID；与 source_upload_id 必须且只能提供一个",
    )
    title: str | None = Field(default=None, max_length=120, description="新工程标题")


class EditorProjectSaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: dict[str, Any] = Field(
        description="完整工程数据；片段 file 等服务端字段会被忽略并从现有工程恢复"
    )


class EditorTrackCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=80, description="音轨名称")
    kind: Literal["source", "vocal", "bgm", "ai", "effect", "audio"] = Field(
        default="audio",
        description="音轨类型",
    )


class EditorClipImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: str = Field(description="需要导入的音频上传 ID")
    start: float = Field(default=0.0, ge=0, description="片段在时间轴上的开始秒数")


class EditorSilenceSplitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    threshold_db: float = Field(default=-42.0, ge=-100, le=0, description="静音阈值 dB")
    noise_db: float = Field(default=-60.0, ge=-120, le=0, description="噪声参考值 dB")
    min_silence: float = Field(default=0.3, ge=0.05, le=10, description="最短静音秒数")
    min_clip: float = Field(default=0.45, ge=0.05, le=30, description="最短片段秒数")
    crossfade: float = Field(default=0.04, ge=0, le=2, description="切口交叉淡化秒数")
    padding: float = Field(default=0.03, ge=0, le=2, description="切分边界留白秒数")
    adaptive: bool = Field(default=True, description="是否自适应静音阈值")


class EditorLyricLineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time: float = Field(ge=0, description="歌词时间戳，单位秒")
    text: str = Field(description="歌词正文")


class EditorLyricsSplitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lyrics: str | list[EditorLyricLineRequest] = Field(description="TXT/LRC 文本或歌词行数组")
    padding: float = Field(default=0.0, ge=0, le=2, description="切分边界留白秒数")
    min_clip: float = Field(default=0.2, ge=0.05, le=10, description="最短片段秒数")
    time_mode: Literal["project", "clip"] = Field(default="project", description="时间戳基准")
    auto_silence: bool = Field(default=True, description="无时间戳时是否吸附附近静音")
    threshold_db: float = Field(default=-42.0, ge=-100, le=0, description="静音阈值 dB")
    min_silence: float = Field(default=0.3, ge=0.05, le=10, description="最短静音秒数")


class EditorSeparationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    engine: Literal["uvr", "pymss"] = Field(
        default="uvr",
        description="人声分离引擎；pymss 使用独立 PyMSS 环境",
    )
    model: str | None = Field(default=None, description="UVR 分离模型文件名；省略时使用默认值")
    pymss_model: str | None = Field(
        default=None,
        description="PyMSS 人声分离模型名；engine=pymss 时使用",
    )
    pymss_purpose: Literal["vocal_separation", "dereverb", "harmony_removal", "generic"] = Field(
        default="vocal_separation",
        description="PyMSS 处理用途；generic 开放完整 catalog 与多音轨结果",
    )
    harmony_removal_enabled: bool = Field(
        default=False,
        description="engine=pymss 时，分离后是否使用 PyMSS 去混响/人声净化模型",
    )
    harmony_model: str | None = Field(
        default=None,
        description="PyMSS 去混响/人声净化模型名",
    )
    mute_source: bool = Field(default=True, description="分离成功后是否静音原片段")
    device: Literal["auto", "cuda", "rocm", "directml", "cpu"] = Field(
        default="auto",
        description="分离推理设备；PyMSS 支持 NVIDIA CUDA、AMD ROCm 和 CPU，不使用 DirectML 后端；DirectML 安装环境会回退 CPU，auto 根据实际环境选择",
    )


class EditorRerunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str = Field(description="用于局部重推理的声音模型 ID")
    reference_upload_id: str | None = Field(
        default=None,
        description="SeedVC 局部重推理所需的参考音频上传 ID",
    )
    params: InferenceParamsRequest = Field(
        default_factory=InferenceParamsRequest,
        description="局部重推理参数",
    )
    vocal_enhancement: VocalEnhancementRequest = Field(
        default_factory=VocalEnhancementRequest,
        description="局部重推理后的自然修音、AI 角色共振峰与歌声增强设置",
    )


class EditorMergeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clip_ids: list[str] = Field(min_length=2, description="按时间顺序合并的片段 ID")


class EditorMidiNotesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # 省略 = 用已保存的音符；显式传空数组 = 把整段演唱静音（删除即静音）。
    notes: list[dict[str, Any]] | None = Field(
        default=None,
        description="音符列表：start/end（片段内秒）、pitch（MIDI 编号）、detune（音分）；省略时使用已保存的音符",
    )


class EditorMidiResponse(BaseModel):
    ok: bool = Field(description="操作是否成功")
    error: str | None = Field(default=None, description="失败原因")
    scope: str | None = Field(default=None, description="clip 或 track")
    clip_id: str | None = Field(default=None, description="片段 ID")
    track_id: str | None = Field(default=None, description="音轨 ID")
    duration: float | None = Field(default=None, description="可编辑时间轴长度（秒）")
    notes: list[dict[str, Any]] | None = Field(default=None, description="可编辑的 MIDI 音符")
    analysis: dict[str, Any] | None = Field(default=None, description="F0 分析摘要")
    meta: dict[str, Any] | None = Field(default=None, description="片段或音轨上的 MIDI 摘要")
    cached: bool | None = Field(default=None, description="是否直接使用了缓存的分析结果")
    midi_ready: bool | None = Field(default=None, description="MIDI 音高重绘环境是否就绪")
    clip_spans: list[dict[str, Any]] | None = Field(
        default=None, description="轨道范围内的片段位置（轨道 MIDI 用来显示分段）"
    )
    report: dict[str, Any] | None = Field(default=None, description="音高重绘报告")
    project: EditorProjectResponse | None = Field(default=None, description="操作后的工程")
    clip: dict[str, Any] | None = Field(default=None, description="受影响的片段")
    clips: list[dict[str, Any]] | None = Field(default=None, description="受影响的片段列表")
    audio_path: str | None = Field(default=None, description="应用后的音频路径（服务端）")


class EditorMidiSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session: dict[str, Any] | None = Field(
        default=None,
        description="编曲会话：tempo / time_signature / parts（每个声部含 instrument 与 notes）",
    )
    options: dict[str, Any] | None = Field(
        default=None,
        description="渲染选项：mode=tracks（分乐器各出一轨）或 mix（混成一条片段）",
    )


class EditorMidiSessionResponse(BaseModel):
    ok: bool = Field(description="操作是否成功")
    error: str | None = Field(default=None, description="失败原因")
    cancelled: bool = Field(default=False, description="用户是否取消了文件选择")
    track_id: str | None = Field(default=None, description="音轨 ID")
    track_name: str | None = Field(default=None, description="音轨名称")
    duration: float | None = Field(default=None, description="编曲时间轴长度（秒）")
    session: dict[str, Any] | None = Field(default=None, description="编曲会话")
    summary: dict[str, Any] | None = Field(default=None, description="会话摘要")
    instruments: list[dict[str, Any]] | None = Field(default=None, description="GM 音色表")
    families: list[dict[str, Any]] | None = Field(default=None, description="GM 音色族")
    clip_spans: list[dict[str, Any]] | None = Field(default=None, description="轨道已有片段")
    has_audio: bool | None = Field(default=None, description="轨道上是否已有音频")
    midi_ready: bool | None = Field(default=None, description="MIDI 音高重绘环境是否就绪")
    mode: str | None = Field(default=None, description="渲染模式：tracks 或 mix")
    audio: str | None = Field(default=None, description="试听音频 data URI")
    path: str | None = Field(default=None, description="导出的 .mid 文件路径")
    report: dict[str, Any] | None = Field(default=None, description="渲染报告")
    project: EditorProjectResponse | None = Field(default=None, description="操作后的工程")
    clips: list[dict[str, Any]] | None = Field(default=None, description="渲染出的片段")
    tracks: list[dict[str, Any]] | None = Field(default=None, description="渲染出的音轨")
    bytes: int | None = Field(default=None, description="导出的文件字节数")


class RetryResponse(BaseModel):
    ok: bool = Field(description="是否已成功重新加入推理队列")
    job_id: str = Field(description="被重试的任务 ID")

class HealthResponse(BaseModel):
    ok: bool = Field(description="服务是否正常响应")
    app: str = Field(description="应用名称")
    version: str = Field(description="XB-SVCB 软件版本")
    api_version: str = Field(description="HTTP API 版本")


class UploadResponse(BaseModel):
    upload_id: str = Field(description="上传文件 ID，创建任务或删除上传时使用")
    filename: str = Field(description="原始文件名，仅保留文件名部分")
    size: int = Field(description="已接收的文件字节数")


class DeleteUploadResponse(BaseModel):
    ok: bool = Field(description="是否删除成功")
    upload_id: str = Field(description="已删除的上传 ID")


class ModelResponse(BaseModel):
    id: str = Field(description="模型 ID，创建任务时传入 model_id")
    name: str = Field(description="模型显示名称")
    type: str | None = Field(default=None, description="模型类型标签")
    framework: str | None = Field(
        default=None,
        description="推理框架：so-vits-svc、rvc、seed-vc 或 ddsp-svc",
    )
    sample_rate: str | None = Field(default=None, description="模型采样率显示值")
    size: str | None = Field(default=None, description="模型文件总大小显示值")
    favorite: bool | None = Field(default=None, description="是否在软件内收藏")
    tags: list[str] | None = Field(default=None, description="模型标签")


class ModelListResponse(BaseModel):
    items: list[ModelResponse] = Field(description="可用于创建任务的模型列表")
    total: int = Field(description="模型总数")
    default_id: str | None = Field(description="软件当前默认模型 ID，未设置时为 null")


class PipelineStepResponse(BaseModel):
    key: str = Field(description="流水线步骤标识")
    label: str = Field(description="步骤显示名称")
    status: Literal["wait", "active", "done", "failed"] = Field(
        description="步骤状态：等待、执行中、完成或失败"
    )


class JobResponse(BaseModel):
    id: str = Field(description="任务 ID，用于查询、重试和下载")
    title: str = Field(description="作品标题")
    model: str = Field(description="模型显示名称")
    model_id: str = Field(description="使用的模型 ID")
    framework: str | None = Field(default=None, description="实际推理框架")
    status: Literal["queue", "running", "done", "failed"] = Field(
        description="任务状态：排队、处理中、完成或失败"
    )
    progress: int = Field(description="整体进度百分比，范围 0~100")
    duration: str | None = Field(default=None, description="生成音频时长显示值")
    format: str | None = Field(default=None, description="生成音频格式显示值")
    size: str | None = Field(default=None, description="生成文件大小显示值")
    created_at: str = Field(description="任务创建时间，ISO 8601 本地时间")
    error: str | None = Field(default=None, description="失败原因，非失败任务通常为 null")
    steps: list[PipelineStepResponse] = Field(description="各处理步骤及状态")
    workflow: str | None = Field(default=None, description="任务后处理流程")
    vocal_enhancement: VocalEnhancementRequest | None = Field(
        default=None,
        description="本任务使用的 AI 歌声增强设置",
    )
    preprocess: PreprocessRequest | None = Field(
        default=None,
        description="本任务使用的前期人声处理设置",
    )
    queue_position: int | None = Field(default=None, description="排队位置；未排队时可能为 null")
    result_url: str | None = Field(
        default=None,
        description="任务完成后的成品下载路径；未完成时为 null",
    )


class JobListResponse(BaseModel):
    items: list[JobResponse] = Field(description="按软件作品列表顺序返回的任务")
    total: int = Field(description="本次响应包含的任务数量")


class JobBatchResponse(BaseModel):
    items: list[JobResponse] = Field(description="本次批量创建的任务")
    total: int = Field(description="成功创建的任务数量")


class ActionResponse(BaseModel):
    ok: bool = Field(description="操作是否成功")
    id: str | None = Field(default=None, description="被操作的资源 ID")


class InferenceHistoryResponse(BaseModel):
    items: list[dict[str, Any]] = Field(description="按完成时间倒序排列的推理历史")
    total: int = Field(description="本次响应包含的历史数量")


class InferencePresetResponse(BaseModel):
    id: str = Field(description="参数预设 ID")
    name: str = Field(description="参数预设名称")
    params: dict[str, Any] = Field(description="推理参数")
    updated_at: str = Field(description="最后更新时间")


class InferencePresetListResponse(BaseModel):
    items: list[InferencePresetResponse] = Field(description="参数预设列表")
    total: int = Field(description="预设数量")


class ModelInspectResponse(BaseModel):
    ok: bool = Field(description="模型文件是否通过检查")
    model: ModelResponse | None = Field(default=None, description="检查后的公开模型信息")
    issues: list[dict[str, Any]] = Field(default_factory=list, description="发现的问题")
    fixed: list[str] = Field(default_factory=list, description="已自动修复的字段")


class EditorProjectSummaryResponse(BaseModel):
    id: str = Field(description="编辑工程 ID")
    title: str = Field(description="编辑工程标题")
    duration: float = Field(description="工程时长，单位秒")
    tracks: int = Field(description="音轨数量")
    updated_at: str = Field(description="最后更新时间")


class EditorProjectListResponse(BaseModel):
    items: list[EditorProjectSummaryResponse] = Field(description="编辑工程列表")
    total: int = Field(description="编辑工程数量")


class EditorProjectResponse(BaseModel):
    id: str = Field(description="编辑工程 ID")
    title: str = Field(description="编辑工程标题")
    tracks: list[dict[str, Any]] = Field(description="音轨和片段；片段使用 audio_url 访问音频")
    roles: list[dict[str, Any]] = Field(default_factory=list, description="工程角色列表")
    duration: float = Field(description="工程时长，单位秒")
    sample_rate: int = Field(description="工程采样率")
    waveform_cache: dict[str, Any] = Field(default_factory=dict, description="波形缓存")
    metadata: dict[str, Any] = Field(default_factory=dict, description="不含本机路径的工程元数据")
    created_at: str = Field(description="创建时间")
    updated_at: str = Field(description="最后更新时间")
    render_url: str = Field(description="当前工程混音的下载路径")


class EditorOperationResponse(BaseModel):
    ok: bool = Field(description="操作是否成功")
    error: str | None = Field(default=None, description="失败原因")
    project: EditorProjectResponse | None = Field(default=None, description="操作后的工程")
    track: dict[str, Any] | None = Field(default=None, description="受影响的音轨")
    clip: dict[str, Any] | None = Field(default=None, description="受影响的片段")
    tracks: list[dict[str, Any]] | None = Field(default=None, description="新建或受影响的音轨")
    clips: list[dict[str, Any]] | None = Field(default=None, description="新建或受影响的片段")
    cuts: list[float] | None = Field(default=None, description="切分点")
    relative_cuts: list[float] | None = Field(default=None, description="片段内相对切分点")
    silences: list[dict[str, Any]] | None = Field(default=None, description="检测到的静音区间")
    lines: list[dict[str, Any]] | None = Field(default=None, description="解析后的歌词行")
    timing: str | None = Field(default=None, description="歌词切分方式")
    simulated: bool | None = Field(default=None, description="是否使用了模拟结果")
    engine: Literal["uvr", "pymss"] | None = Field(default=None, description="使用的人声分离引擎")
    harmony_removed: bool | None = Field(default=None, description="是否已完成 PyMSS 和声去除")
    removed_track_id: str | None = Field(default=None, description="被删除的音轨 ID")
    merged_clip_ids: list[str] | None = Field(default=None, description="被合并的片段 ID")
    job_id: str | None = Field(default=None, description="后台编辑器任务 ID")
    status: str | None = Field(default=None, description="后台编辑器任务状态")
    progress: int | None = Field(default=None, description="后台编辑器任务进度")
    message: str | None = Field(default=None, description="后台编辑器任务当前阶段")
    log_path: str | None = Field(default=None, description="后台编辑器任务日志路径")


class EditorWaveformResponse(BaseModel):
    ok: bool = Field(description="是否成功读取波形")
    clip_id: str | None = Field(default=None, description="片段 ID")
    bins: int | None = Field(default=None, description="波形采样点数量")
    peaks: list[float] = Field(default_factory=list, description="归一化波形峰值")


class QueueResponse(BaseModel):
    running: bool = Field(description="当前是否有任务正在执行")
    pending: list[str] = Field(description="等待执行的任务 ID 列表")
    size: int = Field(description="等待执行的任务数量，不包含正在执行的任务")


class ToolStatusResponse(BaseModel):
    key: str = Field(description="集成工具标识")
    name: str = Field(description="集成工具显示名称")
    desc: str = Field(description="该工具在翻唱流程中的用途")
    version: str = Field(description="已检测到的版本；未安装时显示“未安装”")
    status: str = Field(description="当前运行环境和设备状态说明")
    ok: bool = Field(description="该工具是否可正常使用")


class InferenceDeviceItemResponse(BaseModel):
    backend: Literal["cuda", "rocm", "directml", "cpu"] = Field(
        description="设备后端：NVIDIA CUDA、AMD ROCm、Windows AMD DirectML 或 CPU"
    )
    name: str = Field(description="显卡或处理器设备名称")
    index: int = Field(description="设备在当前推理环境中的索引")


class InferenceDeviceRuntimeResponse(BaseModel):
    ok: bool = Field(description="该框架隔离环境是否探测成功")
    torch_version: str = Field(description="该框架隔离环境中的 PyTorch 版本")
    backends: list[Literal["cuda", "rocm", "directml", "cpu"]] = Field(
        description="该框架当前可使用的推理后端"
    )
    devices: list[InferenceDeviceItemResponse] = Field(description="已探测到的加速设备")
    preferred: Literal["cuda", "rocm", "directml", "cpu"] = Field(
        description="auto 模式为该框架优先选择的后端"
    )
    error: str | None = Field(default=None, description="环境探测失败原因；成功时为 null")
    note: str | None = Field(default=None, description="框架特定的设备兼容说明；没有时为 null")


class InferenceDeviceOptionResponse(BaseModel):
    value: Literal["auto", "cuda", "rocm", "directml", "cpu"] = Field(
        description="提交 params.device 时使用的值"
    )
    label: str = Field(description="设备选项显示名称")
    backend: Literal["auto", "cuda", "rocm", "directml", "cpu"] = Field(
        description="该选项对应的推理后端"
    )
    name: str | None = Field(default=None, description="探测到的设备名称；可能为空")
    frameworks: list[str] = Field(description="当前支持该设备选项的模型框架")


class InferenceDeviceCapabilitiesResponse(BaseModel):
    preferred: Literal["cuda", "rocm", "directml", "cpu"] = Field(
        description="所有框架综合后的首选 GPU 后端；无可用 GPU 时为 cpu"
    )
    options: list[InferenceDeviceOptionResponse] = Field(
        description="前端和 API 可选择的设备选项"
    )
    frameworks: dict[str, InferenceDeviceRuntimeResponse] = Field(
        description="按 uvr、so-vits-svc、rvc、seed-vc、ddsp-svc 列出的环境探测结果"
    )


class SystemResponse(BaseModel):
    ready: bool = Field(description="系统状态信息是否已完成读取")
    tools: list[ToolStatusResponse] = Field(description="各集成工具及模型引擎状态")
    inference_devices: InferenceDeviceCapabilitiesResponse | None = Field(
        default=None,
        description="各隔离环境可用的 CUDA、ROCm、DirectML 和 CPU 推理能力",
    )
    selected_components: list[str] = Field(
        default_factory=list,
        description="用户在引擎管理中保留的组件（只探测这些组件）",
    )
    selected_conversion_engines: list[str] = Field(
        default_factory=list,
        description="用户选中的歌声转换引擎 id：svc/rvc/seedvc/ddsp",
    )


class ErrorResponse(BaseModel):
    detail: str | list[dict[str, Any]] = Field(
        description="错误原因；请求格式校验失败时为字段错误列表"
    )


def _resource_api_doc(
    summary: str,
    method: str,
    path: str,
    parameters: list[tuple[str, str, str, str, str]] | None = None,
    *,
    note: str = "",
) -> str:
    """为资源类接口生成统一且可扫描的 OpenAPI 说明。"""

    return _api_operation_description(
        summary,
        method,
        path,
        parameters or NO_PARAMETERS,
        [
            ("ok", "boolean", "操作类响应表示是否成功；资源响应通常省略"),
            ("id", "string|null", "相关资源 ID"),
            ("items", "array|null", "列表类响应的数据项"),
            ("error", "string|null", "业务失败原因"),
        ],
        '{"ok": true}',
        note=note,
    )


def _public_model(item: dict[str, Any]) -> dict[str, Any]:
    """移除本机模型文件路径，仅保留外部调用需要的模型信息。"""
    return {
        key: item.get(key)
        for key in (
            "id",
            "name",
            "type",
            "framework",
            "sample_rate",
            "size",
            "favorite",
            "tags",
        )
    }


def _public_work(item: dict[str, Any], base_path: str = "/api/v1") -> dict[str, Any]:
    """将作品记录投影成稳定的 HTTP DTO，避免泄露内部文件与模型路径。"""
    work_id = str(item.get("id") or "")
    result = {
        key: item.get(key)
        for key in (
            "id",
            "title",
            "model",
            "model_id",
            "framework",
            "status",
            "progress",
            "duration",
            "format",
            "size",
            "created_at",
            "error",
            "steps",
            "workflow",
            "vocal_enhancement",
            "preprocess",
            "queue_position",
        )
    }
    result["result_url"] = (
        f"{base_path}/jobs/{work_id}/audio" if item.get("status") == "done" else None
    )
    return result


_LOCAL_PATH_KEYS = {
    "file",
    "path",
    "source_path",
    "output_path",
    "log_path",
    "host_path",
    "state_path",
    "rerun_input",
    "rerun_source_file",
    "paths",
}
_PUBLIC_DERIVED_KEYS = {"audio_url", "waveform_url", "render_url"}


def _is_local_path_key(key: str) -> bool:
    normalized = str(key or "").strip().lower()
    return normalized in _LOCAL_PATH_KEYS or normalized.endswith("_path")


def _strip_local_paths(value: Any) -> Any:
    """递归移除对外 DTO 中的本机路径和编辑器服务端文件引用。"""

    if isinstance(value, dict):
        return {
            str(key): _strip_local_paths(item)
            for key, item in value.items()
            if not _is_local_path_key(str(key))
        }
    if isinstance(value, list):
        return [_strip_local_paths(item) for item in value]
    return value


def _public_editor_clip(
    clip: dict[str, Any], project_id: str, base_path: str = "/api/v1"
) -> dict[str, Any]:
    public = _strip_local_paths(copy.deepcopy(clip))
    clip_id = str(clip.get("id") or "")
    public["audio_url"] = f"{base_path}/editor/projects/{project_id}/clips/{clip_id}/audio"
    public["waveform_url"] = (
        f"{base_path}/editor/projects/{project_id}/clips/{clip_id}/waveform"
    )
    return public


def _public_editor_track(
    track: dict[str, Any], project_id: str, base_path: str = "/api/v1"
) -> dict[str, Any]:
    public = _strip_local_paths(copy.deepcopy(track))
    public["clips"] = [
        _public_editor_clip(clip, project_id, base_path)
        for clip in (track.get("clips") or [])
        if isinstance(clip, dict)
    ]
    track_id = str(track.get("id") or "")
    public["audio_url"] = f"{base_path}/editor/projects/{project_id}/tracks/{track_id}/audio"
    return public


def _public_editor_project(
    project: dict[str, Any], base_path: str = "/api/v1"
) -> dict[str, Any]:
    project_id = str(project.get("id") or "")
    public = _strip_local_paths(copy.deepcopy(project))
    public.pop("history", None)
    public.pop("future", None)
    public["tracks"] = [
        _public_editor_track(track, project_id, base_path)
        for track in (project.get("tracks") or [])
        if isinstance(track, dict)
    ]
    public.setdefault("roles", [])
    public.setdefault("waveform_cache", {})
    public.setdefault("metadata", {})
    public["render_url"] = f"{base_path}/editor/projects/{project_id}/audio"
    return public


def _public_editor_operation(
    result: dict[str, Any], project_id: str, base_path: str = "/api/v1"
) -> dict[str, Any]:
    public = _strip_local_paths(copy.deepcopy(result))
    if isinstance(result.get("project"), dict):
        public["project"] = _public_editor_project(result["project"], base_path)
    if isinstance(result.get("track"), dict):
        public["track"] = _public_editor_track(result["track"], project_id, base_path)
    if isinstance(result.get("clip"), dict):
        public["clip"] = _public_editor_clip(result["clip"], project_id, base_path)
    if isinstance(result.get("tracks"), list):
        public["tracks"] = [
            _public_editor_track(item, project_id, base_path)
            for item in result["tracks"]
            if isinstance(item, dict)
        ]
    if isinstance(result.get("clips"), list):
        public["clips"] = [
            _public_editor_clip(item, project_id, base_path)
            for item in result["clips"]
            if isinstance(item, dict)
        ]
    return public


def _restore_server_fields(incoming: Any, stored: Any) -> Any:
    """恢复编辑器工程中只能由服务端持有的路径字段。"""

    if isinstance(incoming, dict):
        stored_dict = stored if isinstance(stored, dict) else {}
        restored: dict[str, Any] = {}
        for key, value in incoming.items():
            if str(key) in _PUBLIC_DERIVED_KEYS:
                continue
            if _is_local_path_key(str(key)):
                if key in stored_dict:
                    restored[key] = copy.deepcopy(stored_dict[key])
                continue
            restored[key] = _restore_server_fields(value, stored_dict.get(key))
        for key, value in stored_dict.items():
            if _is_local_path_key(str(key)) and key not in restored:
                restored[key] = copy.deepcopy(value)
        return restored
    if isinstance(incoming, list):
        stored_list = stored if isinstance(stored, list) else []
        stored_by_id = {
            str(item.get("id")): item
            for item in stored_list
            if isinstance(item, dict) and item.get("id")
        }
        restored_list = []
        for index, item in enumerate(incoming):
            match: Any = None
            if isinstance(item, dict) and item.get("id"):
                match = stored_by_id.get(str(item.get("id")))
            elif index < len(stored_list):
                match = stored_list[index]
            restored_list.append(_restore_server_fields(item, match))
        return restored_list
    return incoming


def _hydrate_editor_project(
    incoming: dict[str, Any], stored: dict[str, Any], project_id: str
) -> dict[str, Any]:
    if str(incoming.get("id") or "") != project_id:
        raise HTTPException(status_code=422, detail="project.id 必须与路径中的 project_id 一致")
    owned_clip_ids = {
        str(clip.get("id"))
        for track in (stored.get("tracks") or [])
        for clip in (track.get("clips") or [])
        if isinstance(clip, dict) and clip.get("id")
    }
    for track in incoming.get("tracks") or []:
        if not isinstance(track, dict):
            raise HTTPException(status_code=422, detail="tracks 中包含无效音轨")
        for clip in track.get("clips") or []:
            clip_id = str(clip.get("id") or "") if isinstance(clip, dict) else ""
            if not clip_id or clip_id not in owned_clip_ids:
                raise HTTPException(
                    status_code=422,
                    detail="工程保存不能新增未知片段；请先调用片段导入或切分接口",
                )
    hydrated = _restore_server_fields(copy.deepcopy(incoming), stored)
    hydrated["id"] = project_id
    hydrated["created_at"] = stored.get("created_at")
    hydrated.pop("history", None)
    hydrated.pop("future", None)
    return hydrated


def _content_type(path: Path) -> str:
    return {
        ".flac": "audio/flac",
        ".m4a": "audio/mp4",
        ".mp3": "audio/mpeg",
        ".ogg": "audio/ogg",
        ".opus": "audio/ogg",
        ".wav": "audio/wav",
    }.get(path.suffix.lower(), "application/octet-stream")


def _resolve_upload(upload_id: str) -> Path:
    normalized = (upload_id or "").strip().lower()
    if len(normalized) != 32 or any(c not in "0123456789abcdef" for c in normalized):
        raise HTTPException(status_code=422, detail="upload_id 格式无效")
    matches = list(config.API_UPLOADS_DIR.glob(f"{normalized}.*"))
    if len(matches) != 1 or not matches[0].is_file():
        raise HTTPException(status_code=404, detail="上传文件不存在或已删除")
    return matches[0]


def _normalize_key_records(api_key_or_records: str | list[dict[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(api_key_or_records, str):
        return [{"secret": api_key_or_records, "enabled": True, "expires_at": None}]
    return [dict(record) for record in api_key_or_records if isinstance(record, dict)]


def _is_key_expired(record: dict[str, Any]) -> bool:
    expires_at = record.get("expires_at")
    if not expires_at:
        return False
    try:
        expiry = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        return expiry <= datetime.now(timezone.utc)
    except ValueError:
        return True


def _key_is_active(record: dict[str, Any], value: str) -> bool:
    if not record.get("enabled", True) or _is_key_expired(record):
        return False
    secret = str(record.get("secret") or "")
    return bool(secret) and secrets.compare_digest(secret, value)


def create_http_app(
    facade: "Api",
    api_key_or_records: str | list[dict[str, Any]],
) -> FastAPI:
    """构建 HTTP 应用；与桌面桥复用同一个业务服务实例。"""
    app = FastAPI(
        title="XB-SVCB API",
        summary="XB-SVCB AI 翻唱外部接入接口",
        description=API_OVERVIEW_DESCRIPTION,
        version=config.APP_VERSION,
        openapi_tags=[
            {"name": "服务", "description": "健康检查、集成工具状态和当前 GPU 推理环境。"},
            {"name": "模型", "description": "读取、检查和管理 XB-SVCB 中的声音模型。"},
            {
                "name": "音频",
                "description": "上传源歌曲或参考音频，以及下载任务生成的音频。上传不限制文件大小。",
            },
            {"name": "任务", "description": "创建和管理单模型、多模型及批量 AI 翻唱任务。"},
            {
                "name": "音乐",
                "description": "搜索曲库歌词、列出与下载已下载素材、把素材复制为任务上传件。",
            },
            {"name": "编辑器", "description": "Audio Editor Lite 工程、音轨、片段和渲染接口。"},
        ],
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=False,
    )

    api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
    api_key_records = _normalize_key_records(api_key_or_records)

    def require_api_key(value: str | None = Security(api_key_header)) -> None:
        if not value or not any(_key_is_active(record, value) for record in api_key_records):
            raise HTTPException(status_code=401, detail="API Key 无效")

    @app.get(
        "/health",
        response_model=HealthResponse,
        tags=["服务"],
        summary="检查 API 服务",
        description=HEALTH_API_DOC,
    )
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "app": config.APP_NAME,
            "version": config.APP_VERSION,
            "api_version": "v1",
        }

    router = APIRouter(
        prefix="/api/v1",
        dependencies=[Depends(require_api_key)],
        responses={
            401: {
                "model": ErrorResponse,
                "description": "未提供 X-API-Key，或 API Key 不正确",
            }
        },
    )

    @router.get(
        "/system",
        response_model=SystemResponse,
        tags=["服务"],
        summary="读取系统和推理环境",
        description=SYSTEM_API_DOC,
    )
    def system_status() -> dict[str, Any]:
        return facade.get_system_status()

    def _music_file_by_name(name: str) -> Path:
        """按文件名解析已下载素材，并限制在音乐目录内。"""
        clean = name.strip()
        if not clean or Path(clean).name != clean:
            raise HTTPException(status_code=404, detail="素材不存在")
        try:
            allowed = config.MUSIC_DIR.resolve()
        except OSError as exc:
            raise HTTPException(status_code=409, detail="无法读取素材目录") from exc
        for item in facade.list_music():
            candidate = Path(str(item.get("path") or ""))
            if candidate.name != clean:
                continue
            try:
                resolved = candidate.resolve()
            except OSError:
                continue
            if resolved.parent != allowed or not resolved.is_file():
                break
            return resolved
        raise HTTPException(status_code=404, detail="素材不存在")

    @router.get(
        "/music/sources",
        tags=["音乐"],
        summary="列出歌词曲库",
        description=MUSIC_SOURCE_API_DOC,
    )
    def list_music_sources() -> dict[str, Any]:
        sources = facade.list_music_sources()
        return {
            "items": sources,
            "total": len(sources),
            "default_id": facade.get_music_source(),
        }

    @router.get(
        "/music/search",
        tags=["音乐"],
        summary="搜索歌曲歌词候选",
        description=MUSIC_SEARCH_API_DOC,
    )
    def search_music(
        query: str = Query(description="歌名、歌手或两者组合"),
        source: str | None = Query(default=None, description="曲库：wy、qq 或 kuwo"),
        limit: int = Query(default=15, ge=1, le=50, description="返回数量，范围 1~50"),
    ) -> dict[str, Any]:
        return facade.search_music(query, 1, limit, source)

    @router.get(
        "/music/lyrics",
        tags=["音乐"],
        summary="获取时间轴歌词",
        description=MUSIC_LYRICS_API_DOC,
    )
    def music_lyrics(
        query: str = Query(description="产生该候选序号的原始搜索关键词"),
        n: int = Query(ge=1, description="搜索结果中的 songs[].n"),
        source: str | None = Query(default=None, description="曲库：wy、qq 或 kuwo"),
        song_id: str | None = Query(default=None, description="可选歌曲 ID；酷我忽略"),
    ) -> dict[str, Any]:
        return facade.get_music_lyrics(query, n, source, song_id)

    @router.post(
        "/music/downloads",
        response_model=MusicDownloadResponse,
        tags=["音乐"],
        summary="下载在线素材到电脑端",
        description=_resource_api_doc(
            "按搜索结果把一首歌曲或伴奏下载到电脑端「资源获取」素材库。",
            "POST",
            "/api/v1/music/downloads",
            [
                ("query", "string", "是", "-", "产生该候选序号的原始搜索关键词"),
                ("n", "integer", "是", "-", "搜索结果中的 songs[].n"),
                ("source", "string|null", "否", "wy", "曲库：wy、qq 或 kuwo"),
                ("song_id", "string|null", "否", "null", "可选歌曲 ID；酷我忽略"),
            ],
            note="下载在电脑端完成后才会返回，可通过 GET /api/v1/music/downloaded 刷新列表。",
        ),
    )
    def download_music(request: MusicDownloadRequest) -> dict[str, Any]:
        result = facade.download_music(
            request.query,
            request.n,
            request.source,
            request.song_id,
        )
        if not result.get("ok"):
            raise HTTPException(
                status_code=400,
                detail=result.get("error") or "下载素材失败",
            )
        return {
            "ok": True,
            "name": result.get("name") or request.query,
            "message": "已下载到电脑端素材库",
        }

    @router.get(
        "/music/downloaded",
        response_model=MusicLibraryListResponse,
        tags=["音乐"],
        summary="列出已下载素材",
        description=_resource_api_doc(
            "列出软件「资源获取」中已下载的歌曲素材，供创建翻唱时直接选用。",
            "GET",
            "/api/v1/music/downloaded",
            note="只返回文件名 id、显示名与大小，不暴露电脑端绝对路径。",
        ),
    )
    def list_downloaded_music() -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        for item in facade.list_music():
            path = Path(str(item.get("path") or ""))
            if not path.name:
                continue
            items.append(
                {
                    "id": path.name,
                    "name": item.get("name") or path.stem,
                    "size": item.get("size") or "",
                }
            )
        return {"items": items, "total": len(items)}

    @router.post(
        "/music/downloaded/use",
        response_model=UploadResponse,
        status_code=201,
        tags=["音乐"],
        summary="把已下载素材复制为任务上传",
        description=_resource_api_doc(
            "把一首已下载素材复制到 API 上传目录，返回 upload_id 供创建任务使用。",
            "POST",
            "/api/v1/music/downloaded/use",
            [("name", "string", "是", "-", "已下载素材文件名，来自下载列表的 id")],
            note="不会移动或删除原素材；复制件与普通上传一样可调用删除上传接口清理。",
        ),
        responses={404: {"model": ErrorResponse, "description": "素材不存在"}},
    )
    def use_downloaded_music(request: MusicLibraryUseRequest) -> dict[str, Any]:
        resolved = _music_file_by_name(request.name)
        suffix = resolved.suffix.lower()
        if suffix not in SUPPORTED_MEDIA_SUFFIXES:
            raise HTTPException(status_code=415, detail="不支持的音频或媒体格式")
        config.API_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        upload_id = uuid.uuid4().hex
        destination = config.API_UPLOADS_DIR / f"{upload_id}{suffix}"
        try:
            shutil.copyfile(resolved, destination)
        except OSError as exc:
            destination.unlink(missing_ok=True)
            raise HTTPException(status_code=409, detail=f"复制素材失败：{exc}") from exc
        return {
            "upload_id": upload_id,
            "filename": resolved.name,
            "size": destination.stat().st_size,
        }

    @router.get(
        "/music/downloaded/{name:path}/audio",
        response_class=FileResponse,
        tags=["音乐"],
        summary="下载已下载素材",
        description=_resource_api_doc(
            "把电脑端已下载的歌曲素材以音频文件返回，供手机保存到本地。",
            "GET",
            "/api/v1/music/downloaded/{name}/audio",
            [("name", "string", "是", "-", "已下载素材文件名")],
            note="支持流式下载；文件名来自 GET /api/v1/music/downloaded 的 id。",
        ),
        responses={404: {"model": ErrorResponse, "description": "素材不存在"}},
    )
    def download_downloaded_music(
        name: str = ApiPath(..., description="已下载素材文件名")
    ) -> FileResponse:
        path = _music_file_by_name(name)
        return FileResponse(path, media_type=_content_type(path), filename=path.name)

    @router.delete(
        "/music/downloaded/{name:path}",
        response_model=ActionResponse,
        tags=["音乐"],
        summary="删除已下载素材",
        description=_resource_api_doc(
            "删除电脑端「资源获取」中的一首已下载歌曲。",
            "DELETE",
            "/api/v1/music/downloaded/{name}",
            [("name", "string", "是", "-", "已下载素材文件名")],
            note="会删除电脑端文件，无法通过 API 恢复。",
        ),
        responses={404: {"model": ErrorResponse, "description": "素材不存在"}},
    )
    def delete_downloaded_music(
        name: str = ApiPath(..., description="已下载素材文件名")
    ) -> dict[str, Any]:
        path = _music_file_by_name(name)
        if not facade.delete_music(str(path)):
            raise HTTPException(status_code=409, detail="无法删除素材")
        return {"ok": True, "id": path.name}

    @router.get(
        "/uploads/{upload_id}/duration",
        response_model=UploadDurationResponse,
        tags=["音频"],
        summary="读取上传音频时长",
        description=_resource_api_doc(
            "探测已上传音频的时长，供歌词分段或多模型时间轴使用。",
            "GET",
            "/api/v1/uploads/{upload_id}/duration",
            [("upload_id", "string", "是", "-", "上传文件 ID")],
            note="返回秒数；无法探测时返回 0。",
        ),
        responses={404: {"model": ErrorResponse, "description": "上传文件不存在"}},
    )
    def upload_duration(
        upload_id: str = ApiPath(
            ...,
            description="上传文件 ID，由 POST /api/v1/uploads 返回",
            min_length=32,
            max_length=32,
        )
    ) -> dict[str, Any]:
        path = _resolve_upload(upload_id)
        duration = float(facade.get_audio_duration(str(path)) or 0)
        return {"upload_id": upload_id, "duration": round(duration, 2)}

    @router.get(
        "/models",
        response_model=ModelListResponse,
        tags=["模型"],
        summary="列出声音模型",
        description=MODEL_LIST_API_DOC,
    )
    def list_models() -> dict[str, Any]:
        items = [_public_model(item) for item in facade.list_models()]
        return {"items": items, "total": len(items), "default_id": facade.get_default_model()}

    @router.get(
        "/preprocess/pymss/models",
        tags=["模型"],
        summary="列出 PyMSS 前期分离模型",
        description="method: `GET`\n\n参数:\n\n| 参数名 | 类型 | 必填 | 默认值 | 说明 |\n|---|---|---|---|---|\n| purpose | string | 否 | 空 | vocal_separation 人声分离，或 dereverb 去混响/人声净化 |\n| all_models | boolean | 否 | false | true 返回 PyMSS 全部受支持能力，并带一级/二级分类 |\n\n返回: PyMSS 模型列表与运行状态。\n\n响应数据:\n\n| 字段名 | 类型 | 说明 |\n|---|---|---|\n| items | array | PyMSS 模型列表，包含 category_label 分类显示名 |\n| status | object | 当前运行状态 |",
    )
    def list_pymss_models(
        purpose: str = Query(default="", description="vocal_separation 或 dereverb"),
        all_models: bool = Query(default=False, description="是否返回全部 PyMSS 分类"),
    ) -> dict[str, Any]:
        return {"items": facade.pymss_models(purpose, all_models), "status": facade.pymss_status()}

    @router.post(
        "/preprocess/pymss/models/{model_name:path}/download",
        tags=["模型"],
        summary="下载 PyMSS 前期分离模型",
        description="method: `POST`\n\n参数: model_name（路径参数，PyMSS catalog 模型名）\n\n| 参数名 | 类型 | 必填 | 默认值 | 说明 |\n|---|---|---|---|---|\n| model_name | string | 是 | - | PyMSS catalog 模型名 |\n\n返回: 下载结果，包含 ok、model 或 error。\n\n响应数据:\n\n| 字段名 | 类型 | 说明 |\n|---|---|---|\n| ok | boolean | 是否成功 |\n| model | string | 模型名 |\n| error | string | 失败原因 |\n\n从 PyMSS 默认 ModelScope 模型站下载指定 catalog 模型。",
    )
    def download_pymss_model(model_name: str) -> dict[str, Any]:
        result = facade.pymss_download_model(model_name)
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("error") or "PyMSS 模型下载失败")
        return result

    @router.delete(
        "/preprocess/pymss/models/{model_name:path}",
        response_model=ActionResponse,
        tags=["模型"],
        summary="删除 PyMSS 前期分离模型",
        description=_resource_api_doc(
            "删除指定 PyMSS 模型的本地权重与下载标记。",
            "DELETE",
            "/api/v1/preprocess/pymss/models/{model_name}",
            [("model_name", "string", "是", "-", "PyMSS catalog 模型名")],
            note="此操作会删除本地文件，无法通过 API 撤销。",
        ),
        responses={404: {"model": ErrorResponse, "description": "模型不存在"}},
    )
    def delete_pymss_model(model_name: str = ApiPath(..., description="PyMSS catalog 模型名")) -> dict[str, Any]:
        if not facade.delete_pymss_model(model_name):
            raise HTTPException(status_code=404, detail="模型不存在")
        return {"ok": True, "id": model_name}

    @router.get(
        "/preprocess/pymss/downloads",
        tags=["模型"],
        summary="查询 PyMSS 后台下载任务",
        description="method: `GET`\n\n参数:\n\n| 参数名 | 类型 | 必填 | 默认值 | 说明 |\n|---|---|---|---|---|\n| - | - | 否 | - | 无参数 |\n\n返回: 当前会话中的 PyMSS 模型后台下载任务；任务 key 可用于查询单个任务。\n\n响应数据:\n\n| 字段名 | 类型 | 说明 |\n|---|---|---|\n| items | array | 下载任务列表 |",
    )
    def list_pymss_downloads() -> dict[str, Any]:
        return {"items": facade.pymss_download_jobs()}

    @router.get(
        "/preprocess/pymss/downloads/{job_key:path}",
        tags=["模型"],
        summary="查询 PyMSS 下载进度",
        description="method: `GET`\n\n参数:\n\n| 参数名 | 类型 | 必填 | 默认值 | 说明 |\n|---|---|---|---|---|\n| job_key | string | 是 | - | 后台任务 key |\n\n返回: 按任务 key 查询 PyMSS 模型后台下载进度。\n\n响应数据:\n\n| 字段名 | 类型 | 说明 |\n|---|---|---|\n| status | string | running、done 或 failed |\n| pct | number | 下载进度百分比 |",
    )
    def get_pymss_download(job_key: str) -> dict[str, Any]:
        return facade.pymss_download_progress(job_key)

    @router.get(
        "/hub/models",
        tags=["模型"],
        summary="搜索模型站声音模型",
        description=_resource_api_doc(
            "搜索由本软件上传到 ModelScope 模型站的声音模型。",
            "GET",
            "/api/v1/hub/models",
            [
                ("query", "string", "否", "空", "搜索关键词；留空表示浏览"),
                ("page", "integer", "否", "1", "页码，从 1 开始"),
                ("page_size", "integer", "否", "12", "每页数量，范围 1~50"),
                ("framework", "string|null", "否", "null", "按框架筛选"),
            ],
            note="返回仓库 ID、名称、框架、作者、采样率、标签与本地安装状态。",
        ),
    )
    def search_hub_models(
        query: str = Query(default="", description="搜索关键词；留空表示浏览"),
        page: int = Query(default=1, ge=1, description="页码，从 1 开始"),
        framework: str | None = Query(
            default=None,
            description="按框架筛选：so-vits-svc、rvc、seed-vc 或 ddsp-svc",
        ),
        page_size: int = Query(default=12, ge=1, le=50, description="每页数量"),
    ) -> dict[str, Any]:
        return facade.hub_search_models(query, page, framework, page_size)

    @router.post(
        "/hub/downloads",
        status_code=202,
        tags=["模型"],
        summary="从模型站下载并导入声音模型",
        description=_resource_api_doc(
            "按仓库 ID 启动模型站下载，完成后自动导入本地模型库。",
            "POST",
            "/api/v1/hub/downloads",
            [("repo_id", "string", "是", "-", "模型站仓库 ID，形如 用户名/模型名")],
            note="立即返回任务 key；下载进度可轮询 GET /api/v1/hub/downloads。",
        ),
    )
    def start_hub_download(request: HubDownloadRequest) -> dict[str, Any]:
        result = facade.hub_start_download(request.repo_id)
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("error") or "模型下载启动失败")
        return result

    @router.get(
        "/hub/downloads",
        tags=["模型"],
        summary="列出模型站下载任务",
        description=_resource_api_doc(
            "返回当前会话中由模型站发起的下载任务及其实时进度。",
            "GET",
            "/api/v1/hub/downloads",
            note="任务 key 形如 dl:用户名/模型名。",
        ),
    )
    def list_hub_downloads() -> dict[str, Any]:
        items = [
            job
            for job in facade.hub_list_jobs()
            if str(job.get("key", "")).startswith("dl:")
        ]
        return {"items": items, "total": len(items)}

    @router.get(
        "/hub/downloads/{job_key:path}",
        tags=["模型"],
        summary="查询模型站下载进度",
        description=_resource_api_doc(
            "按任务 key 查询模型站下载进度。",
            "GET",
            "/api/v1/hub/downloads/{job_key}",
            [("job_key", "string", "是", "-", "任务 key，形如 dl:用户名/模型名")],
        ),
    )
    def get_hub_download(job_key: str) -> dict[str, Any]:
        return facade.hub_progress(job_key)

    @router.post(
        "/models/default",
        response_model=ActionResponse,
        tags=["模型"],
        summary="设置默认声音模型",
        description=_resource_api_doc(
            "设置创建单模型任务时默认使用的声音模型。",
            "POST",
            "/api/v1/models/default",
            [("model_id", "string", "是", "-", "声音模型 ID")],
        ),
        responses={404: {"model": ErrorResponse, "description": "模型不存在"}},
    )
    def set_default_model(request: ModelDefaultRequest) -> dict[str, Any]:
        if not facade.set_default_model(request.model_id):
            raise HTTPException(status_code=404, detail="模型不存在")
        return {"ok": True, "id": request.model_id}

    @router.get(
        "/models/{model_id}",
        response_model=ModelResponse,
        tags=["模型"],
        summary="读取单个声音模型",
        description=MODEL_GET_API_DOC,
        responses={404: {"model": ErrorResponse, "description": "模型 ID 不存在"}},
    )
    def get_model(
        model_id: str = ApiPath(
            ...,
            description="声音模型 ID，由 GET /api/v1/models 的 items[].id 返回",
            examples=["model_0123456789abcdef"],
        )
    ) -> dict[str, Any]:
        item = facade.models.get(model_id)
        if not item:
            raise HTTPException(status_code=404, detail="模型不存在")
        return _public_model(item)

    @router.patch(
        "/models/{model_id}",
        response_model=ModelResponse,
        tags=["模型"],
        summary="重命名声音模型",
        description="仅修改模型显示名称，不会修改模型权重、配置或模型 ID。",
        responses={404: {"model": ErrorResponse, "description": "模型 ID 不存在"}},
    )
    def rename_model(
        request: ModelRenameRequest,
        model_id: str = ApiPath(..., description="声音模型 ID"),
    ) -> dict[str, Any]:
        item = facade.models.rename(model_id, request.name)
        if not item:
            raise HTTPException(status_code=404, detail="模型不存在或名称无效")
        return _public_model(item)

    @router.post(
        "/models/{model_id}/favorite",
        response_model=ModelResponse,
        tags=["模型"],
        summary="切换模型收藏状态",
        description=_resource_api_doc(
            "切换指定声音模型的收藏状态。",
            "POST",
            "/api/v1/models/{model_id}/favorite",
            [("model_id", "string", "是", "-", "声音模型 ID")],
        ),
        responses={404: {"model": ErrorResponse, "description": "模型不存在"}},
    )
    def toggle_model_favorite(model_id: str = ApiPath(..., description="声音模型 ID")) -> dict[str, Any]:
        item = facade.toggle_model_favorite(model_id)
        if not item:
            raise HTTPException(status_code=404, detail="模型不存在")
        return _public_model(item)

    @router.post(
        "/models/{model_id}/inspect",
        response_model=ModelInspectResponse,
        tags=["模型"],
        summary="检查声音模型",
        description=_resource_api_doc(
            "检查模型文件、配置和可修复的 RVC Index 绑定。",
            "POST",
            "/api/v1/models/{model_id}/inspect",
            [
                ("model_id", "string", "是", "-", "声音模型 ID"),
                ("repair", "boolean", "否", "false", "是否执行可用的自动修复"),
            ],
        ),
        responses={404: {"model": ErrorResponse, "description": "模型不存在"}},
    )
    def inspect_model(
        model_id: str = ApiPath(..., description="声音模型 ID"),
        repair: bool = Query(default=False, description="是否执行可用的自动修复"),
    ) -> dict[str, Any]:
        if not facade.models.get(model_id):
            raise HTTPException(status_code=404, detail="模型不存在")
        result = facade.inspect_model(model_id, repair)
        return {
            "ok": bool(result.get("ok")),
            "model": _public_model(result.get("model") or {}) if result.get("model") else None,
            "issues": _strip_local_paths(result.get("issues") or []),
            "fixed": list(result.get("fixed") or []),
        }

    @router.delete(
        "/models/{model_id}",
        response_model=ActionResponse,
        tags=["模型"],
        summary="删除声音模型",
        description=_resource_api_doc(
            "删除模型记录及其由 XB-SVCB 管理的本地模型目录。",
            "DELETE",
            "/api/v1/models/{model_id}",
            [("model_id", "string", "是", "-", "声音模型 ID")],
            note="此操作会删除模型文件，无法通过 API 撤销。",
        ),
        responses={404: {"model": ErrorResponse, "description": "模型不存在"}},
    )
    def delete_model(model_id: str = ApiPath(..., description="声音模型 ID")) -> dict[str, Any]:
        if not facade.delete_model(model_id):
            raise HTTPException(status_code=404, detail="模型不存在")
        return {"ok": True, "id": model_id}

    @router.post(
        "/uploads",
        response_model=UploadResponse,
        status_code=201,
        tags=["音频"],
        summary="上传音频或媒体文件",
        description=UPLOAD_API_DOC,
        responses={
            415: {"model": ErrorResponse, "description": "文件扩展名不受支持"},
        },
    )
    async def upload_audio(
        file: UploadFile = File(
            ...,
            description=(
                "源歌曲或 SeedVC 参考音频文件。支持 AAC、FLAC、M4A、MKV、MOV、MP3、MP4、"
                "OGG、OPUS、WAV、WEBM、WMA；不限制文件大小。"
            ),
        )
    ) -> dict[str, Any]:
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in SUPPORTED_MEDIA_SUFFIXES:
            raise HTTPException(status_code=415, detail="不支持的音频或媒体格式")
        config.API_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        upload_id = uuid.uuid4().hex
        target = config.API_UPLOADS_DIR / f"{upload_id}{suffix}"
        total = 0
        try:
            with target.open("xb") as output:
                while chunk := await file.read(UPLOAD_CHUNK_BYTES):
                    total += len(chunk)
                    output.write(chunk)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        finally:
            await file.close()
        return {
            "upload_id": upload_id,
            "filename": Path(file.filename or target.name).name,
            "size": total,
        }

    @router.delete(
        "/uploads/{upload_id}",
        response_model=DeleteUploadResponse,
        tags=["音频"],
        summary="删除已上传文件",
        description=UPLOAD_DELETE_API_DOC,
        responses={
            404: {"model": ErrorResponse, "description": "上传文件不存在或已删除"},
            409: {"model": ErrorResponse, "description": "文件被占用或操作系统拒绝删除"},
        },
    )
    def delete_upload(
        upload_id: str = ApiPath(
            ...,
            description="上传文件 ID，由 POST /api/v1/uploads 返回",
            min_length=32,
            max_length=32,
            examples=["0123456789abcdef0123456789abcdef"],
        )
    ) -> dict[str, Any]:
        path = _resolve_upload(upload_id)
        try:
            path.unlink()
        except OSError as exc:
            raise HTTPException(status_code=409, detail=f"无法删除上传文件：{exc}") from exc
        return {"ok": True, "upload_id": upload_id}

    @router.get(
        "/jobs",
        response_model=JobListResponse,
        tags=["任务"],
        summary="列出翻唱任务",
        description=JOB_LIST_API_DOC,
    )
    def list_jobs(
        limit: int = Query(
            default=50,
            ge=1,
            le=200,
            description="最多返回多少条任务，默认 50，允许范围 1~200",
        )
    ) -> dict[str, Any]:
        items = [_public_work(item) for item in facade.list_works()[:limit]]
        return {"items": items, "total": len(items)}

    def _prepare_job_request(request: JobCreateRequest) -> dict[str, Any]:
        """把 HTTP 请求转换成用例层载荷。

        传输相关的事（上传件解析、Pydantic → dict）留在表现层；
        业务规则（模式/工作流/模型/分句/SeedVC 参考音频）由
        ``facade.validate_work_request`` 在用例层统一校验。
        """
        if bool(request.source_upload_id) == bool(request.source_path):
            raise HTTPException(
                status_code=422,
                detail="source_upload_id 与 source_path 必须且只能提供一个",
            )
        if request.source_upload_id:
            source = _resolve_upload(request.source_upload_id)
        else:
            try:
                source = Path(str(request.source_path)).expanduser().resolve()
            except OSError as exc:
                raise HTTPException(status_code=422, detail="source_path 无效") from exc
            if not source.is_file():
                raise HTTPException(status_code=404, detail="source_path 指向的文件不存在")

        payload: dict[str, Any] = {
            "source_path": str(source),
            "title": request.title or "",
            "workflow": request.workflow,
            "vocal_enhancement": request.vocal_enhancement.model_dump(),
            "preprocess": request.preprocess.model_dump(),
            # Keep the top-level params for compatibility with older clients;
            # WorkService uses its high-pitch guard switch as a fallback when a
            # model entry does not provide one.
            "params": request.params.model_dump(),
            "mode": request.mode,
        }
        if request.mode == "multi":
            shared_guard_explicit = "auto_high_pitch_guard" in request.params.model_fields_set
            shared_guard = request.params.auto_high_pitch_guard
            shared_rounds_explicit = "high_pitch_guard_rounds" in request.params.model_fields_set
            shared_rounds = request.params.high_pitch_guard_rounds
            models: list[dict[str, Any]] = []
            for entry in request.models or []:
                params = entry.params.model_dump()
                # Pydantic fills omitted model fields with their defaults.  If
                # the caller supplied the legacy top-level switch, propagate it
                # to model entries that did not explicitly override the switch;
                # otherwise a default ``true`` would silently defeat ``false``.
                if (
                    shared_guard_explicit
                    and "auto_high_pitch_guard" not in entry.params.model_fields_set
                ):
                    params["auto_high_pitch_guard"] = shared_guard
                if (
                    shared_rounds_explicit
                    and "high_pitch_guard_rounds" not in entry.params.model_fields_set
                ):
                    params["high_pitch_guard_rounds"] = shared_rounds
                if entry.reference_upload_id:
                    params["reference_audio"] = str(_resolve_upload(entry.reference_upload_id))
                models.append({"model_id": entry.model_id, "params": params})
            payload["models"] = models
            payload["segments"] = [segment.model_dump() for segment in request.segments or []]
        else:
            if request.reference_upload_id:
                payload["params"]["reference_audio"] = str(
                    _resolve_upload(request.reference_upload_id)
                )
            if request.model_id:
                payload["model_id"] = request.model_id

        try:
            return facade.validate_work_request(payload)
        except WorkRequestError as exc:
            raise HTTPException(
                status_code=404 if exc.not_found else 422,
                detail=str(exc),
            ) from exc

    def _create_job_from_request(request: JobCreateRequest) -> dict[str, Any]:
        return _public_work(facade.create_work(_prepare_job_request(request)))

    @router.post(
        "/jobs",
        response_model=JobResponse,
        status_code=202,
        tags=["任务"],
        summary="创建 AI 翻唱任务",
        description=JOB_CREATE_API_DOC,
        responses={
            404: {"model": ErrorResponse, "description": "源文件或模型不存在"},
        },
    )
    def create_job(
        request: JobCreateRequest = Body(
            ...,
            description=(
                "任务来源、模型、工作流与推理参数。source_upload_id 和 source_path 必须且只能提供一个。"
            ),
        )
    ) -> dict[str, Any]:
        return _create_job_from_request(request)

    @router.post(
        "/jobs/batch",
        response_model=JobBatchResponse,
        status_code=202,
        tags=["任务"],
        summary="批量创建翻唱任务",
        description=_resource_api_doc(
            "一次提交最多 50 个单模型或多模型翻唱任务，任务进入同一串行队列。",
            "POST",
            "/api/v1/jobs/batch",
            [("jobs", "array", "是", "-", "完整任务请求数组，最多 50 项")],
        ),
    )
    def create_batch_jobs(request: JobBatchCreateRequest) -> dict[str, Any]:
        payloads = [_prepare_job_request(job) for job in request.jobs]
        items = [_public_work(facade.create_work(payload)) for payload in payloads]
        return {"items": items, "total": len(items)}

    @router.get(
        "/jobs/queue",
        response_model=QueueResponse,
        tags=["任务"],
        summary="读取推理队列",
        description=QUEUE_API_DOC,
    )
    def queue_status() -> dict[str, Any]:
        return facade.get_inference_queue()

    @router.get(
        "/jobs/history",
        response_model=InferenceHistoryResponse,
        tags=["任务"],
        summary="读取推理历史",
        description=_resource_api_doc(
            "读取任务最近的成功或失败执行记录。",
            "GET",
            "/api/v1/jobs/history",
            [("limit", "integer", "否", "50", "返回数量，范围 1~200")],
        ),
    )
    def inference_history(
        limit: int = Query(default=50, ge=1, le=200, description="返回历史数量")
    ) -> dict[str, Any]:
        items = [_strip_local_paths(item) for item in facade.list_inference_history(limit)]
        return {"items": items, "total": len(items)}

    @router.get(
        "/jobs/presets",
        response_model=InferencePresetListResponse,
        tags=["任务"],
        summary="列出推理参数预设",
        description=_resource_api_doc(
            "列出软件内保存的推理参数预设。", "GET", "/api/v1/jobs/presets"
        ),
    )
    def list_inference_presets() -> dict[str, Any]:
        items = facade.list_inference_presets()
        return {"items": items, "total": len(items)}

    @router.post(
        "/jobs/presets",
        response_model=InferencePresetResponse,
        status_code=201,
        tags=["任务"],
        summary="保存推理参数预设",
        description=_resource_api_doc(
            "按名称保存推理参数预设；同名预设会被替换。",
            "POST",
            "/api/v1/jobs/presets",
            [
                ("name", "string", "是", "-", "预设名称"),
                ("params", "object", "是", "-", "推理参数"),
            ],
        ),
    )
    def save_inference_preset(request: PresetCreateRequest) -> dict[str, Any]:
        return facade.save_inference_preset(request.name, request.params.model_dump())

    @router.delete(
        "/jobs/presets/{preset_id}",
        response_model=ActionResponse,
        tags=["任务"],
        summary="删除推理参数预设",
        description=_resource_api_doc(
            "删除指定推理参数预设。",
            "DELETE",
            "/api/v1/jobs/presets/{preset_id}",
            [("preset_id", "string", "是", "-", "参数预设 ID")],
        ),
        responses={404: {"model": ErrorResponse, "description": "预设不存在"}},
    )
    def delete_inference_preset(
        preset_id: str = ApiPath(..., description="参数预设 ID")
    ) -> dict[str, Any]:
        if not facade.delete_inference_preset(preset_id):
            raise HTTPException(status_code=404, detail="参数预设不存在")
        return {"ok": True, "id": preset_id}

    @router.get(
        "/jobs/{job_id}",
        response_model=JobResponse,
        tags=["任务"],
        summary="读取翻唱任务",
        description=JOB_GET_API_DOC,
        responses={404: {"model": ErrorResponse, "description": "任务 ID 不存在"}},
    )
    def get_job(
        job_id: str = ApiPath(
            ...,
            description="翻唱任务 ID，由 POST /api/v1/jobs 返回",
            examples=["wrk_0123456789abcdef"],
        )
    ) -> dict[str, Any]:
        item = facade.get_work(job_id)
        if not item:
            raise HTTPException(status_code=404, detail="任务不存在")
        return _public_work(item)

    @router.post(
        "/jobs/{job_id}/retry",
        response_model=RetryResponse,
        tags=["任务"],
        summary="重试失败任务",
        description=JOB_RETRY_API_DOC,
        responses={
            404: {"model": ErrorResponse, "description": "任务 ID 不存在"},
            409: {"model": ErrorResponse, "description": "任务当前状态不允许重试"},
        },
    )
    def retry_job(
        job_id: str = ApiPath(
            ...,
            description="需要重新执行的失败任务 ID",
            examples=["wrk_0123456789abcdef"],
        )
    ) -> RetryResponse:
        if not facade.get_work(job_id):
            raise HTTPException(status_code=404, detail="任务不存在")
        if not facade.retry_work(job_id):
            raise HTTPException(status_code=409, detail="任务无法重试")
        return RetryResponse(ok=True, job_id=job_id)

    @router.patch(
        "/jobs/{job_id}",
        response_model=JobResponse,
        tags=["任务"],
        summary="重命名翻唱任务",
        description=_resource_api_doc(
            "修改作品标题。",
            "PATCH",
            "/api/v1/jobs/{job_id}",
            [
                ("job_id", "string", "是", "-", "任务 ID"),
                ("title", "string", "是", "-", "新标题"),
            ],
        ),
        responses={404: {"model": ErrorResponse, "description": "任务不存在"}},
    )
    def rename_job(
        request: RenameJobRequest,
        job_id: str = ApiPath(..., description="翻唱任务 ID"),
    ) -> dict[str, Any]:
        if not facade.rename_work(job_id, request.title):
            raise HTTPException(status_code=404, detail="任务不存在")
        return _public_work(facade.get_work(job_id) or {})

    @router.delete(
        "/jobs/{job_id}",
        response_model=ActionResponse,
        tags=["任务"],
        summary="删除翻唱任务",
        description=_resource_api_doc(
            "删除任务记录和 XB-SVCB 管理的该任务全部生成文件。",
            "DELETE",
            "/api/v1/jobs/{job_id}",
            [("job_id", "string", "是", "-", "任务 ID")],
            note="不会删除用户最初提供的源歌曲，但会删除分离、转换、混音和日志文件。",
        ),
        responses={404: {"model": ErrorResponse, "description": "任务不存在"}},
    )
    def delete_job(job_id: str = ApiPath(..., description="翻唱任务 ID")) -> dict[str, Any]:
        if not facade.delete_work(job_id):
            raise HTTPException(status_code=404, detail="任务不存在")
        return {"ok": True, "id": job_id}

    @router.get(
        "/jobs/{job_id}/audio",
        response_class=FileResponse,
        tags=["音频"],
        summary="下载任务音频",
        description=JOB_AUDIO_API_DOC,
        responses={
            200: {
                "description": "音频文件二进制内容",
                "content": {
                    "audio/wav": {"schema": {"type": "string", "format": "binary"}},
                    "audio/mpeg": {"schema": {"type": "string", "format": "binary"}},
                    "audio/flac": {"schema": {"type": "string", "format": "binary"}},
                },
            },
            404: {"model": ErrorResponse, "description": "任务 ID 不存在"},
            409: {"model": ErrorResponse, "description": "请求的音频尚未生成"},
        },
    )
    def download_audio(
        job_id: str = ApiPath(
            ...,
            description="已创建的翻唱任务 ID",
            examples=["wrk_0123456789abcdef"],
        ),
        stem: Literal["output", "instrumental", "vocals"] = Query(
            default="output",
            description=(
                "下载内容：output 为最终伴奏混音成品，instrumental 为 UVR 分离出的伴奏，"
                "vocals 为声音模型转换后、尚未与伴奏混合的人声"
            ),
        ),
    ) -> FileResponse:
        work = facade.get_work(job_id)
        if not work:
            raise HTTPException(status_code=404, detail="任务不存在")
        path = facade.work_stem_path(job_id, stem)
        if not path or not path.is_file():
            raise HTTPException(status_code=409, detail="请求的音频尚未生成")
        filename = f"{job_id}_{stem}{path.suffix.lower()}"
        return FileResponse(path, media_type=_content_type(path), filename=filename)

    def _editor_result(result: dict[str, Any], project_id: str) -> dict[str, Any]:
        if not result.get("ok"):
            error = str(result.get("error") or "编辑器操作失败")
            status = 404 if "不存在" in error else 409
            raise HTTPException(status_code=status, detail=error)
        return _public_editor_operation(result, project_id)

    def _editor_audio_response(path: Path | None, filename: str) -> FileResponse:
        if path is None or not path.is_file():
            raise HTTPException(status_code=409, detail="音频渲染失败或资源不存在")
        return FileResponse(path, media_type=_content_type(path), filename=filename)

    @router.get(
        "/editor/projects",
        response_model=EditorProjectListResponse,
        tags=["编辑器"],
        summary="列出编辑工程",
        description=_resource_api_doc(
            "列出 Audio Editor Lite 的全部工程。", "GET", "/api/v1/editor/projects"
        ),
    )
    def list_editor_projects() -> dict[str, Any]:
        items = facade.list_editor_projects()
        return {"items": items, "total": len(items)}

    @router.post(
        "/editor/projects",
        response_model=EditorProjectResponse,
        status_code=201,
        tags=["编辑器"],
        summary="创建编辑工程",
        description=_resource_api_doc(
            "从上传音频或已有翻唱作品创建编辑工程。",
            "POST",
            "/api/v1/editor/projects",
            [
                ("source_upload_id", "string|null", "条件必填", "null", "上传音频 ID"),
                ("work_id", "string|null", "条件必填", "null", "已有翻唱任务 ID"),
                ("title", "string|null", "否", "null", "工程标题"),
            ],
        ),
    )
    def create_editor_project(request: EditorProjectCreateRequest) -> dict[str, Any]:
        if bool(request.source_upload_id) == bool(request.work_id):
            raise HTTPException(
                status_code=422,
                detail="source_upload_id 与 work_id 必须且只能提供一个",
            )
        if request.source_upload_id:
            project = facade.create_editor_project_from_audio(
                str(_resolve_upload(request.source_upload_id)), request.title
            )
        else:
            if not facade.get_work(str(request.work_id)):
                raise HTTPException(status_code=404, detail="翻唱任务不存在")
            project = facade.create_editor_project_from_work(str(request.work_id))
        if not project:
            raise HTTPException(status_code=409, detail="无法创建编辑工程")
        return _public_editor_project(project)

    @router.get(
        "/editor/projects/{project_id}",
        response_model=EditorProjectResponse,
        tags=["编辑器"],
        summary="读取编辑工程",
        description=_resource_api_doc(
            "读取完整时间轴；响应不包含本机文件路径。",
            "GET",
            "/api/v1/editor/projects/{project_id}",
            [("project_id", "string", "是", "-", "编辑工程 ID")],
        ),
        responses={404: {"model": ErrorResponse, "description": "工程不存在"}},
    )
    def get_editor_project(
        project_id: str = ApiPath(..., description="编辑工程 ID")
    ) -> dict[str, Any]:
        project = facade.get_editor_project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="编辑工程不存在")
        return _public_editor_project(project)

    @router.put(
        "/editor/projects/{project_id}",
        response_model=EditorProjectResponse,
        tags=["编辑器"],
        summary="保存编辑工程",
        description=_resource_api_doc(
            "保存时间轴、音量、淡化、效果器、角色和工程设置。",
            "PUT",
            "/api/v1/editor/projects/{project_id}",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("project", "object", "是", "-", "修改后的完整工程"),
            ],
            note="file、source_path 等本机字段由服务端恢复；未知片段必须先通过导入或切分接口创建。",
        ),
        responses={404: {"model": ErrorResponse, "description": "工程不存在"}},
    )
    def save_editor_project(
        request: EditorProjectSaveRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
    ) -> dict[str, Any]:
        stored = facade.get_editor_project(project_id)
        if not stored:
            raise HTTPException(status_code=404, detail="编辑工程不存在")
        hydrated = _hydrate_editor_project(request.project, stored, project_id)
        saved = facade.save_editor_project(hydrated)
        if not saved:
            raise HTTPException(status_code=409, detail="编辑工程保存失败")
        return _public_editor_project(saved)

    @router.delete(
        "/editor/projects/{project_id}",
        response_model=ActionResponse,
        tags=["编辑器"],
        summary="删除编辑工程",
        description=_resource_api_doc(
            "删除工程记录及导入到该工程的编辑素材。",
            "DELETE",
            "/api/v1/editor/projects/{project_id}",
            [("project_id", "string", "是", "-", "编辑工程 ID")],
            note="原始歌曲和翻唱作品不会被删除。",
        ),
        responses={404: {"model": ErrorResponse, "description": "工程不存在"}},
    )
    def delete_editor_project(
        project_id: str = ApiPath(..., description="编辑工程 ID")
    ) -> dict[str, Any]:
        if not facade.delete_editor_project(project_id):
            raise HTTPException(status_code=404, detail="编辑工程不存在")
        return {"ok": True, "id": project_id}

    @router.post(
        "/editor/projects/{project_id}/undo",
        response_model=EditorProjectResponse,
        tags=["编辑器"],
        summary="撤销编辑",
        description=_resource_api_doc(
            "撤销工程最近一次保存操作。",
            "POST",
            "/api/v1/editor/projects/{project_id}/undo",
            [("project_id", "string", "是", "-", "编辑工程 ID")],
        ),
    )
    def undo_editor_project(
        project_id: str = ApiPath(..., description="编辑工程 ID")
    ) -> dict[str, Any]:
        project = facade.undo_editor_project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="编辑工程不存在")
        return _public_editor_project(project)

    @router.post(
        "/editor/projects/{project_id}/redo",
        response_model=EditorProjectResponse,
        tags=["编辑器"],
        summary="重做编辑",
        description=_resource_api_doc(
            "重做工程最近一次撤销操作。",
            "POST",
            "/api/v1/editor/projects/{project_id}/redo",
            [("project_id", "string", "是", "-", "编辑工程 ID")],
        ),
    )
    def redo_editor_project(
        project_id: str = ApiPath(..., description="编辑工程 ID")
    ) -> dict[str, Any]:
        project = facade.redo_editor_project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="编辑工程不存在")
        return _public_editor_project(project)

    @router.post(
        "/editor/projects/{project_id}/tracks",
        response_model=EditorOperationResponse,
        status_code=201,
        tags=["编辑器"],
        summary="添加编辑器音轨",
        description=_resource_api_doc(
            "向工程添加空音轨。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("name", "string|null", "否", "null", "音轨名称"),
                ("kind", "string", "否", "audio", "音轨类型"),
            ],
        ),
    )
    def add_editor_track(
        request: EditorTrackCreateRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
    ) -> dict[str, Any]:
        return _editor_result(
            facade.add_editor_track(project_id, request.name, request.kind), project_id
        )

    @router.delete(
        "/editor/projects/{project_id}/tracks/{track_id}",
        response_model=EditorOperationResponse,
        tags=["编辑器"],
        summary="删除编辑器音轨",
        description=_resource_api_doc(
            "删除指定音轨及其片段引用。",
            "DELETE",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
            ],
        ),
    )
    def delete_editor_track(
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
    ) -> dict[str, Any]:
        return _editor_result(facade.delete_editor_track(project_id, track_id), project_id)

    @router.post(
        "/editor/projects/{project_id}/tracks/{track_id}/clips",
        response_model=EditorOperationResponse,
        status_code=201,
        tags=["编辑器"],
        summary="导入音频片段",
        description=_resource_api_doc(
            "把上传音频复制到工程并放入指定音轨。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "目标音轨 ID"),
                ("upload_id", "string", "是", "-", "音频上传 ID"),
                ("start", "number", "否", "0", "时间轴开始秒数"),
            ],
        ),
    )
    def import_editor_clip(
        request: EditorClipImportRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="目标音轨 ID"),
    ) -> dict[str, Any]:
        source = _resolve_upload(request.upload_id)
        result = facade.import_audio_to_editor_track(
            project_id, str(source), track_id, request.start
        )
        return _editor_result(result, project_id)

    @router.get(
        "/editor/projects/{project_id}/audio",
        response_class=FileResponse,
        tags=["编辑器", "音频"],
        summary="下载编辑器工程混音",
        description=_resource_api_doc(
            "渲染并下载当前编辑工程。",
            "GET",
            "/api/v1/editor/projects/{project_id}/audio",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("format", "string", "否", "wav", "wav、mp3 或 flac"),
            ],
        ),
    )
    def download_editor_project_audio(
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        format: Literal["wav", "mp3", "flac"] = Query(default="wav", description="输出格式"),
    ) -> FileResponse:
        path = facade.editor.render(project_id, format)
        return _editor_audio_response(path, f"{project_id}.{format}")

    @router.get(
        "/editor/projects/{project_id}/tracks/{track_id}/audio",
        response_class=FileResponse,
        tags=["编辑器", "音频"],
        summary="下载编辑器音轨",
        description=_resource_api_doc(
            "单独渲染并下载指定音轨。",
            "GET",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/audio",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("format", "string", "否", "wav", "wav、mp3 或 flac"),
            ],
        ),
    )
    def download_editor_track_audio(
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
        format: Literal["wav", "mp3", "flac"] = Query(default="wav", description="输出格式"),
    ) -> FileResponse:
        path = facade.editor.render_track(project_id, track_id, format)
        return _editor_audio_response(path, f"{project_id}_{track_id}.{format}")

    @router.get(
        "/editor/projects/{project_id}/clips/{clip_id}/audio",
        response_class=FileResponse,
        tags=["编辑器", "音频"],
        summary="下载编辑器片段",
        description=_resource_api_doc(
            "按片段边界、声道、淡化、包络和效果链渲染下载。",
            "GET",
            "/api/v1/editor/projects/{project_id}/clips/{clip_id}/audio",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("clip_id", "string", "是", "-", "片段 ID"),
                ("format", "string", "否", "flac", "wav、mp3 或 flac"),
            ],
        ),
    )
    def download_editor_clip_audio(
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        clip_id: str = ApiPath(..., description="片段 ID"),
        format: Literal["wav", "mp3", "flac"] = Query(default="flac", description="输出格式"),
    ) -> FileResponse:
        path = facade.editor.render_clip(project_id, clip_id, format, cache=True)
        return _editor_audio_response(path, f"{project_id}_{clip_id}.{format}")

    @router.get(
        "/editor/projects/{project_id}/clips/{clip_id}/waveform",
        response_model=EditorWaveformResponse,
        tags=["编辑器"],
        summary="读取片段波形",
        description=_resource_api_doc(
            "读取指定密度的归一化波形峰值。",
            "GET",
            "/api/v1/editor/projects/{project_id}/clips/{clip_id}/waveform",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("clip_id", "string", "是", "-", "片段 ID"),
                ("bins", "integer", "否", "160", "波形采样点，范围 16~4000"),
            ],
        ),
    )
    def get_editor_waveform(
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        clip_id: str = ApiPath(..., description="片段 ID"),
        bins: int = Query(default=160, ge=16, le=4000, description="波形采样点数量"),
    ) -> dict[str, Any]:
        result = facade.get_editor_waveform(project_id, clip_id, bins)
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail="工程或片段不存在")
        return result

    @router.post(
        "/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/split/silence",
        response_model=EditorOperationResponse,
        tags=["编辑器"],
        summary="按静音切分片段",
        description=_resource_api_doc(
            "检测片段静音并自动切句。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/split/silence",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("clip_id", "string", "是", "-", "片段 ID"),
                ("threshold_db", "number", "否", "-42", "静音阈值"),
            ],
        ),
    )
    def split_editor_clip_by_silence(
        request: EditorSilenceSplitRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
        clip_id: str = ApiPath(..., description="片段 ID"),
    ) -> dict[str, Any]:
        result = facade.split_editor_clip_by_silence(
            project_id, track_id, clip_id, request.model_dump()
        )
        return _editor_result(result, project_id)

    @router.post(
        "/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/split/lyrics",
        response_model=EditorOperationResponse,
        tags=["编辑器"],
        summary="按歌词切分片段",
        description=_resource_api_doc(
            "按 LRC 时间戳或 TXT 句子切分片段。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/split/lyrics",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("clip_id", "string", "是", "-", "片段 ID"),
                ("lyrics", "string|array", "是", "-", "TXT/LRC 或歌词行数组"),
            ],
        ),
    )
    def split_editor_clip_by_lyrics(
        request: EditorLyricsSplitRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
        clip_id: str = ApiPath(..., description="片段 ID"),
    ) -> dict[str, Any]:
        payload = request.model_dump()
        lyrics = payload.pop("lyrics")
        result = facade.split_editor_clip_by_lyrics(
            project_id, track_id, clip_id, lyrics, payload
        )
        return _editor_result(result, project_id)

    @router.post(
        "/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/separate",
        response_model=EditorOperationResponse,
        tags=["编辑器"],
        summary="分离片段人声与伴奏",
        description=_resource_api_doc(
            "对选中片段执行 UVR 或 PyMSS，并创建人声和伴奏音轨；PyMSS 可选在分离后去除和声。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/separate",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("clip_id", "string", "是", "-", "片段 ID"),
                ("engine", "string", "否", "uvr", "uvr 或 pymss"),
                ("model", "string|null", "否", "软件默认值", "UVR 分离模型"),
                ("pymss_model", "string|null", "engine=pymss 时建议填写", "软件默认值", "PyMSS 人声分离模型"),
                ("harmony_removal_enabled", "boolean", "否", "false", "PyMSS 分离后是否去除和声"),
                ("harmony_model", "string|null", "否", "软件默认值", "PyMSS BVE 和声去除模型"),
                ("device", "string", "否", "auto", "分离推理设备"),
            ],
        ),
    )
    def separate_editor_clip(
        request: EditorSeparationRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
        clip_id: str = ApiPath(..., description="片段 ID"),
    ) -> dict[str, Any]:
        result = facade.separate_editor_clip_vocals(
            project_id, track_id, clip_id, request.model_dump(exclude_none=True)
        )
        return _editor_result(result, project_id)

    @router.post(
        "/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/rerun",
        response_model=EditorOperationResponse,
        tags=["编辑器"],
        summary="局部重推理片段",
        description=_resource_api_doc(
            "用声音模型重新推理选中片段并替换片段音频。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/rerun",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("clip_id", "string", "是", "-", "片段 ID"),
                ("model_id", "string", "是", "-", "声音模型 ID"),
                ("reference_upload_id", "string|null", "SeedVC 必填", "null", "参考音频上传 ID"),
                ("vocal_enhancement", "object", "否", "禁用", "局部自然修音、角色音色聚焦与增强设置"),
            ],
        ),
    )
    def rerun_editor_clip(
        request: EditorRerunRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
        clip_id: str = ApiPath(..., description="片段 ID"),
    ) -> dict[str, Any]:
        model = facade.models.get(request.model_id)
        if not model:
            raise HTTPException(status_code=404, detail="声音模型不存在")
        params = request.params.model_dump()
        if request.reference_upload_id:
            params["reference_audio"] = str(_resolve_upload(request.reference_upload_id))
        if str(model.get("framework") or "") == "seed-vc" and not params.get("reference_audio"):
            raise HTTPException(status_code=422, detail="SeedVC 局部重推理需要 reference_upload_id")
        result = facade.rerun_editor_clip(
            project_id,
            track_id,
            clip_id,
            request.model_id,
            params,
            request.vocal_enhancement.model_dump(),
        )
        return _editor_result(result, project_id)

    @router.get(
        "/editor/reruns/{job_id}",
        response_model=EditorOperationResponse,
        tags=["编辑器"],
        summary="查询局部重推理进度",
        description=_api_operation_description(
            "查询编辑器局部重推理的状态、阶段进度和完成结果。",
            "GET",
            "/api/v1/editor/reruns/{job_id}",
            [("job_id", "string", "是", "-", "局部重推理接口返回的任务 ID")],
            [
                ("job_id", "string", "后台任务 ID"),
                ("status", "string", "queued、running、done 或 failed"),
                ("progress", "integer", "阶段进度，范围 0~100"),
                ("message", "string|null", "当前处理阶段"),
                ("project", "object|null", "完成后的编辑工程"),
                ("error", "string|null", "失败原因"),
            ],
            '{"ok": true, "job_id": "rerun_demo", "status": "running", "progress": 42, "message": "正在执行模型推理"}',
        ),
    )
    def get_editor_rerun_status(
        job_id: str = ApiPath(..., description="局部重推理任务 ID"),
    ) -> dict[str, Any]:
        result = facade.get_editor_rerun_status(job_id)
        if not result:
            raise HTTPException(status_code=404, detail="重推理任务不存在")
        return _public_editor_operation(result, str(result.get("project_id") or ""))

    @router.get(
        "/editor/reruns/{job_id}/log",
        response_class=PlainTextResponse,
        tags=["编辑器"],
        summary="读取局部重推理日志",
        description=_api_operation_description(
            "读取编辑器局部重推理任务的运行日志。",
            "GET",
            "/api/v1/editor/reruns/{job_id}/log",
            [("job_id", "string", "是", "-", "局部重推理接口返回的任务 ID")],
            [("响应体", "text", "按时间追加的重推理日志文本")],
            "[11:45:37] 开始校验片段与模型\n[11:45:40] 正在执行模型推理",
            response_example_language="text",
            note="任务运行期间可以重复读取，日志会随着处理阶段追加。",
        ),
    )
    def get_editor_rerun_log(
        job_id: str = ApiPath(..., description="局部重推理任务 ID"),
    ) -> PlainTextResponse:
        log = facade.get_editor_rerun_log(job_id)
        if log is None:
            raise HTTPException(status_code=404, detail="重推理任务不存在")
        return PlainTextResponse(log)

    # ---- MIDI 子编辑器 ----

    @router.get(
        "/editor/projects/{project_id}/clips/{clip_id}/midi",
        response_model=EditorMidiResponse,
        tags=["编辑器"],
        summary="读取片段 MIDI 音符",
        description=_resource_api_doc(
            "分析片段人声并返回可编辑的 MIDI 音符；`refresh=1` 时强制重新分析基频。",
            "GET",
            "/api/v1/editor/projects/{project_id}/clips/{clip_id}/midi",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("clip_id", "string", "是", "-", "片段 ID"),
                ("refresh", "boolean", "否", "false", "是否强制重新分析基频"),
            ],
        ),
    )
    def get_editor_clip_midi(
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        clip_id: str = ApiPath(..., description="片段 ID"),
        refresh: bool = Query(False, description="是否强制重新分析"),
    ) -> dict[str, Any]:
        result = facade.get_editor_clip_midi(project_id, clip_id, bool(refresh))
        if not result.get("ok"):
            error = str(result.get("error") or "MIDI 分析失败")
            code = 503 if "未就绪" in error else 409
            raise HTTPException(status_code=code, detail=error)
        analysis = dict(result.get("analysis") or {})
        analysis.pop("f0_curve", None)
        return {
            "ok": True,
            "scope": "clip",
            "clip_id": result.get("clip_id") or clip_id,
            "track_id": result.get("track_id") or "",
            "duration": result.get("duration"),
            "notes": result.get("notes") or [],
            "analysis": analysis,
            "meta": result.get("meta") or {},
            "cached": bool(result.get("cached")),
            "midi_ready": bool(result.get("midi_ready")),
        }

    @router.put(
        "/editor/projects/{project_id}/clips/{clip_id}/midi",
        response_model=EditorMidiResponse,
        tags=["编辑器"],
        summary="保存片段 MIDI 音符",
        description=_resource_api_doc(
            "保存 MIDI 子编辑器的音符（只改音符数据，不改音频）。",
            "PUT",
            "/api/v1/editor/projects/{project_id}/clips/{clip_id}/midi",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("clip_id", "string", "是", "-", "片段 ID"),
                ("notes", "array", "是", "-", "音符列表：start/end/pitch/detune"),
            ],
        ),
    )
    def save_editor_clip_midi(
        request: EditorMidiNotesRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        clip_id: str = ApiPath(..., description="片段 ID"),
    ) -> dict[str, Any]:
        result = facade.save_editor_clip_midi(project_id, clip_id, request.notes or [])
        if not result.get("ok"):
            error = str(result.get("error") or "MIDI 保存失败")
            raise HTTPException(status_code=409, detail=error)
        project = result.get("project")
        return {
            "ok": True,
            "clip_id": clip_id,
            "duration": result.get("duration"),
            "notes": result.get("notes") or [],
            "meta": result.get("meta") or {},
            "project": _public_editor_project(project, "/api/v1")
            if isinstance(project, dict)
            else None,
        }

    @router.post(
        "/editor/projects/{project_id}/clips/{clip_id}/midi/apply",
        response_model=EditorMidiResponse,
        tags=["编辑器"],
        summary="应用 MIDI 音符到音频",
        description=_resource_api_doc(
            "把 MIDI 子编辑器的音符落到音频上：逐音符保共振峰移调后替换片段音频（可撤销）；删掉的音符对应区间静音。",
            "POST",
            "/api/v1/editor/projects/{project_id}/clips/{clip_id}/midi/apply",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("clip_id", "string", "是", "-", "片段 ID"),
                ("notes", "array", "否", "已保存的音符", "不传时使用已保存的 MIDI 音符；传空数组会静音所有已提取的演唱区间"),
            ],
        ),
    )
    def apply_editor_clip_midi(
        request: EditorMidiNotesRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        clip_id: str = ApiPath(..., description="片段 ID"),
    ) -> dict[str, Any]:
        result = facade.apply_editor_clip_midi(
            project_id, clip_id, request.notes, {}
        )
        if not result.get("ok"):
            error = str(result.get("error") or "应用 MIDI 失败")
            code = 503 if "未就绪" in error else 409
            raise HTTPException(status_code=code, detail=error)
        project = result.get("project")
        clip = result.get("clip")
        return {
            "ok": True,
            "scope": "clip",
            "clip_id": clip_id,
            "report": result.get("report") or {},
            "audio_path": str(result.get("audio_path") or ""),
            "project": _public_editor_project(project, "/api/v1")
            if isinstance(project, dict)
            else None,
            "clip": _public_editor_clip(clip, project_id, "/api/v1")
            if isinstance(clip, dict)
            else None,
        }

    @router.get(
        "/editor/projects/{project_id}/tracks/{track_id}/midi",
        response_model=EditorMidiResponse,
        tags=["编辑器"],
        summary="读取整轨 MIDI 音符",
        description=_resource_api_doc(
            "按音轨返回可编辑的 MIDI 音符（绝对时间），空白轨道返回空音符以便直接编排。",
            "GET",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("refresh", "boolean", "否", "false", "是否强制重新分析基频"),
            ],
        ),
    )
    def get_editor_track_midi(
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
        refresh: bool = Query(False, description="是否强制重新分析"),
    ) -> dict[str, Any]:
        result = facade.get_editor_track_midi(project_id, track_id, bool(refresh))
        if not result.get("ok"):
            error = str(result.get("error") or "MIDI 分析失败")
            code = 503 if "未就绪" in error else 409
            raise HTTPException(status_code=code, detail=error)
        analysis = dict(result.get("analysis") or {})
        for item in analysis.get("clips") or []:
            if isinstance(item, dict):
                item.pop("f0_curve", None)
        return {
            "ok": True,
            "scope": "track",
            "track_id": result.get("track_id") or track_id,
            "duration": result.get("duration"),
            "notes": result.get("notes") or [],
            "analysis": analysis,
            "meta": result.get("meta") or {},
            "cached": bool(result.get("cached")),
            "midi_ready": bool(result.get("midi_ready")),
            "clip_spans": result.get("clip_spans") or [],
        }

    @router.put(
        "/editor/projects/{project_id}/tracks/{track_id}/midi",
        response_model=EditorMidiResponse,
        tags=["编辑器"],
        summary="保存整轨 MIDI 音符",
        description=_resource_api_doc(
            "保存整轨音符（绝对时间，只改音符数据）。空白轨道也可以保存草稿。",
            "PUT",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("notes", "array", "是", "-", "音符列表：start/end/pitch/detune"),
            ],
        ),
    )
    def save_editor_track_midi(
        request: EditorMidiNotesRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
    ) -> dict[str, Any]:
        result = facade.save_editor_track_midi(project_id, track_id, request.notes or [])
        if not result.get("ok"):
            error = str(result.get("error") or "MIDI 保存失败")
            raise HTTPException(status_code=409, detail=error)
        project = result.get("project")
        return {
            "ok": True,
            "scope": "track",
            "track_id": track_id,
            "duration": result.get("duration"),
            "notes": result.get("notes") or [],
            "meta": result.get("meta") or {},
            "project": _public_editor_project(project, "/api/v1")
            if isinstance(project, dict)
            else None,
        }

    @router.post(
        "/editor/projects/{project_id}/tracks/{track_id}/midi/apply",
        response_model=EditorMidiResponse,
        tags=["编辑器"],
        summary="应用整轨 MIDI 到音频",
        description=_resource_api_doc(
            "按片段切分整轨音符并逐个保共振峰移调，替换对应片段音频（可撤销）；删掉的音符对应区间静音。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi/apply",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("notes", "array", "否", "已保存的音符", "不传时使用已保存的整轨音符；传空数组会静音所有已提取的演唱区间"),
            ],
        ),
    )
    def apply_editor_track_midi(
        request: EditorMidiNotesRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
    ) -> dict[str, Any]:
        result = facade.apply_editor_track_midi(
            project_id, track_id, request.notes, {}
        )
        if not result.get("ok"):
            error = str(result.get("error") or "应用 MIDI 失败")
            code = 503 if "未就绪" in error else 409
            raise HTTPException(status_code=code, detail=error)
        project = result.get("project")
        raw_clips = result.get("clips")
        clips: list[Any] = raw_clips if isinstance(raw_clips, list) else []
        return {
            "ok": True,
            "scope": "track",
            "track_id": track_id,
            "report": result.get("report") or {},
            "project": _public_editor_project(project, "/api/v1")
            if isinstance(project, dict)
            else None,
            "clips": [
                _public_editor_clip(clip, project_id, "/api/v1")
                for clip in clips
                if isinstance(clip, dict)
            ],
        }

    @router.get(
        "/editor/projects/{project_id}/tracks/{track_id}/midi-session",
        response_model=EditorMidiSessionResponse,
        tags=["编辑器"],
        summary="读取 MIDI 编曲会话",
        description=_resource_api_doc(
            "读取多乐器 MIDI 编曲会话（速度、拍号、各声部乐器与音符）；空轨道也一样可以编辑。",
            "GET",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi-session",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
            ],
        ),
    )
    def get_editor_midi_session(
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
    ) -> dict[str, Any]:
        result = facade.get_editor_midi_session(project_id, track_id)
        if not result.get("ok"):
            raise HTTPException(
                status_code=404, detail=str(result.get("error") or "音轨不存在")
            )
        return {**result, "ok": True}

    @router.put(
        "/editor/projects/{project_id}/tracks/{track_id}/midi-session",
        response_model=EditorMidiSessionResponse,
        tags=["编辑器"],
        summary="保存 MIDI 编曲会话",
        description=_resource_api_doc(
            "保存多乐器 MIDI 编曲会话（只改音符与乐器设置，不改音频）。",
            "PUT",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi-session",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("session", "object", "是", "-", "编曲会话"),
            ],
        ),
    )
    def save_editor_midi_session(
        request: EditorMidiSessionRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
    ) -> dict[str, Any]:
        result = facade.save_editor_midi_session(project_id, track_id, request.session or {})
        if not result.get("ok"):
            raise HTTPException(
                status_code=409, detail=str(result.get("error") or "MIDI 编曲保存失败")
            )
        project = result.get("project")
        return {
            "ok": True,
            "track_id": track_id,
            "session": result.get("session"),
            "summary": result.get("summary") or {},
            "duration": result.get("duration"),
            "project": _public_editor_project(project, "/api/v1")
            if isinstance(project, dict)
            else None,
        }

    @router.post(
        "/editor/projects/{project_id}/tracks/{track_id}/midi-session/render",
        response_model=EditorMidiSessionResponse,
        tags=["编辑器"],
        summary="把 MIDI 编曲渲染成音频",
        description=_resource_api_doc(
            "用内置多乐器合成器把编曲渲染成音频：mode=tracks 时每个声部生成一条新音轨，"
            "mode=mix 时混成一条片段落回当前音轨（可撤销）。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi-session/render",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("session", "object", "否", "已保存的会话", "编曲会话"),
                ("options", "object", "否", "{\"mode\":\"tracks\"}", "渲染选项"),
            ],
        ),
    )
    def render_editor_midi_session(
        request: EditorMidiSessionRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
    ) -> dict[str, Any]:
        result = facade.render_editor_midi_session(
            project_id, track_id, request.session, request.options or {}
        )
        if not result.get("ok"):
            raise HTTPException(
                status_code=409, detail=str(result.get("error") or "渲染失败")
            )
        project = result.get("project")
        clips = [clip for clip in result.get("clips") or [] if isinstance(clip, dict)]
        return {
            "ok": True,
            "track_id": track_id,
            "mode": result.get("mode") or "",
            "report": result.get("report") or {},
            "project": _public_editor_project(project, "/api/v1")
            if isinstance(project, dict)
            else None,
            "clips": [
                _public_editor_clip(clip, project_id, "/api/v1") for clip in clips
            ],
            "tracks": result.get("tracks") or [],
        }

    @router.post(
        "/editor/projects/{project_id}/tracks/{track_id}/midi-session/export",
        response_model=EditorMidiSessionResponse,
        tags=["编辑器"],
        summary="导出 MIDI 编曲为 .mid 文件",
        description=_resource_api_doc(
            "把编曲会话导出成标准 MIDI 文件（一轨一声部），返回服务端文件路径。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi-session/export",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("session", "object", "否", "已保存的会话", "编曲会话"),
            ],
        ),
    )
    def export_editor_midi_session(
        request: EditorMidiSessionRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
    ) -> dict[str, Any]:
        result = facade.export_editor_midi_session(
            project_id, track_id, request.session
        )
        if not result.get("ok"):
            raise HTTPException(
                status_code=409, detail=str(result.get("error") or "导出失败")
            )
        return {
            "ok": True,
            "track_id": track_id,
            "path": result.get("path") or "",
            "bytes": int(result.get("bytes") or 0),
            "summary": result.get("summary") or {},
        }

    @router.post(
        "/editor/projects/{project_id}/tracks/{track_id}/midi-session/preview",
        response_model=EditorMidiSessionResponse,
        tags=["编辑器"],
        summary="试听 MIDI 编曲",
        description=_resource_api_doc(
            "用内置合成器渲染一段试听音频，返回可直接播放的 data URI。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi-session/preview",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("session", "object", "否", "已保存的会话", "编曲会话"),
            ],
        ),
    )
    def preview_editor_midi_session(
        request: EditorMidiSessionRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
    ) -> dict[str, Any]:
        result = facade.preview_editor_midi_session(
            project_id, track_id, request.session
        )
        if not result.get("ok"):
            raise HTTPException(
                status_code=409, detail=str(result.get("error") or "试听渲染失败")
            )
        return {
            "ok": True,
            "track_id": track_id,
            "audio": result.get("audio") or "",
            "duration": result.get("duration"),
        }

    @router.post(
        "/editor/projects/{project_id}/tracks/{track_id}/clips/merge",
        response_model=EditorOperationResponse,
        tags=["编辑器"],
        summary="合并编辑器片段",
        description=_resource_api_doc(
            "渲染并合并同一音轨上的多个片段。",
            "POST",
            "/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/merge",
            [
                ("project_id", "string", "是", "-", "编辑工程 ID"),
                ("track_id", "string", "是", "-", "音轨 ID"),
                ("clip_ids", "array", "是", "-", "至少两个片段 ID"),
            ],
        ),
    )
    def merge_editor_clips(
        request: EditorMergeRequest,
        project_id: str = ApiPath(..., description="编辑工程 ID"),
        track_id: str = ApiPath(..., description="音轨 ID"),
    ) -> dict[str, Any]:
        result = facade.merge_editor_clips(project_id, track_id, request.clip_ids)
        return _editor_result(result, project_id)

    app.include_router(router)
    return app


class HttpApiServer:
    """在当前 GUI 进程的后台线程运行 Uvicorn，不创建控制台子进程。"""

    SETTINGS_KEY = "http_api"

    def __init__(self, facade: "Api", settings: SettingsRepository) -> None:
        self._facade = facade
        self._settings = settings
        self._lock = threading.RLock()
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self._last_error = ""
        # 桌面入口用它在服务启停时切换托盘模式（API 运行期间关闭窗口只隐藏）。
        self._state_listener: Callable[[bool], None] | None = None
        self._ensure_config()

    def set_state_listener(self, listener: Callable[[bool], None] | None) -> None:
        """注册服务运行状态回调；回调在启停线程中执行，必须是非阻塞的。"""
        self._state_listener = listener

    def _emit_state(self, running: bool | None = None) -> None:
        listener = self._state_listener
        if listener is None:
            return
        try:
            listener(self._is_running() if running is None else running)
        except Exception:  # noqa: BLE001 - 状态通知失败不应影响服务本身
            pass

    @staticmethod
    def _normalize_domain(value: Any) -> str:
        domain = str(value or "").strip().lower()
        domain = re.sub(r"^https?://", "", domain)
        domain = domain.split("/", 1)[0].strip().rstrip(".")
        return domain

    @classmethod
    def _valid_domain(cls, value: Any) -> str | None:
        domain = cls._normalize_domain(value)
        if not domain:
            return ""
        if len(domain) > 253 or any(
            not label or len(label) > 63 or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
            for label in domain.split(".")
        ):
            return None
        return domain

    @staticmethod
    def _new_api_key() -> str:
        return f"{API_KEY_PREFIX}{secrets.token_urlsafe(32)}"

    @staticmethod
    def _new_key_id() -> str:
        return f"key_{uuid.uuid4().hex[:12]}"

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

    @classmethod
    def _normalize_expiry(cls, value: Any) -> str | None:
        if value in (None, ""):
            return None
        raw = str(value).strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError as exc:
            raise ValueError("Invalid expiry datetime") from exc
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

    @classmethod
    def _normalize_key_record(cls, value: Any, index: int = 0) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            return None
        secret = str(value.get("secret") or value.get("api_key") or "").strip()
        if len(secret) < 16:
            return None
        try:
            expires_at = cls._normalize_expiry(value.get("expires_at"))
        except ValueError:
            expires_at = None
        return {
            "id": str(value.get("id") or cls._new_key_id()),
            "name": str(value.get("name") or f"API Key {index + 1}").strip() or f"API Key {index + 1}",
            "secret": secret,
            "enabled": bool(value.get("enabled", True)),
            "expires_at": expires_at,
            "created_at": str(value.get("created_at") or cls._now_iso()),
        }

    @staticmethod
    def _public_key(record: dict[str, Any]) -> dict[str, Any]:
        return {**record, "expired": _is_key_expired(record)}

    def _ensure_config(self) -> dict[str, Any]:
        current = self._settings.get(self.SETTINGS_KEY, {}) or {}
        scope = current.get("scope") if current.get("scope") in ("local", "lan") else "local"
        try:
            port = int(current.get("port", DEFAULT_HTTP_PORT))
        except (TypeError, ValueError):
            port = DEFAULT_HTTP_PORT
        if not 1024 <= port <= 65535:
            port = DEFAULT_HTTP_PORT
        domain = self._valid_domain(current.get("domain")) or ""
        if scope == "local":
            domain = ""

        raw_records = current.get("api_keys")
        records: list[dict[str, Any]] = []
        if isinstance(raw_records, list):
            records = [
                normalized
                for index, item in enumerate(raw_records)
                if (normalized := self._normalize_key_record(item, index)) is not None
            ]
        legacy_key = str(current.get("api_key") or "").strip()
        if not records and len(legacy_key) >= 16:
            records = [{
                "id": self._new_key_id(),
                "name": "Default API Key",
                "secret": legacy_key,
                "enabled": True,
                "expires_at": None,
                "created_at": self._now_iso(),
            }]
        if not records:
            records = [{
                "id": self._new_key_id(),
                "name": "Default API Key",
                "secret": self._new_api_key(),
                "enabled": True,
                "expires_at": None,
                "created_at": self._now_iso(),
            }]
        primary = next((item for item in records if item["enabled"] and not _is_key_expired(item)), records[0])
        normalized = {
            "scope": scope,
            "port": port,
            "domain": domain,
            "api_key": primary["secret"],
            "api_keys": records,
        }
        if normalized != current:
            self._settings.set(self.SETTINGS_KEY, normalized)
        return normalized

    def configure(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            if self._is_running():
                return {**self.status(), "ok": False, "error": "请先停止 API 服务再修改配置"}
            payload = payload or {}
            current = self._ensure_config()
            scope = str(payload.get("scope", current["scope"]))
            if scope not in ("local", "lan"):
                return {**self.status(), "ok": False, "error": "监听范围只能是 local 或 lan"}
            try:
                port = int(payload.get("port", current["port"]))
            except (TypeError, ValueError):
                port = 0
            if not 1024 <= port <= 65535:
                return {**self.status(), "ok": False, "error": "端口必须在 1024 到 65535 之间"}
            if scope == "local":
                domain = ""
            else:
                raw_domain = payload.get("domain", current["domain"])
                domain = self._valid_domain(raw_domain)
                if domain is None:
                    return {**self.status(), "ok": False, "error": "???????????? test.juzidc.cn ????"}
            updated = {**current, "scope": scope, "port": port, "domain": domain}
            self._settings.set(self.SETTINGS_KEY, updated)
            return {**self.status(), "ok": True}

    def _mutation_blocked(self) -> str | None:
        return "Stop the API service before editing keys" if self._is_running() else None

    def list_keys(self) -> dict[str, Any]:
        with self._lock:
            current = self._ensure_config()
            return {"ok": True, "items": [self._public_key(item) for item in current["api_keys"]]}

    def create_key(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            if (error := self._mutation_blocked()):
                return {"ok": False, "error": error}
            current = self._ensure_config()
            payload = payload or {}
            try:
                expires_at = self._normalize_expiry(payload.get("expires_at"))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            record = {
                "id": self._new_key_id(),
                "name": str(payload.get("name") or f"API Key {len(current['api_keys']) + 1}").strip(),
                "secret": self._new_api_key(),
                "enabled": bool(payload.get("enabled", True)),
                "expires_at": expires_at,
                "created_at": self._now_iso(),
            }
            record["name"] = record["name"] or f"API Key {len(current['api_keys']) + 1}"
            current["api_keys"].append(record)
            self._settings.set(self.SETTINGS_KEY, current)
            return {"ok": True, "key": self._public_key(record), "items": [self._public_key(item) for item in current["api_keys"]]}

    def update_key(self, key_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            if (error := self._mutation_blocked()):
                return {"ok": False, "error": error}
            current = self._ensure_config()
            record = next((item for item in current["api_keys"] if item["id"] == key_id), None)
            if record is None:
                return {"ok": False, "error": "API Key not found"}
            payload = payload or {}
            try:
                if "expires_at" in payload:
                    record["expires_at"] = self._normalize_expiry(payload.get("expires_at"))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            if "name" in payload:
                record["name"] = str(payload.get("name") or "").strip() or record["name"]
            if "enabled" in payload:
                record["enabled"] = bool(payload["enabled"])
            self._settings.set(self.SETTINGS_KEY, current)
            return {"ok": True, "key": self._public_key(record), "items": [self._public_key(item) for item in current["api_keys"]]}

    def delete_key(self, key_id: str) -> dict[str, Any]:
        with self._lock:
            if (error := self._mutation_blocked()):
                return {"ok": False, "error": error}
            current = self._ensure_config()
            if len(current["api_keys"]) <= 1:
                return {"ok": False, "error": "At least one API Key must remain"}
            remaining = [item for item in current["api_keys"] if item["id"] != key_id]
            if len(remaining) == len(current["api_keys"]):
                return {"ok": False, "error": "API Key not found"}
            current["api_keys"] = remaining
            current["api_key"] = remaining[0]["secret"]
            self._settings.set(self.SETTINGS_KEY, current)
            return {"ok": True, "items": [self._public_key(item) for item in remaining]}

    def regenerate_key(self) -> dict[str, Any]:
        with self._lock:
            if (error := self._mutation_blocked()):
                return {**self.status(), "ok": False, "error": error}
            current = self._ensure_config()
            current["api_keys"][0]["secret"] = self._new_api_key()
            current["api_key"] = current["api_keys"][0]["secret"]
            self._settings.set(self.SETTINGS_KEY, current)
            return {**self.status(), "ok": True}

    def start(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            if self._is_running():
                self._emit_state(True)
                return {**self.status(), "ok": True, "message": "API 服务已在运行"}
            if payload:
                configured = self.configure(payload)
                if not configured.get("ok"):
                    return configured
            current = self._ensure_config()
            host = "0.0.0.0" if current["scope"] == "lan" else "127.0.0.1"
            port = int(current["port"])
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                    probe.bind((host, port))
            except OSError as exc:
                self._last_error = f"端口 {port} 无法使用：{exc}"
                return {**self.status(), "ok": False, "error": self._last_error}

            app = create_http_app(self._facade, current["api_keys"])
            uvicorn_config = uvicorn.Config(
                app,
                host=host,
                port=port,
                log_level="warning",
                access_log=False,
                log_config=None,
                lifespan="on",
            )
            self._server = uvicorn.Server(uvicorn_config)
            self._last_error = ""
            self._thread = threading.Thread(
                target=self._run,
                name="xb-fastapi",
                daemon=True,
            )
            self._thread.start()

        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            with self._lock:
                if self._server and self._server.started:
                    self._emit_state()
                    return {**self.status(), "ok": True, "message": "API 服务已启动"}
                if not self._thread or not self._thread.is_alive():
                    break
            time.sleep(0.05)
        with self._lock:
            if not self._last_error:
                self._last_error = "API 服务启动超时"
            self._request_stop()
        self._emit_state(False)
        with self._lock:
            return {**self.status(), "ok": False, "error": self._last_error}

    def _run(self) -> None:
        server = self._server
        if not server:
            return
        try:
            server.run()
        except Exception as exc:  # noqa: BLE001 - 转为可在桌面页显示的启动错误
            with self._lock:
                self._last_error = f"API 服务异常退出：{exc}"
            self._emit_state(False)

    def stop(self) -> dict[str, Any]:
        with self._lock:
            thread = self._thread
            thread_alive = bool(thread and thread.is_alive())
            if not self._is_running() and not thread_alive:
                self._server = None
                self._thread = None
                result = {**self.status(), "ok": True, "message": "API 服务已停止"}
                self._emit_state(False)
                return result
            self._request_stop()
        if thread and thread is not threading.current_thread():
            thread.join(timeout=5.0)
        with self._lock:
            if thread and thread.is_alive() and self._server:
                self._server.force_exit = True
                thread.join(timeout=1.0)
            stopped = not thread or not thread.is_alive()
            if stopped:
                self._server = None
                self._thread = None
            result = {
                **self.status(),
                "ok": stopped,
                "message": "API 服务已停止" if stopped else "API 服务停止超时",
                **({} if stopped else {"error": "API 服务停止超时"}),
            }
        self._emit_state(False)
        return result

    def _request_stop(self) -> None:
        if self._server:
            self._server.should_exit = True

    def test(self) -> dict[str, Any]:
        status = self.status()
        if not status["running"]:
            return {"ok": False, "error": "请先启动 API 服务"}
        started = time.perf_counter()
        try:
            response = httpx.get(
                f"http://127.0.0.1:{status['port']}/api/v1/models",
                headers={"X-API-Key": status["api_key"]},
                timeout=5.0,
                trust_env=False,
            )
            response.raise_for_status()
            data = response.json()
        except Exception as exc:  # noqa: BLE001 - 返回给前端显示诊断信息
            return {"ok": False, "error": f"连通性测试失败：{exc}"}
        return {
            "ok": True,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "model_count": int(data.get("total", 0)),
            "message": "API 鉴权与模型接口调用正常",
        }

    def open_docs(self, kind: str = "docs") -> bool:
        path = "redoc" if kind == "redoc" else "docs"
        status = self.status()
        if not status["running"]:
            return False
        base_url = status["domain_url"] or f"http://127.0.0.1:{status['port']}"
        return bool(webbrowser.open(f"{base_url}/{path}"))

    def status(self) -> dict[str, Any]:
        with self._lock:
            current = self._ensure_config()
            running = self._is_running()
            port = int(current["port"])
            local_url = f"http://127.0.0.1:{port}"
            domain_url = f"http://{current['domain']}:{port}" if current["domain"] else ""
            urls = [local_url]
            if current["scope"] == "lan":
                for address in self._lan_addresses():
                    url = f"http://{address}:{port}"
                    if url not in urls:
                        urls.append(url)
                if domain_url and domain_url not in urls:
                    urls.append(domain_url)
            docs_base = domain_url or local_url
            return {
                "running": running,
                "scope": current["scope"],
                "host": "0.0.0.0" if current["scope"] == "lan" else "127.0.0.1",
                "port": port,
                "domain": current["domain"],
                "domain_url": domain_url,
                "api_key": next(
                    (item["secret"] for item in current["api_keys"] if item["enabled"] and not _is_key_expired(item)),
                    current["api_keys"][0]["secret"],
                ),
                "api_keys": [self._public_key(item) for item in current["api_keys"]],
                "base_urls": urls,
                "docs_url": f"{docs_base}/docs",
                "redoc_url": f"{docs_base}/redoc",
                "last_error": self._last_error,
            }

    def shutdown(self) -> None:
        self.stop()

    def _is_running(self) -> bool:
        return bool(
            self._server
            and self._server.started
            and self._thread
            and self._thread.is_alive()
        )

    @staticmethod
    def _lan_addresses() -> list[str]:
        addresses: set[str] = set()
        try:
            for row in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                address = str(row[4][0])
                if not address.startswith("127.") and address != "0.0.0.0":
                    addresses.add(address)
        except OSError:
            pass
        return sorted(addresses)
