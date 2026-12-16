from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import patch

import pytest

import config
from application.engine_manager_service import EngineManagerService
from application.system_service import SystemService
from domain.engines import ENGINE_COMPONENT_IDS, ENGINE_COMPONENTS_SETTING
from infrastructure.engine_manager import (
    _PAYLOAD_MARKERS,
    EngineEnvironmentManager,
    _parse_installer_env_text,
)
from infrastructure.engine_packages import EnginePackageError, EnginePackageStore


class _MemorySettings:
    """Tiny settings repository so these tests do not depend on pytest's tmp_path."""

    def __init__(self) -> None:
        self._values: dict[str, object] = {}

    def set_path(self, path: Path) -> None:  # pragma: no cover - protocol conformance
        raise AssertionError("not used")

    def get(self, key: str, default=None):
        return self._values.get(key, default)

    def set(self, key: str, value) -> None:
        self._values[key] = value


class _Tool:
    def __init__(self, available: bool, status: str = "未安装") -> None:
        self.available = available
        self._status = status

    def status(self) -> str:
        return self._status

    def version(self) -> str | None:
        return "test" if self.available else None


def _capabilities(*, svc_ok: bool = True) -> dict:
    runtime = {
        "ok": svc_ok,
        "preferred": "cpu",
        "backends": ["cpu"] if svc_ok else [],
        "devices": [],
    }
    return {
        "preferred": "cpu",
        "options": [],
        "frameworks": {
            "so-vits-svc": dict(runtime),
            "rvc": dict(runtime),
            "seed-vc": dict(runtime),
            "ddsp-svc": dict(runtime),
            "uvr": dict(runtime),
            "pymss": dict(runtime),
        },
    }


def test_system_status_hides_unselected_conversion_engines_and_probes_selected_only() -> None:
    settings = _MemorySettings()
    settings.set(ENGINE_COMPONENTS_SETTING, {"version": 1, "selected": ["svc"]})
    service = SystemService(
        ffmpeg=_Tool(True),
        uvr=_Tool(True, "已就绪"),
        svc=_Tool(True),
        rvc=_Tool(True),
        seedvc=_Tool(True),
        ddsp=_Tool(True),
        vocal_enhancement=_Tool(True),
        pymss=_Tool(True, "已就绪"),
        settings=settings,
    )
    with patch(
        "application.system_service.inference_device_capabilities",
        return_value=_capabilities(svc_ok=True),
    ) as capabilities:
        result = service.status()

    assert [tool["key"] for tool in result["tools"]] == [
        "uvr", "ffmpeg", "svc", "pymss", "vocal-enhancement",
    ]
    assert result["ready"] is True
    assert result["selected_components"] == ["svc"]
    assert result["selected_conversion_engines"] == ["svc"]
    # Selected conversion engines plus the always-probed installer components.
    assert capabilities.call_args.args[0] == ["so-vits-svc", "uvr", "pymss"]


def test_system_status_reports_not_ready_when_no_conversion_engine_selected() -> None:
    settings = _MemorySettings()
    settings.set(ENGINE_COMPONENTS_SETTING, {"version": 1, "selected": []})
    service = SystemService(
        ffmpeg=_Tool(True),
        uvr=_Tool(True, "已就绪"),
        svc=_Tool(True),
        pymss=_Tool(True, "已就绪"),
        vocal_enhancement=_Tool(True),
        settings=settings,
    )
    with patch(
        "application.system_service.inference_device_capabilities",
        return_value=_capabilities(),
    ):
        result = service.status()

    assert result["ready"] is False
    assert result["selected_conversion_engines"] == []
    # UVR / PyMSS / vocal enhancement stay outside Engine Manager and keep
    # being reported even when every conversion engine is deselected.
    assert [tool["key"] for tool in result["tools"]] == [
        "uvr", "ffmpeg", "pymss", "vocal-enhancement",
    ]


def test_default_selection_includes_all_conversion_components() -> None:
    settings = _MemorySettings()
    service = SystemService(
        ffmpeg=_Tool(True),
        uvr=_Tool(True, "已就绪"),
        svc=_Tool(True),
        settings=settings,
    )
    with patch(
        "application.system_service.inference_device_capabilities",
        return_value=_capabilities(),
    ):
        result = service.status()

    assert result["selected_components"] == ["svc", "rvc", "seedvc", "ddsp"]
    assert "uvr" in [tool["key"] for tool in result["tools"]]


