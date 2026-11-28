"""RVC 运行环境依赖预检。

用户侧最常见的一类失败是「升级了程序，但没重装 RVC 环境」：
子进程报 ``No module named 'faiss'`` / ``numpy``，而这时人声分离已经跑了几分钟。
这里验证：缺失依赖能被提前探测到，并且错误信息带上可执行的修复命令。
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from application.conversion_service import ConversionService
from infrastructure import rvc_engine


def _fake_venv(tmp_path: Path) -> Path:
    python = tmp_path / ".venv-rvc" / "Scripts" / "python.exe"
    python.parent.mkdir(parents=True, exist_ok=True)
    python.write_bytes(b"x")
    return python


def _fake_engine_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    python = _fake_venv(tmp_path)
    worker = tmp_path / "rvc_worker.py"
    worker.write_text("# worker", encoding="utf-8")
    monkeypatch.setattr(rvc_engine.config, "RVC_PYTHON", python)
    monkeypatch.setattr(rvc_engine.config, "RVC_DIRECTML_PYTHON", None)
    monkeypatch.setattr(rvc_engine.config, "RVC_WORKER", worker)
    monkeypatch.setattr(rvc_engine.config, "subprocess_no_window", lambda: {})
    return python


def test_probe_missing_rvc_modules_parses_probe_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    python = _fake_venv(tmp_path)
    calls: list[list[str]] = []
    envs: list[dict[str, str]] = []

    def fake_run(cmd, **kwargs):  # noqa: ANN001, ANN202
        calls.append(list(cmd))
        envs.append(dict(kwargs.get("env") or {}))
        return SimpleNamespace(
            returncode=0,
            stdout="XB_RVC_IMPORTS " + json.dumps(["faiss", "numpy"]) + "\n",
            stderr="",
        )

    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "app"))
    monkeypatch.setattr(rvc_engine.subprocess, "run", fake_run)
    monkeypatch.setattr(rvc_engine, "_import_probe_cache", {})

    assert rvc_engine.probe_missing_rvc_modules(python) == ("faiss", "numpy")
    # 同一环境签名命中缓存，不重复起子进程。
    assert rvc_engine.probe_missing_rvc_modules(python) == ("faiss", "numpy")
    assert len(calls) == 1
    assert "find_spec" in calls[0][2]
    # 父进程 PYTHONPATH 不能掩盖 RVC 环境里缺失的依赖。
    assert "PYTHONPATH" not in envs[0]
    assert "PYTHONHOME" not in envs[0]


def test_probe_missing_rvc_modules_ignores_unknown_names(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    python = _fake_venv(tmp_path)
    monkeypatch.setattr(
        rvc_engine.subprocess,
        "run",
        lambda *_a, **_k: SimpleNamespace(
            returncode=0,
            stdout="XB_RVC_IMPORTS " + json.dumps(["faiss", "some_other_module"]) + "\n",
            stderr="",
        ),
    )
    monkeypatch.setattr(rvc_engine, "_import_probe_cache", {})

    assert rvc_engine.probe_missing_rvc_modules(python) == ("faiss",)


def test_probe_missing_rvc_modules_survives_broken_interpreter(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    python = _fake_venv(tmp_path)

    def boom(*_args, **_kwargs):  # noqa: ANN002, ANN003, ANN202
        raise OSError("not a valid Win32 application")

    monkeypatch.setattr(rvc_engine.subprocess, "run", boom)
    monkeypatch.setattr(rvc_engine, "_import_probe_cache", {})

    # 探测失败不应阻断推理：交给 worker 报真实错误。
    assert rvc_engine.probe_missing_rvc_modules(python) == ()


def test_readiness_issue_reports_missing_packages_with_repair_command(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_engine_environment(monkeypatch, tmp_path)
    monkeypatch.setattr(
        rvc_engine,
        "probe_missing_rvc_modules",
        lambda _python: ("faiss", "numpy"),
    )

    issue = rvc_engine.RvcEngine().readiness_issue("cpu")

    assert "faiss-cpu" in issue
    assert "numpy" in issue
    assert "setup_env.bat --only rvc" in issue


def test_readiness_issue_is_empty_for_ready_runtime(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_engine_environment(monkeypatch, tmp_path)
    monkeypatch.setattr(rvc_engine, "probe_missing_rvc_modules", lambda _python: ())

    assert rvc_engine.RvcEngine().readiness_issue("cpu") == ""


def test_infer_fails_before_worker_when_runtime_deps_are_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_engine_environment(monkeypatch, tmp_path)
    monkeypatch.setattr(rvc_engine, "probe_missing_rvc_modules", lambda _python: ("faiss",))
    model = tmp_path / "voice.pth"
    model.write_bytes(b"x")
    vocals = tmp_path / "vocals.wav"
    vocals.write_bytes(b"x")
    called: list[object] = []

    def fail_worker(*_args, **_kwargs):  # noqa: ANN002, ANN003, ANN202
        called.append(True)
        raise AssertionError("缺少依赖时不应启动推理子进程")

    engine = rvc_engine.RvcEngine()
    monkeypatch.setattr(engine, "_run_worker", fail_worker)
    params = SimpleNamespace(device="cpu", rvc_version="v2")

    with pytest.raises(RuntimeError, match="faiss-cpu"):
        engine.infer(
            {"main_model_path": str(model)},
            vocals,
            tmp_path / "out.wav",
            params,
            10.0,
        )
    assert called == []


def test_error_tail_translates_missing_module_into_repair_hint() -> None:
    message = rvc_engine.RvcEngine._error_tail(
        "RVC_ERR 官方 RVC 推理栈加载失败: No module named 'faiss'\n"
        "---- 子进程退出码 ----\n1\n",
        "",
    )

    assert "No module named 'faiss'" in message
    assert "faiss-cpu" in message
    assert "setup_env.bat --only rvc" in message


def test_error_tail_translates_missing_numpy_from_stderr() -> None:
    message = rvc_engine.RvcEngine._error_tail(
        "",
        "ModuleNotFoundError: No module named 'numpy'",
    )

    assert "numpy" in message
    assert "setup_env.bat --only rvc" in message


def test_error_tail_explains_broken_dll_dependency() -> None:
    message = rvc_engine.RvcEngine._error_tail(
        "RVC_ERR 官方 RVC 推理栈加载失败: DLL load failed while importing _swigfaiss: "
        "找不到指定的模块。",
        "",
    )

    assert "DLL" in message
    assert "setup_env.bat --only rvc" in message


def test_conversion_service_preflight_aborts_before_separation() -> None:
    engine = SimpleNamespace(readiness_issue=lambda _device: "RVC 运行环境缺少依赖：faiss-cpu")

    with pytest.raises(RuntimeError, match="faiss-cpu"):
        ConversionService._ensure_engine_ready(engine, "cpu")


def test_conversion_service_preflight_ignores_engines_without_probe() -> None:
    # so-vits / seedvc 等引擎没有 readiness_issue：预检不应报错。
    ConversionService._ensure_engine_ready(SimpleNamespace(), "cpu")


def test_rvc_repair_hint_points_to_setup_env_rvc_step() -> None:
    assert rvc_engine.RVC_REPAIR_HINT.strip()
    assert "setup_env.bat --only rvc" in rvc_engine.RVC_REPAIR_HINT
