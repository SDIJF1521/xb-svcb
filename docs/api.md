[简体中文](api.md) | [English](en/api.md) | [日本語](ja/api.md)

# XB-SVCB FastAPI 接入文档

适用版本：XB-SVCB 0.1.2

## 启动与安全

FastAPI 服务默认关闭，不会随 XB-SVCB 自动启动。打开软件的“资料库 -> API 接入”，配置监听范围和端口，然后手动点击“启动服务”。API 服务运行期间软件处于托盘模式：关闭主窗口只会隐藏到系统托盘，服务继续运行，需从托盘菜单选择“退出 XB-SVCB”才会真正结束软件；点击“停止服务”同样会释放监听端口。

- 仅本机：监听 `127.0.0.1`，适合同一台电脑上的自动化程序。
- 局域网：监听 `0.0.0.0`，同一网络的设备可通过软件页面显示的局域网地址调用；此模式可填写已经解析到本机的绑定域名。切回本机模式会清空域名。
- 默认端口：`8760`，可改为 `1024` 到 `65535` 之间的空闲端口。
- 鉴权：除 `GET /health`、`/docs`、`/redoc` 和 `/openapi.json` 外，请求必须携带 `X-API-Key`。
- API Key：在“API 接入”页管理多条密钥，可命名、设置有效期和启停。仅启用且未过期的 Key 可用于鉴权；至少保留一条。修改、删除或切换状态前需先停止服务。旧版单 Key 配置会在读取时迁移。

局域网模式只应在可信网络使用。域名绑定仅改变访问地址，不会自动配置 DNS、HTTPS 或公网安全策略。Windows 防火墙首次拦截时，需要允许 XB-SVCB 在专用网络通信；不要把端口直接映射到公网。

## 在线接口文档

服务启动后可访问：

- Swagger UI：`http://127.0.0.1:8760/docs`
- ReDoc：`http://127.0.0.1:8760/redoc`
- OpenAPI JSON：`http://127.0.0.1:8760/openapi.json`

端口修改后请同步替换上述地址；局域网绑定域名时也可使用状态页显示的域名 URL。软件内“连通性测试”会使用当前有效 API Key 实际请求模型接口，并返回延迟与模型数量。

## 标准调用流程

1. 调用 `POST /api/v1/uploads` 上传源音频，取得 `upload_id`。
2. 调用 `GET /api/v1/models` 读取模型及 `default_id`。
3. 调用 `POST /api/v1/jobs` 创建单模型或多模型任务，HTTP 状态码为 `202`；批量任务可使用 `POST /api/v1/jobs/batch`。
4. 轮询 `GET /api/v1/jobs/{job_id}`，直到 `status` 为 `done` 或 `failed`。
5. 成功后请求返回的 `result_url` 下载成品。

任务进入 XB-SVCB 的同一条串行推理队列。软件界面和外部 API 创建的任务会相互可见，并使用当前安装包提供的 CUDA、ROCm 10、DirectML 或 CPU 推理环境。

## 模型管理

模型显示名称可通过 API 修改，不会改变模型 ID、权重文件、配置文件或来源记录：

```http
PATCH /api/v1/models/{model_id}
Content-Type: application/json

{"name": "新的模型显示名称"}
```

## 已下载素材与时间轴歌词

移动端创建多模型翻唱时，可以直接选用电脑端「资源获取」里已下载的歌曲，并通过
曲库接口获取时间轴歌词来初始化分段：

```http
GET /api/v1/music/downloaded
POST /api/v1/music/downloads
Content-Type: application/json

{"query": "起风了 周深", "n": 1, "source": "wy"}

POST /api/v1/music/downloaded/use
Content-Type: application/json

{"name": "起风了 - 周深.mp3"}

GET /api/v1/music/downloaded/起风了 - 周深.mp3/audio
DELETE /api/v1/music/downloaded/起风了 - 周深.mp3

GET /api/v1/music/sources
GET /api/v1/music/search?query=起风了 周深&source=wy&limit=15
GET /api/v1/music/lyrics?query=起风了 周深&n=1&source=wy
GET /api/v1/uploads/{upload_id}/duration
```

