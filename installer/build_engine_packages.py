"""Build ModelScope engine packages for ``lkpp233/xb_svcb_engine``.

The installer ships the SVC engine payload on a fresh install.  All four
singing conversion engines (So-VITS-SVC, RVC, SeedVC and DDSP-SVC) are also
published here so Engine Manager can restore an engine after it is deselected
and its local source/weights are removed.  The per-stack offline wheelhouses
needed to reconfigure shared runtimes are published here too; when a shared
runtime is missing, the app downloads the matching wheelhouse and rebuilds it.
UVR, PyMSS and AI Vocal Enhancement remain installer-managed.

Usage:
    python installer/build_engine_packages.py --output .tmp/engine-packages
    python installer/build_engine_packages.py --output .tmp/engine-packages --wheels
    python installer/build_engine_packages.py --output .tmp/engine-packages \
        --upload --token <modelscope token>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "xb-svcb.engine.v1"
REPO_ID = "lkpp233/xb_svcb_engine"
MANIFEST_NAME = "xb-svcb-engine.json"
STACKS = ("cpu", "rocm10", "directml", "cu126", "cu128")

# component id -> engine directory under engines/ and required marker files.
PACKAGES: dict[str, dict[str, Any]] = {
    "svc": {
        "dir": "engines/so-vits-svc",
        "markers": [
            "engines/so-vits-svc/inference/infer_tool.py",
            "engines/so-vits-svc/pretrain/checkpoint_best_legacy_500.pt",
            "engines/so-vits-svc/pretrain/rmvpe.pt",
            "engines/so-vits-svc/pretrain/nsf_hifigan/model",
            "engines/so-vits-svc/pretrain/fcpe.pt",
        ],
    },
    "rvc": {
        "dir": "engines/rvc",
        "markers": [
            "engines/rvc/rvc_session.py",
            "engines/rvc/infer/modules/vc/pipeline.py",
            "engines/rvc/pretrain/hubert_base.pt",
            "engines/rvc/pretrain/rmvpe.pt",
        ],
    },
    "seedvc": {
        "dir": "engines/seed-vc",
        "markers": [
            "engines/seed-vc/inference.py",
            "engines/seed-vc/checkpoints/campplus_cn_common.bin",
            "engines/seed-vc/checkpoints/local_whisper_small/model.safetensors",
            "engines/seed-vc/checkpoints/local_bigvgan_v2_44khz_128band_512x/bigvgan_generator.pt",
            "engines/seed-vc/checkpoints/rmvpe.pt",
        ],
    },
    "ddsp": {
        "dir": "engines/ddsp-svc",
        "markers": [
            "engines/ddsp-svc/main_reflow.py",
            "engines/ddsp-svc/pretrain/contentvec/pytorch_model.bin",
            "engines/ddsp-svc/pretrain/rmvpe/model.pt",
            "engines/ddsp-svc/pretrain/nsf_hifigan/model",
        ],
    },
}

SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".tmp",
    "logs",
    "outputs",
}
SKIP_SUFFIXES = {".pyc", ".pyo"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _skip(path: Path) -> bool:
    lower = {part.lower() for part in path.parts}
    if lower & SKIP_DIRS:
        return True
    return path.suffix.lower() in SKIP_SUFFIXES


def _build_payload(root: Path, output: Path, component: str, spec: dict[str, Any]) -> dict[str, Any]:
    engine_dir = root / spec["dir"]
    if not engine_dir.is_dir():
        raise FileNotFoundError(f"engine source directory missing: {engine_dir}")
    for marker in spec["markers"]:
        if not (root / marker).is_file():
            raise FileNotFoundError(f"engine marker missing for {component}: {marker}")
    archive = output / "packages" / f"{component}.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as zf:
        for path in sorted(engine_dir.rglob("*")):
            if not path.is_file() or _skip(path.relative_to(engine_dir)):
                continue
            relative = (Path(spec["dir"]) / path.relative_to(engine_dir)).as_posix()
            zf.write(path, relative)
    return {
        "file": archive.relative_to(output).as_posix(),
        "sha256": _sha256(archive),
        "size": archive.stat().st_size,
        "markers": list(spec["markers"]),
    }


def _zip_tree(directory: Path, archive: Path) -> None:
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as zf:
        for path in sorted(directory.rglob("*")):
            if not path.is_file():
                continue
            zf.write(path, path.relative_to(directory).as_posix())


def _build_wheels(root: Path, output: Path, stacks: list[str]) -> dict[str, dict[str, Any]]:
    stage_file = root / "installer" / "stage_wheelhouse.py"
    if not stage_file.is_file():
        raise FileNotFoundError(stage_file)
    sys.path.insert(0, str(root / "installer"))
    try:
        import stage_wheelhouse  # type: ignore[import-not-found]
    finally:
        sys.path.pop(0)
    wheels: dict[str, dict[str, Any]] = {}
    for stack in stacks:
        if stack not in STACKS:
            continue
        stage_dir = root / ".tmp" / f"engine-wheelhouse-{stack}"
        if stage_dir.exists():
            shutil.rmtree(stage_dir)
        try:
            stage_wheelhouse.stage_wheelhouse(root, stack, stage_dir)
        except Exception as exc:  # noqa: BLE001 - optional per-stack wheelhouse
            print(f"[warn] skip {stack} offline wheels: {exc}", flush=True)
            continue
        archive = output / "wheels" / f"{stack}.zip"
        _zip_tree(stage_dir, archive)
        shutil.rmtree(stage_dir, ignore_errors=True)
        wheels[stack] = {
            "file": archive.relative_to(output).as_posix(),
            "sha256": _sha256(archive),
            "size": archive.stat().st_size,
        }
    return wheels


def _write_manifest(output: Path, version: str, components: dict[str, Any], wheels: dict[str, Any]) -> Path:
    payload = {
        "schema": SCHEMA,
        "version": version,
        "repository": REPO_ID,
        "components": components,
        "wheels": wheels,
    }
    path = output / MANIFEST_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _upload(output: Path, repo_id: str, token: str) -> None:
    try:
        from modelscope.hub.api import HubApi
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"需要 modelscope SDK 才能上传：{exc}") from exc
    api = HubApi()
    api.login(token)
    files = sorted(path for path in output.rglob("*") if path.is_file())
    for path in files:
        relative = path.relative_to(output).as_posix()
        print(f"[upload] {repo_id}/{relative}", flush=True)
        api.upload_file(
            path_or_fileobj=str(path),
            path_in_repo=relative,
            repo_id=repo_id,
            token=token,
            commit_message=f"upload {relative} via XB-SVCB engine packager",
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Build ModelScope engine packages")
    parser.add_argument("--output", type=Path, default=ROOT / ".tmp" / "engine-packages")
    parser.add_argument("--version", default="1.0")
    parser.add_argument(
        "--components",
        nargs="*",
        choices=sorted(PACKAGES),
        default=["svc", "rvc", "seedvc", "ddsp"],
        help="engine payloads to package (default: all four)",
    )
    parser.add_argument(
        "--wheels",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="stage per-stack offline wheelhouses (use --no-wheels to skip)",
    )
    parser.add_argument("--stacks", nargs="*", choices=list(STACKS), default=list(STACKS))
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--token", default=os.environ.get("MODELSCOPE_API_TOKEN", ""))
    parser.add_argument("--repo", default=REPO_ID)
    args = parser.parse_args()

    output = args.output.expanduser().resolve()
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True, exist_ok=True)
    components = {
        component: _build_payload(ROOT, output, component, PACKAGES[component])
        for component in args.components
    }
    wheels = _build_wheels(ROOT, output, args.stacks) if args.wheels else {}
    manifest = _write_manifest(output, args.version, components, wheels)
    print(f"manifest: {manifest}")
    print(f"components: {', '.join(sorted(components))}")
    print(f"wheels: {', '.join(sorted(wheels)) or '(none)'}")
    if args.upload:
        if not args.token:
            parser.error("--upload requires --token or MODELSCOPE_API_TOKEN")
        _upload(output, args.repo, args.token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