class _FakeEngineManager:
    def __init__(self) -> None:
        self.installed = {"svc"}
        self.installs: list[str] = []
        self.uninstalled: list[str] = []
        self.reconciled: list[str] = []

    def describe(self) -> dict:
        return {
            "layout": "isolated",
            "components": [
                {
                    "id": component_id,
                    "kind": "conversion",
                    "name": component_id.upper(),
                    "installed": component_id in self.installed,
                }
                for component_id in ("svc", "rvc", "seedvc", "ddsp")
            ],
            "runtime_groups": [],
        }

    def install(self, component: str, on_progress=None) -> dict:
        self.installs.append(component)
        if on_progress:
            on_progress("50", "安装中")
        self.installed.add(component)
        return {"ok": True, "message": "installed"}

    def uninstall(self, component: str, on_progress=None) -> dict:
        self.uninstalled.append(component)
        self.installed.discard(component)
        if on_progress:
            on_progress("100", "已移除")
        return {"ok": True, "removed": True, "message": "removed"}

    def reconcile(self, selected, on_progress=None) -> dict:
        self.reconciled = list(selected)
        if on_progress:
            on_progress("50", "清理中")
        return {"ok": True, "removed": [], "kept": []}


def _wait_job(service: EngineManagerService, job_id: str) -> dict:
    deadline = time.time() + 3
    while time.time() < deadline:
        job = service.job(job_id)
        if job and job.get("status") != "running":
            return job
        time.sleep(0.01)
    raise AssertionError("engine manager job did not finish")


def test_apply_selection_installs_missing_and_reconciles() -> None:
    settings = _MemorySettings()
    manager = _FakeEngineManager()
    service = EngineManagerService(settings, manager)

    started = service.apply_selection({"selected": ["svc", "rvc"]})
    assert started["ok"] is True
    job = _wait_job(service, started["job"]["id"])

    assert job["status"] == "done", job
    assert manager.installs == ["rvc"]
    assert manager.reconciled == ["svc", "rvc"]
    assert settings.get(ENGINE_COMPONENTS_SETTING)["selected"] == ["svc", "rvc"]
    status = service.status()
    states = {item["id"]: item["state"] for item in status["components"]}
    assert states["svc"] == "installed"
    assert states["rvc"] == "installed"
    assert states["seedvc"] == "not_installed"
    assert states["ddsp"] == "not_installed"


def test_apply_selection_removes_deselected_engine_payload() -> None:
    settings = _MemorySettings()
    manager = _FakeEngineManager()
    manager.installed = {"svc", "rvc"}
    service = EngineManagerService(settings, manager)

    started = service.apply_selection({"selected": ["svc"]})
    assert started["ok"] is True
    job = _wait_job(service, started["job"]["id"])

    assert job["status"] == "done", job
    assert manager.uninstalled == ["rvc"]
    assert manager.installs == []
    assert manager.reconciled == ["svc"]
    status = service.status()
    states = {item["id"]: item["state"] for item in status["components"]}
    assert states["rvc"] == "not_installed"


def test_apply_selection_rejects_invalid_payload() -> None:
    settings = _MemorySettings()
    service = EngineManagerService(settings, _FakeEngineManager())

    assert service.apply_selection("not-a-selection")["ok"] is False
    assert settings.get(ENGINE_COMPONENTS_SETTING) is None


def _shared_core_group(root: Path, unmanaged: list[str] | None = None) -> dict:
    return {
        "path": root / "runtimes" / "core-cu128",
        "components": ["ddsp", "seedvc"],
        "unmanaged_users": list(unmanaged or []),
        "size_bytes": 1024,
        "shared": True,
    }


def test_shared_runtime_is_removed_only_after_every_selected_user_is_gone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path("engine-manager-test-root")
    core = root / "runtimes" / "core-cu128"
    manager = EngineEnvironmentManager(root=root)
    monkeypatch.setattr(manager, "_env_groups", lambda: [_shared_core_group(root)])
    monkeypatch.setattr("config.refresh_runtime_paths", lambda: None)
    removed_dirs: list[Path] = []
    monkeypatch.setattr(
        "infrastructure.engine_manager.shutil.rmtree",
        lambda path: removed_dirs.append(Path(path)),
    )

    kept = manager.reconcile({"seedvc"})
    assert removed_dirs == []
    assert any(item["path"] == str(core) for item in kept["kept"])

    removed = manager.reconcile({"svc"})
    assert removed_dirs == [core]
    assert any(item["path"] == str(core) for item in removed["removed"])