`music/downloaded` 只返回文件名、显示名与大小，不暴露电脑端绝对路径；
`music/downloads` 按搜索结果把新素材下载到电脑端资源库；`music/downloaded/use`
会把选中的素材复制到 API 上传目录并返回 `upload_id`，之后按普通上传件创建任务；
`music/downloaded/{name}/audio` 以音频文件返回素材，供手机保存；`DELETE` 会删除电脑端
原文件。`uploads/{upload_id}/duration` 返回探测到的秒数，用于多模型分段与歌词时间轴
对齐；无法探测时返回 `0`。

## 模型站声音模型

模型站接口用于搜索、下载并自动导入由本软件上传到 ModelScope 的声音模型，
供移动端和外部程序管理本地模型库：

```http
GET /api/v1/hub/models?query=&page=1&page_size=12&framework=rvc
POST /api/v1/hub/downloads
Content-Type: application/json

{"repo_id": "用户名/模型名"}

GET /api/v1/hub/downloads
GET /api/v1/hub/downloads/dl:用户名/模型名
```

搜索结果是分页对象，包含 `repo_id`、名称、框架、作者、采样率、标签与
`update.installed` 安装状态。下载接口会立即返回 `{ok, key}`，模型进入电脑端
后台传输中心；轮询任务列表可读取 `status`、`pct` 与 `msg`，完成后模型自动
出现在 `GET /api/v1/models` 中。下载失败时返回 `failed` 与 `error`，可重新提交
同一 `repo_id` 继续下载。

## PyMSS 音源分离与人声处理
模型站可列出 PyMSS catalog 中的全部受支持模型，并返回一级、二级分类和中文分类名。
`purpose` 仍用于筛选翻唱前处理兼容的 `vocal_separation`（人声分离）与
`dereverb`（去混响/人声净化）模型：

```http
GET /api/v1/preprocess/pymss/models?purpose=vocal_separation
GET /api/v1/preprocess/pymss/models?all_models=true
POST /api/v1/preprocess/pymss/models/UVR-DeEcho-DeReverb.pth/download
DELETE /api/v1/preprocess/pymss/models/UVR-DeEcho-DeReverb.pth
GET /api/v1/preprocess/pymss/downloads
```

创建翻唱任务时，把前期处理写入 `preprocess`。去混响净化会在人声分离完成后执行，降低房间反射与残响，输出更干净的干声。为兼容旧项目，字段名 `harmony_removal_enabled` / `harmony_model` 仍可继续使用：

```json
{
  "preprocess": {
    "enabled": true,
    "engine": "pymss",
    "pymss_model": "bs_roformer_voc_hyperacev2",
    "harmony_removal_enabled": true,
    "harmony_model": "UVR-DeEcho-DeReverb.pth"
  }
}
```

`harmony_removal_enabled` 默认为 `false`。模型下载会立即进入统一传输任务中心，可通过 `GET /api/v1/preprocess/pymss/downloads` 查询进度。模型未下载或 PyMSS 环境不可用时，任务会明确失败并提示先到模型站处理。

编辑器选中片段后也可调用同一套前处理能力：

```json
{
  "engine": "pymss",
  "pymss_model": "bs_roformer_voc_hyperacev2.ckpt",
  "harmony_removal_enabled": true,
  "harmony_model": "UVR-DeEcho-DeReverb.pth",
  "mute_source": true,
  "device": "auto"
}
```

编辑器使用其它分类或多音轨模型时设置 `pymss_purpose` 为 `generic`。模型生成的每个
stem 都会作为独立音轨加入时间线：

```json
{
  "engine": "pymss",
  "pymss_model": "HTDemucs4_6stems.th",
  "pymss_purpose": "generic",
  "mute_source": true,
  "device": "auto"
}
```

请求地址为 `/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/separate`。
编辑器从翻唱作品创建工程时会保留原任务的 `preprocess` 配置，后续局部分离可继续选择相同引擎和模型。

## Python 示例

需要安装 `requests`：

```bash
pip install requests
```

