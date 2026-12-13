"""AI 厂商目录与连接配置规则。

这里只描述「怎么连、怎么查余额」这类纯数据，不包含任何网络请求或密钥存储。
适配器 ``infrastructure.ai_gateway`` 按 ``protocol`` 选择线协议：

* ``openai``    —— OpenAI Chat Completions 兼容（DeepSeek / Kimi / 智谱 / 通义 /
  SiliconFlow / OpenRouter / Groq / xAI / Ollama / 自定义中转）；
* ``anthropic`` —— Anthropic Messages API；
* ``gemini``    —— Google Gemini generateContent API。

余额查询按 ``balance.parser`` 归一化：厂商没有余额接口时显式返回
``supported=False``，前端展示本地 token 用量，而不是伪造一个余额。
"""

from __future__ import annotations

from typing import Any

PROTOCOLS = ("openai", "anthropic", "gemini")
BALANCE_PARSERS = ("deepseek", "moonshot", "siliconflow", "openrouter", "generic_path")

# 余额查询方式：
#   url      绝对地址；以 ``/`` 开头时拼在 base_url 的站点根上
#   parser   响应解析器
#   currency 该厂商余额的默认币种
_BALANCE_DEEPSEEK = {
    "url": "https://api.deepseek.com/user/balance",
    "parser": "deepseek",
    "currency": "CNY",
}
_BALANCE_MOONSHOT = {
    "url": "/v1/users/me/balance",
    "parser": "moonshot",
    "currency": "CNY",
}
_BALANCE_SILICONFLOW = {
    "url": "/v1/user/info",
    "parser": "siliconflow",
    "currency": "CNY",
}
_BALANCE_OPENROUTER = {
    "url": "https://openrouter.ai/api/v1/credits",
    "parser": "openrouter",
    "currency": "USD",
}

