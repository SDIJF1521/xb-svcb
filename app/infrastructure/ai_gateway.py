"""多厂商大模型网关。

支持三种线协议：

* ``openai``    —— OpenAI Chat Completions 兼容（覆盖大多数国内外厂商与中转站）；
* ``anthropic`` —— Anthropic Messages API；
* ``gemini``    —— Google Gemini generateContent API。

只使用标准库 + ``httpx``；不依赖任何厂商 SDK。网关不保存密钥，连接配置由用例层
解密后传入。所有错误统一为 ``AiGatewayError``，消息里不会包含密钥。
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx

from domain.ai_providers import absolute_balance_url, balance_endpoint


class AiGatewayError(RuntimeError):
    def __init__(self, message: str, *, status: int = 0, detail: str = "") -> None:
        super().__init__(message)
        self.status = int(status or 0)
        self.detail = detail


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _text(value: Any, limit: int = 800) -> str:
    return str(value or "").strip()[:limit]


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float | None = None) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number == number else default


def _unwrap_error(payload: Any, fallback: str = "") -> str:
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = error.get("message") or error.get("msg") or error.get("code")
            if message:
                return _text(message)
        if isinstance(error, str) and error:
            return _text(error)
        for key in ("message", "msg", "detail", "error_msg"):
            if payload.get(key):
                return _text(payload.get(key))
    return _text(fallback) or "请求失败"


def _reasoning_level(value: Any) -> str:
    level = _text(value, 12).lower()
    return level if level in {"low", "high", "max"} else ""


def _supports_openai_reasoning(model: str) -> bool:
    return bool(re.match(r"^(o[1-9]|gpt-5)", model, re.IGNORECASE))


def _supports_anthropic_thinking(model: str) -> bool:
    value = model.casefold()
    return "claude-3-7" in value or "claude-4" in value or "claude-sonnet-4" in value or "claude-opus-4" in value


def _supports_gemini_thinking(model: str) -> bool:
    value = model.casefold()
    return "gemini-2.5" in value or "gemini-3" in value


_FENCE_RE = re.compile(r"^```(?:json|JSON)?\s*|\s*```$", re.M)
_TRAILING_COMMA_RE = re.compile(r",(\s*[}\]])")


def parse_tool_arguments(raw: Any) -> dict[str, Any]:
    """把模型返回的工具参数尽量解析成对象。

    各家模型偶尔会返回带 ```json 围栏、前后说明文字、尾逗号甚至单引号的
    「JSON」，直接 json.loads 失败会让一次工具调用白白作废。这里做几层容错，
    仍然失败时才交给上层回一条可自纠的错误。
    """
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str):
        return {}
    text = raw.strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        pass
    # 去掉 ```json 围栏和围栏外的说明文字，只保留最外层大括号。
    cleaned = _FENCE_RE.sub("", text).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start : end + 1]
    candidates = [cleaned, _TRAILING_COMMA_RE.sub(r"\1", cleaned)]
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return {"__invalid_json__": raw}


def _merge_url(base: str, suffix: str) -> str:
    root = str(base or "").strip().rstrip("/")
    if not root:
        raise AiGatewayError("未配置 Base URL")
    if root.endswith(suffix):
        return root
    if suffix.startswith("/v1/") and root.endswith("/v1"):
        return root + suffix[3:]
    return root + suffix


def _headers(connection: dict[str, Any], protocol: str) -> dict[str, str]:
    api_key = _text(connection.get("api_key"), 4000)
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if protocol == "anthropic":
        headers["x-api-key"] = api_key
        headers["anthropic-version"] = "2023-06-01"
    elif protocol == "gemini":
        if api_key:
            headers["x-goog-api-key"] = api_key
    else:
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
    for key, value in (connection.get("extra_headers") or {}).items():
        if isinstance(key, str) and isinstance(value, str):
            headers[key] = value
    return headers


def _openai_tool(tool: dict[str, Any]) -> dict[str, Any]:
    parameters = tool.get("parameters")
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool.get("description", ""),
            "parameters": parameters if isinstance(parameters, dict) else {"type": "object", "properties": {}},
        },
    }


def _anthropic_tool(tool: dict[str, Any]) -> dict[str, Any]:
    parameters = tool.get("parameters")
    return {
        "name": tool["name"],
        "description": tool.get("description", ""),
        "input_schema": parameters if isinstance(parameters, dict) else {"type": "object", "properties": {}},
    }