```python
import time
from pathlib import Path

import requests

BASE_URL = "http://127.0.0.1:8760"
HEADERS = {"X-API-Key": "替换为软件中显示的 API Key"}

with open("song.wav", "rb") as audio:
    response = requests.post(
        f"{BASE_URL}/api/v1/uploads",
        headers=HEADERS,
        files={"file": ("song.wav", audio, "audio/wav")},
        timeout=None,
    )
    response.raise_for_status()
    upload = response.json()

models = requests.get(f"{BASE_URL}/api/v1/models", headers=HEADERS, timeout=30)
models.raise_for_status()
model_data = models.json()
model_id = model_data["default_id"] or model_data["items"][0]["id"]

response = requests.post(
    f"{BASE_URL}/api/v1/jobs",
    headers=HEADERS,
    json={
        "source_upload_id": upload["upload_id"],
        "model_id": model_id,
        "params": {"pitch": 0, "f0_method": "rmvpe", "device": "auto"},
    },
    timeout=30,
)
response.raise_for_status()
job = response.json()

while True:
    response = requests.get(
        f"{BASE_URL}/api/v1/jobs/{job['id']}", headers=HEADERS, timeout=30
    )
    response.raise_for_status()
    current = response.json()
    if current["status"] in {"done", "failed"}:
        break
    time.sleep(2)

if current["status"] != "done":
    raise RuntimeError(current.get("error") or "任务失败")

response = requests.get(f"{BASE_URL}{current['result_url']}", headers=HEADERS, timeout=None)
response.raise_for_status()
Path("cover.wav").write_bytes(response.content)
```

## SeedVC 任务

SeedVC 需要额外的目标音色参考音频。先通过上传接口分别上传源音频和参考音频，再把参考音频 ID 放入 `reference_upload_id`：

```json
{
  "source_upload_id": "源音频 upload_id",
  "reference_upload_id": "参考音频 upload_id",
  "model_id": "SeedVC 模型 ID",
  "params": {
    "pitch": 0,
    "device": "auto"
  }
}
```

## 多模型混唱

`mode` 设为 `multi` 后，在 `models` 中为每个模型设置独立参数，再用 `segments` 分配演唱区间。同一段的 `model_ids` 包含多个模型时会生成人声合唱：

```json
{
  "source_upload_id": "源音频 upload_id",
  "mode": "multi",
  "workflow": "auto_vocal_merge",
  "models": [
    {"model_id": "model_svc", "params": {"pitch": 0, "device": "auto"}},
    {
      "model_id": "model_seedvc",
      "reference_upload_id": "SeedVC 参考音频 upload_id",
      "params": {"pitch": 0, "device": "auto"}
    }
  ],
  "segments": [
    {"start": 0, "end": 12.5, "model_ids": ["model_svc"]},
    {"start": 12.5, "end": 24, "model_ids": ["model_svc", "model_seedvc"]}
  ]
}
```

多模型工作流可使用 `auto_mix`、`auto_vocal_merge`、`manual_vocal_merge`、`auto_then_editor` 和 `full_manual_editor`。`auto_vocal_merge`、`manual_vocal_merge` 不适用于单模型模式。

`models[].params.auto_high_pitch_guard` 控制该模型的高音保护，默认开启。检测到超过可靠音域的高音时，服务会只对对应高音区域先降调推理，完成后恢复原调；因此合唱片段中的每个模型都可以独立设置保护开关。旧请求也可以在顶层 `params.auto_high_pitch_guard` 提供回退值。恢复原调后，服务还会在上述已确认的高音区用 Snake-HiFiGAN（缺失权重时退回随包 NSF-HiFiGAN）声码器重建交叉频点以上的频带，只采纳通过电平、气声与窄带峰验收的区段，因此不需要额外参数。

### 完整 Python 示例

下面的示例使用两个非 SeedVC 模型完成一首多模型翻唱：前 `20` 秒由模型 A 演唱，`20-40` 秒由模型 B 演唱，`40-60` 秒由两个模型合唱。运行前请在 `GET /api/v1/models` 的响应或软件模型页中找到模型 ID，并修改歌曲路径、API Key、模型 ID 和时间段。

