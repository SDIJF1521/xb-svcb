# AI 音频编辑助手

AI 音频编辑助手是 `Audio Editor Lite` 内置的智能编辑入口。它不生成或执行代码，而是通过工具调用使用编辑器已有的能力：读取工程、修改片段 / 音轨 / 角色、挂载 VST3、分析响度、切分、合并、分离人声、AI 增强与渲染。

入口在编辑器顶部工具栏的「AI 助手」按钮。点击后从右侧滑出抽屉面板，支持多厂商模型、用户自填 API Key、余额查询、对话式编辑和一键撤销；抽屉打开时仍可查看/操作左侧时间轴。

## 1. 设计原则

1. **工具调用，不写代码**
   模型只能调用固定的工具集。所有修改最终落到 `AudioEditorService` 与领域命令层，和用户在界面上的操作走同一套工程结构与校验。

2. **AI 能做的，用户都能继续调整**
   AI 只修改工程 JSON：片段参数、音轨参数、角色、效果链、VST3 参数。落地后用户可以继续拖动、改参数、打开插件 GUI，或直接撤销。

3. **VST3 是效果节点，不烘焙**
   AI 添加 VST3 时写入 `effects[]` 中的 `plugin` 节点与归一化参数，不渲染进音频文件。之后可以在「效果器」面板修改参数 JSON，或打开 JUCE Host 的原生插件窗口继续调。

4. **一轮 AI 编辑 = 一个撤销步骤（长任务除外）**
   同一轮里的多次工具调用先在工作副本上累积，结束时只保存一次，并把旧工程压入历史。前端在应用 AI 结果前也会 `pushHistory()`，所以本地撤销与后端撤销都能恢复。

5. **密钥不出本机**
   API Key 只保存在本机设置中；Windows 下用当前用户作用域的 DPAPI 加密。前端只看到 `has_key` 与掩码提示，AI 模型本身也看不到密钥。

6. **并发保护**
   一轮 AI 编辑开始时会记录工程指纹；如果在模型思考/工具调用期间用户手动改了同一个工程，保存前会检测到变化并放弃本轮写入，提示重新发送，避免覆盖用户的手动修改。

   更完整的人类/AI 同时编辑处理：

   - 发送前先刷新手动保存队列，AI 从用户当前看到的状态开始；
   - 后端保存时用 `updated_at` 基准做原子校验（检查版本和写入在同一把锁内），手动保存与 AI 提交不会交错覆盖；
   - 前端记录本地编辑序号。AI 返回时如果用户期间改过工程，不静默套用 AI 结果，而是弹出冲突选择：「应用 AI 结果」或「保留我的修改」；
   - 只选择片段、移动播放头、缩放时间轴不算编辑，不会误报冲突；
   - 冲突确认框打开期间如果又发生修改，会再检查一次，避免二次覆盖。

## 非破坏性边界

AI 的所有编辑只作用于**当前编辑工程**：

- 修改的是工程 JSON 里的片段、音轨、角色、效果链和参数；
- VST3 只作为效果节点保存，预览/渲染时才处理，不会覆盖原始音频；
- `process_audio` 的合并、分离、增强、重推理会生成工程内的派生文件或缓存，原始素材文件保持不变；
- 删除音轨/片段只删除工程中的引用，不删除磁盘上的原始音频；
- 只有用户显式导出/删除工程时，才涉及工程目录或导出文件。

面板底部会常驻提示「AI 只修改当前编辑工程，不改原始音频文件」。

## 任务流水与选择卡片
AI 面板参考 DSH 的交互，提供三类可见反馈：

- **任务消息**：任务卡片直接出现在会话流里，而不是独立浮层。每轮对话会显示「理解需求 → 规划编辑 → 思考 → 工具执行 → 保存修改 → 整理回复」等步骤；「思考」和失败步骤自动展开，思考/整理回复内容按 Markdown 渲染，工具步骤展开后显示调用参数与结果 JSON。执行中的步骤有状态点，失败会单独标记。后端把进度写入内存，前端在等待请求时轮询 `get_ai_chat_progress`，完成后把任务快照写进会话历史。
- **选择卡片**：模型需要用户在明确方案中做决定时调用 `ask_user` 工具，返回 2-4 个选项；本轮暂停并展示卡片，用户点击后直接把选项作为下一条消息继续。历史记录会保留问题和已选项。
- **逐字呈现**：回复返回后先清空再按块渲染（尊重 `prefers-reduced-motion`），配合任务流水形成持续反馈；当前不是厂商 token 级 SSE，而是任务轮询 + 前端逐字呈现。

## 音频参考与 F0