PROVIDERS: tuple[dict[str, Any], ...] = (
    {
        "id": "deepseek",
        "label": "DeepSeek 深度求索",
        "protocol": "openai",
        "base_url": "https://api.deepseek.com/v1",
        "docs_url": "https://platform.deepseek.com/api_keys",
        "key_required": True,
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "balance": _BALANCE_DEEPSEEK,
        "hint": "余额接口可查；deepseek-chat 适合大多数编辑指令，reasoner 推理更稳但更慢。",
    },
    {
        "id": "moonshot",
        "label": "Moonshot / Kimi",
        "protocol": "openai",
        "base_url": "https://api.moonshot.cn/v1",
        "docs_url": "https://platform.moonshot.cn/console/api-keys",
        "key_required": True,
        "models": [
            "kimi-k2-0905-preview",
            "kimi-k2-turbo-preview",
            "moonshot-v1-128k",
        ],
        "balance": _BALANCE_MOONSHOT,
        "hint": "余额接口可查；Kimi K2 系列支持工具调用。",
    },
    {
        "id": "siliconflow",
        "label": "硅基流动 SiliconFlow",
        "protocol": "openai",
        "base_url": "https://api.siliconflow.cn/v1",
        "docs_url": "https://cloud.siliconflow.cn/account/ak",
        "key_required": True,
        "models": [
            "deepseek-ai/DeepSeek-V3.2",
            "deepseek-ai/DeepSeek-V3.1",
            "Qwen/Qwen3-235B-A22B-Instruct-2507",
            "moonshotai/Kimi-K2-Instruct-0905",
            "zai-org/GLM-4.6",
        ],
        "balance": _BALANCE_SILICONFLOW,
        "hint": "一个 Key 聚合多家开源模型；余额接口可查。",
    },
    {
        "id": "openrouter",
        "label": "OpenRouter",
        "protocol": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "docs_url": "https://openrouter.ai/settings/keys",
        "key_required": True,
        "models": [
            "openai/gpt-5",
            "anthropic/claude-sonnet-4.5",
            "google/gemini-2.5-pro",
            "deepseek/deepseek-chat",
        ],
        "balance": _BALANCE_OPENROUTER,
        "hint": "聚合路由；余额需要 Management Key，普通 Key 会返回 403，可改用「自定义余额地址」。",
    },
    {
        "id": "openai",
        "label": "OpenAI",
        "protocol": "openai",
        "base_url": "https://api.openai.com/v1",
        "docs_url": "https://platform.openai.com/api-keys",
        "key_required": True,
        "models": ["gpt-4.1", "gpt-4.1-mini", "gpt-4o", "o4-mini"],
        "balance": None,
        "hint": "官方未提供普通 Key 的余额接口；用量以本地 token 统计为准。",
    },
    {
        "id": "anthropic",
        "label": "Anthropic Claude",
        "protocol": "anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "docs_url": "https://console.anthropic.com/settings/keys",
        "key_required": True,
        "models": [
            "claude-sonnet-4-5",
            "claude-opus-4-1",
            "claude-haiku-4-5",
            "claude-3-7-sonnet-latest",
        ],
        "balance": None,
        "hint": "官方未提供余额接口；用量以本地 token 统计为准。",
    },
    {
        "id": "google",
        "label": "Google Gemini",
        "protocol": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "docs_url": "https://aistudio.google.com/app/apikey",
        "key_required": True,
        "models": ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-3-pro-preview"],
        "balance": None,
        "hint": "官方未提供余额接口；免费额度与计费请在 Google AI Studio 查看。",
    },
    {
        "id": "zhipu",
        "label": "智谱 GLM",
        "protocol": "openai",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "docs_url": "https://open.bigmodel.cn/usercenter/apikeys",
        "key_required": True,
        "models": ["glm-4.6", "glm-4.5", "glm-4.5-air"],
        "balance": None,
        "hint": "官方未提供余额接口；用量以本地 token 统计为准。",
    },
    {
        "id": "qwen",
        "label": "阿里云百炼 / 通义千问",
        "protocol": "openai",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "docs_url": "https://bailian.console.aliyun.com/",
        "key_required": True,
        "models": ["qwen3-max", "qwen-plus", "qwen3-235b-a22b-instruct-2507"],
        "balance": None,
        "hint": "使用 DashScope 的 OpenAI 兼容入口；余额请在阿里云控制台查看。",
    },
    {
        "id": "groq",
        "label": "Groq",
        "protocol": "openai",
        "base_url": "https://api.groq.com/openai/v1",
        "docs_url": "https://console.groq.com/keys",
        "key_required": True,
        "models": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"],
        "balance": None,
        "hint": "低延迟推理；官方未提供余额接口。",
    },
    {
        "id": "xai",
        "label": "xAI Grok",
        "protocol": "openai",
        "base_url": "https://api.x.ai/v1",
        "docs_url": "https://console.x.ai/",
        "key_required": True,
        "models": ["grok-4", "grok-3", "grok-3-mini"],
        "balance": None,
        "hint": "官方未提供余额接口；用量以本地 token 统计为准。",
    },
    {
        "id": "minimax",
        "label": "MiniMax",
        "protocol": "openai",
        "base_url": "https://api.minimaxi.com/v1",
        "docs_url": "https://platform.minimaxi.com/user-center/basic-information/interface-key",
        "key_required": True,
        "models": ["MiniMax-M2", "abab6.5s-chat"],
        "balance": None,
        "hint": "使用 OpenAI 兼容入口；余额请在 MiniMax 控制台查看。",
    },
    {
        "id": "ollama",
        "label": "Ollama 本地",
        "protocol": "openai",
        "base_url": "http://127.0.0.1:11434/v1",
        "docs_url": "https://ollama.com/",
        "key_required": False,
        "models": ["qwen3:8b", "qwen2.5:7b", "llama3.1:8b"],
        "balance": None,
        "hint": "本地模型不消耗云端额度，也无需 API Key；显存不足时请换更小模型。",
    },
    {
        "id": "lmstudio",
        "label": "LM Studio 本地",
        "protocol": "openai",
        "base_url": "http://127.0.0.1:1234/v1",
        "docs_url": "https://lmstudio.ai/",
        "key_required": False,
        "models": [],
        "balance": None,
        "hint": "在本机 LM Studio 启动 OpenAI 兼容服务器后填写模型名。",
    },
    {
        "id": "custom",
        "label": "自定义 / 中转站",
        "protocol": "openai",
        "base_url": "",
        "docs_url": "",
        "key_required": False,
        "models": [],
        "balance": None,
        "hint": "任意 OpenAI / Anthropic / Gemini 兼容地址；可另填余额 JSON 地址与字段路径。",
    },
)

_PROVIDERS_BY_ID = {item["id"]: item for item in PROVIDERS}
DEFAULT_PROVIDER_ID = "deepseek"


def provider_by_id(provider_id: str) -> dict[str, Any] | None:
    return _PROVIDERS_BY_ID.get(str(provider_id or "").strip().lower())