def test_uninstall_removes_engine_payload_but_keeps_shared_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = tmp_path / "engines" / "so-vits-svc"
    (engine / "inference").mkdir(parents=True)
    (engine / "inference" / "infer_tool.py").write_text("", encoding="utf-8")
    shared = tmp_path / "assets" / "models" / "pretrain" / "rmvpe.pt"
    shared.parent.mkdir(parents=True)
    shared.write_bytes(b"shared")
    manager = EngineEnvironmentManager(root=tmp_path)
    monkeypatch.setattr(config, "refresh_runtime_paths", lambda: None)

    result = manager.uninstall("svc")

    assert result["ok"] is True
    assert result["removed"] is True
    assert not engine.exists()
    assert shared.read_bytes() == b"shared"


def test_runtime_groups_classify_non_managed_components_as_unmanaged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("core", "svc", "pymss"):
        (tmp_path / f".venv-{name}").mkdir()
    shared = {
        "uvr": "core", "seedvc": "core", "ddsp": "core",
        "svc": "svc", "rvc": "svc", "vocal": "svc",
        "pymss": "pymss",
    }
    routes = {
        "python": {
            name: f".venv-{env}/Scripts/python.exe"
            for name, env in shared.items()
        }
    }
    manager = EngineEnvironmentManager(root=tmp_path)
    monkeypatch.setattr(manager, "_runtime_manifest", lambda: routes)
    monkeypatch.setattr(manager, "_component_states", lambda: {c: False for c in ENGINE_COMPONENT_IDS})
    monkeypatch.setattr(manager, "_layout", lambda: "consolidated")
    monkeypatch.setattr(manager, "_installed_stack", lambda: "cu128")

    groups = {Path(group["path"]).name: group for group in manager._env_groups()}
    assert groups[".venv-core"]["components"] == ["ddsp", "seedvc"]
    assert groups[".venv-core"]["unmanaged_users"] == ["uvr"]
    assert groups[".venv-pymss"]["components"] == []
    assert groups[".venv-pymss"]["unmanaged_users"] == ["pymss"]
    assert groups[".venv-svc"]["components"] == ["rvc", "svc"]
    assert groups[".venv-svc"]["unmanaged_users"] == ["vocal"]

    # Engine Manager only lists runtime groups that contain a managed engine;
    # UVR/PyMSS-only environments still exist but are not exposed as managed.
    status = manager.describe()
    assert all(group["components"] for group in status["runtime_groups"])
    assert any("uvr" in group["unmanaged_users"] for group in status["runtime_groups"])


def test_unmanaged_uvr_pins_shared_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path("engine-manager-test-root")
    core = root / "runtimes" / "core-cu128"
    manager = EngineEnvironmentManager(root=root)
    monkeypatch.setattr(
        manager, "_env_groups", lambda: [_shared_core_group(root, ["uvr"])]
    )
    monkeypatch.setattr("config.refresh_runtime_paths", lambda: None)
    removed_dirs: list[Path] = []
    monkeypatch.setattr(
        "infrastructure.engine_manager.shutil.rmtree",
        lambda path: removed_dirs.append(Path(path)),
    )

    result = manager.reconcile(set())
    assert removed_dirs == []
    kept = next(item for item in result["kept"] if item["path"] == str(core))
    assert "uvr" in kept["reason"]


def _manager_for_stack(
    monkeypatch: pytest.MonkeyPatch,
    *,
    stack: str,
    env_layout: str = "isolated",
    manifest_layout: str | None = None,
    manifest_stack: str | None = None,
) -> EngineEnvironmentManager:
    manager = EngineEnvironmentManager(root=Path("engine-manager-test-root"))

    def installer_env() -> dict:
        return {
            "XB_GPU_STACK": stack,
            "XB_RUNTIME_LAYOUT": env_layout,
        }

    def runtime_manifest() -> dict:
        return {
            "payload": {},
            "layout": manifest_layout,
            "stack": manifest_stack or stack,
            "python": {},
        }

    monkeypatch.setattr(manager, "_installer_environment", installer_env)
    monkeypatch.setattr(manager, "_runtime_manifest", runtime_manifest)
    return manager