`analyze_audio` 除了 LUFS、真峰值和静音区间，还会分析人声 F0：

- 响度：LUFS、真峰值、LRA、RMS、峰值、波峰因数、DC 偏置、噪声底、是否削波；
- 音轨/片段：片段列表、角色、音量/静音/锁定、淡入淡出、现有效果链摘要；
- 人声 F0：最低、中位、P95、最高基频、音名、音域半音数、高频比例/频谱质心；
- 静音区间和总静音比例。

F0 与统计结果按「音频路径 + 修改时间」缓存，同一片段不会重复分析。AI 在参考音频、角色音高、变调、齿音/高频处理前应优先读取这组数据。F0 分析环境不可用时，响度和静音/统计仍然返回，只有 `pitch.ok=false`。

### 频谱

`analyze_spectrum` 与 `analyze_audio` 使用同一条「渲染当前效果链」的流程，但把音频压成紧凑的频谱摘要，供 AI 判断音色方向：

- 对数频段（默认 24 段，可调 8-48）的 dB 与相对 dB；
- 频谱重心、85% 滚降、平坦度、峰值频率、波峰因数；
- 低频（20-250 Hz）/ 中频（250-4 kHz）/ 高频（4-20 kHz）能量与占比；
- 最多 8 段的逐时相对频谱，用于定位只出现在某一段的齿音、低频或高频；
- 可指定 `start` / `end` 只分析某一段时间；静音返回 `silent=true`，不会把噪声底或补零当成真实能量。

分析最多读取 48 个 FFT 帧，耗时与音频总时长基本无关；结果按「渲染文件 + 参数」缓存。频段与时间片都是压缩后的数值，不向模型发送原始 FFT 数组，避免长音频撑爆模型上下文和前端工具日志。

### 整轨 / 角色音量与重推理

- 音轨音量（`update_track` / 编辑器滑杆）与角色音量（`update_role` / 角色管理滑杆，0~2）都参与最终渲染；角色音量先作用于角色总线，再叠加音轨音量。
- 重推理支持 `clip` / `track` / `role` 三种范围：整轨或角色会按片段逐个处理，片段在时间轴上的位置不变，**片段之间的空白不会被拼接成连续音频**。
- 空白处理分两层：筛选阶段跳过静音片段、已锁定片段和过短片段；每个片段再检测 -50 dBFS 以下的空白，首尾空白裁掉后再推理，并把结果按原时间位置补回静音，保持波形与对齐不变。全部片段都在空白时间段时不会生成新音频。
- 整批重推理只保存一次（一个撤销点），进度日志会列出成功 / 跳过 / 失败数量。

### VST3 参数与默认兜底

VST3 参数是 0~1 归一化值，不同插件的 display 映射并不一致。原生 Host 的 `inspect` 现在会为每个参数返回 9 个归一化采样点（0、1/8…1）及对应文本；AI 通过 `map_vst3_parameters` 把 `250 Hz`、`-1.5 dB`、`Q=1.0`、`Bell` 等显示值映射为 normalized，再写入 `add_effect` 的 `parameters`，不再手算映射：

- 支持常见枚举别名，例如 Pro-Q 的 High Pass 实际显示为 Low Cut；
- 能映射时使用映射结果调参；
- 映射失败或插件没有可读采样时，先用默认参数添加插件节点，用户再打开插件 GUI 细调；
- 如果 AI 检查过插件、但最终仍未添加 VST3，后端会把已检查的插件以默认参数挂到当前片段/音轨，保证效果器面板能看到插件节点；
- 插件加载失败时保留具体错误，不会静默替换成内置效果。

> 修改参数采样需要重建 `native/juce-vst3-host`，并让 `engines/juce-vst3-host/xb-juce-vst3-host.exe` 使用新构建。

## 推理等级

模型选择旁提供 `Auto / Low / High / Max` 推理等级，按连接保存在本机：

- **DeepSeek**：OpenAI 兼容格式的 `reasoning_effort: low|high|max`，并显式启用 `thinking`；返回的 `reasoning_content` 会保存到会话并在后续工具调用中回传。
- **OpenAI o 系列 / GPT-5**：`reasoning_effort: low|high`；`Max` 映射为 `high`。
- **Anthropic Claude 3.7/4**：开启 extended thinking，Low/High/Max 对应 2048/8192/16384 token budget；thinking blocks 连同 signature 会回传，保证带工具的多轮请求可用。
- **Gemini 2.5/3**：`thinkingConfig.thinkingBudget` 对应 1024/8192/24576。
- 非推理模型或无法识别的模型会忽略该设置，避免向不支持的接口发送非法字段。

`Auto` 不显式指定，使用厂商默认行为。

