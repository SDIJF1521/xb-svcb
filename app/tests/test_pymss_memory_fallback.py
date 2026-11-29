"""PyMSS CPU 内存不足（DefaultCPUAllocator）的降级重试与错误可读性。

用户日志里 bs_roformer 默认 ``chunk_size=960000`` 会一次性申请约 1.4GB，
低内存机器直接失败；PyMSS 只在内部 logger 里警告，父进程原先只能看到
tqdm 进度条。这里覆盖：识别 OOM、自动降分块重试、错误信息提取关键行。
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import config
from infrastructure import pymss_tool, pymss_worker
from infrastructure.pymss_tool import PymssTool

OOM_LINE = (
    "15:41:40 | WAR | .venv-pymss\\Lib\\site-packages\\pymss\\separator.py:1472 | "
    "Cannot separate track: E:\\XB-SVCB\\works\\wrk_1\\source.wav, error: "
    "[enforce fail at alloc_cpu.cpp:116] data. DefaultCPUAllocator: not enough memory: "
    "you tried to allocate 1429241856 bytes."
)


def test_error_tail_prefers_real_error_over_progress_bars() -> None:
    stderr = "\n".join(
        [
            "15:41:40 | INF | .venv-pymss\\Lib\\site-packages\\pymss\\separator.py:1430 | "
            "Input_file: E:\\song.wav, Total files found: 1, Use sample rate: 44100",
            "",
            OOM_LINE,
            "",
            "Total progress:   0%|          | 0/1 [00:01<?, ?it/s, track=source.wav]",
        ]
    )
    stdout = "PYMSS_RUNTIME backend=cpu device=cpu gradients=off matmul=default tf32=default cpu_threads=8"

    message = PymssTool._error_tail(stdout, stderr)

    assert "not enough memory" in message
    assert "内存不足" in message
    assert "Total progress" not in message
    assert "it/s" not in message


def test_error_tail_strips_ansi_and_reports_exception() -> None:
    stderr = (
        "\x1b[31m15:41:40 | ERR | x.py:1 | RuntimeError: PyMSS 未生成有效人声音轨\x1b[0m\n"
        "Total progress:  50%|#####     | 1/2 [00:01<00:01,  1.0it/s]\n"
        "Traceback (most recent call last):\n"
        "RuntimeError: PyMSS 未生成有效人声音轨（输出为空或近似静音）"
    )

    message = PymssTool._error_tail("", stderr)

    assert "\x1b" not in message
    assert "RuntimeError" in message
    assert "未生成有效人声音轨" in message


def test_output_resolved_cpu_detection() -> None:
    assert PymssTool._output_resolved_cpu("PYMSS_RUNTIME backend=cpu device=cpu", "")
    assert PymssTool._output_resolved_cpu("", "Using device: cpu, device_ids: [0]")
    assert not PymssTool._output_resolved_cpu("PYMSS_RUNTIME backend=cuda device=cuda:0", "")


def test_format_attempt_errors_dedupes_identical_tails() -> None:
    same = [("auto", "not enough memory"), ("cpu", "not enough memory")]
    assert PymssTool._format_attempt_errors(same) == "not enough memory"

    different = [("auto", "CUDA out of memory"), ("cpu", "not enough memory")]
    text = PymssTool._format_attempt_errors(different)
    assert "自动设备" in text and "CPU" in text
    assert "CUDA out of memory" in text and "not enough memory" in text


def test_memory_params_step_down_chunk_size() -> None:
    first = pymss_worker._next_memory_params("bs_roformer_hyperace", {})
    assert first is not None
    assert first["chunk_size"] == 485100
    assert first["batch_size"] == 1
    assert first["stem_batch_size"] == 1

    second = pymss_worker._next_memory_params("bs_roformer_hyperace", first)
    assert second is not None
    assert second["chunk_size"] == 264600

    third = pymss_worker._next_memory_params("bs_roformer_hyperace", second)
    assert third is not None
    assert third["chunk_size"] == 176400

    assert pymss_worker._next_memory_params("bs_roformer_hyperace", third) is None


def test_memory_params_only_batch_for_vr_models() -> None:
    first = pymss_worker._next_memory_params("vr_deecho_dereverb", {})
    assert first == {"batch_size": 1}
    assert pymss_worker._next_memory_params("vr_deecho_dereverb", first) is None


def test_base_inference_params_honours_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XB_PYMSS_CHUNK_SIZE", "264600")
    monkeypatch.setenv("XB_PYMSS_BATCH_SIZE", "1")

    params = pymss_worker._base_inference_params()

    assert params["chunk_size"] == 264600
    assert params["batch_size"] == 1
    assert params["normalize"] is False


def test_separate_skips_redundant_cpu_retry_after_auto_resolved_cpu(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    tool = _patched_tool(monkeypatch, tmp_path)
    calls: list[list[str]] = []

    def fake_run(command, **_kwargs):  # noqa: ANN001, ANN202
        calls.append(list(command))
        return SimpleNamespace(
            returncode=1,
            stdout="PYMSS_RUNTIME backend=cpu device=cpu",
            stderr=OOM_LINE,
        )

    monkeypatch.setattr(pymss_tool.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError) as excinfo:
        tool.separate(_input_file(tmp_path), tmp_path / "out", "demo.ckpt", "auto")

    assert len(calls) == 1
    assert calls[0][calls[0].index("--device") + 1] == "auto"
    assert "not enough memory" in str(excinfo.value)
    assert "内存不足" in str(excinfo.value)


def test_separate_reports_both_attempts_when_auto_was_gpu(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    tool = _patched_tool(monkeypatch, tmp_path)
    calls: list[list[str]] = []

    def fake_run(command, **_kwargs):  # noqa: ANN001, ANN202
        calls.append(list(command))
        device = command[command.index("--device") + 1]
        if device == "auto":
            return SimpleNamespace(
                returncode=1,
                stdout="PYMSS_RUNTIME backend=cuda device=cuda:0",
                stderr="RuntimeError: CUDA out of memory",
            )
        return SimpleNamespace(returncode=1, stdout="", stderr=OOM_LINE)

    monkeypatch.setattr(pymss_tool.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError) as excinfo:
        tool.separate(_input_file(tmp_path), tmp_path / "out", "demo.ckpt", "auto")

    assert len(calls) == 2
    message = str(excinfo.value)
    assert "CUDA out of memory" in message
    assert "not enough memory" in message


def _input_file(tmp_path: Path) -> Path:
    source = tmp_path / "source.wav"
    source.write_bytes(b"RIFF")
    return source


def _patched_tool(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> PymssTool:
    python = tmp_path / "python.exe"
    worker = tmp_path / "pymss_worker.py"
    model_dir = tmp_path / "models"
    for path in (python, worker):
        path.write_bytes(b"x")
    model_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(config, "PYMSS_PYTHON", python)
    monkeypatch.setattr(config, "PYMSS_WORKER", worker)
    monkeypatch.setattr(config, "PYMSS_MODEL_DIR", model_dir)
    monkeypatch.setattr(config, "pymss_environment_ready", lambda: True)
    monkeypatch.setattr(config, "subprocess_no_window", lambda: {})
    monkeypatch.setattr(
        PymssTool,
        "_resolve_model",
        lambda self, model, purpose: (  # noqa: ARG005, ANN001
            "demo.ckpt",
            {"name": "demo.ckpt", "target_stem": "vocals"},
            "vocal_separation",
        ),
    )
    return PymssTool()


def test_worker_retries_with_smaller_chunk_on_oom(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """worker 端到端：第一次 OOM → 清空输出 → 用更小 chunk 重试成功。"""
    created: list[dict[str, object]] = []

    class FakeSeparator:
        model_type = "bs_roformer_hyperace"

        def __init__(self, params: dict[str, object], out_dir: Path) -> None:
            self.params = params
            self.out_dir = out_dir
            self.config = SimpleNamespace(
                training={"instruments": ["vocals", "instrumental"], "target_instrument": "vocals"}
            )

        def process_folder(self, _source: str) -> list[str]:
            if int(self.params.get("chunk_size") or 960000) > 485100:
                logging.getLogger("logger").warning(
                    "Cannot separate track: x.wav, error: DefaultCPUAllocator: not enough memory"
                )
                return []
            self.out_dir.mkdir(parents=True, exist_ok=True)
            (self.out_dir / "vocals.wav").write_bytes(b"v")
            (self.out_dir / "instrumental.wav").write_bytes(b"i")
            return ["x.wav"]

        def close(self) -> None:
            return None

    def fake_from_model_name(_name, **kwargs):  # noqa: ANN001, ANN202
        created.append(dict(kwargs.get("inference_params") or {}))
        return FakeSeparator(dict(kwargs.get("inference_params") or {}), Path(kwargs["store_dirs"]))

    fake_pymss = SimpleNamespace(
        MSSeparator=SimpleNamespace(from_model_name=staticmethod(fake_from_model_name)),
        download_model=lambda *_a, **_k: {},
    )
    monkeypatch.setitem(sys.modules, "pymss", fake_pymss)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(device=lambda name: name))
    monkeypatch.setattr(
        pymss_worker,
        "ResolvedDevice",
        lambda device, backend, label: SimpleNamespace(device=device, backend=backend),
    )
    monkeypatch.setattr(
        pymss_worker,
        "configure_torch_inference",
        lambda _torch, _device: SimpleNamespace(summary="backend=cpu device=cpu"),
    )
    monkeypatch.setattr(pymss_worker, "_resolve_device", lambda _requested: ("cpu", "cpu"))
    monkeypatch.setattr(pymss_worker, "_audio_stats", lambda _path: (0.1, 0.1, 100))

    source = tmp_path / "source.wav"
    source.write_bytes(b"RIFF")
    out_dir = tmp_path / "out"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pymss_worker.py",
            "--model", "demo.ckpt",
            "--model-dir", str(tmp_path / "models"),
            "--input", str(source),
            "--out-dir", str(out_dir),
            "--device", "cpu",
            "--purpose", "vocal_separation",
        ],
    )

    assert pymss_worker.main() == 0

    assert len(created) == 2, created
    assert "chunk_size" not in created[0]
    assert created[1]["chunk_size"] == 485100
    assert created[1]["batch_size"] == 1
    payload = json.loads((out_dir / "pymss_result.json").read_text(encoding="utf-8"))
    assert Path(payload["vocals"]).is_file()