def test_parse_installer_env_reads_recorded_stack() -> None:
    values = _parse_installer_env_text(
        '@echo off\r\n'
        'set "XB_GPU_STACK=cpu"\r\n'
        'set "XB_RUNTIME_LAYOUT=isolated"\r\n'
        'set "XB_FFMPEG_DIR=C:\\Tools\\ffmpeg"\r\n'
    )
    assert values["XB_GPU_STACK"] == "cpu"
    assert values["XB_RUNTIME_LAYOUT"] == "isolated"
    assert values["XB_FFMPEG_DIR"] == "C:\\Tools\\ffmpeg"


def test_engine_install_args_follow_installed_package_stack(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A CPU package must not auto-detect a GPU and replace CPU engines.
    cpu = _manager_for_stack(
        monkeypatch,
        stack="cpu",
        manifest_layout="consolidated",
        manifest_stack="cu128",
    )
    assert cpu._installed_stack() == "cpu"
    assert cpu._layout() == "isolated"
    assert cpu._install_version_args() == ["--cpu"]

    directml = _manager_for_stack(
        monkeypatch,
        stack="directml",
        manifest_layout="consolidated",
        manifest_stack="cu128",
    )
    assert directml._install_version_args() == ["--directml"]

    rocm = _manager_for_stack(
        monkeypatch,
        stack="rocm10",
        manifest_layout="routed",
        manifest_stack="cpu",
    )
    assert rocm._layout() == "rocm-shared"
    assert rocm._install_version_args() == ["--rocm10"]


def test_cuda_install_args_keep_shared_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    cu128 = _manager_for_stack(
        monkeypatch,
        stack="cu128",
        env_layout="shared",
        manifest_layout="consolidated",
    )
    assert cu128._layout() == "consolidated"
    assert cu128._install_version_args() == ["--cu128"]

    cu126 = _manager_for_stack(
        monkeypatch,
        stack="cu126",
        env_layout="shared",
        manifest_layout="consolidated",
    )
    assert cu126._install_version_args() == ["--cu126"]

    # Legacy isolated CUDA must not pass --cu*: setup_env.bat would switch it
    # to the shared entry point. installer_env.cmd carries the stack instead.
    legacy = _manager_for_stack(
        monkeypatch,
        stack="cu126",
        env_layout="isolated",
        manifest_layout="routed",
    )
    assert legacy._layout() == "isolated"
    assert legacy._install_version_args() == []

    # A stale ROCm layout token must not make a CUDA package install ROCm.
    stale = _manager_for_stack(
        monkeypatch,
        stack="cu126",
        env_layout="isolated",
        manifest_layout="rocm-shared",
    )
    assert stale._layout() == "isolated"
    assert stale._install_version_args() == []


class _SelectingFakeManager(_FakeEngineManager):
    def installed_component_ids(self) -> list[str]:
        return ["svc", "rvc", "uvr"]


def test_ensure_default_selection_persists_only_installed_components() -> None:
    settings = _MemorySettings()
    service = EngineManagerService(settings, _SelectingFakeManager())

    assert service.ensure_default_selection() is True
    # uvr is not an Engine Manager component and is filtered out.
    assert settings.get(ENGINE_COMPONENTS_SETTING)["selected"] == ["svc", "rvc"]
    # An explicit choice is never overwritten on later starts.
    settings.set(ENGINE_COMPONENTS_SETTING, {"version": 1, "selected": ["svc"]})
    assert service.ensure_default_selection() is False
    assert settings.get(ENGINE_COMPONENTS_SETTING)["selected"] == ["svc"]


def test_engine_package_builder_markers_match_app_markers() -> None:
    import importlib.util

    root = Path(__file__).resolve().parents[2]
    path = root / "installer" / "build_engine_packages.py"
    spec = importlib.util.spec_from_file_location("xb_engine_package_builder", path)
    assert spec and spec.loader
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)

    for component, markers in _PAYLOAD_MARKERS.items():
        assert set(builder.PACKAGES[component]["markers"]) == set(markers)
    assert builder.SCHEMA == config.ENGINE_PACKAGE_SCHEMA