## Markdown 渲染与前端性能

AI 回复按 Markdown 渲染，但做了性能和安全约束：

- Markdown 解析器放在独立异步 chunk（`AiMarkdown`），只有真正展示 AI 回复时才加载，不进入编辑器首屏；
- 流式逐字阶段按纯文本渲染，避免每个字符都重新解析 Markdown；
- 回复完成后只解析一次，并用有上限的缓存复用相同内容；
- 解析结果缓存最多 120 条，避免长对话无限占内存；
- 禁用原始 HTML 和图片，链接只允许 `http(s)` / `mailto` 并自动加 `target="_blank" rel="noopener noreferrer"`；
- 支持标题、列表、粗体、行内代码、代码块、引用、链接、表格和分隔线，不做语法高亮以控制渲染成本。

## 前端性能取舍
编辑器时间轴本身对播放线做了「不进入 Vue 响应式渲染」的优化，AI 面板不能破坏它：

- 播放头不再作为 `prop` 传给 AI 面板，而是传一个 `getPlayhead()` 函数；面板只在发送指令时读取一次，播放时不会让面板/编辑器按帧重渲染。
- 面板关闭时只渲染注释节点；状态、额度、模型列表只在打开面板时加载，不在编辑器挂载时请求网络。
- AI 抽屉是非模态的：打开后时间轴仍可选择片段/音轨、拖动播放头；抽屉关闭后对话状态保留，后台结果仍会正常回来。面板标题栏有最大化按钮：最大化只在编辑器工作区内展开，顶部应用导航栏不会被覆盖；窄屏下抽屉从导航栏下方开始。

额度会自动刷新：打开面板、切换模型/连接、每轮 AI 完成后以及面板打开期间每 60 秒刷新一次；额度按钮保留为手动强制刷新入口，但不再依赖手动点击。
- 模型列表只在连接为空/来源不是 API 时自动拉取，并用 `models_source` 避免每次打开重复请求。
- 消息列表后端限制最多 120 条 UI 消息，面板不做逐 token 流式渲染；长对话不会无限增长 DOM。
- 面板使用 `data-i18n-skip`，避免全局 DOM 本地化器反复扫描 AI 消息；切换语言时由组件显式重新渲染。
- 设置弹窗连接列表和弹窗内容都限制高度并内部滚动，多方案不会撑爆布局。

仍然存在的性能边界：消息列表没有虚拟滚动（120 条以内可接受）；`analyze_audio`、`analyze_spectrum` 和 VST3 渲染本身需要 FFmpeg/JUCE 处理时间，这是音频分析的成本，不是 AI 面板的渲染成本。频谱分析固定最多 48 个 FFT 帧并只返回频段摘要，不随音频时长线性增长，也不会把大数组带进前端。

## 2. 支持的模型厂商

网关实现三种线协议：

| 协议 | 厂商示例 | 说明 |
| --- | --- | --- |
| `openai` | DeepSeek、Kimi / Moonshot、硅基流动、OpenRouter、OpenAI、智谱 GLM、通义千问、Groq、xAI、MiniMax、Ollama、LM Studio、自定义中转 | OpenAI Chat Completions 兼容 |
| `anthropic` | Anthropic Claude | Messages API + `tool_use` |
| `gemini` | Google Gemini | `generateContent` + `functionCall` |

内置目录见 `app/domain/ai_providers.py`，共 15 个厂商/入口。**模型不需要手填**：保存连接后，前端会自动调用厂商的 `/models` 接口，把返回的可用模型填入下拉框；之后可用「刷新模型」重新获取。模型选择只展示 API 实际返回的列表，不再接受自定义模型名。若厂商或中转站没有 `/models` 接口，面板会提示无法获取模型；请换用提供模型列表的端点，或使用支持该接口的中转服务。

AI 面板本身支持简体中文、English、日本語三种界面语言：按钮、设置、厂商名称/说明、额度、错误提示和操作摘要都会跟随右上角的界面语言切换；工程里的用户自定义名称（音轨名、角色名、连接备注等）保持原样，不会被误翻译。

> 不同厂商对工具调用的支持不同；建议优先选择明确支持 function calling 的模型（如 DeepSeek V3、Kimi K2、Claude、Gemini、GPT 系列）。Ollama / LM Studio 需要本地模型本身支持工具调用。

可以保存多个连接（方案），每个方案有独立的 Key、Base URL、模型列表和额度：AI 面板标题右侧的切换按钮用于快速切换；设置里会标记「当前使用」，非当前方案可通过「设为当前」启用。连接较多时列表和设置面板会滚动，不会挤占表单。

