"""作品服务：创建翻唱任务、查询 / 删除 / 重试作品。"""

from __future__ import annotations

import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import config
from domain import FRAMEWORK_DEFAULT, JobStatus, ModelInfo, Work
from domain import log_text
from domain.formatting import file_size_label
from domain.identity import new_id
from domain.work_request import (
    WorkRequestError,
    check_duplicate_model_ids,
    check_workflow_mode,
    default_title,
    normalize_segments,
    require_multi_selection,
    require_seedvc_reference,
)
from domain.workflow_graph import (
    NODE_LABELS,
    strip_local_sources,
    topological_order,
    validate_graph,
)
from domain.workflow_manifest import normalize_workflow_source

from .adapters import ensure_data_dirs, work_files
from .conversion_service import (
    ConversionService,
    default_steps,
    default_steps_ai_enhancement,
    default_steps_multi,
)
from .model_service import ModelService
from .ports import ItemRepository, SettingsRepository, WorkFilesPort

# 工作流文件格式标记（导入时据此识别本软件导出的文件）。
WORKFLOW_FILE_KIND = "xb-cover-workflow"
WORKFLOW_FILE_VERSION = 1


class WorkService:
    _WORKFLOWS = {
        "auto_mix",
        "auto_vocal_merge",
        "manual_vocal_merge",
        "auto_then_editor",
        "full_manual_editor",
        "ai_enhancement",
        "workflow",
    }
    _VOCAL_MERGE_WORKFLOWS = {"auto_vocal_merge", "manual_vocal_merge"}

    def __init__(
        self,
        repo: ItemRepository,
        conversion: ConversionService,
        models: ModelService,
        settings: SettingsRepository,
        files: WorkFilesPort | None = None,
    ) -> None:
        self._repo = repo
        self._conversion = conversion
        self._models = models
        self._settings = settings
        self._files = files or work_files()
        self._realtime_lock = threading.Lock()

    def list(self) -> list[dict[str, Any]]:
        self._cleanup_orphan_work_dirs()
        self._cleanup_orphan_temp_files()
        return [self._view(w) for w in self._repo.all()]

    def register_realtime_output(self, status: dict[str, Any]) -> dict[str, Any] | None:
        """Archive a completed realtime session as a normal playable work.

        The realtime pipeline writes into TEMP_DIR while it is streaming. Once the
        final file exists, copy the complete session directory into the work store
        so the regular player, editor, export and deletion paths can own it.
        """
        if str(status.get("status") or "") != JobStatus.DONE.value:
            return None
        existing_id = str(status.get("work_id") or "").strip()
        if existing_id:
            existing = self._repo.get(existing_id)
            if existing:
                return self._view(existing)
        output = Path(str(status.get("output_path") or ""))
        try:
            output = output.resolve()
            temp_base = (config.TEMP_DIR / "realtime-covers").resolve()
        except OSError:
            return None
        if not output.is_file() or temp_base not in output.parents:
            return None
        session_dir = output.parent
        if session_dir.parent != temp_base:
            return None
        realtime_session_id = str(status.get("id") or session_dir.name).strip()

        with self._realtime_lock:
            existing_id = str(status.get("work_id") or "").strip()
            if existing_id:
                existing = self._repo.get(existing_id)
                if existing:
                    return self._view(existing)
            work_id = new_id("wrk_")
            work_dir = self._files.work_dir(work_id)
            artifact_dir = work_dir / "realtime"
            try:
                work_dir.mkdir(parents=True, exist_ok=False)
                copied = self._files.copy_tree(session_dir, artifact_dir)
            except OSError:
                copied = False
            if not copied:
                self._files.remove_tree(work_dir)
                return None

            archived_output = artifact_dir / output.name
            if not archived_output.is_file():
                self._files.remove_tree(work_dir)
                return None
            names = [str(item).strip() for item in (status.get("model_names") or []) if str(item).strip()]
            model_label = "、".join(names) if names else "实时翻唱"
            seconds = self._duration_seconds(status.get("duration"))
            record = {
                "id": work_id,
                "title": f"{str(status.get('title') or '实时翻唱').strip() or '实时翻唱'} (实时翻唱)",
                "model": model_label,
                "model_id": str((status.get("model_ids") or [""])[0] or ""),
                "status": JobStatus.DONE.value,
                "progress": 100,
                "duration": self._format_duration(seconds),
                "format": archived_output.suffix.lstrip(".").upper() or "WAV",
                "size": file_size_label(archived_output),
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "source_path": status.get("source_path"),
                "output_path": str(archived_output),
                "realtime_session_id": realtime_session_id,
                "error": None,
                "params": {},
                "steps": [{"key": "realtime", "label": "实时翻唱", "status": "done"}],
                "workflow": "realtime_cover",
                "mode": "multi" if status.get("mode") == "multi" else "single",
                "segments": list(status.get("segments") or []),
                "log_path": str(artifact_dir / "realtime.log") if (artifact_dir / "realtime.log").is_file() else None,
            }
            stems_dir = artifact_dir / "stems"
            for key, names_to_try in {
                "vocals_path": ("vocals.wav", "vocals.flac"),
                "instrumental_path": ("instrumental.wav", "instrumental.flac"),
            }.items():
                candidate = next((stems_dir / name for name in names_to_try if (stems_dir / name).is_file()), None)
                if candidate:
                    record[key] = str(candidate)
            self._repo.add(record)
            return self._view(record)

    def import_rendered_audio(
        self,
        source: Path | str,
        *,
        title: str = "",
        model_label: str = "音频编辑器",
        workflow: str = "audio_editor",
        duration: float = 0.0,
    ) -> dict[str, Any] | None:
        """把编辑器渲染好的成品复制进作品库，登记为一条已完成作品。

        与 AI 任务不同，这里没有推理队列：渲染文件已经存在，只需要归档到
        ``WORKS_DIR/<id>``，之后就能走统一的播放器、编辑器、导出和删除路径。
        """
        try:
            src = Path(source).expanduser().resolve()
        except (OSError, ValueError):
            return None
        if not src.is_file() or src.suffix.lower() not in config.AUDIO_EXTS:
            return None

        work_id = new_id("wrk_")
        work_dir = self._files.work_dir(work_id)
        destination = work_dir / f"output{src.suffix.lower()}"
        try:
            work_dir.mkdir(parents=True, exist_ok=False)
            shutil.copyfile(src, destination)
        except OSError:
            self._files.remove_tree(work_dir)
            return None

        record = {
            "id": work_id,
            "title": str(title or "").strip() or "音频编辑器成品",
            "model": str(model_label or "").strip() or "音频编辑器",
            "model_id": "",
            "status": JobStatus.DONE.value,
            "progress": 100,
            "duration": self._format_duration(duration) if duration > 0 else "—",
            "format": destination.suffix.lstrip(".").upper() or "WAV",
            "size": file_size_label(destination),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "source_path": None,
            "output_path": str(destination),
            "error": None,
            "params": {},
            "steps": [{"key": "editor", "label": "音频编辑器", "status": JobStatus.DONE.value}],
            "workflow": str(workflow or "audio_editor"),
            "mode": "single",
            "segments": [],
            "log_path": None,
        }
        self._repo.add(record)
        return self._view(record)

    @staticmethod
    def _duration_seconds(value: Any) -> float:
        try:
            return max(0.0, float(value or 0.0))
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _format_duration(seconds: float) -> str:
        total = max(0, int(round(seconds)))
        return f"{total // 60:02d}:{total % 60:02d}"

    def _cleanup_orphan_work_dirs(self) -> None:
        """Remove generated work directories whose database record was deleted."""
        try:
            base = config.WORKS_DIR.resolve()
            known = {str(item.get("id") or "") for item in self._repo.all()}
            if not base.exists():
                return
            for child in self._files.list_entries(base):
                if child.is_dir() and child.name.startswith("wrk_") and child.name not in known:
                    self._files.remove_tree(child)
        except OSError:
            return

    def _cleanup_orphan_temp_files(self) -> None:
        """清理已无作品记录的试听缓存和失去所有者的旧实时会话。"""
        try:
            temp_root = config.TEMP_DIR.resolve()
            if not temp_root.exists():
                return
            works = self._repo.all()
            known_work_ids = {str(item.get("id") or "") for item in works}
            known_session_ids = {
                str(item.get("realtime_session_id") or "")
                for item in works
                if item.get("realtime_session_id")
            }
            cache_suffixes = ("_output.mp3", "_instrumental.mp3", "_vocals.mp3")
            for candidate in self._files.list_entries(temp_root):
                if not candidate.is_file():
                    continue
                suffix = next((item for item in cache_suffixes if candidate.name.endswith(item)), "")
                if not suffix:
                    continue
                work_id = candidate.name[: -len(suffix)]
                if work_id.startswith("wrk_") and work_id not in known_work_ids:
                    candidate.unlink(missing_ok=True)

            realtime_root = temp_root / "realtime-covers"
            if not realtime_root.is_dir():
                return
            stale_before = time.time() - 6 * 60 * 60
            for session_dir in self._files.list_entries(realtime_root):
                if (
                    not session_dir.is_dir()
                    or not session_dir.name.startswith("live_")
                    or session_dir.name in known_session_ids
                ):
                    continue
                # 未归档的实时任务没有作品记录；只清理长期未更新的目录，保护活跃会话。
                if session_dir.stat().st_mtime < stale_before:
                    self._files.remove_tree(session_dir)
        except (OSError, RuntimeError):
            return

    def get(self, work_id: str) -> dict[str, Any] | None:
        work = self._repo.get(work_id)
        return self._view(work) if work else None

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        """根据前端配置创建翻唱任务并启动后台处理。"""
        if str((payload or {}).get("workflow") or "") == "ai_enhancement":
            return self._create_ai_enhancement(payload or {})
        if (payload or {}).get("mode") == "workflow":
            return self._create_workflow(payload or {})
        if (payload or {}).get("mode") == "multi":
            return self._create_multi(payload or {})
        return self._create_single(payload or {})

    def validate_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        """严格校验并归一化任务创建请求（桌面桥与 HTTP 共用同一套规则）。

        ``create`` 保持宽容摄取（跳过失效模型/分句，兼容旧客户端数据），
        本方法则把非法请求挡在用例边界之外，规则本身位于 ``domain.work_request``。
        """
        data = dict(payload or {})
        mode = str(data.get("mode") or "single")
        workflow = str(data.get("workflow") or "auto_mix")
        data["title"] = default_title(data.get("title"), data.get("source_path"))

        if mode == "multi":
            entries = [dict(entry or {}) for entry in data.get("models") or []]
            segments = list(data.get("segments") or [])
            require_multi_selection(entries, segments)
            check_duplicate_model_ids(
                [str(entry.get("model_id") or "") for entry in entries]
            )
            resolved: dict[str, dict[str, Any]] = {}
            normalized_entries: list[dict[str, Any]] = []
            for entry in entries:
                model_id = str(entry.get("model_id") or "")
                model = self._models.get(model_id) if model_id else None
                if not model:
                    raise WorkRequestError(f"模型不存在：{model_id}", not_found=True)
                params = dict(entry.get("params") or {})
                require_seedvc_reference(
                    model,
                    params,
                    f"SeedVC 模型 {model_id} 需要 reference_upload_id",
                )
                resolved[model_id] = model
                normalized_entries.append({"model_id": model_id, "params": params})
            data["models"] = normalized_entries
            data["segments"] = normalize_segments(segments, resolved)
            return data

        check_workflow_mode(workflow, mode)
        model_id = str(data.get("model_id") or self._models.default_id() or "")
        model = self._models.get(model_id) if model_id else None
        if not model:
            raise WorkRequestError("未找到可用模型，请提供有效 model_id", not_found=True)
        data["model_id"] = model_id
        require_seedvc_reference(
            model,
            data.get("params") or {},
            "SeedVC 任务需要 reference_upload_id 或 params.reference_audio",
        )
        return data

    def create_batch(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        """批量创建单模型翻唱任务，任务会进入串行推理队列。"""
        sources = payload.get("source_paths") or []
        created: list[dict[str, Any]] = []
        for raw in sources:
            if not raw:
                continue
            item = dict(payload)
            item.pop("source_paths", None)
            item["source_path"] = raw
            if not item.get("title"):
                item["title"] = Path(str(raw)).stem
            created.append(self.create(item))
        return created

    def queue_status(self) -> dict[str, Any]:
        return self._conversion.queue_status()

    def history(self, limit: int = 50) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for work in self._repo.all():
            for item in work.get("history") or []:
                rows.append(
                    {
                        **item,
                        "work_id": work.get("id"),
                        "title": work.get("title", ""),
                        "model": work.get("model", ""),
                        "workflow": work.get("workflow", "auto_mix"),
                    }
                )
        rows.sort(key=lambda x: str(x.get("finished_at") or ""), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def log_path(self, work_id: str) -> Path | None:
        """解析作品的日志路径：优先使用记录中的 ``log_path``，否则回落到工作目录。"""
        if not work_id:
            return None
        work = self._repo.get(work_id)
        recorded = str((work or {}).get("log_path") or "").strip()
        if recorded:
            return self._files.log_path(work_id, recorded)
        return self._files.work_dir(work_id)

    def read_log(self, work_id: str, tail: int = 300) -> str:
        """读取作品运行日志的末尾若干行，供前端实时显示执行流程。"""
        work = self._repo.get(work_id)
        recorded = str((work or {}).get("log_path") or "").strip()
        target = self._files.log_path(work_id, recorded or None)
        limit = max(1, min(2000, int(tail or 300)))
        return self._files.read_text_tail(target, limit)

    def list_presets(self) -> list[dict[str, Any]]:
        return list(self._settings.get("inference_presets", []) or [])

    def save_preset(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        presets = self.list_presets()
        preset = {
            "id": new_id("pre_"),
            "name": (name or "未命名预设").strip() or "未命名预设",
            "params": params or {},
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        presets = [p for p in presets if p.get("name") != preset["name"]]
        presets.insert(0, preset)
        self._settings.set("inference_presets", presets[:30])
        return preset

    def delete_preset(self, preset_id: str) -> bool:
        presets = self.list_presets()
        next_presets = [p for p in presets if p.get("id") != preset_id]
        self._settings.set("inference_presets", next_presets)
        return len(next_presets) != len(presets)

    # ---- 自定义翻唱工作流 ----
    def list_workflows(self) -> list[dict[str, Any]]:
        return list(self._settings.get("cover_workflows", []) or [])

    def save_workflow(self, name: str, graph: dict[str, Any]) -> dict[str, Any]:
        """保存（新建或按 id 覆盖）一个自定义翻唱工作流。"""
        error = validate_graph(graph or {})
        if error:
            raise ValueError(error)
        workflows = self.list_workflows()
        existing_id = str((graph or {}).get("id") or "").strip()
        display_name = (name or "未命名工作流").strip() or "未命名工作流"
        # 重名会让列表里出现两条同名工作流、导出时也分不清；自动加序号保证唯一。
        others = [w for w in workflows if str(w.get("id") or "") != existing_id]
        display_name = self._unique_workflow_name(display_name, others)
        workflow = {
            "id": existing_id or new_id("wf_"),
            "name": display_name,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "nodes": (graph or {}).get("nodes") or [],
            "edges": (graph or {}).get("edges") or [],
        }
        # 覆盖保存时保留商城来源信息，避免编辑后“已下载 / 已分享”标记凭空消失。
        existing = next(
            (w for w in workflows if str(w.get("id") or "") == workflow["id"]),
            None,
        )
        if existing and isinstance(existing.get("source"), dict) and existing["source"]:
            workflow["source"] = dict(existing["source"])
        workflows = [w for w in workflows if w.get("id") != workflow["id"]]
        workflows.insert(0, workflow)
        self._settings.set("cover_workflows", workflows[:50])
        return workflow

    @staticmethod
    def _unique_workflow_name(name: str, workflows: list[dict[str, Any]]) -> str:
        """同名时追加 (2)、(3)… 直到唯一。"""
        names = {str(w.get("name") or "").strip() for w in workflows}
        if name not in names:
            return name
        index = 2
        while f"{name} ({index})" in names:
            index += 1
        return f"{name} ({index})"

    def delete_workflow(self, workflow_id: str) -> bool:
        workflows = self.list_workflows()
        next_workflows = [w for w in workflows if w.get("id") != workflow_id]
        self._settings.set("cover_workflows", next_workflows)
        return len(next_workflows) != len(workflows)

    # ---- 工作流商城：来源信息与下载入库 ----

    def get_workflow(self, workflow_id: str) -> dict[str, Any] | None:
        target = str(workflow_id or "").strip()
        if not target:
            return None
        for workflow in self.list_workflows():
            if str(workflow.get("id") or "") == target:
                return dict(workflow)
        return None

    def find_workflow_by_source(self, repo_id: str) -> dict[str, Any] | None:
        """按 ModelScope 仓库 ID 找到已经下载过的工作流。"""
        target = str(repo_id or "").strip().strip("/")
        if not target:
            return None
        for workflow in self.list_workflows():
            source = workflow.get("source")
            if not isinstance(source, dict):
                continue
            if str(source.get("repo_id") or "").strip().strip("/") == target:
                return dict(workflow)
        return None

    @staticmethod
    def _normalize_workflow_source(source: Any) -> dict[str, Any]:
        """规整工作流来源信息（规则在领域层，用例层保留薄封装）。"""
        return normalize_workflow_source(source)

    def save_imported_workflow(
        self,
        name: str,
        graph: dict[str, Any],
        source: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """把商城下载的工作流写入「已保存工作流」，并保留来源信息。

        同一来源仓库重复下载时原地更新节点图（保留本地 id 与用户后续改动过的名称），
        避免每次下载都多出一条同名工作流。
        """
        error = validate_graph(graph or {})
        if error:
            raise ValueError(error)
        workflows = self.list_workflows()
        clean_source = self._normalize_workflow_source(source)
        repo_id = str(clean_source.get("repo_id") or "")
        existing = next(
            (
                w
                for w in workflows
                if repo_id
                and isinstance(w.get("source"), dict)
                and str(w["source"].get("repo_id") or "").strip().strip("/") == repo_id
            ),
            None,
        )
        display_name = (name or "未命名工作流").strip() or "未命名工作流"
        if existing:
            previous_remote = str(
                (existing.get("source") or {}).get("remote_name") or ""
            ).strip()
            # 用户下载后改过名字就尊重本地名称；没改过则跟随作者的新名称。
            if previous_remote and str(existing.get("name") or "") != previous_remote:
                display_name = str(existing.get("name") or display_name)
            others = [w for w in workflows if str(w.get("id") or "") != str(existing.get("id") or "")]
            display_name = self._unique_workflow_name(display_name, others)
            workflow = {
                **existing,
                "name": display_name,
                "updated_at": datetime.now().isoformat(timespec="seconds"),
                "nodes": (graph or {}).get("nodes") or [],
                "edges": (graph or {}).get("edges") or [],
            }
            if clean_source:
                workflow["source"] = clean_source
        else:
            display_name = self._unique_workflow_name(display_name, workflows)
            workflow = {
                "id": new_id("wf_"),
                "name": display_name,
                "updated_at": datetime.now().isoformat(timespec="seconds"),
                "nodes": (graph or {}).get("nodes") or [],
                "edges": (graph or {}).get("edges") or [],
            }
            if clean_source:
                workflow["source"] = clean_source
        workflows = [w for w in workflows if w.get("id") != workflow["id"]]
        workflows.insert(0, workflow)
        self._settings.set("cover_workflows", workflows[:50])
        return workflow

    def mark_workflow_shared(
        self,
        workflow_id: str,
        source: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """上传成功后给本地工作流记录来源仓库，供列表展示「已分享」。"""
        target = str(workflow_id or "").strip()
        clean_source = self._normalize_workflow_source(source)
        if not target or not clean_source:
            return None
        workflows = self.list_workflows()
        updated: dict[str, Any] | None = None
        for index, workflow in enumerate(workflows):
            if str(workflow.get("id") or "") != target:
                continue
            updated = {**workflow, "source": clean_source}
            workflows[index] = updated
            break
        if updated is None:
            return None
        self._settings.set("cover_workflows", workflows[:50])
        return dict(updated)

    @staticmethod
    def workflow_file_payload(graph: dict[str, Any]) -> dict[str, Any]:
        """导出工作流文件的内容（带格式标记，方便将来兼容升级）。

        节点里选的本地音频路径属于本机数据，导出前抹掉，避免分享时泄漏目录结构。
        """
        graph = strip_local_sources(graph or {})
        return {
            "kind": WORKFLOW_FILE_KIND,
            "version": WORKFLOW_FILE_VERSION,
            "app": "XB-SVCB",
            "exported_at": datetime.now().isoformat(timespec="seconds"),
            "name": str(graph.get("name") or "未命名工作流").strip() or "未命名工作流",
            "nodes": list(graph.get("nodes") or []),
            "edges": list(graph.get("edges") or []),
        }

    @staticmethod
    def parse_workflow_file(data: Any) -> dict[str, Any]:
        """解析工作流文件，返回可直接载入画布的 graph；非法时抛 ValueError。"""
        if not isinstance(data, dict):
            raise ValueError("工作流文件格式不正确")
        nodes = data.get("nodes")
        edges = data.get("edges")
        if not isinstance(nodes, list) or not isinstance(edges, list):
            raise ValueError("工作流文件缺少节点或连线数据")
        graph = {
            "id": "",
            "name": str(data.get("name") or "导入的工作流").strip() or "导入的工作流",
            "updated_at": "",
            "nodes": nodes,
            "edges": edges,
        }
        problem = validate_graph(graph)
        if problem:
            raise ValueError(f"工作流文件无效：{problem}")
        return graph

    def _create_single(self, payload: dict[str, Any]) -> dict[str, Any]:
        model_id = payload.get("model_id") or self._models.default_id()
        model = self._models.get(model_id) if model_id else None
        source_path = payload.get("source_path")
        workflow = self._workflow(payload, mode="single")
        vocal_enhancement = self._vocal_enhancement(payload, workflow)
        preprocess = self._preprocess(payload)

        title = default_title(payload.get("title"), source_path)

        work = Work(
            id=new_id("wrk_"),
            title=f"{title} (AI 翻唱)",
            model=model["name"] if model else "默认模型",
            model_id=model_id or "",
            status=JobStatus.QUEUE.value,
            progress=0,
            duration="—",
            format="—",
            size="—",
            created_at=datetime.now().isoformat(timespec="seconds"),
            source_path=source_path,
            params=ModelService.apply_detected_rvc_version(
                model, payload.get("params", {}) or {}
            ),
            steps=default_steps(
                vocal_enhancement["enabled"],
                preprocess["enabled"],
                preprocess["harmony_removal_enabled"],
            ),
            workflow=workflow,
            vocal_enhancement=vocal_enhancement,
            preprocess=preprocess,
        )
        record = work.to_dict()
        record.update(self._resolve_model_paths(model))
        record["ui_locale"] = self._ui_locale(payload)
        self._repo.add(record)
        self._conversion.start(work.id)
        return self._view(record)

    def _create_ai_enhancement(self, payload: dict[str, Any]) -> dict[str, Any]:
        parent_id = str(payload.get("target_work_id") or payload.get("parent_work_id") or "").strip()
        parent = self._repo.get(parent_id) if parent_id else None
        target_audio = str(payload.get("target_audio_path") or payload.get("cover_audio_path") or "").strip()
        if parent and parent.get("status") != JobStatus.DONE.value:
            raise ValueError("请选择一个已完成的翻唱作品")
        if parent:
            target_output = Path(str(parent.get("output_path") or ""))
        else:
            target_output = Path(target_audio)
            if not target_audio:
                raise ValueError("请选择已完成翻唱作品或导入待增强音频")
        if not target_output.is_file():
            raise ValueError("待增强的翻唱音频不存在")
        original = Path(str(payload.get("original_audio_path") or payload.get("source_path") or ""))
        if not original.is_file():
            raise ValueError("请选择与翻唱作品对应的原始歌曲音频")

        settings = self._vocal_enhancement(payload, "ai_enhancement")
        settings["enabled"] = True
        title = str(payload.get("title") or (parent or {}).get("title") or target_output.stem).strip()
        work = Work(
            id=new_id("wrk_"),
            title=f"{title} (AI 增强)",
            model=f"{(parent or {}).get('model') or '导入音频'} · AI 增强",
            model_id=str((parent or {}).get("model_id") or ""),
            status=JobStatus.QUEUE.value,
            progress=0,
            duration=str((parent or {}).get("duration") or "—"),
            format="—",
            size="—",
            created_at=datetime.now().isoformat(timespec="seconds"),
            source_path=str(original),
            params=payload.get("params", {}) or {},
            steps=default_steps_ai_enhancement(),
            workflow="ai_enhancement",
            vocal_enhancement=settings,
            mode=str((parent or {}).get("mode") or "single"),
        )
        record = work.to_dict()
        record.update(
            {
                "parent_work_id": parent_id or None,
                "original_audio_path": str(original),
                "target_output_path": str(target_output),
                "target_vocal_path": str(
                    (parent or {}).get("ai_merged_vocal_path")
                    or (parent or {}).get("converted_path")
                    or ""
                ),
                "target_instrumental_path": str((parent or {}).get("instrumental_path") or ""),
            }
        )
        record["ui_locale"] = self._ui_locale(payload)
        self._repo.add(record)
        self._conversion.start(work.id)
        return self._view(record)

    def _create_multi(self, payload: dict[str, Any]) -> dict[str, Any]:
        """创建多模型混合翻唱任务：每句歌词指派给不同模型。"""
        source_path = payload.get("source_path")
        title = default_title(payload.get("title"), source_path)

        # 收集本次用到的模型及其各自参数（解析为可推理的本地路径）
        workflow = self._workflow(payload, mode="multi")
        vocal_enhancement = self._vocal_enhancement(payload, workflow)
        preprocess = self._preprocess(payload)
        shared_params = payload.get("params")
        shared_guard: Any = None
        shared_guard_rounds: Any = None
        shared_manual: Any = None
        if isinstance(shared_params, dict):
            for key in ("auto_high_pitch_guard", "autoHighPitchGuard"):
                if key in shared_params:
                    shared_guard = shared_params[key]
                    break
            for key in ("high_pitch_guard_rounds", "highPitchGuardRounds"):
                if key in shared_params:
                    shared_guard_rounds = shared_params[key]
                    break
            for key in ("manual_params_enabled", "manualParamsEnabled"):
                if key in shared_params:
                    shared_manual = shared_params[key]
                    break
        seg_models: dict[str, Any] = {}
        for entry in payload.get("models", []) or []:
            mid = entry.get("model_id")
            if not mid or mid in seg_models:
                continue
            model = self._models.get(mid)
            if not model:
                continue
            model_params = entry.get("params")
            model_params = dict(model_params) if isinstance(model_params, dict) else {}
            model_params = ModelService.apply_detected_rvc_version(model, model_params)
            # Multi-model requests own parameters per model.  Keep the legacy
            # top-level switch as a fallback, then make the default explicit so
            # every model follows the same high-pitch protection contract.
            if (
                "auto_high_pitch_guard" not in model_params
                and "autoHighPitchGuard" not in model_params
            ):
                model_params["auto_high_pitch_guard"] = (
                    True if shared_guard is None else shared_guard
                )
            if (
                "manual_params_enabled" not in model_params
                and "manualParamsEnabled" not in model_params
            ):
                # New UI payloads carry the switch at the shared level; legacy
                # payloads keep their historical manual tuning semantics.
                model_params["manual_params_enabled"] = (
                    True if shared_manual is None else shared_manual
                )
            if (
                "high_pitch_guard_rounds" not in model_params
                and "highPitchGuardRounds" not in model_params
                and shared_guard_rounds is not None
            ):
                model_params["high_pitch_guard_rounds"] = shared_guard_rounds
            seg_models[mid] = {
                "name": model.get("name", mid),
                "params": model_params,
                **self._resolve_model_paths(model),
            }

        # 仅保留指派给有效模型的演唱句。每句支持「合唱」：可指派多个模型
        # （model_ids 数组）。兼容旧的单模型字段 model_id。
        segments: list[dict[str, Any]] = []
        for s in payload.get("segments", []) or []:
            try:
                start = float(s.get("start", 0.0))
                end = float(s.get("end", 0.0))
            except (TypeError, ValueError):
                continue
            if end <= start:
                continue
            raw_ids = s.get("model_ids")
            if not raw_ids:
                single = s.get("model_id")
                raw_ids = [single] if single else []
            # 去重并仅保留有效模型，保持指派顺序
            ids: list[str] = []
            for mid in raw_ids:
                if mid in seg_models and mid not in ids:
                    ids.append(mid)
            if not ids:
                continue
            segments.append(
                {"start": start, "end": end, "model_id": ids[0], "model_ids": ids}
            )

        # 展示用：主模型名取首个模型；基础参数（分离设备/UVR 模型）取首个模型参数
        first = next(iter(seg_models.values()), None)
        base_params = first["params"] if first else {}
        model_label = (
            "多模型混合（{} 个）".format(len(seg_models)) if seg_models else "多模型混合"
        )

        work = Work(
            id=new_id("wrk_"),
            title=f"{title} (混合翻唱)",
            model=model_label,
            model_id=next(iter(seg_models), ""),
            status=JobStatus.QUEUE.value,
            progress=0,
            duration="—",
            format="—",
            size="—",
            created_at=datetime.now().isoformat(timespec="seconds"),
            source_path=source_path,
            params=base_params,
            steps=default_steps_multi(
                vocal_enhancement["enabled"],
                preprocess["enabled"],
                preprocess["harmony_removal_enabled"],
            ),
            workflow=workflow,
            vocal_enhancement=vocal_enhancement,
            preprocess=preprocess,
            mode="multi",
            segments=segments,
        )
        record = work.to_dict()
        record["seg_models"] = seg_models
        record["ui_locale"] = self._ui_locale(payload)
        self._repo.add(record)
        self._conversion.start(work.id)
        return self._view(record)

    def _create_workflow(self, payload: dict[str, Any]) -> dict[str, Any]:
        """创建自定义工作流任务：解析节点图并把每个歌声转换节点解析为可推理模型。

        工作流不强制包含「输入音频」节点（未来 SVS 等生成式工作流用歌词 / 乐谱起头）。
        「输入音频」节点可以有很多个，源文件挂在每个节点的 ``params.source_path`` 上；
        请求里带 ``source_path`` 时作为兜底，兼容只给任务级源歌曲的旧调用方。
        """
        graph = payload.get("workflow_graph") or {}
        error = validate_graph(graph, require_source=True)
        if error:
            raise ValueError(error)

        workflow_name = str(graph.get("name") or "自定义工作流").strip() or "自定义工作流"
        nodes = graph.get("nodes") or []
        payload_source = str(payload.get("source_path") or "").strip()
        node_sources: list[str] = []
        for node in nodes:
            if str(node.get("type") or "") != "input":
                continue
            params = node.get("params") or {}
            path = str(params.get("source_path") or "").strip() or payload_source
            if not path:
                raise ValueError("有「输入音频」节点还没选择音频文件")
            if not Path(path).is_file():
                raise ValueError(f"输入音频文件不存在：{path}")
            node_sources.append(path)
        # 作品记录只保留一份 source_path（作品列表、编辑器导入等旧逻辑仍会读它）。
        source_path = node_sources[0] if node_sources else payload_source or None
        title = default_title(payload.get("title"), source_path or workflow_name)

        # VST3 节点必须在创建时就确认插件还在（插件被卸载 / 盘符变动时早失败）。
        for node in nodes:
            if str(node.get("type") or "") != "vst3":
                continue
            params = node.get("params") or {}
            plugin_path = str(params.get("path") or params.get("plugin_path") or "").strip()
            if not plugin_path:
                raise ValueError("有「VST3 插件」节点还没选择插件")
            if not Path(plugin_path).exists():
                raise ValueError(f"VST3 插件不存在：{plugin_path}")

        # 为每个「歌声转换」节点解析出可推理的模型路径与框架。
        workflow_models: dict[str, Any] = {}
        for node in nodes:
            if str(node.get("type") or "") != "convert":
                continue
            raw_params = dict(node.get("params") or {})
            model_id = str(raw_params.get("model_id") or "").strip()
            if not model_id:
                continue
            model = self._models.get(model_id)
            if not model:
                continue
            model_params = {k: v for k, v in raw_params.items() if k != "model_id"}
            model_params = ModelService.apply_detected_rvc_version(model, model_params)
            workflow_models[str(node.get("id") or "")] = {
                "name": model.get("name", model_id),
                "model_id": model_id,
                "params": model_params,
                **self._resolve_model_paths(model),
            }

        node_by_id = {str(node.get("id") or ""): node for node in nodes}
        order = topological_order(nodes, graph.get("edges") or []) or [
            str(node.get("id") or "") for node in nodes
        ]
        steps = [
            {
                "key": node_id,
                "label": NODE_LABELS.get(
                    str((node_by_id.get(node_id) or {}).get("type") or ""),
                    "节点",
                ),
                "status": "wait",
            }
            for node_id in order
        ]

        work = Work(
            id=new_id("wrk_"),
            title=title,
            model=f"自定义工作流 · {workflow_name}",
            model_id="",
            status=JobStatus.QUEUE.value,
            progress=0,
            duration="—",
            format="—",
            size="—",
            created_at=datetime.now().isoformat(timespec="seconds"),
            source_path=source_path,
            params=payload.get("params", {}) or {},
            steps=steps,
            workflow="workflow",
            mode="workflow",
        )
        record = work.to_dict()
        record["workflow_graph"] = graph
        record["workflow_models"] = workflow_models
        record["ui_locale"] = self._ui_locale(payload)
        self._repo.add(record)
        self._conversion.start(work.id)
        return self._view(record)

    @staticmethod
    def _ui_locale(payload: dict[str, Any]) -> str:
        """记录创建任务时的界面语言，运行日志按它翻译。"""
        return log_text.normalize_locale((payload or {}).get("ui_locale"))

    @classmethod
    def _workflow(cls, payload: dict[str, Any], mode: str = "single") -> str:
        value = str((payload or {}).get("workflow") or "auto_mix")
        if value not in cls._WORKFLOWS:
            return "auto_mix"
        if mode != "multi" and value in cls._VOCAL_MERGE_WORKFLOWS:
            return "auto_mix"
        return value

    @staticmethod
    def _vocal_enhancement(
        payload: dict[str, Any], workflow: str
    ) -> dict[str, Any]:
        raw = (payload or {}).get("vocal_enhancement") or {}
        if not isinstance(raw, dict):
            raw = {}
        level = str(raw.get("level") or "basic").strip().lower()
        if level not in {"basic", "advanced"}:
            level = "basic"

        def strength(key: str, default: float) -> float:
            try:
                value = float(raw.get(key, default))
            except (TypeError, ValueError):
                value = default
            if value != value:
                value = default
            return max(0.0, min(1.0, value))

        # 手动人声合并没有自动生成的整轨 AI 人声，增强应在编辑器导出后进行。
        enabled = bool(raw.get("enabled")) and workflow != "manual_vocal_merge"
        return {
            "enabled": enabled,
            "level": level,
            "pitch_correction": strength("pitch_correction", 0.45),
            "timing_alignment": strength("timing_alignment", 0.45),
            "timbre_focus": strength("timbre_focus", 0.60),
            "ai_eq": strength("ai_eq", 0.55),
            "ai_compressor": strength("ai_compressor", 0.45),
            "ai_exciter": strength("ai_exciter", 0.25),
            "stereo_width": strength("stereo_width", 0.30),
            "loudness_envelope": strength("loudness_envelope", 0.58),
        }

    @staticmethod
    def _preprocess(payload: dict[str, Any] | None) -> dict[str, Any]:
        raw = (payload or {}).get("preprocess") or {}
        if not isinstance(raw, dict):
            raw = {}
        enabled = raw.get("enabled", True) is not False
        engine = str(raw.get("engine") or "uvr").strip().lower()
        if engine not in {"uvr", "pymss"}:
            engine = "uvr"
        model = str(raw.get("pymss_model") or config.PYMSS_DEFAULT_MODEL).strip()
        harmony_enabled = bool(enabled and raw.get("harmony_removal_enabled"))
        harmony_model = str(
            raw.get("harmony_model") or config.PYMSS_DEFAULT_HARMONY_MODEL
        ).strip()
        return {
            "enabled": bool(enabled),
            "engine": engine,
            "pymss_model": model,
            "harmony_removal_enabled": harmony_enabled,
            "harmony_model": harmony_model,
        }

    @staticmethod
    def _resolve_model_paths(model: dict[str, Any] | None) -> dict[str, Any]:
        """从模型记录提取推理所需的文件路径与框架标识。

        映射规则由领域实体 ``ModelInfo.engine_paths`` 统一提供；这里只补充
        作品记录需要的附加字段 ``model_metadata``。
        """
        if not model:
            return {
                "framework": FRAMEWORK_DEFAULT,
                "main_model_path": "",
                "main_config_path": "",
                "diffusion_model_path": "",
                "diffusion_config_path": "",
                "index_path": "",
                "model_metadata": {},
            }
        info = ModelInfo.from_dict(model)
        return {**info.engine_paths(), "model_metadata": model.get("metadata") or {}}

    def retry(self, work_id: str) -> bool:
        work = self._repo.get(work_id)
        if not work:
            return False
        # 实时翻唱的归档记录没有普通转换任务所需的推理参数，不能按常规任务重跑。
        if work.get("workflow") == "realtime_cover":
            return False
        if work.get("mode") == "workflow":
            for node_id, entry in (work.get("workflow_models") or {}).items():
                model_id = str(entry.get("model_id") or "")
                model = self._models.get(model_id) if model_id else None
                if not model or not isinstance(entry, dict):
                    continue
                entry.update(self._resolve_model_paths(model))
                entry["params"] = ModelService.apply_detected_rvc_version(
                    model, entry.get("params") or {}
                )
        elif work.get("mode") == "multi":
            for model_id, entry in (work.get("seg_models") or {}).items():
                model = self._models.get(str(model_id))
                if not model or not isinstance(entry, dict):
                    continue
                entry.update(self._resolve_model_paths(model))
                entry["params"] = ModelService.apply_detected_rvc_version(
                    model, entry.get("params") or {}
                )
        else:
            model_id = str(work.get("model_id") or "")
            model = self._models.get(model_id) if model_id else None
            if model:
                work.update(self._resolve_model_paths(model))
                work["params"] = ModelService.apply_detected_rvc_version(
                    model, work.get("params") or {}
                )
        work["status"] = JobStatus.QUEUE.value
        work["progress"] = 0
        work["error"] = None
        enhancement_enabled = bool(
            (work.get("vocal_enhancement") or {}).get("enabled")
        )
        preprocess_record = work.get("preprocess") or {}
        preprocess_enabled = bool(preprocess_record.get("enabled", True))
        harmony_enabled = bool(
            preprocess_enabled and preprocess_record.get("harmony_removal_enabled")
        )
        if work.get("workflow") == "ai_enhancement":
            work["steps"] = default_steps_ai_enhancement()
        elif work.get("mode") == "workflow":
            wf_graph = work.get("workflow_graph") or {}
            wf_nodes = wf_graph.get("nodes") or []
            wf_by_id = {str(node.get("id") or ""): node for node in wf_nodes}
            wf_order = topological_order(wf_nodes, wf_graph.get("edges") or []) or [
                str(node.get("id") or "") for node in wf_nodes
            ]
            work["steps"] = [
                {
                    "key": node_id,
                    "label": NODE_LABELS.get(
                        str((wf_by_id.get(node_id) or {}).get("type") or ""),
                        "节点",
                    ),
                    "status": "wait",
                }
                for node_id in wf_order
            ]
        else:
            work["steps"] = (
                default_steps_multi(enhancement_enabled, preprocess_enabled, harmony_enabled)
                if work.get("mode") == "multi"
                else default_steps(enhancement_enabled, preprocess_enabled, harmony_enabled)
            )
        self._repo.update(work_id, work)
        self._conversion.start(work_id)
        return True

    def recover_stale(self) -> int:
        """把上次会话残留的 running/queue 任务标记为失败（其线程已随进程退出）。"""
        count = 0
        for work in self._repo.all():
            if work.get("status") in (JobStatus.RUNNING.value, JobStatus.QUEUE.value):
                work["status"] = JobStatus.FAILED.value
                work["error"] = "上次任务因程序退出而中断，请重试"
                for step in work.get("steps", []):
                    if step.get("status") == "active":
                        step["status"] = "failed"
                self._repo.update(work["id"], work)
                count += 1
        return count

    def rename(self, work_id: str, title: str) -> bool:
        """重命名作品（标题用于展示与导出文件名）。"""
        work = self._repo.get(work_id)
        if not work:
            return False
        new_title = (title or "").strip()
        if not new_title:
            return False
        work["title"] = new_title[:120]
        self._repo.update(work_id, work)
        return True

    def remove(self, work_id: str) -> bool:
        """删除作品：移除记录的同时真正删除该作品在本地生成的所有文件。

        作品的全部产物（人声分离结果、F0、推理/混音音频、日志等）都集中在
        ``config.WORKS_DIR/<work_id>`` 目录内，整目录删除即可彻底清理。
        用户自备的源音频（source_path，可能在音乐库或任意位置）不在此删除范围。
        """
        if not self._repo.get(work_id):
            return False
        work = self._repo.get(work_id) or {}
        self._repo.remove(work_id)
        self._purge_work_dir(work_id)
        self._purge_work_cache(work_id, work)
        return True

    def _purge_work_dir(self, work_id: str) -> None:
        """删除作品目录（校验其确实位于 WORKS_DIR 内，避免误删任意路径）。"""
        if not work_id:
            return
        try:
            base = config.WORKS_DIR.resolve()
            target = self._files.work_dir(work_id).resolve()
        except OSError:
            return
        # 仅允许删除 WORKS_DIR 下的子目录，防止 work_id 含 .. 等导致越界
        if target.parent != base or not target.exists():
            return
        self._files.remove_tree(target)

    def _purge_work_cache(self, work_id: str, work: dict[str, Any] | None = None) -> None:
        """删除作品关联的试听缓存和实时会话目录，不触碰用户导出的文件。"""
        if not work_id:
            return
        try:
            temp_dir = config.TEMP_DIR.resolve()
        except OSError:
            return
        for kind in ("output", "instrumental", "vocals"):
            target = temp_dir / f"{work_id}_{kind}.mp3"
            try:
                if target.parent == temp_dir and target.is_file():
                    target.unlink()
            except OSError:
                continue
        session_id = str((work or {}).get("realtime_session_id") or "").strip()
        if not session_id or Path(session_id).name != session_id:
            return
        realtime_base = temp_dir / "realtime-covers"
        session_dir = realtime_base / session_id
        try:
            if session_dir.parent == realtime_base and session_dir.is_dir():
                self._files.remove_tree(session_dir)
        except OSError:
            return

    @staticmethod
    def _view(work: dict[str, Any]) -> dict[str, Any]:
        """对外视图：补充展示用的相对时间字段，隐藏内部路径无需特别处理。"""
        view = dict(work)
        view["time"] = WorkService._relative_time(work.get("created_at", ""))
        view["output"] = work.get("output_path")
        return view

    @staticmethod
    def _relative_time(iso: str) -> str:
        if not iso:
            return "—"
        try:
            created = datetime.fromisoformat(iso)
        except ValueError:
            return iso
        delta = datetime.now() - created
        secs = int(delta.total_seconds())
        if secs < 60:
            return "刚刚"
        if secs < 3600:
            return f"{secs // 60} 分钟前"
        if secs < 86400:
            return f"{secs // 3600} 小时前"
        if secs < 172800:
            return "昨天"
        return created.strftime("%m-%d %H:%M")