def test_engine_package_store_downloads_and_extracts_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    import shutil as _shutil
    import zipfile

    archive = tmp_path / "rvc.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("engines/rvc/rvc_session.py", "print('rvc')\n")
        zf.writestr("engines/rvc/pretrain/hubert_base.pt", b"weights")
    manifest = {
        "schema": "xb-svcb.engine.v1",
        "components": {
            "rvc": {
                "file": "packages/rvc.zip",
                "sha256": __import__("hashlib").sha256(archive.read_bytes()).hexdigest(),
                "size": archive.stat().st_size,
                "markers": [
                    "engines/rvc/rvc_session.py",
                    "engines/rvc/pretrain/hubert_base.pt",
                ],
            }
        },
    }

    class FakeClient:
        async def fetch_raw(self, _token, _repo, _path):
            return json.dumps(manifest).encode("utf-8")

        async def download_to(self, _token, _repo, _path, dst, _cb, _size):
            _shutil.copyfile(archive, dst)
            return True

    monkeypatch.setattr("infrastructure.model_hub_client.ModelHubClient", FakeClient)
    root = tmp_path / "install"
    store = EnginePackageStore(root, repo_id="owner/repo", cache_dir=tmp_path / "cache")

    result = store.ensure_payload("rvc")

    assert result["ok"] is True
    assert result["downloaded"] is True
    assert (root / "engines/rvc/rvc_session.py").is_file()
    assert (root / "engines/rvc/pretrain/hubert_base.pt").read_bytes() == b"weights"


def test_engine_package_store_rejects_unsafe_zip_members(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib
    import json
    import shutil as _shutil
    import zipfile

    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../outside.txt", "bad")
    manifest = {
        "schema": "xb-svcb.engine.v1",
        "components": {
            "rvc": {
                "file": "bad.zip",
                "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                "size": archive.stat().st_size,
                "markers": ["engines/rvc/rvc_session.py"],
            }
        },
    }

    class FakeClient:
        async def fetch_raw(self, _token, _repo, _path):
            return json.dumps(manifest).encode("utf-8")

        async def download_to(self, _token, _repo, _path, dst, _cb, _size):
            _shutil.copyfile(archive, dst)
            return True

    monkeypatch.setattr("infrastructure.model_hub_client.ModelHubClient", FakeClient)
    store = EnginePackageStore(tmp_path / "install", repo_id="owner/repo", cache_dir=tmp_path / "cache")

    with pytest.raises(EnginePackageError, match="非法路径"):
        store.ensure_payload("rvc")


def test_engine_package_store_downloads_per_stack_wheelhouse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib
    import json
    import shutil as _shutil
    import zipfile

    archive = tmp_path / "cpu.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("wheelhouse.json", '{"schema": 2}\n')
        zf.writestr("svc/py312/cpu/test.whl", b"wheel")
    manifest = {
        "schema": "xb-svcb.engine.v1",
        "components": {},
        "wheels": {
            "cpu": {
                "file": "wheels/cpu.zip",
                "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                "size": archive.stat().st_size,
            }
        },
    }

    class FakeClient:
        async def fetch_raw(self, _token, _repo, _path):
            return json.dumps(manifest).encode("utf-8")

        async def download_to(self, _token, _repo, _path, dst, _cb, _size):
            _shutil.copyfile(archive, dst)
            return True

    monkeypatch.setattr("infrastructure.model_hub_client.ModelHubClient", FakeClient)
    store = EnginePackageStore(tmp_path / "install", repo_id="owner/repo", cache_dir=tmp_path / "cache")

    result = store.ensure_wheelhouse("cpu")

    assert result["ok"] is True
    assert result["available"] is True
    assert (Path(result["path"]) / "wheelhouse.json").is_file()


def test_unmanaged_runtime_route_pins_shared_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path("engine-manager-test-root")
    core = root / "runtimes" / "core-cu128"
    manager = EngineEnvironmentManager(root=root)
    monkeypatch.setattr(manager, "_env_groups", lambda: [_shared_core_group(root, ["hub"])])
    monkeypatch.setattr("config.refresh_runtime_paths", lambda: None)
    removed_dirs: list[Path] = []
    monkeypatch.setattr(
        "infrastructure.engine_manager.shutil.rmtree",
        lambda path: removed_dirs.append(Path(path)),
    )

    result = manager.reconcile(set())

    assert removed_dirs == []
    assert any(item["path"] == str(core) and "hub" in item["reason"] for item in result["kept"])