## 3. 余额与用量

设置面板与编辑器面板会显示当前连接的额度：

| 厂商 | 余额接口 | 行为 |
| --- | --- | --- |
| DeepSeek | `GET /user/balance` | 显示剩余金额（CNY） |
| Moonshot / Kimi | `GET /v1/users/me/balance` | 显示 `available_balance` |
| 硅基流动 | `GET /v1/user/info` | 显示 `totalBalance` |
| OpenRouter | `GET /api/v1/credits` | `total_credits - total_usage`；需要 Management Key，普通 Key 会 403 |
| OpenAI / Anthropic / Gemini / 智谱 / 通义 / Groq / xAI / MiniMax | 官方未提供普通 Key 余额接口 | 显示本地 token 用量与请求次数 |
| 自定义 / 中转站 | 用户填写余额 URL + JSON 字段路径 | 例如 `data.remaining` |

本地用量按连接、模型累计输入/输出 token 和请求次数，保存在设置文件 `ai_usage` 中。余额查询结果缓存于 `ai_quota`，可手动刷新；余额接口失败不会阻止编辑。

> OpenRouter 的 `/credits` 需要 Management Key；如果只有普通 Key，可以继续使用编辑功能，额度部分会提示查询失败。

余额接口参考：[DeepSeek 查询余额](https://api-docs.deepseek.com/api/get-user-balance/)、
[Kimi 查询余额](https://platform.kimi.ai/docs/api/balance)、
[SiliconFlow 用户信息](https://docs.siliconflow.com/en/api-reference/userinfo/get-user-info)、
[OpenRouter Credits](https://openrouter.ai/docs/api/api-reference/credits/get-remaining-credits)。

## 4. 编辑范围与目标

AI 面板会把当前编辑器上下文发给模型：

- 当前选中片段 / 音轨的 ID 与名称；
- 片段所属角色；
- 播放头位置；
- 选中片段的时间范围。

模型可以据此处理「当前片段」「这条音轨」「这个角色」等指代。涉及多个对象时，它会先调用 `get_editor_state` 获取真实 ID 和时间，避免猜 ID。

支持的作用范围：

- **片段**：移动、裁剪、偏移、音量、静音、锁定、淡入淡出、声道、时间拉伸、音量包络、复制、删除、按时间/静音/歌词切分、合并、人声分离、AI 增强、重推理。
- **音轨**：新增、删除、重命名、类型、音量、静音、锁定、角色分配、整轨效果、VST3。
- **角色**：新增、删除、重命名、颜色、音高、模型绑定、备注、角色效果、VST3、片段/音轨角色分配。
- **工程**：标题、渲染、导出为工程缓存音频。

## 5. VST3 工作流

1. `list_vst3_plugins`
   扫描系统常见 VST3 目录与用户导入目录，返回名称、路径、分组。
2. `inspect_vst3_plugin`
   由 JUCE Host 打开插件并读取元数据与参数表：参数 ID、名称、当前值、默认值、显示文本、是否离散。
3. `apply_editor_commands` → `add_effect`
   ```json
   {
     "action": "add_effect",
     "scope": "clip",
     "target_id": "clp_xxx",
     "type": "plugin",
     "name": "Pro-Q 3",
     "params_json": "{\"path\":\"C:\\\\VST3\\\\Pro-Q 3.vst3\",\"plugin_name\":\"Pro-Q 3\",\"parameters\":{\"0\":0.4,\"1\":0.6}}"
   }
   ```
   参数值是 VST3 的归一化值 `0..1`，键可以是参数 ID、索引或参数名（与 JUCE Host 一致）。
4. 后续调整
   - 编辑器「效果器」面板会把它显示为 VST3 节点；
   - 可继续执行 `update_effect` 合并参数；
   - 可打开「插件 GUI」用原生界面调整，关闭时状态会回写工程；
   - 可旁通、删除、调整效果链顺序。

AI 不会把 VST3 渲染成音频，也不会替用户决定永久烘焙。

> **调用前校验**：AI 添加或修改 VST3 路径时，后端会先确认文件/插件包存在，再通过 JUCE Host 真正加载一次插件，校验它不是乐器插件且具备音频输入/输出，才会写入效果链；校验失败会直接返回错误，不会留下无效的插件节点。相同路径 + 文件修改时间的结果会缓存，避免重复加载。

## 6. 工具清单

| 工具 | 用途 |
| --- | --- |
| `get_editor_state` | 读取音轨、片段、角色、效果链、选中上下文 |
| `list_effects` | 内置效果器类型、参数范围、默认值 |
| `list_vst3_plugins` | 扫描 VST3 |
| `inspect_vst3_plugin` | 读取 VST3 元数据与参数 |
| `analyze_audio` | 渲染后测量 LUFS、真峰值、静音比例与区间 |
| `analyze_spectrum` | 渲染后输出对数频段频谱、重心/滚降/低中高频占比 |
| `apply_editor_commands` | 批量执行编辑器命令（原子） |
| `process_audio` | 合并、按静音/歌词切分、人声分离、AI 增强、按片段/音轨/角色重推理 |
| `render_audio` | 渲染工程 / 音轨 / 片段 |

`apply_editor_commands` 支持的 `action`：

```
update_project
add_track / update_track / delete_track
update_clip / move_clip / delete_clip / duplicate_clip / split_clip
add_effect / update_effect / remove_effect / move_effect
set_volume_envelope
add_role / update_role / delete_role / assign_role
```

单轮最多 60 条命令、16 个模型回合。批量命令默认原子：任一条失败会回滚整批，不会留下半成品。

## 7. 长任务与取消

`process_audio` 中的人声分离、AI 增强、重推理可能耗时较长：

- 调用前会先把当前修改保存；
- 重推理会轮询后台任务，默认最多等待 15 分钟；
- 面板上的「停止」会在当前模型回合结束后停止后续工具调用；已经在后台运行的重推理任务不会被强杀，完成后仍可在编辑器中看到结果。

普通编辑一轮只产生一个撤销点；长任务会先把当前修改提交一次，再由长任务自身保存结果，因此可能产生两个撤销点。

## 8. 隐私与安全

发送给模型的内容：

- 工程摘要：标题、时长、音轨名、片段名、时间、音量、效果器名称等；
- 用户指令与当前选中上下文；
- 工具结果：分析数值（含压缩后的频谱频段 / 相对 dB）、VST3 名称/参数、错误信息。

不会发送：

- API Key（只作为 HTTP 鉴权头发给对应厂商）；
- 音频文件本身（`analyze_audio` 在本机渲染与测量，只把数值发给模型）；
- 用户绝对文件路径（工程状态里的片段只暴露文件名；VST3 需要完整路径才能挂载，因此会单独发送插件路径）。

密钥存储：

- Windows：`CryptProtectData` / `CryptUnprotectData`（当前用户作用域）；
- 其他平台或 DPAPI 不可用：带前缀的 base64 兜底，仅避免明文直读，不提供强保护。

## 9. 已知边界

以下操作目前不在 AI 工具集中，仍需用户手动完成：

- MIDI 钢琴卷帘里的逐音符编辑；
- 系统剪贴板复制 / 粘贴；
- 依赖原生保存对话框的「导出到指定路径」；
- 「保存到我的作品」入口（AI 可以渲染试听文件，归档仍由用户点击）；
- 播放、暂停、拖动播放头等纯播放控制；
- 模型回复当前为一次性返回，没有逐字流式输出；
- 对话上下文保存在进程内，应用重启后只保留工程本身，聊天记录会清空。

这些操作不影响 AI 对片段、音轨、角色、效果器与 VST3 的编辑，也不影响用户在 AI 结果上继续调整。

## 10. 代码结构

| 层 | 文件 | 职责 |
| --- | --- | --- |
| 领域 | `app/domain/ai_providers.py` | 厂商目录、连接归一化、余额端点 |
| 领域 | `app/domain/audio_effect_catalog.py` | 内置效果器目录与参数裁剪 |
| 领域 | `app/domain/ai_editor_commands.py` | 纯工程命令、锁定校验、包络切分 |
| 用例 | `app/application/ai_editor_service.py` | 连接/额度/会话、工具循环、提示词、长任务 |
| 端口 | `app/application/ports.py` | `AiGatewayPort`、`SecretCodecPort` |
| 适配 | `app/infrastructure/ai_gateway.py` | OpenAI / Anthropic / Gemini 线协议、模型列表、余额解析 |
| 适配 | `app/infrastructure/secret_codec.py` | Windows DPAPI 密钥保护 |
| 表现 | `app/api/bridge.py` | pywebview 桥方法 |
| 前端 | `web/src/components/editor/AiEditorPanel.vue` | 对话、模型设置、额度、目标上下文 |
| 前端 | `web/src/views/editor/editor.vue` | AI 入口、应用结果、撤销点 |

测试：

```powershell
app\.venv\Scripts\python.exe -m pytest app\tests\test_ai_gateway.py app\tests\test_ai_editor_service.py app\tests\test_domain_ai_editor.py -q
app\.venv\Scripts\python.exe -m pytest app\tests\test_architecture.py -q
cd web; npm run type-check; npm run build-only
```