```python
import time
from pathlib import Path

import requests

BASE_URL = "http://127.0.0.1:8760"
API_KEY = "替换为软件中显示的 API Key"
SOURCE_AUDIO = Path("song.wav")
OUTPUT_AUDIO = Path("multi_model_cover.wav")

# 从 GET /api/v1/models 返回的 items[].id 中选择两个模型。
MODEL_A_ID = "替换为模型 A 的 ID"
MODEL_B_ID = "替换为模型 B 的 ID"

session = requests.Session()
session.headers.update({"X-API-Key": API_KEY})

# 1. 检查所选模型。这个示例不使用 SeedVC，因而不需要参考音频。
response = session.get(f"{BASE_URL}/api/v1/models", timeout=30)
response.raise_for_status()
available_models = {item["id"]: item for item in response.json()["items"]}

for model_id in (MODEL_A_ID, MODEL_B_ID):
    if model_id not in available_models:
        choices = ", ".join(
            f"{item['name']}={item['id']}" for item in available_models.values()
        )
        raise RuntimeError(f"模型 ID 不存在：{model_id}\n可用模型：{choices}")
    if available_models[model_id].get("framework") == "seed-vc":
        raise RuntimeError("此示例请选择非 SeedVC 模型；SeedVC 还需要上传参考音频")

print("模型 A：", available_models[MODEL_A_ID]["name"])
print("模型 B：", available_models[MODEL_B_ID]["name"])

# 2. 上传源歌曲。
with SOURCE_AUDIO.open("rb") as audio:
    response = session.post(
        f"{BASE_URL}/api/v1/uploads",
        files={"file": (SOURCE_AUDIO.name, audio, "application/octet-stream")},
        timeout=None,
    )
response.raise_for_status()
source_upload_id = response.json()["upload_id"]

# 3. 创建多模型任务。model_ids 中有多个 ID 的片段会生成合唱。
response = session.post(
    f"{BASE_URL}/api/v1/jobs",
    json={
        "source_upload_id": source_upload_id,
        "title": "多模型翻唱示例",
        "mode": "multi",
        "workflow": "auto_mix",
        "models": [
            {
                "model_id": MODEL_A_ID,
                "params": {"pitch": 0, "f0_method": "rmvpe", "device": "auto"},
            },
            {
                "model_id": MODEL_B_ID,
                "params": {"pitch": 0, "f0_method": "rmvpe", "device": "auto"},
            },
        ],
        "segments": [
            {"start": 0.0, "end": 20.0, "model_ids": [MODEL_A_ID]},
            {"start": 20.0, "end": 40.0, "model_ids": [MODEL_B_ID]},
            {
                "start": 40.0,
                "end": 60.0,
                "model_ids": [MODEL_A_ID, MODEL_B_ID],
            },
        ],
    },
    timeout=30,
)
response.raise_for_status()
job = response.json()
print("任务已创建：", job["id"])

# 4. 等待串行推理完成。
while True:
    response = session.get(f"{BASE_URL}/api/v1/jobs/{job['id']}", timeout=30)
    response.raise_for_status()
    current = response.json()
    print(f"状态：{current['status']}，进度：{current.get('progress', 0)}%")
    if current["status"] in {"done", "failed"}:
        break
    time.sleep(2)

if current["status"] != "done":
    raise RuntimeError(current.get("error") or "多模型翻唱失败")

# 5. 流式下载最终混音成品。
with session.get(
    f"{BASE_URL}{current['result_url']}", stream=True, timeout=None
) as response:
    response.raise_for_status()
    with OUTPUT_AUDIO.open("wb") as output:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            if chunk:
                output.write(chunk)

# 任务结束后再清理源文件；任务和成品仍保留在“我的作品”中。
response = session.delete(
    f"{BASE_URL}/api/v1/uploads/{source_upload_id}", timeout=30
)
response.raise_for_status()
print("成品已保存：", OUTPUT_AUDIO.resolve())
```

`segments` 的时间单位为秒，应按歌曲实际时长覆盖需要演唱的区间；每个 `model_ids` 必须来自同一请求的 `models`。要使用 SeedVC，请先上传参考音频，并在对应的 `models` 项中增加 `reference_upload_id`。

## 音频编辑器调用流程