def provider_payload() -> list[dict[str, Any]]:
    """公开目录（不含任何密钥）。"""
    return [
        {
            "id": item["id"],
            "label": item["label"],
            "protocol": item["protocol"],
            "base_url": item["base_url"],
            "docs_url": item["docs_url"],
            "key_required": item["key_required"],
            "models": list(item["models"]),
            "balance_supported": bool(item["balance"]),
            "balance_currency": (item.get("balance") or {}).get("currency", ""),
            "hint": item["hint"],
        }
        for item in PROVIDERS
    ]


def _text(value: Any, limit: int = 500) -> str:
    return str(value or "").strip()[:limit]


def normalize_base_url(value: Any) -> str:
    """统一去掉末尾斜杠；只允许 http(s) 与本地 http 地址。"""
    url = _text(value, 500).rstrip("/")
    if not url:
        return ""
    lowered = url.lower()
    if not (lowered.startswith("http://") or lowered.startswith("https://")):
        return ""
    return url


def normalize_connection(raw: Any, existing: dict[str, Any] | None = None) -> dict[str, Any]:
    """把前端提交的连接配置收敛成可持久化结构（不处理密钥加密）。"""
    payload = raw if isinstance(raw, dict) else {}
    current = existing if isinstance(existing, dict) else {}
    provider_id = _text(payload.get("provider", current.get("provider")), 40).lower()
    provider = provider_by_id(provider_id) or provider_by_id(DEFAULT_PROVIDER_ID)
    assert provider is not None
    provider_id = provider["id"]

    protocol = _text(payload.get("protocol", current.get("protocol")), 20).lower()
    if protocol not in PROTOCOLS:
        protocol = provider["protocol"]

    base_url = normalize_base_url(payload.get("base_url", current.get("base_url")))
    if not base_url and provider["base_url"]:
        base_url = provider["base_url"]

    models_raw = payload.get("models", current.get("models"))
    models: list[str] = []
    if isinstance(models_raw, list):
        for item in models_raw:
            name = _text(item, 200)
            if name and name not in models:
                models.append(name)
    if not models:
        # 模型列表只来自厂商 API 的自动拉取；不在保存时用内置建议冒充。
        models = []

    model = _text(payload.get("model", current.get("model")), 200)
    if not model and models:
        model = models[0]

    balance_url = _text(payload.get("balance_url", current.get("balance_url")), 500)
    balance_path = _text(payload.get("balance_path", current.get("balance_path")), 200)
    balance_currency = _text(
        payload.get("balance_currency", current.get("balance_currency")), 8
    ).upper()
    if not balance_currency:
        balance_currency = str((provider.get("balance") or {}).get("currency") or "")

    return {
        "id": _text(payload.get("id", current.get("id")), 80),
        "provider": provider_id,
        "label": _text(payload.get("label", current.get("label")), 60)
        or f"{provider['label']}",
        "protocol": protocol,
        "base_url": base_url,
        "model": model,
        "models": models[:200],
        "balance_url": balance_url,
        "balance_path": balance_path,
        "balance_currency": balance_currency,
        "created_at": _text(current.get("created_at"), 40),
        "updated_at": _text(current.get("updated_at"), 40),
    }


def balance_endpoint(connection: dict[str, Any]) -> dict[str, Any] | None:
    """解析连接的余额查询配置；没有可用配置时返回 None。"""
    provider = provider_by_id(connection.get("provider", "")) or {}
    configured_url = _text(connection.get("balance_url"), 500)
    configured_path = _text(connection.get("balance_path"), 200)
    if configured_url:
        return {
            "url": configured_url,
            "parser": "generic_path" if configured_path else str((provider.get("balance") or {}).get("parser") or "generic_path"),
            "path": configured_path,
            "currency": _text(connection.get("balance_currency"), 8)
            or str((provider.get("balance") or {}).get("currency") or ""),
        }
    balance = provider.get("balance")
    if not isinstance(balance, dict) or not balance.get("url"):
        return None
    return {
        "url": str(balance["url"]),
        "parser": str(balance.get("parser") or "generic_path"),
        "path": "",
        "currency": _text(connection.get("balance_currency"), 8)
        or str(balance.get("currency") or ""),
    }


def absolute_balance_url(connection: dict[str, Any], endpoint: dict[str, Any]) -> str:
    """把 ``/v1/...`` 形式的余额地址拼到连接站点根上。"""
    url = str(endpoint.get("url") or "")
    if not url.startswith("/"):
        return url
    base = str(connection.get("base_url") or "")
    if not base:
        return url
    # 去掉路径部分，只保留 scheme://host[:port]。
    parts = base.split("/", 3)
    origin = "/".join(parts[:3])
    return origin + url
