"""AI 网关与密钥保护单测。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from domain.ai_providers import normalize_connection  # noqa: E402
from infrastructure.ai_gateway import AiGateway, AiGatewayError  # noqa: E402
from infrastructure.secret_codec import SecretCodec  # noqa: E402


def gateway(handler) -> AiGateway:
    return AiGateway(client=httpx.Client(transport=httpx.MockTransport(handler)))


def deepseek_connection(**extra):
    connection = normalize_connection({"provider": "deepseek", "model": "deepseek-chat"})
    connection["api_key"] = "sk-test"
    connection.update(extra)
    return connection


def test_openai_chat_parses_tool_calls_and_usage() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "先看看工程。",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "get_editor_state",
                                        "arguments": '{"include_clips": true}',
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
            },
        )

    result = gateway(handler).chat(
        deepseek_connection(),
        "system prompt",
        [{"role": "user", "content": "帮我处理人声"}],
        [{"name": "get_editor_state", "description": "读取工程", "parameters": {"type": "object"}}],
    )
    assert seen["url"].endswith("/chat/completions")
    assert seen["auth"] == "Bearer sk-test"
    assert seen["body"]["messages"][0] == {"role": "system", "content": "system prompt"}
    assert result["text"] == "先看看工程。"
    assert result["tool_calls"][0]["name"] == "get_editor_state"
    assert result["tool_calls"][0]["arguments"] == {"include_clips": True}
    assert result["usage"] == {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}


def test_anthropic_converts_messages_and_tools() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-api-key")
        seen["version"] = request.headers.get("anthropic-version")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "content": [
                    {"type": "text", "text": "我来调参。"},
                    {"type": "tool_use", "id": "toolu_1", "name": "apply_editor_commands", "input": {"commands": []}},
                ],
                "stop_reason": "tool_use",
                "usage": {"input_tokens": 30, "output_tokens": 10},
            },
        )

    connection = normalize_connection(
        {"provider": "anthropic", "model": "claude-sonnet-4-5"}
    )
    connection["api_key"] = "sk-ant"
    result = gateway(handler).chat(
        connection,
        "system",
        [
            {"role": "user", "content": "加压缩"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"id": "call_1", "name": "get_editor_state", "arguments": {}}],
            },
            {"role": "tool", "tool_call_id": "call_1", "name": "get_editor_state", "content": "{}"},
        ],
        [{"name": "get_editor_state", "description": "读取工程", "parameters": {"type": "object"}}],
    )
    assert seen["url"].endswith("/v1/messages")
    assert seen["key"] == "sk-ant"
    assert seen["version"] == "2023-06-01"
    assert seen["body"]["system"] == "system"
    messages = seen["body"]["messages"]
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["content"][0]["type"] == "tool_use"
    assert messages[2]["role"] == "user"
    assert messages[2]["content"][0]["type"] == "tool_result"
    assert seen["body"]["tools"][0]["input_schema"] == {"type": "object"}
    assert result["tool_calls"][0]["arguments"] == {"commands": []}
    assert result["usage"]["total_tokens"] == 40


def test_gemini_converts_schema_and_function_calls() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "好的"},
                                {"functionCall": {"name": "apply_editor_commands", "args": {"commands": [{"action": "update_track"}]}}},
                            ]
                        },
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 12,
                    "candidatesTokenCount": 7,
                    "totalTokenCount": 19,
                },
            },
        )

    connection = normalize_connection(
        {"provider": "google", "model": "gemini-2.5-pro"}
    )
    connection["api_key"] = "AIza-test"
    result = gateway(handler).chat(
        connection,
        "system",
        [
            {"role": "user", "content": "加压缩"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "x", "name": "get_editor_state", "arguments": {}}]},
            {"role": "tool", "tool_call_id": "x", "name": "get_editor_state", "content": "{}"},
        ],
        [
            {
                "name": "apply_editor_commands",
                "description": "编辑",
                "parameters": {
                    "type": "object",
                    "properties": {"commands": {"type": "array", "items": {"type": "object"}}},
                    "additionalProperties": False,
                },
            }
        ],
    )
    assert "models/gemini-2.5-pro:generateContent" in seen["url"]
    assert seen["key"] == "AIza-test"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "system"
    assert seen["body"]["tools"][0]["functionDeclarations"][0]["parameters"]["type"] == "OBJECT"
    assert "additionalProperties" not in seen["body"]["tools"][0]["functionDeclarations"][0]["parameters"]
    contents = seen["body"]["contents"]
    assert contents[1]["role"] == "model"
    assert contents[1]["parts"][0]["functionCall"]["name"] == "get_editor_state"
    assert contents[2]["parts"][0]["functionResponse"]["name"] == "get_editor_state"
    assert result["tool_calls"][0]["arguments"]["commands"][0]["action"] == "update_track"
    assert result["usage"]["total_tokens"] == 19


def test_openai_invalid_tool_json_is_flagged_for_retry() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {"id": "call_bad", "function": {"name": "apply_editor_commands", "arguments": "{oops"}}
                            ]
                        }
                    }
                ]
            },
        )

    result = gateway(handler).chat(deepseek_connection(), "", [{"role": "user", "content": "x"}], [])
    assert "__invalid_json__" in result["tool_calls"][0]["arguments"]


def test_openai_401_error_is_readable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "invalid api key"}})

    with pytest.raises(AiGatewayError) as exc:
        gateway(handler).chat(deepseek_connection(), "", [{"role": "user", "content": "x"}], [])
    assert exc.value.status == 401
    assert "API Key" in str(exc.value)


def test_balance_deepseek() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.deepseek.com/user/balance"
        return httpx.Response(
            200,
            json={
                "is_available": True,
                "balance_infos": [
                    {"currency": "CNY", "total_balance": "88.50", "granted_balance": "0", "topped_up_balance": "88.50"}
                ],
            },
        )

    result = gateway(handler).probe_balance(deepseek_connection())
    assert result["ok"] and result["supported"]
    assert result["remaining"] == 88.5
    assert result["currency"] == "CNY"


def test_balance_moonshot_siliconflow_openrouter_and_generic() -> None:
    responses = {
        "https://api.moonshot.cn/v1/users/me/balance": {"data": {"available_balance": 12.3}},
        "https://api.siliconflow.cn/v1/user/info": {"data": {"totalBalance": "9.5", "chargeBalance": "1"}},
        "https://openrouter.ai/api/v1/credits": {"data": {"total_credits": 20, "total_usage": 5}},
        "https://relay.example.com/api/balance": {"data": {"remaining": 7}},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=responses[str(request.url)])

    client = gateway(handler)
    moonshot = normalize_connection({"provider": "moonshot"})
    moonshot["api_key"] = "k"
    assert client.probe_balance(moonshot)["remaining"] == 12.3
    silicon = normalize_connection({"provider": "siliconflow"})
    silicon["api_key"] = "k"
    assert client.probe_balance(silicon)["remaining"] == 9.5
    openrouter = normalize_connection({"provider": "openrouter"})
    openrouter["api_key"] = "k"
    assert client.probe_balance(openrouter)["remaining"] == 15
    generic = client.probe_balance(
        normalize_connection(
            {
                "provider": "custom",
                "base_url": "https://relay.example.com/v1",
                "balance_url": "https://relay.example.com/api/balance",
                "balance_path": "data.remaining",
            }
        )
    )
    assert generic["remaining"] == 7


def test_balance_unsupported_provider_and_http_error() -> None:
    result = gateway(lambda request: httpx.Response(200, json={})).probe_balance(
        normalize_connection({"provider": "openai"})
    )
    assert result["ok"] and result["supported"] is False

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"message": "management key required"}})

    openrouter = normalize_connection({"provider": "openrouter"})
    openrouter["api_key"] = "k"
    result = gateway(handler).probe_balance(openrouter)
    assert result["ok"] is False
    assert result["status"] == 403
    assert "management" in result["message"]


def test_list_models_openai_and_gemini() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "generativelanguage" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "models/gemini-2.5-pro", "displayName": "Gemini 2.5 Pro", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/embedding-1", "supportedGenerationMethods": ["embedContent"]},
                    ]
                },
            )
        return httpx.Response(200, json={"data": [{"id": "deepseek-chat"}, {"id": "deepseek-reasoner"}]})

    client = gateway(handler)
    models = client.list_models(deepseek_connection())
    assert [item["id"] for item in models["models"]] == ["deepseek-chat", "deepseek-reasoner"]
    gemini = normalize_connection({"provider": "google"})
    gemini["api_key"] = "k"
    gemini_models = client.list_models(gemini)
    assert [item["id"] for item in gemini_models["models"]] == ["gemini-2.5-pro"]


def test_reasoning_effort_maps_to_provider_specific_fields() -> None:
    seen: dict[str, dict] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        host = request.url.host
        seen[host] = body
        if "anthropic" in host:
            return httpx.Response(
                200,
                json={"content": [{"type": "text", "text": "ok"}], "usage": {}},
            )
        if "generativelanguage" in host:
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "ok"}]}}]},
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "ok"}}], "usage": {}},
        )

    client = gateway(handler)

    openai = normalize_connection({"provider": "openai", "model": "o3-mini"})
    openai["api_key"] = "k"
    client.chat(openai, "s", [{"role": "user", "content": "u"}], [], reasoning_effort="max")
    assert seen["api.openai.com"]["reasoning_effort"] == "high"

    anthropic = normalize_connection({"provider": "anthropic", "model": "claude-sonnet-4-5"})
    anthropic["api_key"] = "k"
    client.chat(anthropic, "s", [{"role": "user", "content": "u"}], [], reasoning_effort="high")
    assert seen["api.anthropic.com"]["thinking"] == {"type": "enabled", "budget_tokens": 8192}
    assert seen["api.anthropic.com"]["max_tokens"] >= 9216

    gemini = normalize_connection({"provider": "google", "model": "gemini-2.5-pro"})
    gemini["api_key"] = "k"
    client.chat(gemini, "s", [{"role": "user", "content": "u"}], [], reasoning_effort="max")
    assert seen["generativelanguage.googleapis.com"]["generationConfig"]["thinkingConfig"] == {
        "thinkingBudget": 24576
    }


def test_deepseek_reasoning_effort_and_reasoning_content_round_trip() -> None:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        if len(seen) == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": "先读取工程。",
                                "reasoning_content": "需要先确认工程结构。",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {"name": "get_editor_state", "arguments": "{}"},
                                    }
                                ],
                            }
                        }
                    ],
                    "usage": {},
                },
            )
        return httpx.Response(200, json={"choices": [{"message": {"content": "完成"}}], "usage": {}})

    client = gateway(handler)
    connection = deepseek_connection()
    first = client.chat(
        connection,
        "s",
        [{"role": "user", "content": "u"}],
        [{"name": "get_editor_state", "description": "state", "parameters": {"type": "object"}}],
        reasoning_effort="max",
    )
    assert seen[0]["reasoning_effort"] == "max"
    assert seen[0]["thinking"] == {"type": "enabled"}
    assert first["reasoning"] == "需要先确认工程结构。"

    second_messages = [
        {"role": "user", "content": "u"},
        {"role": "assistant", "content": "先读取工程。", "reasoning": first["reasoning"], "tool_calls": first["tool_calls"]},
        {"role": "tool", "tool_call_id": "call_1", "name": "get_editor_state", "content": "{}"},
    ]
    client.chat(connection, "s", second_messages, [], reasoning_effort="high")
    assistant_payload = next(item for item in seen[1]["messages"] if item.get("role") == "assistant")
    assert assistant_payload["reasoning_content"] == "需要先确认工程结构。"


def test_reasoning_effort_is_ignored_for_non_reasoning_models() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}], "usage": {}})

    client = gateway(handler)
    connection = normalize_connection({"provider": "moonshot", "model": "moonshot-v1-8k"})
    connection["api_key"] = "k"
    client.chat(connection, "s", [{"role": "user", "content": "u"}], [], reasoning_effort="high")
    assert "reasoning_effort" not in seen["body"]


def test_secret_codec_roundtrip_and_masking() -> None:
    codec = SecretCodec()
    secret = "sk-very-secret-value"
    protected = codec.protect(secret)
    assert protected and secret not in protected
    assert codec.unprotect(protected) == secret
    assert codec.unprotect("legacy-plain-key") == "legacy-plain-key"
    assert codec.describe()["scheme"] in {"windows-dpapi-user", "base64-fallback"}


def test_parse_tool_arguments_repairs_common_model_output() -> None:
    from infrastructure.ai_gateway import parse_tool_arguments

    assert parse_tool_arguments({"a": 1}) == {"a": 1}
    assert parse_tool_arguments('{"a": 1}') == {"a": 1}
    # ```json 围栏 + 前后说明文字
    assert parse_tool_arguments('```json\n{"commands": []}\n```') == {"commands": []}
    assert parse_tool_arguments('好的，参数如下：{"volume": 0.8} 请执行') == {"volume": 0.8}
    # 尾逗号
    assert parse_tool_arguments('{"a": 1,}') == {"a": 1}
    # 完全解析不了时留给上层报错
    assert "__invalid_json__" in parse_tool_arguments("not json at all")


def test_gateway_uses_repaired_tool_arguments() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "function": {
                                        "name": "get_editor_state",
                                        "arguments": '```json\n{"include_clips": false}\n```',
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
                "usage": {},
            },
        )

    result = gateway(handler).chat(
        deepseek_connection(),
        "system",
        [{"role": "user", "content": "hi"}],
        [{"name": "get_editor_state", "description": "x", "parameters": {"type": "object"}}],
    )
    assert result["tool_calls"][0]["arguments"] == {"include_clips": False}