1. 上传本地音频后调用 `POST /api/v1/editor/projects`，或直接通过 `work_id` 从翻唱作品创建工程。
2. 调用 `GET /api/v1/editor/projects/{project_id}` 读取时间轴。片段不返回本机 `file` 路径，而是提供 `audio_url` 和 `waveform_url`。
3. 可直接修改音量、淡化、声道、包络、角色和效果链，再通过 `PUT /api/v1/editor/projects/{project_id}` 保存；新素材必须先调用片段导入、切分、人声分离或局部重推理接口创建。
4. 调用工程、音轨或片段的 `/audio` 接口渲染下载 WAV、MP3 或 FLAC。

客户端可以把读取到的工程原样修改后提交。`audio_url`、`waveform_url` 和 `render_url` 会在保存时自动丢弃，片段真实文件引用由服务端恢复，外部请求不能覆盖为任意本机路径。

片段的 `time_stretch` 为 `0.25 - 4.0` 的时间拉伸倍率，缺省为 `1.0`；编辑器会据此同步调整片段时长，并让波形区间、试听、插件监听和工程渲染保持一致。局部重推理请求可以传 `auto_high_pitch_guard: true`（默认开启），检测到高音时会选择性降调推理并恢复原调；若同时传入 AI 美声配置，服务端会自动降低高频染色强度。

### MIDI 子编辑器

编辑器内置 MIDI 子编辑器（钢琴卷帘），对音频做**音符级音高编辑**，播放始终使用片段音频本身，不会用 MIDI 音源直接出声。它有两种范围：

| 范围 | 入口 | 时间轴 | 应用目标 |
| --- | --- | --- | --- |
| 片段 | 片段右键「MIDI 音高编辑（片段）」或片段工具栏 | 片段内 0 起 | 该片段音频 |
| 轨道 | 音轨右键「MIDI 音高编辑（整轨）」；空白轨道也可直接编排 | 工程绝对时间 | 按片段切分后逐个重绘 |

1. `GET /api/v1/editor/projects/{project_id}/clips/{clip_id}/midi` 或 `GET .../tracks/{track_id}/midi` 分析并返回可编辑音符：`start`/`end` 为时间（片段范围是片段内秒数，轨道范围是绝对秒数），`pitch` 为 MIDI 编号，`detune` 为原始音准（音分）。加 `?refresh=1` 强制重新分析；轨道接口额外返回 `clip_spans` 用于显示片段分段。
2. `PUT` 同一路径保存音符（只改音符数据）。空白轨道的音符会作为草稿保存。
3. `POST .../midi/apply` 把音符落到音频：逐音符保共振峰 PSOLA 移调，只改写被编辑过的音符区间，生成新片段音频并推入撤销历史；轨道范围会按片段切分后逐个应用，只替换真正有改动的片段。`notes` 省略时使用已保存的音符；显式传空数组（`[]`）表示把已提取的整段演唱静音。没有音符需要修改或空白轨道没有片段时返回 409 与原因。

「试听」按当前音符重绘：片段范围播放该片段的编辑结果；整轨范围会按片段逐个重绘后渲染成一条整轨预览，播放头与钢琴卷帘的整轨时间轴对齐，删除的音符在试听里同样静音。

未编辑的音符保留 `detune`，应用时偏移为 0，因此“提取 → 应用”不会把歌手的自然音准洗成电音；只有被拖动/改动的音符才会压到目标音高。**删除音符不是空操作**：被删掉的音符对应的演唱区间会在试听和应用后静音——编辑器会把提取时的音符跨度记成“参考演唱区间”（sidecar 里的 `voice_spans`），当前音符没有覆盖到的部分就是要静音的区间。整段音符删光后应用，会把这段人声静音（换气、辅音等非浊音部分保留）。编辑器支持多选（框选 / Shift 点选）、量化、半音移调、复制粘贴，以及 Ctrl+Z / Ctrl+Shift+Z / Ctrl+A / Ctrl+C / Ctrl+V / Ctrl+Q / Delete / 方向键等快捷键。