def _gemini_schema(value: Any) -> Any:
    """把 JSON Schema 收敛到 Gemini 支持的 OpenAPI 子集。"""
    if isinstance(value, list):
        return [_gemini_schema(item) for item in value]
    if not isinstance(value, dict):
        return value
    cleaned: dict[str, Any] = {}
    for key, item in value.items():
        if key in {"additionalProperties", "$schema", "$id", "default", "examples", "title"}:
            continue
        if key == "type" and isinstance(item, str):
            cleaned[key] = item.upper()
            continue
        if key in {"properties"} and isinstance(item, dict):
            cleaned[key] = {str(name): _gemini_schema(schema) for name, schema in item.items()}
            continue
        if key in {"items"}:
            cleaned[key] = _gemini_schema(item)
            continue
        if key in {"anyOf", "oneOf", "allOf"}:
            # Gemini 不支持联合类型；直接丢弃约束，保留外层类型。
            continue
        cleaned[key] = _gemini_schema(item) if isinstance(item, (dict, list)) else item
    return cleaned


def _gemini_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    declarations = []
    for tool in tools:
        parameters = tool.get("parameters")
        declarations.append(
            {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": _gemini_schema(
                    parameters if isinstance(parameters, dict) else {"type": "object", "properties": {}}
                ),
            }
        )
    return [{"functionDeclarations": declarations}] if declarations else []


