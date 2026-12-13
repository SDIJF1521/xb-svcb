from __future__ import annotations

import configparser
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
MANIFEST_BUILDER = ROOT / "installer" / "build_online_manifest.py"
ONLINE_SCRIPT = ROOT / "installer" / "xb-svcb-online.iss"
OFFLINE_SCRIPT = ROOT / "installer" / "xb-svcb.iss"
APP_EXE_VERSION = ROOT / "installer" / "xb-svcb-version.txt"
ONLINE_BUILD = ROOT / "installer" / "build-online.ps1"
MODELSCOPE_BUILD = ROOT / "installer" / "build-online-modelscope.ps1"
MODELSCOPE_PUBLISH = ROOT / "installer" / "publish-modelscope.ps1"
# 默认发布仓库；改仓库名时这里与两个 PowerShell 脚本必须一起改。
MODELSCOPE_REPO = "lkpp233/xb-svcb"


def _read_version(path: Path, pattern: str) -> str:
    match = re.search(pattern, path.read_text(encoding="utf-8"))
    assert match, f"version not found in {path}"
    return match.group(1)


RELEASE_VERSION = _read_version(
    ROOT / "app" / "config.py", r'APP_VERSION\s*=\s*["\']([^"\']+)["\']'
)


def _load_manifest_builder():
    spec = importlib.util.spec_from_file_location(
        "xb_build_online_manifest", MANIFEST_BUILDER
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _write_release_files(dist: Path, builder) -> None:
    dist.mkdir(parents=True, exist_ok=True)
    for stack, base_name in builder.STACK_BASE_NAMES.items():
        (dist / f"{base_name}.exe").write_bytes(f"setup:{stack}".encode())
        # Create out of order to prove manifest ordering is numeric, not lexical.
        (dist / f"{base_name}-2.bin").write_bytes(f"part2:{stack}".encode())
        (dist / f"{base_name}-1.bin").write_bytes(f"part1:{stack}".encode())


def test_online_manifest_pins_every_release_artifact(tmp_path: Path) -> None:
    builder = _load_manifest_builder()
    dist = tmp_path / "dist"
    output = dist / "online-manifest.ini"
    _write_release_files(dist, builder)

    manifest = builder.build_manifest(dist, output, RELEASE_VERSION)

    assert manifest["release"]["version"] == RELEASE_VERSION
    assert manifest["release"]["stacks"].split(",") == list(
        builder.STACK_BASE_NAMES
    )
    for stack, base_name in builder.STACK_BASE_NAMES.items():
        section = manifest[f"stack.{stack}"]
        expected_names = [
            f"{base_name}.exe",
            f"{base_name}-1.bin",
            f"{base_name}-2.bin",
        ]
        assert section["count"] == "3"
        assert section["setup"] == expected_names[0]
        assert [section[f"file{i}"] for i in range(3)] == expected_names
        for index, name in enumerate(expected_names):
            content = (dist / name).read_bytes()
            assert section[f"sha256_{index}"] == hashlib.sha256(content).hexdigest()
            assert section[f"size_{index}"] == str(len(content))

    parsed = configparser.ConfigParser(interpolation=None)
    parsed.read(output, encoding="utf-8")
    assert parsed["stack.cu128"]["file1"] == "XB-SVCB-Setup-CUDA128-1.bin"


def test_online_manifest_requires_all_five_packages(tmp_path: Path) -> None:
    builder = _load_manifest_builder()
    dist = tmp_path / "dist"
    _write_release_files(dist, builder)
    missing_base = builder.STACK_BASE_NAMES["directml"]
    (dist / f"{missing_base}.exe").unlink()

    with pytest.raises(FileNotFoundError):
        builder.build_manifest(dist, dist / "online-manifest.ini", RELEASE_VERSION)


def test_existing_online_manifest_can_be_validated_without_release_files(
    tmp_path: Path,
) -> None:
    builder = _load_manifest_builder()
    dist = tmp_path / "dist"
    output = dist / "online-manifest.ini"
    _write_release_files(dist, builder)
    builder.build_manifest(dist, output, RELEASE_VERSION)
    for artifact in dist.iterdir():
        if artifact != output:
            artifact.unlink()

    manifest = builder.validate_existing_manifest(output, RELEASE_VERSION)

    assert manifest["release"]["version"] == RELEASE_VERSION
    assert manifest["stack.cu128"]["setup"] == "XB-SVCB-Setup-CUDA128.exe"


def test_existing_online_manifest_rejects_invalid_hash(tmp_path: Path) -> None:
    builder = _load_manifest_builder()
    dist = tmp_path / "dist"
    output = dist / "online-manifest.ini"
    _write_release_files(dist, builder)
    builder.build_manifest(dist, output, RELEASE_VERSION)
    text = output.read_text(encoding="utf-8")
    output.write_text(re.sub(r"sha256_0=[0-9a-f]{64}", "sha256_0=bad", text, count=1), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid SHA-256"):
        builder.validate_existing_manifest(output, RELEASE_VERSION)


def test_online_manifest_rejects_noncontiguous_split_volumes(tmp_path: Path) -> None:
    builder = _load_manifest_builder()
    dist = tmp_path / "dist"
    base_name = builder.STACK_BASE_NAMES["cpu"]
    dist.mkdir()
    (dist / f"{base_name}.exe").write_bytes(b"setup")
    (dist / f"{base_name}-1.bin").write_bytes(b"one")
    (dist / f"{base_name}-3.bin").write_bytes(b"three")

    with pytest.raises(ValueError, match="not contiguous"):
        builder.collect_stack(dist, "cpu")


def test_online_inno_script_localizes_and_verifies_downloads() -> None:
    script = ONLINE_SCRIPT.read_text(encoding="utf-8")

    assert f'#define MyAppVersion "{RELEASE_VERSION}"' in script
    assert 'Name: "zhcn"; MessagesFile: "languages\\ChineseSimplified.isl"' in script
    assert 'Name: "en"; MessagesFile: "compiler:Default.isl"' in script
    assert 'Name: "ja"; MessagesFile: "languages\\Japanese.isl"' in script
    assert "DownloadPage.Add(ArtifactUrl(ManifestName), ManifestName," in script
    assert "'{#XB_ONLINE_MANIFEST_SHA256}'" in script
    assert "--continue-at - --output" in script
    assert "PartialPath := DestinationPath + '.part'" in script
    assert "MarkerPath := ExpandConstant('{tmp}\\\\xb_svcb_curl_' + IntToStr(ArtifactIndex) + '.exitcode')" in script
    assert "ScriptPath := ExpandConstant('{tmp}\\\\xb_svcb_curl_' + IntToStr(ArtifactIndex) + '.cmd')" in script
    assert "PowerShellScriptPath := ExpandConstant('{tmp}\\\\xb_svcb_download_' + IntToStr(ArtifactIndex) + '.ps1')" in script
    assert "CmdLine := '/d /c call ' + QuoteCommandArg(ScriptPath)" in script
    assert "until FileExists(MarkerPath);" in script
    assert "OpenProcess" not in script
    assert "GetExitCodeProcess" not in script
    assert "RenameFile(PartialPath, DestinationPath)" in script
    assert "GetSHA256OfFile(PartialPath)" in script
    assert "ProgressUnits := Integer(((CompletedArtifactBytes + CompletedBytes) * 1000) div PendingArtifactBytes)" in script
    assert "ArtifactProgressPage.SetProgress(ProgressUnits, 1000)" in script
    assert "function PowerShellPath" in script
    assert "Invoke-WebRequest -UseBasicParsing -Uri" in script
    assert "ArtifactProgressPage := CreateOutputProgressPage" in script
    assert "AddBackslash(ExpandConstant('{tmp}')) +\n          DownloadedArtifactNames[Index]" not in script
    assert "function IsSafeBaseName" in script
    assert "function IsHexHash" in script
    assert "GetIniString(SectionName, 'file0'" in script
    assert "GetIniString(SectionName, 'size_' + IntToStr(Index), '0', ManifestPath)" in script
    assert "GetIniString(SectionName, 'size' + IntToStr(Index), '0', ManifestPath)" not in script
    assert "ActiveLanguage()" in script
    assert "ewWaitUntilTerminated" in script
    assert "Get-CimInstance Win32_VideoController" in script
    assert "--query-gpu=compute_cap" in script
    assert "ExpandConstant('{src}')" in script
    assert "XB-SVCB-Downloads\\{#MyAppVersion}\\" in script
    assert "ForceDirectories(DownloadDirectory)" in script
    assert "DownloadedSetup := AddBackslash(DownloadDirectory) + SetupName" in script
    assert "PlanPage := CreateCustomPage" in script
    assert "PlanDetailLabel.Caption := M('OnlinePlanReady');" in script
    assert "else\n    PlanDetailLabel.Caption := M('OnlinePreparing');" not in script
    assert "else if CurPageID = PlanPage.ID then" in script
    assert "Result := DownloadArtifacts();" in script
    assert "OnlinePlanCache" in script
    assert "GetSHA256OfFile(DestinationPath)" in script
    assert "ManifestPrepared" in script
    assert "if PendingArtifactCount = 0 then" in script
    assert "OnlineInstalling" in script
    assert "DownloadDirectory, SW_SHOW, ewNoWait, ResultCode" in script
    assert "DownloadDirectory, SW_SHOW, ewWaitUntilTerminated, ResultCode" not in script
    assert "WizardForm.StatusLabel.Caption := M('OnlineLaunched')" in script

    custom = script.split("[CustomMessages]", 1)[1].split("[Code]", 1)[0]
    catalogs: dict[str, set[str]] = {
        language: set() for language in ("zhcn", "en", "ja")
    }
    for language, key in re.findall(
        r"^(zhcn|en|ja)\.([A-Za-z0-9]+)=", custom, re.MULTILINE
    ):
        catalogs[language].add(key)
    assert catalogs["zhcn"]
    assert catalogs["zhcn"] == catalogs["en"] == catalogs["ja"]

    code = script.split("[Code]", 1)[1]
    referenced = set(re.findall(r"\bM(?:[12])?\('([A-Za-z0-9]+)'", code))
    assert referenced <= catalogs["en"]
    assert re.findall(r"'[^'\r\n]*[\u4e00-\u9fff][^'\r\n]*'", code) == []


def test_online_build_uses_public_url_without_oss_credentials() -> None:
    build = ONLINE_BUILD.read_text(encoding="utf-8")

    assert "$env:XB_OSS_BASE_URL" in build
    assert "must use HTTPS" in build
    assert "plain HTTP is allowed only for localhost tests" in build
    assert "Get-FileHash -LiteralPath $ManifestPath -Algorithm SHA256" in build
    assert "/DXB_ONLINE_BASE_URL=$publicBaseUrl" in build
    assert "/DXB_ONLINE_MANIFEST_SHA256=$manifestHash" in build
    assert "[switch]$ReuseManifest" in build
    assert "--validate-existing $ManifestPath" in build
    assert "AccessKey" not in build
    assert "Secret" not in build


def test_online_installer_supports_a_separate_modelscope_edition() -> None:
    build = ONLINE_BUILD.read_text(encoding="utf-8")
    wrapper = MODELSCOPE_BUILD.read_text(encoding="utf-8")
    script = ONLINE_SCRIPT.read_text(encoding="utf-8")

    assert "[ValidateSet('oss', 'modelscope')]" in build
    assert "Normalize-ModelScopeRepo" in build
    assert "Normalize-ModelScopeRevision" in build
    assert "Normalize-ModelScopePath" in build
    assert "XB_MODELSCOPE_REPO" in build
    assert "ModelScopeRoot" in build
    assert "/DXB_ONLINE_MODELSCOPE=1" in build
    assert "/DXB_ONLINE_OUTPUT_FILENAME=XB-SVCB-Online-Setup-ModelScope" in build
    assert "Source = 'modelscope'" in wrapper
    assert "build-online.ps1" in wrapper
    assert "#ifdef XB_ONLINE_MODELSCOPE" in script
    assert "https://www.modelscope.cn/api/v1/models/" in script
    assert "?Revision={#XB_ONLINE_MODELSCOPE_REVISION}" in script
    assert "if '{#XB_ONLINE_MODELSCOPE_PATH}' <> '' then" in script
    assert "Result := Result + '{#XB_ONLINE_MODELSCOPE_PATH}/';" in script
    assert "OutputBaseFilename={#XB_ONLINE_OUTPUT_FILENAME}" in script
    assert "XB-SVCB 在线安装器（魔搭社区版）" in script
    assert f"[string]$Repo = '{MODELSCOPE_REPO}'" in wrapper
    assert "[string]$Revision," in wrapper
    assert "if ($Revision) { $forward.ModelScopeRevision = $Revision }" in wrapper
    source_files_url = (
        f"https://www.modelscope.cn/models/{MODELSCOPE_REPO}/files"
        f"?version=v{RELEASE_VERSION}"
    )
    assert source_files_url in wrapper
    assert "ModelScopeRoot = $true" in wrapper
    assert 'else { "v$appVersion" }' in build


def test_modelscope_publish_script_uploads_before_tagging() -> None:
    script = MODELSCOPE_PUBLISH.read_text(encoding="utf-8")

    assert f"[string]$Repo = '{MODELSCOPE_REPO}'" in script
    assert "build_online_manifest.py" in script
    assert "build-online.ps1" in script
    assert "--revision master" in script
    assert "/repo/tag" in script
    assert script.index("upload $Repo $stage") < script.index("/repo/tag")
    assert "$Revision = \"v$appVersion\"" in script


def test_release_installers_use_the_web_favicon_as_the_canonical_icon() -> None:
    offline = (ROOT / "installer" / "xb-svcb.iss").read_text(encoding="utf-8")
    online = ONLINE_SCRIPT.read_text(encoding="utf-8")
    spec = (ROOT / "installer" / "xb-svcb-app.spec").read_text(encoding="utf-8")

    assert "SetupIconFile=..\\web\\public\\favicon.ico" in offline
    assert 'Source: "..\\web\\public\\favicon.ico"' in offline
    assert "SetupIconFile=..\\web\\public\\favicon.ico" in online
    assert 'ICON = ROOT / "web" / "public" / "favicon.ico"' in spec
    assert "assets\\icon\\xb-svcb.ico" not in offline
    assert "assets" not in spec.split("ICON =", 1)[1].splitlines()[0]


def test_release_package_requires_splash_and_tray_assets() -> None:
    """启动动画/托盘图标来自 web/dist，打包前必须确认它们真的进了前端产物。"""
    build = (ROOT / "installer" / "build.ps1").read_text(encoding="utf-8")
    spec = (ROOT / "installer" / "xb-svcb-app.spec").read_text(encoding="utf-8")

    for asset in ("splash.html", "log.png", "favicon.ico"):
        assert rf'Require-File (Join-Path $Root "web\dist\{asset}")' in build
        assert rf'Require-File (Join-Path $stagedInternal "web\dist\{asset}")' in build

    assert 'datas += [(str(APP.parent / "web" / "dist"), "web/dist")]' in spec
    assert "Assert-AppPayloadFresh" in build
    assert "Get-ChildItem -LiteralPath $webDist -Recurse -File" in build

    splash = (ROOT / "web" / "public" / "splash.html").read_text(encoding="utf-8")
    assert "./log.png" in splash
    assert "xb-theme" in splash
    assert "xb-locale" in splash


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell installer build")
@pytest.mark.parametrize("flag", ["-Help", "-h", "--help"])
def test_online_installer_build_help_exits_before_release_checks(
    tmp_path: Path, flag: str
) -> None:
    script = tmp_path / "build-online.ps1"
    script.write_bytes(ONLINE_BUILD.read_bytes())

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            flag,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Usage: .\\installer\\build-online.ps1" in result.stdout
    assert "-BaseUrl" in result.stdout
    assert "Online installer validation passed" not in result.stdout


def test_release_version_is_aligned_across_app_frontend_and_installers() -> None:
    """Mirror the build.ps1 gate so a partial version bump fails in unit tests."""

    version = RELEASE_VERSION
    escaped = re.escape(version)
    pyproject = (ROOT / "app" / "pyproject.toml").read_text(encoding="utf-8")
    uv_lock = (ROOT / "app" / "uv.lock").read_text(encoding="utf-8")
    exe_version = APP_EXE_VERSION.read_text(encoding="utf-8")
    offline = OFFLINE_SCRIPT.read_text(encoding="utf-8")
    online = ONLINE_SCRIPT.read_text(encoding="utf-8")
    web_package = json.loads(
        (ROOT / "web" / "package.json").read_text(encoding="utf-8")
    )
    web_lock = (ROOT / "web" / "package-lock.json").read_text(encoding="utf-8")

    assert re.search(rf'(?m)^version\s*=\s*"{escaped}"', pyproject)
    assert re.search(
        rf'\[\[package\]\]\s*name\s*=\s*"app"\s*version\s*=\s*"{escaped}"',
        uv_lock,
    )
    assert f"ProductVersion', u'{version}'" in exe_version
    assert f"#define MyAppVersion \"{version}\"" in offline
    assert f"#define MyAppVersion \"{version}\"" in online
    assert web_package["version"] == version
    assert len(re.findall(rf'"name": "web",\s*"version": "{escaped}"', web_lock)) == 2

    notes_stem = f"release_notes_v{version.replace('.', '_')}"
    for suffix in ("", ".en", ".ja"):
        notes = ROOT / "docs" / "release-notes" / f"{notes_stem}{suffix}.md"
        assert notes.is_file(), notes
        assert f"{notes_stem}{suffix}.md" in offline