音高曲线（滑音 / 颤音）按“笔”分段保存：同一笔内连续，笔与笔之间默认**不插值**，没有画过的区间回落到原唱 F0 —— 因此可以只修改一小段，不会把两笔之间没画过的地方强行连成一条直线。打开工具栏的「续画」后，新一笔靠近已有曲线的端点（约 14px，按缩放换算成时间）时会接上去并保持连续；两端都靠近时同时接上，正好用来补画中间断开的部分。擦除同样只把段切开、不会跨过空洞插值，撤销 / 重做按段快照恢复。

## 接口清单

| 方法               | 路径                                                                                     | 说明                                                 |
| ------------------ | ---------------------------------------------------------------------------------------- | ---------------------------------------------------- |
| `GET`            | `/health`                                                                              | 健康检查，无需 API Key                               |
| `GET`            | `/api/v1/system`                                                                       | 查看集成工具与 GPU 推理环境                          |
| `GET`            | `/api/v1/models`                                                                       | 模型列表和默认模型                                   |
| `POST`           | `/api/v1/models/default`                                                               | 设置默认模型                                         |
| `GET`            | `/api/v1/models/{model_id}`                                                            | 单个模型信息                                         |
| `PATCH`          | `/api/v1/models/{model_id}`                                                            | 重命名模型显示名称                                   |
| `POST`           | `/api/v1/models/{model_id}/favorite`                                                   | 切换收藏状态                                         |
| `POST`           | `/api/v1/models/{model_id}/inspect`                                                    | 检查模型，可选自动修复                               |
| `DELETE`         | `/api/v1/models/{model_id}`                                                            | 删除模型及托管文件                                   |
| `GET`            | `/api/v1/hub/models`                                                                   | 搜索模型站声音模型                                   |
| `POST`           | `/api/v1/hub/downloads`                                                                | 下载并导入模型站模型                                 |
| `GET`            | `/api/v1/hub/downloads`                                                                | 列出模型站下载任务                                   |
| `GET`            | `/api/v1/hub/downloads/{key}`                                                          | 查询模型站下载进度                                   |
| `POST`           | `/api/v1/uploads`                                                                      | 流式上传源音频或参考音频，不限制文件大小             |
| `DELETE`         | `/api/v1/uploads/{upload_id}`                                                          | 删除不再使用的上传文件                               |
| `GET`            | `/api/v1/uploads/{upload_id}/duration`                                                 | 探测上传音频时长（秒）                               |
| `GET`            | `/api/v1/music/downloaded`                                                             | 列出已下载歌曲素材                                   |
| `POST`           | `/api/v1/music/downloads`                                                              | 在线搜索后下载新素材到电脑端                         |
| `POST`           | `/api/v1/music/downloaded/use`                                                         | 把已下载素材复制为任务上传                           |
| `GET`            | `/api/v1/music/downloaded/{name}/audio`                                                | 下载已下载素材音频                                   |
| `DELETE`         | `/api/v1/music/downloaded/{name}`                                                      | 删除电脑端已下载素材                                 |
| `GET`            | `/api/v1/music/sources`                                                                | 列出歌词曲库                                         |
| `GET`            | `/api/v1/music/search`                                                                 | 搜索歌词候选歌曲                                     |
| `GET`            | `/api/v1/music/lyrics`                                                                 | 获取时间轴歌词                                       |
| `GET`            | `/api/v1/jobs`                                                                         | 最近任务列表，`limit` 最大 200                     |
| `GET`            | `/api/v1/jobs/queue`                                                                   | 当前推理队列                                         |
| `GET`            | `/api/v1/jobs/history`                                                                 | 推理历史                                             |
| `GET/POST`       | `/api/v1/jobs/presets`                                                                 | 列出或保存推理参数预设                               |
| `DELETE`         | `/api/v1/jobs/presets/{preset_id}`                                                     | 删除参数预设                                         |
| `POST`           | `/api/v1/jobs`                                                                         | 创建单模型或多模型翻唱任务                           |
| `POST`           | `/api/v1/jobs/batch`                                                                   | 批量创建任务，最多 50 项                             |
| `GET`            | `/api/v1/jobs/{job_id}`                                                                | 查询任务状态和进度                                   |
| `PATCH`          | `/api/v1/jobs/{job_id}`                                                                | 重命名任务                                           |
| `DELETE`         | `/api/v1/jobs/{job_id}`                                                                | 删除任务及生成文件                                   |
| `POST`           | `/api/v1/jobs/{job_id}/retry`                                                          | 重试任务                                             |
| `GET`            | `/api/v1/jobs/{job_id}/audio`                                                          | 下载成品；`stem` 可选 output、instrumental、vocals |
| `GET/POST`       | `/api/v1/editor/projects`                                                              | 列出或创建编辑工程                                   |
| `GET/PUT/DELETE` | `/api/v1/editor/projects/{project_id}`                                                 | 读取、保存或删除工程                                 |
| `POST`           | `/api/v1/editor/projects/{project_id}/undo`                                            | 撤销                                                 |
| `POST`           | `/api/v1/editor/projects/{project_id}/redo`                                            | 重做                                                 |
| `POST`           | `/api/v1/editor/projects/{project_id}/tracks`                                          | 添加音轨                                             |
| `DELETE`         | `/api/v1/editor/projects/{project_id}/tracks/{track_id}`                               | 删除音轨                                             |
| `POST`           | `/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips`                         | 从 upload_id 导入片段                                |
| `GET`            | `/api/v1/editor/projects/{project_id}/audio`                                           | 渲染下载工程混音                                     |
| `GET`            | `/api/v1/editor/projects/{project_id}/tracks/{track_id}/audio`                         | 渲染下载音轨                                         |
| `GET`            | `/api/v1/editor/projects/{project_id}/clips/{clip_id}/audio`                           | 渲染下载片段                                         |
| `GET`            | `/api/v1/editor/projects/{project_id}/clips/{clip_id}/waveform`                        | 读取片段波形                                         |
| `POST`           | `/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/split/silence` | 静音检测切句                                         |
| `POST`           | `/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/split/lyrics`  | TXT/LRC 歌词切分                                     |
| `POST`           | `/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/separate`      | UVR / PyMSS 人声分离，可选去除和声                   |
| `POST`           | `/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/{clip_id}/rerun`         | 用声音模型局部重推理                                 |
| `POST`           | `/api/v1/editor/projects/{project_id}/tracks/{track_id}/clips/merge`                   | 渲染合并多个片段                                     |
| `GET`            | `/api/v1/editor/projects/{project_id}/clips/{clip_id}/midi`                            | 读取片段 MIDI 音符（可选 `refresh=1`）             |
| `PUT`            | `/api/v1/editor/projects/{project_id}/clips/{clip_id}/midi`                            | 保存片段 MIDI 音符                                   |
| `POST`           | `/api/v1/editor/projects/{project_id}/clips/{clip_id}/midi/apply`                      | 把 MIDI 音符应用到片段音频                           |
| `GET`            | `/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi`                          | 读取整轨 MIDI 音符（空白轨道返回空音符）           |
| `PUT`            | `/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi`                          | 保存整轨 MIDI 音符                                   |
| `POST`           | `/api/v1/editor/projects/{project_id}/tracks/{track_id}/midi/apply`                    | 按片段切分后应用 MIDI 到音频                         |

## 常见状态码

| 状态码  | 含义                                |
| ------- | ----------------------------------- |
| `200` | 请求成功                            |
| `201` | 音频上传成功                        |
| `202` | 任务已加入推理队列                  |
| `401` | API Key 缺失或错误                  |
| `404` | 模型、任务、文件或 upload_id 不存在 |
| `409` | 结果尚未生成，或当前状态不允许操作  |
| `415` | 文件格式不受支持                    |
| `422` | 请求字段或参数组合无效              |

## 文件与清理

API 不设置上传大小上限，接收内容时以固定小块流式写盘，不会把整份音频一次载入内存；实际容量只受数据目录所在磁盘的可用空间限制。上传文件保存在 XB-SVCB 当前数据目录的 `api/uploads` 下，并会随数据目录迁移。任务创建后请等推理结束再删除对应上传文件；不再使用时可调用删除接口清理。生成作品仍由 XB-SVCB 的“我的作品”统一管理。