class AiGateway:
    """实现 ``AiGatewayPort``。"""

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(300.0, connect=20.0),
            follow_redirects=True,
        )

    # ---- 统一入口 ----

    def chat(
        self,
        connection: dict[str, Any],
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        max_tokens: int = 4096,
        reasoning_effort: str = "",
    ) -> dict[str, Any]:
        protocol = _text(connection.get("protocol"), 20).lower() or "openai"
        started = time.perf_counter()
        if protocol == "anthropic":
            result = self._chat_anthropic(connection, system, messages, tools, max_tokens, reasoning_effort)
        elif protocol == "gemini":
            result = self._chat_gemini(connection, system, messages, tools, max_tokens, reasoning_effort)
        else:
            result = self._chat_openai(connection, system, messages, tools, max_tokens, reasoning_effort)
        result["latency_ms"] = int((time.perf_counter() - started) * 1000)
        result.setdefault("usage", {})
        usage = result["usage"]
        usage.setdefault("input_tokens", 0)
        usage.setdefault("output_tokens", 0)
        usage.setdefault("total_tokens", usage["input_tokens"] + usage["output_tokens"])
        return result

    def list_models(self, connection: dict[str, Any]) -> dict[str, Any]:
        protocol = _text(connection.get("protocol"), 20).lower() or "openai"
        try:
            if protocol == "anthropic":
                payload = self._get_json(
                    _merge_url(str(connection.get("base_url") or ""), "/models") + "?limit=100",
                    _headers(connection, protocol),
                )
                models = self._anthropic_models(payload)
            elif protocol == "gemini":
                payload = self._get_json(
                    _merge_url(str(connection.get("base_url") or ""), "/models") + "?pageSize=200",
                    _headers(connection, protocol),
                )
                models = self._gemini_models(payload)
            else:
                payload = self._get_json(
                    _merge_url(str(connection.get("base_url") or ""), "/models"),
                    _headers(connection, protocol),
                )
                models = self._openai_models(payload)
            return {"ok": True, "models": models, "message": ""}
        except AiGatewayError as exc:
            return {"ok": False, "models": [], "error": str(exc), "status": exc.status}

    def test_connection(self, connection: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        listed = self.list_models(connection)
        if listed.get("ok"):
            return {
                "ok": True,
                "models": listed.get("models") or [],
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "message": "连接成功",
            }
        # 某些中转站不实现 /models，用一次最小对话兜底验证。
        model = _text(connection.get("model"), 200)
        if model:
            try:
                probe = dict(connection)
                probe["model"] = model
                self.chat(
                    probe,
                    "You are a connection probe. Reply with OK.",
                    [{"role": "user", "content": "ping"}],
                    [],
                    max_tokens=8,
                )
                return {
                    "ok": True,
                    "models": listed.get("models") or [],
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                    "message": "连接成功（厂商未提供模型列表，已用最小请求验证）",
                }
            except AiGatewayError as exc:
                return {
                    "ok": False,
                    "models": [],
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                    "error": str(exc),
                    "message": str(exc),
                }
        return {
            "ok": False,
            "models": listed.get("models") or [],
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "error": listed.get("error") or "连接失败",
            "message": listed.get("error") or "连接失败",
        }

    def probe_balance(self, connection: dict[str, Any]) -> dict[str, Any]:
        endpoint = balance_endpoint(connection)
        if not endpoint:
            return {
                "ok": True,
                "supported": False,
                "message": "该厂商未提供余额查询接口；可查看本地 token 用量。",
                "fetched_at": _utc_now(),
            }
        url = absolute_balance_url(connection, endpoint)
        if not url.startswith(("http://", "https://")):
            return {
                "ok": False,
                "supported": True,
                "message": "余额地址无效，请填写完整的 http(s) 地址。",
                "fetched_at": _utc_now(),
            }
        try:
            response = self._client.get(
                url,
                headers=_headers(connection, _text(connection.get("protocol"), 20) or "openai"),
                timeout=30.0,
            )
        except httpx.HTTPError as exc:
            return {
                "ok": False,
                "supported": True,
                "message": f"余额查询失败：{exc}",
                "fetched_at": _utc_now(),
            }
        if response.status_code < 200 or response.status_code >= 300:
            return {
                "ok": False,
                "supported": True,
                "status": response.status_code,
                "message": f"余额查询失败（HTTP {response.status_code}）：{_unwrap_error(self._json(response), response.text)}",
                "fetched_at": _utc_now(),
            }
        payload = self._json(response)
        parsed = self._parse_balance(endpoint, payload)
        parsed["supported"] = True
        parsed["fetched_at"] = _utc_now()
        parsed["currency"] = _text(parsed.get("currency") or endpoint.get("currency"), 8)
        return parsed

    # ---- OpenAI 兼容 ----

    def _chat_openai(
        self,
        connection: dict[str, Any],
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
        reasoning_effort: str = "",
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": _text(connection.get("model"), 200),
            "messages": self._openai_messages(system, messages),
        }
        level = _reasoning_level(reasoning_effort)
        if level and _supports_openai_reasoning(str(body["model"])):
            # OpenAI 目前使用 low/medium/high；Max 映射到 high。
            body["reasoning_effort"] = "high" if level == "max" else level
        elif level and _text(connection.get("provider"), 40).lower() == "deepseek":
            # DeepSeek 原生支持 low/high/max；thinking 默认开启，显式传入便于兼容。
            body["reasoning_effort"] = level
            body["thinking"] = {"type": "enabled"}
        model_name = str(body["model"])
        token_limit = max(64, min(32000, int(max_tokens)))
        # OpenAI 的 o 系列 / gpt-5 只接受 max_completion_tokens；兼容厂商仍用 max_tokens。
        if str(connection.get("provider") or "") == "openai" and re.match(r"^(o[1-9]|gpt-5)", model_name):
            body["max_completion_tokens"] = token_limit
        else:
            body["max_tokens"] = token_limit
        if tools:
            body["tools"] = [_openai_tool(tool) for tool in tools]
            body["tool_choice"] = "auto"
        url = _merge_url(str(connection.get("base_url") or ""), "/chat/completions")
        payload = self._post_json(url, body, _headers(connection, "openai"))
        choices = payload.get("choices")
        choice = choices[0] if isinstance(choices, list) and choices else {}
        message = choice.get("message") if isinstance(choice, dict) else {}
        message = message if isinstance(message, dict) else {}
        text = self._content_text(message.get("content"))
        tool_calls: list[dict[str, Any]] = []
        raw_calls = message.get("tool_calls")
        if isinstance(raw_calls, list):
            for index, call in enumerate(raw_calls):
                if not isinstance(call, dict):
                    continue
                function = call.get("function") if isinstance(call.get("function"), dict) else {}
                arguments = function.get("arguments")
                if isinstance(arguments, str):
                    parsed = parse_tool_arguments(arguments)
                elif isinstance(arguments, dict):
                    parsed = arguments
                else:
                    parsed = {}
                tool_calls.append(
                    {
                        "id": _text(call.get("id"), 200) or f"call_{index}",
                        "name": _text(function.get("name"), 200),
                        "arguments": parsed if isinstance(parsed, dict) else {},
                    }
                )
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        return {
            "text": text,
            "reasoning": _text(message.get("reasoning_content") or message.get("reasoning"), 20000),
            "tool_calls": tool_calls,
            "finish_reason": _text(choice.get("finish_reason"), 60),
            "usage": {
                "input_tokens": _as_int(usage.get("prompt_tokens") or usage.get("input_tokens")),
                "output_tokens": _as_int(usage.get("completion_tokens") or usage.get("output_tokens")),
                "total_tokens": _as_int(usage.get("total_tokens")),
            },
        }

    @staticmethod
    def _content_text(value: Any) -> str:
        if isinstance(value, str):
            return value
        if isinstance(value, list):
            parts: list[str] = []
            for item in value:
                if isinstance(item, str):
                    parts.append(item)
                elif isinstance(item, dict):
                    if isinstance(item.get("text"), str):
                        parts.append(item["text"])
                    elif item.get("type") == "output_text" and isinstance(item.get("content"), str):
                        parts.append(item["content"])
            return "".join(parts)
        return ""

    def _openai_messages(self, system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = [{"role": "system", "content": system}] if system else []
        for message in messages:
            role = _text(message.get("role"), 20)
            if role == "assistant":
                calls = message.get("tool_calls")
                item: dict[str, Any] = {
                    "role": "assistant",
                    "content": _text(message.get("content"), 200000) or None,
                }
                reasoning = _text(message.get("reasoning") or message.get("reasoning_content"), 200000)
                if reasoning:
                    item["reasoning_content"] = reasoning
                if isinstance(calls, list) and calls:
                    item["tool_calls"] = [
                        {
                            "id": str(call.get("id") or f"call_{index}"),
                            "type": "function",
                            "function": {
                                "name": str(call.get("name") or ""),
                                "arguments": json.dumps(call.get("arguments") or {}, ensure_ascii=False),
                            },
                        }
                        for index, call in enumerate(calls)
                        if isinstance(call, dict)
                    ]
                result.append(item)
            elif role == "tool":
                result.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(message.get("tool_call_id") or ""),
                        "content": _text(message.get("content"), 200000) or "{}",
                    }
                )
            else:
                result.append({"role": "user", "content": _text(message.get("content"), 200000)})
        return result

    # ---- Anthropic ----

    def _chat_anthropic(
        self,
        connection: dict[str, Any],
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
        reasoning_effort: str = "",
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": _text(connection.get("model"), 200),
            "max_tokens": max(64, min(32000, int(max_tokens))),
            "messages": self._anthropic_messages(messages),
        }
        level = _reasoning_level(reasoning_effort)
        if level and _supports_anthropic_thinking(str(body["model"])):
            budget = {"low": 2048, "high": 8192, "max": 16384}[level]
            body["thinking"] = {"type": "enabled", "budget_tokens": budget}
            body["max_tokens"] = max(int(body["max_tokens"]), min(32000, budget + 1024))
        if system:
            body["system"] = system
        if tools:
            body["tools"] = [_anthropic_tool(tool) for tool in tools]
        url = _merge_url(str(connection.get("base_url") or ""), "/messages")
        payload = self._post_json(url, body, _headers(connection, "anthropic"))
        content = payload.get("content")
        text_parts: list[str] = []
        thinking_parts: list[str] = []
        thinking_blocks: list[dict[str, Any]] = []
        tool_calls: list[dict[str, Any]] = []
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "thinking":
                    if isinstance(block.get("thinking"), str):
                        thinking_parts.append(block["thinking"])
                    thinking_blocks.append(dict(block))
                elif block.get("type") == "text" and isinstance(block.get("text"), str):
                    text_parts.append(block["text"])
                elif block.get("type") == "tool_use":
                    arguments = block.get("input")
                    tool_calls.append(
                        {
                            "id": str(block.get("id") or f"call_{len(tool_calls)}"),
                            "name": str(block.get("name") or ""),
                            "arguments": arguments if isinstance(arguments, dict) else {},
                        }
                    )
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        return {
            "text": "".join(text_parts),
            "thinking": "".join(thinking_parts),
            "thinking_blocks": thinking_blocks,
            "tool_calls": tool_calls,
            "finish_reason": _text(payload.get("stop_reason"), 60),
            "usage": {
                "input_tokens": _as_int(usage.get("input_tokens")),
                "output_tokens": _as_int(usage.get("output_tokens")),
                "total_tokens": _as_int(usage.get("input_tokens")) + _as_int(usage.get("output_tokens")),
            },
        }

    def _anthropic_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []

        def append(role: str, blocks: list[dict[str, Any]]) -> None:
            if not blocks:
                return
            if result and result[-1].get("role") == role:
                result[-1]["content"].extend(blocks)
            else:
                result.append({"role": role, "content": blocks})

        for message in messages:
            role = _text(message.get("role"), 20)
            if role == "assistant":
                blocks: list[dict[str, Any]] = []
                for block in message.get("thinking_blocks") or []:
                    if isinstance(block, dict) and block.get("type") == "thinking":
                        blocks.append(dict(block))
                text = _text(message.get("content"), 200000)
                if text:
                    blocks.append({"type": "text", "text": text})
                for call in message.get("tool_calls") or []:
                    if not isinstance(call, dict):
                        continue
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": str(call.get("id") or f"call_{len(blocks)}"),
                            "name": str(call.get("name") or ""),
                            "input": call.get("arguments") if isinstance(call.get("arguments"), dict) else {},
                        }
                    )
                append("assistant", blocks)
            elif role == "tool":
                append(
                    "user",
                    [
                        {
                            "type": "tool_result",
                            "tool_use_id": str(message.get("tool_call_id") or ""),
                            "content": _text(message.get("content"), 200000) or "{}",
                            "is_error": bool(message.get("is_error")),
                        }
                    ],
                )
            else:
                append("user", [{"type": "text", "text": _text(message.get("content"), 200000)}])
        return result

    # ---- Gemini ----

    def _chat_gemini(
        self,
        connection: dict[str, Any],
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
        reasoning_effort: str = "",
    ) -> dict[str, Any]:
        model = _text(connection.get("model"), 200)
        if not model:
            raise AiGatewayError("未配置 Gemini 模型")
        if model.startswith("models/"):
            model = model[len("models/") :]
        url = _merge_url(
            str(connection.get("base_url") or ""),
            f"/models/{quote(model, safe='')}:generateContent",
        )
        body: dict[str, Any] = {
            "contents": self._gemini_contents(messages),
            "generationConfig": {"maxOutputTokens": max(64, min(32000, int(max_tokens)))},
        }
        level = _reasoning_level(reasoning_effort)
        if level and _supports_gemini_thinking(model):
            budget = {"low": 1024, "high": 8192, "max": 24576}[level]
            body["generationConfig"]["thinkingConfig"] = {"thinkingBudget": budget}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        gemini_tools = _gemini_tools(tools)
        if gemini_tools:
            body["tools"] = gemini_tools
            body["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}
        payload = self._post_json(url, body, _headers(connection, "gemini"))
        candidates = payload.get("candidates")
        candidate = candidates[0] if isinstance(candidates, list) and candidates else {}
        content = candidate.get("content") if isinstance(candidate, dict) else {}
        parts = content.get("parts") if isinstance(content, dict) else []
        text_parts: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        if isinstance(parts, list):
            for part in parts:
                if not isinstance(part, dict):
                    continue
                if isinstance(part.get("text"), str):
                    text_parts.append(part["text"])
                function_call = part.get("functionCall")
                if isinstance(function_call, dict):
                    arguments = function_call.get("args")
                    if isinstance(arguments, str):
                        arguments = parse_tool_arguments(arguments)
                    tool_calls.append(
                        {
                            "id": f"gemini_call_{len(tool_calls)}",
                            "name": str(function_call.get("name") or ""),
                            "arguments": arguments if isinstance(arguments, dict) else {},
                        }
                    )
        usage = payload.get("usageMetadata") if isinstance(payload.get("usageMetadata"), dict) else {}
        return {
            "text": "".join(text_parts),
            "tool_calls": tool_calls,
            "finish_reason": _text(candidate.get("finishReason") if isinstance(candidate, dict) else "", 60),
            "usage": {
                "input_tokens": _as_int(usage.get("promptTokenCount")),
                "output_tokens": _as_int(usage.get("candidatesTokenCount")),
                "total_tokens": _as_int(usage.get("totalTokenCount")),
            },
        }

    def _gemini_contents(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []

        def append(role: str, parts: list[dict[str, Any]]) -> None:
            if not parts:
                return
            if result and result[-1].get("role") == role:
                result[-1]["parts"].extend(parts)
            else:
                result.append({"role": role, "parts": parts})

        for message in messages:
            role = _text(message.get("role"), 20)
            if role == "assistant":
                parts: list[dict[str, Any]] = []
                text = _text(message.get("content"), 200000)
                if text:
                    parts.append({"text": text})
                for call in message.get("tool_calls") or []:
                    if not isinstance(call, dict):
                        continue
                    parts.append(
                        {
                            "functionCall": {
                                "name": str(call.get("name") or ""),
                                "args": call.get("arguments") if isinstance(call.get("arguments"), dict) else {},
                            }
                        }
                    )
                append("model", parts)
            elif role == "tool":
                append(
                    "user",
                    [
                        {
                            "functionResponse": {
                                "name": str(message.get("name") or ""),
                                "response": {"result": _text(message.get("content"), 200000) or "{}"},
                            }
                        }
                    ],
                )
            else:
                append("user", [{"text": _text(message.get("content"), 200000)}])
        return result

    # ---- 模型列表 ----

    @staticmethod
    def _openai_models(payload: Any) -> list[dict[str, str]]:
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, list):
            data = payload if isinstance(payload, list) else []
        models: list[dict[str, str]] = []
        for item in data:
            if isinstance(item, str):
                models.append({"id": item, "label": item})
            elif isinstance(item, dict):
                model_id = _text(item.get("id") or item.get("name"), 200)
                if model_id:
                    models.append({"id": model_id, "label": _text(item.get("name"), 200) or model_id})
        return sorted(models, key=lambda item: item["id"].lower())

    @staticmethod
    def _anthropic_models(payload: Any) -> list[dict[str, str]]:
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, list):
            data = []
        models: list[dict[str, str]] = []
        for item in data:
            if isinstance(item, dict):
                model_id = _text(item.get("id"), 200)
                if model_id:
                    models.append({"id": model_id, "label": _text(item.get("display_name"), 200) or model_id})
        return sorted(models, key=lambda item: item["id"].lower())

    @staticmethod
    def _gemini_models(payload: Any) -> list[dict[str, str]]:
        data = payload.get("models") if isinstance(payload, dict) else None
        if not isinstance(data, list):
            data = []
        models: list[dict[str, str]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            methods = item.get("supportedGenerationMethods")
            if isinstance(methods, list) and "generateContent" not in methods:
                continue
            name = _text(item.get("name"), 300).removeprefix("models/")
            if name:
                models.append({"id": name, "label": _text(item.get("displayName"), 200) or name})
        return sorted(models, key=lambda item: item["id"].lower())

    # ---- 余额解析 ----

    def _parse_balance(self, endpoint: dict[str, Any], payload: Any) -> dict[str, Any]:
        parser = str(endpoint.get("parser") or "")
        if parser == "deepseek":
            return self._balance_deepseek(payload)
        if parser == "moonshot":
            return self._balance_moonshot(payload)
        if parser == "siliconflow":
            return self._balance_siliconflow(payload)
        if parser == "openrouter":
            return self._balance_openrouter(payload)
        return self._balance_generic(payload, str(endpoint.get("path") or ""))

    @staticmethod
    def _balance_result(
        *,
        remaining: float | None,
        total: float | None = None,
        used: float | None = None,
        currency: str = "",
        message: str = "",
        ok: bool = True,
    ) -> dict[str, Any]:
        return {
            "ok": ok,
            "supported": True,
            "remaining": remaining,
            "total": total,
            "used": used,
            "currency": currency,
            "message": message,
        }

    def _balance_deepseek(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            return self._balance_result(remaining=None, ok=False, message="余额响应格式无法识别")
        infos = payload.get("balance_infos")
        first = infos[0] if isinstance(infos, list) and infos and isinstance(infos[0], dict) else {}
        remaining = _as_float(first.get("total_balance"))
        if remaining is None:
            return self._balance_result(remaining=None, ok=False, message="余额响应缺少 total_balance")
        available = payload.get("is_available")
        return self._balance_result(
            remaining=remaining,
            currency=_text(first.get("currency"), 8) or "CNY",
            message="" if available is not False else "账户余额不足，API 可能不可用",
        )

    def _balance_moonshot(self, payload: Any) -> dict[str, Any]:
        data = payload.get("data") if isinstance(payload, dict) else {}
        data = data if isinstance(data, dict) else {}
        remaining = _as_float(data.get("available_balance"))
        if remaining is None:
            remaining = _as_float(data.get("balance"))
        if remaining is None:
            return self._balance_result(remaining=None, ok=False, message="余额响应缺少 available_balance")
        return self._balance_result(remaining=remaining, currency="CNY")

    def _balance_siliconflow(self, payload: Any) -> dict[str, Any]:
        data = payload.get("data") if isinstance(payload, dict) else {}
        data = data if isinstance(data, dict) else {}
        remaining = _as_float(data.get("totalBalance"))
        if remaining is None:
            remaining = _as_float(data.get("balance"))
        if remaining is None:
            return self._balance_result(remaining=None, ok=False, message="余额响应缺少 totalBalance")
        return self._balance_result(
            remaining=remaining,
            currency="CNY",
        )

    def _balance_openrouter(self, payload: Any) -> dict[str, Any]:
        data = payload.get("data") if isinstance(payload, dict) else {}
        data = data if isinstance(data, dict) else {}
        total = _as_float(data.get("total_credits"))
        used = _as_float(data.get("total_usage"))
        if total is None:
            return self._balance_result(remaining=None, ok=False, message="余额响应缺少 total_credits")
        remaining = round(total - (used or 0.0), 6)
        return self._balance_result(remaining=remaining, total=total, used=used, currency="USD")

    def _balance_generic(self, payload: Any, path: str) -> dict[str, Any]:
        value: Any = payload
        if path:
            for part in path.replace("[", ".").replace("]", "").split("."):
                if not part:
                    continue
                if isinstance(value, dict):
                    value = value.get(part)
                elif isinstance(value, list) and part.isdigit():
                    index = int(part)
                    value = value[index] if 0 <= index < len(value) else None
                else:
                    value = None
                if value is None:
                    break
        if isinstance(value, dict):
            remaining = _as_float(value.get("remaining", value.get("balance", value.get("total"))))
            return self._balance_result(
                remaining=remaining,
                total=_as_float(value.get("total")),
                used=_as_float(value.get("used")),
                currency=_text(value.get("currency"), 8),
                ok=remaining is not None,
                message="" if remaining is not None else "余额字段不是数字",
            )
        remaining = _as_float(value)
        return self._balance_result(
            remaining=remaining,
            ok=remaining is not None,
            message="" if remaining is not None else "未能从响应中解析余额，请检查字段路径",
        )

    # ---- HTTP ----

    def _get_json(self, url: str, headers: dict[str, str]) -> Any:
        try:
            response = self._client.get(url, headers=headers, timeout=45.0)
        except httpx.HTTPError as exc:
            raise AiGatewayError(f"网络请求失败：{exc}") from exc
        return self._response_json(response)

    def _post_json(self, url: str, body: dict[str, Any], headers: dict[str, str]) -> Any:
        try:
            response = self._client.post(url, headers=headers, json=body, timeout=300.0)
        except httpx.HTTPError as exc:
            raise AiGatewayError(f"网络请求失败：{exc}") from exc
        return self._response_json(response)

    def _response_json(self, response: httpx.Response) -> Any:
        payload = self._json(response)
        if response.status_code < 200 or response.status_code >= 300:
            detail = _unwrap_error(payload, response.text)
            if response.status_code == 401:
                raise AiGatewayError("API Key 无效或已过期（HTTP 401）", status=401, detail=detail)
            if response.status_code == 403:
                raise AiGatewayError(f"没有访问权限（HTTP 403）：{detail}", status=403, detail=detail)
            if response.status_code == 429:
                raise AiGatewayError(f"请求过于频繁或额度不足（HTTP 429）：{detail}", status=429, detail=detail)
            raise AiGatewayError(f"模型请求失败（HTTP {response.status_code}）：{detail}", status=response.status_code, detail=detail)
        return payload

    @staticmethod
    def _json(response: httpx.Response) -> Any:
        try:
            return response.json()
        except (json.JSONDecodeError, ValueError):
            return {"message": (response.text or "")[:800]}
