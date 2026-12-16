from __future__ import annotations

import os
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from install.configure_user_env import merge_user_path


DETECTOR = ROOT / "install" / "detect_python.bat"
INSTALLER_SCRIPT = ROOT / "installer" / "xb-svcb.iss"


def _load_wheelhouse_module():
    script = ROOT / "install" / "prepare_wheelhouse.py"
    spec = importlib.util.spec_from_file_location("xb_prepare_wheelhouse", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_install_module():
    script = ROOT / "install" / "install.py"
    spec = importlib.util.spec_from_file_location("xb_install", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run_detector(tmp_path: Path, candidate: Path) -> subprocess.CompletedProcess[str]:
    wrapper = tmp_path / "run_detector.bat"
    wrapper.write_text(
        "@echo off\n"
        "chcp 65001 >nul\n"
        f'call "{DETECTOR}"\n'
        'set "DETECT_RC=%ERRORLEVEL%"\n'
        'echo EXE=%XB_PYTHON_EXE%\n'
        'echo DIR=%XB_PYTHON_DIR%\n'
        'exit /b %DETECT_RC%\n',
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
    env["LOCALAPPDATA"] = str(tmp_path / "empty-local-app-data")
    env["XB_PYTHON_EXE"] = str(candidate)
    env["XB_PYTHON_DIR"] = ""
    return subprocess.run(
        ["cmd.exe", "/d", "/c", str(wrapper)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )


@pytest.mark.skipif(os.name != "nt", reason="Windows cmd.exe detector")
def test_python_detector_accepts_runnable_python_312_or_newer(tmp_path: Path) -> None:
    result = _run_detector(tmp_path, Path(sys.executable))

    assert result.returncode == 0, result.stdout + result.stderr
    assert f"EXE={Path(sys.executable).resolve()}" in result.stdout
    assert f"DIR={Path(sys.executable).resolve().parent}" in result.stdout


@pytest.mark.skipif(os.name != "nt", reason="Windows cmd.exe detector")
def test_python_detector_rejects_an_executable_that_is_not_python(
    tmp_path: Path,
) -> None:
    not_python = Path(os.environ["SystemRoot"]) / "System32" / "where.exe"

    result = _run_detector(tmp_path, not_python)

    assert result.returncode == 1
    assert "EXE=" in result.stdout
    assert str(not_python) not in result.stdout


@pytest.mark.skipif(os.name != "nt", reason="Windows cmd.exe detector")
def test_python_detector_does_not_trust_a_stale_exported_path(tmp_path: Path) -> None:
    wrapper = tmp_path / "run_detector_stale.bat"
    wrapper.write_text(
        "@echo off\n"
        "chcp 65001 >nul\n"
        f'call "{DETECTOR}"\n'
        'set "DETECT_RC=%ERRORLEVEL%"\n'
        'echo EXE=%XB_PYTHON_EXE%\n'
        'exit /b %DETECT_RC%\n',
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
    env["LOCALAPPDATA"] = str(tmp_path / "empty-local-app-data")
    env["XB_PYTHON_EXE"] = str(tmp_path / "old" / "python.exe")
    env["XB_PYTHON_DIR"] = str(Path(sys.executable).resolve().parent)

    result = subprocess.run(
        ["cmd.exe", "/d", "/c", str(wrapper)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert f"EXE={Path(sys.executable).resolve()}" in result.stdout


@pytest.mark.skipif(os.name != "nt", reason="Windows cmd.exe detector")
def test_python_detector_rejects_directory_named_python_exe(tmp_path: Path) -> None:
    candidate = tmp_path / "python.exe"
    candidate.mkdir()
    result = _run_detector(tmp_path, candidate)
    assert result.returncode == 1
    assert "EXE=\n" in result.stdout


def test_ffmpeg_bin_is_added_to_user_path_once() -> None:
    current = r"C:\Windows\System32;C:\Tools"
    ffmpeg_bin = r"C:\Apps\XB-SVCB\tools\ffmpeg\bin"

    merged, added, existing = merge_user_path(current, [ffmpeg_bin, ffmpeg_bin + "\\"])

    assert merged == current + ";" + ffmpeg_bin
    assert added == [ffmpeg_bin]
    assert existing == [ffmpeg_bin + "\\"]


def test_installer_explicitly_packages_and_validates_python_detector() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    prereqs = (ROOT / "install_prereqs.bat").read_text(encoding="utf-8")

    assert 'Source: "..\\install\\detect_python.bat"' in script
    assert "install\\detect_python.bat')) then" in script
    assert "function PythonPathCommandAvailable" in script
    assert "\\windowsapps\\" in script
    assert "M1('PythonNotRunnable', '.venv-plugins')" in script
    assert "M1('PythonNotRunnable', 'UVR')" in script
    assert 'if defined XB_PYTHON_DIR if exist "%XB_PYTHON_DIR%\\python.exe" set "XB_PYTHON_EXE=' not in prereqs


def test_installer_packages_and_locks_bundled_python312() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    build = (ROOT / "installer" / "build.ps1").read_text(encoding="utf-8")
    build_all = (ROOT / "installer" / "build-all-packages.ps1").read_text(encoding="utf-8")
    detector = DETECTOR.read_text(encoding="utf-8")

    assert 'Source: "..\\.tmp\\python312-runtime\\*"' in script
    assert 'DestDir: "{app}\\tools\\python312"' in script
    assert "PythonPathPage := CreateInputFilePage(" in script
    assert "PythonPathPage.Values[0] := ExpandConstant('{app}\\tools\\python312\\python.exe');" in script
    assert "sys.version_info[:2] == (3, 12)" in script
    assert "BatchEscape(SelectedPython)" in script
    assert "PathJoin(AppDir, 'tools\\python312\\python.exe')" in script
    assert "Stage-Python312Runtime $buildPython" in build
    assert "Lib\\site-packages" in build
    assert "ForceDirectories" in script
    assert "[string]$Python" in build
    assert "Resolve-BuildPython312 $Python" in build
    assert "[string]$Python" in build_all
    assert "py.exe may exist without a registered 3.12 runtime" in build
    assert "& $BuildScript -Python $BuildPython @buildArgs" in build_all
    assert "py -3.12" in detector
    assert '%~dp0..\\tools\\python312\\python.exe' in detector
    assert "sys.version_info[:2] == (3, 12)" in detector


def test_installer_packages_and_uses_bundled_git_runtime() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    build = (ROOT / "installer" / "build.ps1").read_text(encoding="utf-8")
    prereqs = (ROOT / "install_prereqs.bat").read_text(encoding="utf-8")
    setup = (ROOT / "setup_env.bat").read_text(encoding="utf-8")

    assert 'Source: "..\\.tmp\\git-runtime\\*"' in script
    assert 'DestDir: "{app}\\tools\\git"' in script
    assert "PathJoin(AppDir, 'tools\\git\\cmd\\git.exe')" in script
    assert "ExpandConstant('{app}\\tools\\git')" in script
    assert "BundledGit" in script
    assert "function Stage-GitRuntime" in build
    assert "MinGit-2.47.1-64-bit.zip" in build
    assert "Stage-GitRuntime $Git" in build
    assert 'Require-File (Join-Path $Root ".tmp\\git-runtime\\cmd\\git.exe")' in build
    assert 'if not defined XB_GIT_DIR if exist "%~dp0tools\\git\\cmd\\git.exe"' in prereqs
    assert "if defined XB_GIT_DIR (" in prereqs
    assert "bundled Git found" in prereqs
    assert 'if not defined XB_GIT_BIN if exist "%~dp0tools\\git\\cmd\\git.exe"' in setup


def test_installer_detects_vbcable_and_provides_manual_official_download() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    prereqs = (ROOT / "install_prereqs.bat").read_text(encoding="utf-8")

    assert "function VbCableAvailable(): Boolean;" in script
    assert "CABLE Input" in script
    assert "CABLE Output" in script
    assert "https://vb-audio.com/Cable/" in script
    assert "VbCableDownloadButton" in script
    assert ":CHECK_VBCABLE" in prereqs
    assert "https://vb-audio.com/Cable/" in prereqs
    assert "XB_VBCABLE_READY" in prereqs


def test_installer_localization_catalog_covers_all_supported_languages() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")

    assert 'Name: "zhcn"; MessagesFile: "languages\\ChineseSimplified.isl"' in script
    assert 'Name: "en"; MessagesFile: "compiler:Default.isl"' in script
    assert 'Name: "ja"; MessagesFile: "languages\\Japanese.isl"' in script
    assert "ShowLanguageDialog=yes" in script
    assert "LanguageDetectionMethod=uilanguage" in script

    language_dir = ROOT / "installer" / "languages"
    chinese = (language_dir / "ChineseSimplified.isl").read_text(encoding="utf-8")
    japanese = (language_dir / "Japanese.isl").read_text(encoding="utf-8")
    assert "LanguageID=$0804" in chinese
    assert "LanguageID=$0411" in japanese

    section = script.split("[CustomMessages]", 1)[1].split("[Tasks]", 1)[0]
    catalogs: dict[str, set[str]] = {language: set() for language in ("zhcn", "en", "ja")}
    for language, key in re.findall(r"^(zhcn|en|ja)\.([A-Za-z0-9]+)=", section, re.MULTILINE):
        catalogs[language].add(key)

    assert catalogs["zhcn"]
    assert catalogs["zhcn"] == catalogs["en"] == catalogs["ja"]

    code = script.split("[Code]", 1)[1]
    referenced = set(re.findall(r"\bM(?:[1-4])?\('([A-Za-z0-9]+)'", code))
    referenced.update(re.findall(r"\{cm:([A-Za-z0-9]+)", script))
    assert referenced <= catalogs["en"]

    cjk_literals = re.findall(r"'[^'\r\n]*[\u4e00-\u9fff][^'\r\n]*'", code)
    assert cjk_literals == []


def test_installer_entrypoints_pin_utf8_and_install_drive_caches() -> None:
    setup_env = (ROOT / "setup_env.bat").read_text(encoding="utf-8")
    shared_env = (ROOT / "setup_shared_env.bat").read_text(encoding="utf-8")
    prereqs = (ROOT / "install_prereqs.bat").read_text(encoding="utf-8")
    detector = DETECTOR.read_text(encoding="utf-8")
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")

    # cmd decodes piped child output with the console code page, which is 65001.
    for source in (setup_env, shared_env, prereqs, detector):
        assert 'if not defined PYTHONUTF8 set "PYTHONUTF8=1"' in source
        assert 'if not defined PYTHONIOENCODING set "PYTHONIOENCODING=utf-8"' in source

    # uv/pip caches and temp traffic must stay on the install drive; uv's
    # default %LOCALAPPDATA%\uv\cache fills small system drives.
    for source in (setup_env, shared_env, prereqs):
        assert 'set "XB_UV_CACHE_DIR=%~dp0.tmp\\uv-cache"' in source
        assert 'set "UV_CACHE_DIR=%XB_UV_CACHE_DIR%"' in source
        assert 'set "XB_PIP_CACHE_DIR=%~dp0.tmp\\pip-cache"' in source
        assert 'set "PIP_CACHE_DIR=%XB_PIP_CACHE_DIR%"' in source
        assert 'if not exist "%XB_UV_CACHE_DIR%" mkdir "%XB_UV_CACHE_DIR%"' in source
        assert 'if not exist "%XB_PIP_CACHE_DIR%" mkdir "%XB_PIP_CACHE_DIR%"' in source

    assert 'set "PYTHONUTF8=1"' in script
    assert 'set "PYTHONIOENCODING=utf-8"' in script
    assert 'set "XB_PIP_CACHE_DIR=' in script
    assert 'set "PIP_CACHE_DIR=%XB_PIP_CACHE_DIR%"' in script
    assert 'set "UV_PYTHON_INSTALL_DIR=' in script


def test_installer_batch_python_probes_emit_utf8_bytes() -> None:
    detector = DETECTOR.read_text(encoding="utf-8")
    prereqs = (ROOT / "install_prereqs.bat").read_text(encoding="utf-8")

    # A plain print() on a redirected pipe uses the ANSI code page while cmd
    # decodes the pipe as UTF-8; write the bytes explicitly instead.
    assert "sys.stdout.buffer.write(sys.executable.encode('utf-8'))" in detector
    assert "(sysconfig.get_path('scripts') or '').encode('utf-8')" in prereqs
    assert "(sysconfig.get_path('scripts', scheme='nt_user') or '').encode('utf-8')" in prereqs


def test_install_ps1_pins_utf8_for_python_detection() -> None:
    script = (ROOT / "install.ps1").read_text(encoding="utf-8-sig")

    assert '$env:PYTHONUTF8 = "1"' in script
    assert '$env:PYTHONIOENCODING = "utf-8"' in script
    assert "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8" in script


def test_installer_writes_utf8_payloads_and_decodes_utf8_logs() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")

    # installer_env.cmd is parsed by cmd at chcp 65001; an ANSI write breaks a
    # Chinese install path and then Python/uv cannot be found.
    assert "SaveStringToFile(ExpandConstant('{app}\\installer_env.cmd'), Utf8Encode(Payload), False)" in script
    # app/config.py reads data_home.json as UTF-8.
    assert "SaveStringToFile(ExpandConstant('{app}\\data_home.json'), Utf8Encode(Payload), False)" in script
    assert "SaveStringToFile(ExpandConstant('{userappdata}\\XB-SVCB\\data_home.json'), Utf8Encode(Payload), False)" in script
    # Step logs and validation lines are written as UTF-8 and read back as UTF-8.
    assert "SaveStringToFile(LastInstallLog, Utf8Encode(Line + #13#10), True)" in script
    assert "SaveStringToFile(CurrentLogPath, Utf8Encode(Line + #13#10), True)" in script
    assert "CurrentText := SafeUtf8Decode(LogText);" in script
    assert "SeenText := SafeUtf8Decode(FinalLogText);" in script
    assert "LastInstallSummary := TailText(SafeUtf8Decode(FinalLogText), 1600);" in script
    # Command output and runtime_manifest.py results are UTF-8 as well.
    assert "Result := DecodeConsoleText(Text);" in script
    assert "Resolved := Trim(DecodeConsoleText(Text))" in script
    assert "function LooksLikeUtf8(" in script
    assert "Utf8Decode(Raw)" in script


def test_installer_warns_before_building_runtime_on_a_full_install_drive() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    code = script.split("[Code]", 1)[1]
    messages = script.split("[CustomMessages]", 1)[1].split("[Tasks]", 1)[0]

    assert "procedure WarnLowDiskSpace();" in code
    assert "GetSpaceOnDisk64(Dir, Free, Total)" in code
    assert "if (FreeGb < 0) or (FreeGb >= 12) then" in code
    assert "WarnLowDiskSpace();" in code
    assert "M2('DiskSpaceLow'" in code
    for language in ("zhcn", "en", "ja"):
        assert f"{language}.DiskSpaceLow=" in messages
    assert "XB_UV_CACHE_DIR" in messages


def test_installer_entrypoints_suppress_uv_cross_drive_hardlink_warning() -> None:
    setup_env = (ROOT / "setup_env.bat").read_text(encoding="utf-8")
    prereqs = (ROOT / "install_prereqs.bat").read_text(encoding="utf-8")
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")

    assert 'set "UV_LINK_MODE=copy"' in setup_env
    assert 'set "UV_LINK_MODE=copy"' in prereqs
    assert 'set "UV_LINK_MODE=copy"' in script
    assert 'set "XB_UV_CACHE_DIR=%~dp0.tmp\\uv-cache"' in setup_env
    assert 'set "UV_CACHE_DIR=%XB_UV_CACHE_DIR%"' in setup_env
    assert 'set "XB_UV_CACHE_DIR=%~dp0.tmp\\uv-cache"' in prereqs
    assert 'set "UV_CACHE_DIR=%XB_UV_CACHE_DIR%"' in prereqs
    assert 'set "XB_UV_CACHE_DIR=' in script
    assert 'set "UV_CACHE_DIR=%XB_UV_CACHE_DIR%"' in script
    assert 'set "XB_RUNTIME_TEMP=%~dp0.tmp\\runtime-temp"' in setup_env
    assert 'set "XB_RUNTIME_TEMP=%~dp0.tmp\\runtime-temp"' in prereqs
    assert 'set "TEMP=%XB_RUNTIME_TEMP%"' in setup_env
    assert 'set "TMP=%XB_RUNTIME_TEMP%"' in setup_env
    assert 'set "TEMP=%XB_RUNTIME_TEMP%"' in prereqs
    assert 'set "TMP=%XB_RUNTIME_TEMP%"' in prereqs
    assert 'set "XB_RUNTIME_TEMP=' in script


def test_pyinstaller_packages_python_plugin_worker_and_sdk() -> None:
    spec = (ROOT / "installer" / "xb-svcb-app.spec").read_text(encoding="utf-8")
    build = (ROOT / "installer" / "build.ps1").read_text(encoding="utf-8")
    installer = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    setup = (ROOT / "install" / "install.py").read_text(encoding="utf-8")

    assert 'for sdk_file in ("__init__.py", "api.py"):' in spec
    assert '"plugin_sdk_python/xb_svcb_plugin"' in spec
    assert '"plugin_worker.py"' in spec
    # RVC 实时 worker 在启动时导入 formant_shift.py；漏打包会让整个实时推理失败。
    assert '"formant_shift.py"' in spec
    assert "infrastructure\\formant_shift.py" in installer
    assert "RVC formant helper source" in build
    workers = build.split("$workerFiles = @(", 1)[1].split(")", 1)[0]
    assert '"plugin_worker.py"' in workers
    assert "(Join-Path $Root 'plugin-sdk\\python\\xb_svcb_plugin')" in build
    assert "$pluginSdkRoot = Join-Path $Root 'plugin-sdk\\python\\xb_svcb_plugin'" in build
    assert "$pluginSdkFiles = @('__init__.py', 'api.py')" in build
    assert "foreach ($sdkFile in $pluginSdkFiles)" in build
    assert "Join-Path $stagedInternal \"plugin_sdk_python\\xb_svcb_plugin\\$sdkFile\"" in build
    assert "'Lib\\ensurepip\\_bundled'" in build
    assert "-Filter 'pip-*.whl'" in build
    assert "$cachedPipWheels.Count -gt 0" in build
    assert 'PLUGIN_VENV = ROOT / ".venv-plugins"' in setup
    assert '"plugins": lambda uv, stack: step_plugins(uv)' in setup
    assert 'run([str(py), "-I", "-c", "import ensurepip, venv"])' in setup
    assert "function PluginPythonAvailable(const FileName: String): Boolean;" in installer
    assert "'-I -c \"import ensurepip, venv\"'" in installer
    assert "function ValidatePluginRuntime(): Boolean;" in installer
    assert ".venv-plugins\\Scripts\\python.exe" in installer
    assert "PluginSdkApi" in installer
    assert "PluginPythonAvailable(PluginPython)" in installer
    bundled_validation = installer.split("function ValidateBundledRuntime(): Boolean;", 1)[1].split(
        "function ValidatePluginRuntime(): Boolean;", 1
    )[0]
    assert "plugin_sdk_python\\xb_svcb_plugin\\api.py" in bundled_validation


def test_plugin_bootstrap_installer_probes_standard_library_in_isolation(
    tmp_path: Path, monkeypatch
) -> None:
    installer = _load_install_module()
    monkeypatch.setattr(installer, "PLUGIN_VENV", tmp_path / ".venv-plugins")
    monkeypatch.setattr(installer, "ensure_venv", lambda *args: None)
    python = installer.venv_python(installer.PLUGIN_VENV)
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="ascii")
    commands = []
    monkeypatch.setattr(installer, "run", lambda command, **kwargs: commands.append(command))

    installer.step_plugins("uv")

    assert commands == [[str(python), "-I", "-c", "import ensurepip, venv"]]


def test_ffmpeg_file_check_does_not_expand_app_before_directory_initialization() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    start = script.index("function SystemFfmpegAvailable(): Boolean;")
    end = script.index("function CommandOutput(", start)
    function = script[start:end]

    assert "CommandSucceeds('ffmpeg -version')" in function
    assert "CommandSucceeds('ffprobe -version')" in function
    assert "{app}" not in function
    ffmpeg_source = next(
        line for line in script.splitlines()
        if 'Source: "..\\assets\\tools\\ffmpeg\\*"' in line
    )
    assert "Check:" not in ffmpeg_source
    assert "tools\\ffmpeg\\bin\\ffmpeg.exe" in script
    assert "tools\\ffmpeg\\bin\\ffprobe.exe" in script
    prereqs = (ROOT / "install_prereqs.bat").read_text(encoding="utf-8")
    bundled_check = prereqs.index('"!XB_FFMPEG_BIN!\\ffmpeg.exe" -version')
    system_check = prereqs.index("ffmpeg -version >nul")
    assert bundled_check < system_check


def test_setup_env_exports_verified_python312_for_runtime_venvs() -> None:
    setup_env = (ROOT / "setup_env.bat").read_text(encoding="utf-8")

    assert 'set "XB_PYTHON_312_EXE=%XB_PYTHON_EXE%"' in setup_env
    assert 'set "XB_PYTHON_EXE=%~dp0tools\\python312\\python.exe"' in setup_env


def test_shared_runtime_audit_allows_ddsp_cold_start() -> None:
    shared = (ROOT / "install" / "install_shared.py").read_text(encoding="utf-8")
    installer = (ROOT / "install" / "install.py").read_text(encoding="utf-8")

    for source in (shared, installer):
        assert '"--timeout"' in source
        assert '"90"' in source
        assert '"--ddsp-timeout"' in source
        assert '"180"' in source


def test_cuda_installer_repairs_keep_the_shared_runtime_layout() -> None:
    setup_env = (ROOT / "setup_env.bat").read_text(encoding="utf-8")
    inno = INSTALLER_SCRIPT.read_text(encoding="utf-8")

    assert 'set "XB_RUNTIME_LAYOUT=' in inno
    assert "RuntimeLayout := 'shared'" in inno
    assert 'if /I "%XB_RUNTIME_LAYOUT%"=="shared"' in setup_env
    assert 'set "XB_RUNTIME_STACK_ARG=--cu126"' in setup_env
    assert 'set "XB_RUNTIME_STACK_ARG=--cu128"' in setup_env
    assert "%XB_RUNTIME_STACK_ARG% %*" in setup_env


def test_setup_env_preserves_every_recorded_hardware_stack() -> None:
    setup_env = (ROOT / "setup_env.bat").read_text(encoding="utf-8")
    for flag in ("--cpu", "--cu126", "--cu128", "--rocm10", "--directml"):
        assert f'set "XB_RUNTIME_STACK_ARG={flag}"' in setup_env


def test_default_single_package_build_is_cuda128_shared() -> None:
    build = (ROOT / "installer" / "build.ps1").read_text(encoding="utf-8")
    inno = INSTALLER_SCRIPT.read_text(encoding="utf-8")

    assert "  } elseif (-not $ValidateOnly) {\n    'cu128'\n  }" in build
    assert '#define XB_PACKAGE_STACK "cu128"' in inno
    assert '#define XB_OUTPUT_BASENAME "XB-SVCB-Setup-CUDA128"' in inno


def test_installer_batch_entrypoints_use_windows_line_endings() -> None:
    for relative in (
        "setup_env.bat",
        "setup_shared_env.bat",
        "install_prereqs.bat",
        "install/detect_python.bat",
    ):
        data = (ROOT / relative).read_bytes()
        assert data.count(b"\n") == data.count(b"\r\n"), relative


def test_install_py_prefers_verified_python312_over_uv_managed_cache(
    tmp_path: Path, monkeypatch
) -> None:
    installer = _load_install_module()
    py312 = tmp_path / "Python312" / "python.exe"
    py314 = tmp_path / "Python314" / "python.exe"
    py312.parent.mkdir()
    py314.parent.mkdir()
    py312.write_text("", encoding="ascii")
    py314.write_text("", encoding="ascii")

    monkeypatch.setenv("XB_PYTHON_312_EXE", str(py312))
    monkeypatch.setenv("XB_PYTHON_EXE", str(py314))

    def fake_minor(path: Path) -> str | None:
        if path == py312:
            return "3.12"
        if path == py314:
            return "3.14"
        return None

    monkeypatch.setattr(installer, "_python_minor_version", fake_minor)

    assert installer.python_spec_for_venv("uv", "3.12") == str(py312)
    assert installer.python_spec_for_venv("uv", "3.9") == "3.9"


def test_install_py_rejects_non312_verified_python_for_py312_venvs(
    tmp_path: Path, monkeypatch
) -> None:
    installer = _load_install_module()
    py314 = tmp_path / "Python314" / "python.exe"
    py314.parent.mkdir()
    py314.write_text("", encoding="ascii")

    monkeypatch.delenv("XB_PYTHON_312_EXE", raising=False)
    monkeypatch.setenv("XB_PYTHON_EXE", str(py314))
    monkeypatch.setattr(installer, "_python_minor_version", lambda path: "3.14")

    assert installer.python_spec_for_venv("uv", "3.12") == "3.12"


def test_install_py_where_python_decodes_utf8_profile_paths(monkeypatch) -> None:
    """`where python` prints UTF-8 under chcp 65001 even on GBK Windows."""
    installer = _load_install_module()
    profile = "C:\\Users\\端木雪堂\\AppData\\Local\\Programs\\Python\\Python312\\python.exe"

    def fake_run(cmd, **kwargs):
        assert kwargs["capture_output"] is True
        # Decoding must happen after the fact instead of trusting text=True:
        # the ANSI code page is GBK and would kill subprocess' reader thread.
        assert "text" not in kwargs and "encoding" not in kwargs
        return SimpleNamespace(
            args=cmd,
            returncode=0,
            stdout=(profile + "\r\n").encode("utf-8"),
            stderr=b"",
        )

    monkeypatch.setattr(installer.subprocess, "run", fake_run)
    monkeypatch.setattr(installer.shutil, "which", lambda name: None)

    assert installer._where_python_paths() == [profile]


def test_install_py_console_decode_handles_gbk_and_missing_stdout(monkeypatch) -> None:
    installer = _load_install_module()
    profile = "C:\\Users\\端木雪堂\\python.exe"

    assert installer._decode_console_output((profile + "\n").encode("utf-8")) == profile + "\n"
    monkeypatch.setattr(
        installer.locale,
        "getpreferredencoding",
        lambda do_setlocale=True: "cp936",
    )
    assert installer._decode_console_output((profile + "\n").encode("gbk")) == profile + "\n"

    # A failed reader thread used to leave stdout as None and crash the
    # installer with AttributeError; the helper must degrade to no paths.
    monkeypatch.setattr(
        installer.subprocess,
        "run",
        lambda cmd, **kwargs: SimpleNamespace(
            args=cmd, returncode=0, stdout=None, stderr=None
        ),
    )
    monkeypatch.setattr(installer.shutil, "which", lambda name: None)

    assert installer._where_python_paths() == []


def test_all_release_stacks_use_the_locked_python312_interpreter() -> None:
    installer = _load_install_module()

    for stack in ("cpu", "directml", "cu126", "cu128"):
        assert installer._svc_python_for_stack(stack) == "3.12"
        assert installer._rvc_python_for_stack(stack) == "3.12"


def test_consolidated_runtime_layout_uses_two_shared_environments(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    monkeypatch.setattr(installer, "ROOT", tmp_path)
    monkeypatch.setattr(installer, "RUNTIMES_DIR", tmp_path / "runtimes")
    monkeypatch.setattr(installer, "RUNTIME_MANIFEST", tmp_path / "runtime.json")
    monkeypatch.setattr(installer, "UVR_VENV", tmp_path / ".venv-uvr")
    installer._configure_runtime_layout(consolidated=True, gpu_stack="cu126")

    core = tmp_path / "runtimes" / "core-cu126"
    svc = tmp_path / "runtimes" / "svc-cu126"
    assert installer.runtime_venv("uvr", tmp_path / ".venv-uvr") == core
    assert installer.runtime_venv("seedvc", tmp_path / ".venv-seedvc") == core
    assert installer.runtime_venv("ddsp", tmp_path / ".venv-ddsp") == core
    assert installer.runtime_venv("vocal", tmp_path / ".venv-vocal") == svc
    assert installer.runtime_venv("rvc", tmp_path / ".venv-rvc") == svc

    core_python = core / "Scripts" / "python.exe"
    core_python.parent.mkdir(parents=True)
    core_python.write_text("", encoding="ascii")
    installer.write_runtime_manifest("cu126", {"uvr", "seedvc", "ddsp"})
    payload = (tmp_path / "runtime.json").read_text(encoding="utf-8")
    assert "runtimes/core-cu126" in payload


def test_consolidated_runtime_is_disabled_for_directml() -> None:
    installer = _load_install_module()
    installer._configure_runtime_layout(consolidated=True, gpu_stack="directml")
    assert installer.CONSOLIDATED_RUNTIME is False
    assert installer.RVC_VENV == installer.ROOT / ".venv-rvc-directml"


def test_rvc_recipe_installs_official_stack_dependencies(tmp_path: Path) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    assert installer.RVC_BASE_MODEL_DIR == tmp_path / "engines" / "rvc" / "pretrain"
    deps = installer.RVC_INFERENCE_DEPS

    assert any(dep.startswith("fairseq-fixed") for dep in deps)
    assert any(dep.startswith("faiss-cpu") for dep in deps)
    assert any(dep.startswith("pyworld") for dep in deps)
    assert any(dep.startswith("torchcrepe") for dep in deps)
    assert not any("rvc-python" in dep for dep in deps)


def test_rvc_runtime_self_check_reports_missing_dependencies(monkeypatch) -> None:
    installer = _load_install_module()
    monkeypatch.setattr(
        installer.subprocess,
        "run",
        lambda *_a, **_k: SimpleNamespace(
            returncode=0, stdout='["faiss", "numpy"]\n', stderr=""
        ),
    )

    with pytest.raises(RuntimeError, match="faiss"):
        installer._verify_rvc_runtime_imports("python.exe")


def test_rvc_runtime_self_check_passes_when_dependencies_exist(monkeypatch) -> None:
    installer = _load_install_module()
    calls: list[list[str]] = []

    def fake_run(cmd, **_kwargs):  # noqa: ANN001, ANN202
        calls.append(list(cmd))
        return SimpleNamespace(returncode=0, stdout="[]\n", stderr="")

    monkeypatch.setattr(installer.subprocess, "run", fake_run)

    installer._verify_rvc_runtime_imports("python.exe")

    assert len(calls) == 1
    assert "find_spec" in calls[0][2]


def test_rvc_runtime_self_check_fails_when_probe_cannot_run(monkeypatch) -> None:
    installer = _load_install_module()
    monkeypatch.setattr(
        installer.subprocess,
        "run",
        lambda *_a, **_k: SimpleNamespace(returncode=1, stdout="", stderr="boom"),
    )

    with pytest.raises(RuntimeError, match="自检失败"):
        installer._verify_rvc_runtime_imports("python.exe")


def test_rvc_base_models_are_seeded_into_the_models_directory(
    tmp_path: Path, monkeypatch
) -> None:
    installer = _load_install_module()
    base_dir = tmp_path / "engines" / "rvc" / "pretrain"
    source = tmp_path / "pretrain" / "hubert_base.pt"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"x" * (32 * 1024 * 1024 + 1))
    rmvpe_source = tmp_path / "pretrain" / "rmvpe.pt"
    rmvpe_source.write_bytes(b"y" * (32 * 1024 * 1024 + 1))

    monkeypatch.setattr(installer, "RVC_BASE_MODEL_DIR", base_dir)
    monkeypatch.setattr(
        installer,
        "_find_rvc_base_source",
        lambda *names: source if any(n.endswith("hubert_base.pt") for n in names) else rmvpe_source,
    )
    def fake_normalize(_py, src, dest):  # noqa: ANN001, ANN202
        Path(dest).write_bytes(Path(src).read_bytes())
        return True

    monkeypatch.setattr(installer, "_normalize_rvc_rmvpe_checkpoint", fake_normalize)

    installer.seed_rvc_base_models(tmp_path / "python.exe")

    assert (base_dir / "hubert_base.pt").is_file()
    assert (base_dir / "rmvpe.pt").is_file()


def test_directml_wheel_plan_includes_cpu_legacy_and_rvc_deps(tmp_path: Path, monkeypatch) -> None:
    wheelhouse = _load_wheelhouse_module()
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    monkeypatch.setattr(wheelhouse, "_load_installer", lambda _root: installer)
    monkeypatch.setattr(
        wheelhouse,
        "_reqs",
        lambda _installer: {name: tmp_path / f"{name}.txt" for name in
                            ("svc-directml", "seedvc", "ddsp-directml", "ddsp-legacy")},
    )

    plan = wheelhouse.build_plan(tmp_path, {"directml"})

    assert any(batch.label == "pymss cpu package" and
               batch.dest == tmp_path / "assets/wheels/pymss/py312/cpu" and
               batch.packages == ("pymss==2.0.18",) for batch in plan)
    assert any(batch.label == "svc directml source wheels" and
               batch.packages == ("fairseq-fixed==0.12.3.1",) for batch in plan)
    assert any(batch.label == "rvc directml source wheels" and
               batch.packages == ("fairseq-fixed==0.12.3.1",) and batch.build_source
               for batch in plan)
    assert any(batch.label == "rvc directml" and
               batch.packages == tuple(
                   dep for dep in installer.RVC_INFERENCE_DEPS
                   if not dep.startswith("fairseq")
               ) for batch in plan)
    assert any(batch.label == "rvc directml fairseq runtime" and
               "omegaconf==2.3.0" in batch.packages and
               "hydra-core==1.3.2" in batch.packages for batch in plan)
    assert any(batch.label == "ddsp legacy directml torch" and
               batch.dest == tmp_path / "assets/wheels/ddsp-legacy/py312/cpu" and
               batch.packages == ("torch==2.5.1", "torchaudio==2.5.1") for batch in plan)


def test_cpu_rvc_wheel_plan_includes_fairseq_runtime_deps(tmp_path: Path, monkeypatch) -> None:
    """CPU 离线包必须带上 fairseq 的传递依赖，否则 --no-index 会 No solution found。"""
    wheelhouse = _load_wheelhouse_module()
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    monkeypatch.setattr(wheelhouse, "_load_installer", lambda _root: installer)
    monkeypatch.setattr(
        wheelhouse,
        "_reqs",
        lambda _installer: {name: tmp_path / f"{name}.txt" for name in
                            ("svc-cpu", "seedvc", "ddsp", "ddsp-legacy")},
    )

    plan = wheelhouse.build_plan(tmp_path, {"cpu"})

    batch = next(batch for batch in plan if batch.label == "rvc py312 fairseq runtime")
    assert batch.dest == tmp_path / "assets/wheels/rvc/py312/cpu"
    assert "omegaconf==2.3.0" in batch.packages
    assert "hydra-core==1.3.2" in batch.packages
    assert "antlr4-python3-runtime==4.9.3" in batch.packages
    # 传递依赖必须一起下载；antlr4 只有 sdist，需要现场构建 wheel。
    assert batch.no_deps is False
    assert batch.build_source is True


def test_npm_resolves_to_the_windows_command_shim(monkeypatch) -> None:
    installer = _load_install_module()
    monkeypatch.setattr(
        installer.shutil,
        "which",
        lambda name: r"C:\node\npm.cmd" if name == "npm.cmd" else None,
    )

    assert installer._npm_executable() == r"C:\node\npm.cmd"


def test_web_step_launches_the_resolved_npm_shim(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(installer, "WEB_DIR", tmp_path)
    monkeypatch.setattr(installer, "have", lambda _cmd: True)
    monkeypatch.setattr(installer, "_npm_executable", lambda: r"C:\node\npm.cmd")
    calls: list[list[str]] = []
    monkeypatch.setattr(installer, "run", lambda cmd, **_kw: calls.append(cmd))

    installer.step_web()

    assert calls == [
        [r"C:\node\npm.cmd", "ci"],
        [r"C:\node\npm.cmd", "run", "build"],
    ]


def test_directml_default_install_includes_pymss(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    svc = tmp_path / "engines" / "so-vits-svc" / "inference"
    svc.mkdir(parents=True)
    (svc / "infer_tool.py").write_text("", encoding="utf-8")
    events = []
    monkeypatch.setattr(installer.sys, "argv", ["install.py", "--root", str(tmp_path), "--directml"])
    monkeypatch.setattr(installer, "ensure_uv", lambda: "uv")
    monkeypatch.setattr(
        installer,
        "STEPS",
        {name: (lambda _uv, _stack, step=name: events.append(step)) for name in installer.ORDER},
    )

    assert installer.main() == 0
    assert "pymss" in events
    # rvc/seedvc/ddsp payloads live in ModelScope and are only installed on
    # isolated layouts when their engine files are already present.
    assert events == [name for name in installer.ORDER if name not in {"rvc", "seedvc", "ddsp"}]


def test_isolated_default_install_includes_engine_only_when_payload_present(
    tmp_path: Path, monkeypatch,
) -> None:
    installer = _load_install_module()
    rvc = tmp_path / "engines" / "rvc"
    (rvc / "infer" / "modules" / "vc").mkdir(parents=True)
    (rvc / "rvc_session.py").write_text("", encoding="utf-8")
    (rvc / "infer" / "modules" / "vc" / "pipeline.py").write_text("", encoding="utf-8")
    events = []
    monkeypatch.setattr(installer.sys, "argv", ["install.py", "--root", str(tmp_path), "--cpu"])
    monkeypatch.setattr(installer, "ensure_uv", lambda: "uv")
    monkeypatch.setattr(
        installer, "STEPS",
        {name: (lambda _uv, _stack, step=name: events.append(step)) for name in installer.ORDER},
    )

    assert installer.main() == 0
    assert "rvc" in events
    assert "svc" not in events
    assert "seedvc" not in events
    assert "ddsp" not in events


def test_optional_engine_requirements_fall_back_when_sources_are_absent(
    tmp_path: Path,
) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)

    assert installer.engine_payload_present("svc") is False
    assert installer.engine_payload_present("rvc") is False
    assert installer.engine_payload_present("seedvc") is False
    assert installer.engine_payload_present("ddsp") is False
    for component in ("svc", "seedvc", "ddsp"):
        path = installer.engine_requirements_path(component)
        assert path == installer.BUNDLED_ENGINE_REQUIREMENTS_DIR / f"{component}.txt"
        assert path.is_file()


def test_directml_explicit_pymss_install_is_allowed(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    events = []
    monkeypatch.setattr(
        installer.sys, "argv",
        ["install.py", "--root", str(tmp_path), "--directml", "--only", "pymss"],
    )
    monkeypatch.setattr(installer, "ensure_uv", lambda: "uv")
    monkeypatch.setattr(
        installer,
        "STEPS",
        {"pymss": lambda _uv, stack: events.append(("pymss", stack))},
    )

    assert installer.main() == 0
    assert events == [("pymss", "directml")]


def test_directml_installer_build_and_repair_contract() -> None:
    build = (ROOT / "installer/build.ps1").read_text(encoding="utf-8")
    build_all = (ROOT / "installer/build-all-packages.ps1").read_text(encoding="utf-8")
    inno = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    setup = (ROOT / "setup_env.bat").read_text(encoding="utf-8")
    prereqs = (ROOT / "install_prereqs.bat").read_text(encoding="utf-8")

    assert "[ValidateSet('cpu', 'rocm10', 'directml', 'cu126', 'cu128')]" in build
    assert "XB-SVCB-Setup-DirectML" in build_all
    assert "Result := '--directml'" in inno
    assert "RuntimePython(AppDir, 'rvc-directml', '.venv-rvc-directml\\Scripts\\python.exe')" in inno
    assert "torch_directml.is_available()" in inno
    assert 'set "XB_RUNTIME_STACK_ARG=--directml"' in setup
    assert 'if /I "%XB_GPU_STACK_REQUESTED%"=="directml" (' in prereqs
    assert '[skip] CUDA check skipped for AMD DirectML mode.' in prereqs


def test_rocm_runtime_lock_guard_reports_process_using_hip_dll(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installer = _load_install_module()
    venv = tmp_path / "runtimes" / "svc-rocm10"
    (venv / "Lib" / "site-packages").mkdir(parents=True)
    monkeypatch.setattr(installer.os, "name", "nt")

    def fake_tasklist(command, **_kwargs):  # noqa: ANN001
        module = command[2]
        stdout = '"python.exe","4321","Console","1","10,000 K"\n' if module == "amd_comgr.dll" else ""
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(installer.subprocess, "run", fake_tasklist)
    lockers = installer._runtime_lockers(venv)

    assert lockers == ["PID 4321 (amd_comgr.dll)"]
    with pytest.raises(RuntimeError, match="正在被运行中的进程使用"):
        installer._guard_runtime_mutation(venv, {"svc"}, installer.ROCM_STACK)


def test_rocm_svc_requirements_replace_legacy_starlette(tmp_path: Path) -> None:
    installer = _load_install_module()
    source = ROOT / "engines" / "so-vits-svc" / "requirements_win.txt"
    if not source.is_file():
        pytest.skip("so-vits-svc engine source is fetched by the installer and absent from this checkout")
    filtered = installer._filter_requirements(
        source,
        extra_deny=installer.BLACKWELL_EXTRA_DENY,
        overrides=installer.SVC_SHARED_REQ_OVERRIDES,
        output=tmp_path / "svc-requirements.txt",
    )
    requirements = filtered.read_text(encoding="utf-8")

    assert "starlette>=0.46,<2" in requirements
    assert "starlette==0.19.1" not in requirements


def test_filtered_requirements_create_missing_scratch_parent(tmp_path: Path) -> None:
    installer = _load_install_module()
    source = tmp_path / "requirements.txt"
    source.write_text("numpy\n", encoding="utf-8")
    output = tmp_path / ".tmp" / "nested" / "requirements.txt"

    result = installer._filter_requirements(source, output=output)

    assert result == output
    assert output.read_text(encoding="utf-8") == "numpy\n"


def test_derive_paths_keeps_uv_and_pip_caches_on_the_install_drive(
    tmp_path: Path, monkeypatch
) -> None:
    installer = _load_install_module()
    for name in ("XB_UV_CACHE_DIR", "XB_PIP_CACHE_DIR", "XB_UV_PYTHON_DIR", "XB_RUNTIME_TEMP"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("UV_CACHE_DIR", r"C:\Users\tester\AppData\Local\uv\cache")

    installer._derive_paths(tmp_path)

    base = tmp_path / ".tmp"
    assert installer.os.environ["UV_CACHE_DIR"] == str(base / "uv-cache")
    assert installer.os.environ["PIP_CACHE_DIR"] == str(base / "pip-cache")
    assert installer.os.environ["UV_PYTHON_INSTALL_DIR"] == str(base / "uv-python")
    assert installer.os.environ["TEMP"] == str((base / "runtime-temp").resolve())
    for name in ("uv-cache", "pip-cache", "uv-python", "runtime-temp"):
        assert (base / name).is_dir()


def test_derive_paths_honours_cache_overrides(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    cache = tmp_path / "other-drive" / "uv-cache"
    pip_cache = tmp_path / "other-drive" / "pip-cache"
    monkeypatch.setenv("XB_UV_CACHE_DIR", str(cache))
    monkeypatch.setenv("XB_PIP_CACHE_DIR", str(pip_cache))

    installer._derive_paths(tmp_path / "install")

    assert installer.os.environ["UV_CACHE_DIR"] == str(cache.resolve())
    assert installer.os.environ["PIP_CACHE_DIR"] == str(pip_cache.resolve())


def test_storage_warning_points_at_the_uv_cache_override(tmp_path: Path) -> None:
    installer = _load_install_module()
    cache = tmp_path / "uv-cache"

    assert installer.storage_warning(installer.STORAGE_MIN_FREE_BYTES, cache) is None
    assert installer.storage_warning(None, cache) is None
    warning = installer.storage_warning(2 * 1024 ** 3, cache)
    assert warning is not None
    assert "磁盘剩余空间不足" in warning
    assert "XB_UV_CACHE_DIR" in warning
    assert "XB_PIP_CACHE_DIR" in warning


def test_main_derives_caches_even_without_root_argument(
    tmp_path: Path, monkeypatch
) -> None:
    installer = _load_install_module()
    assert installer._DERIVED_ROOT is None
    derived: list[Path] = []
    monkeypatch.setattr(installer, "_derive_paths", lambda root: derived.append(root))
    monkeypatch.setattr(
        installer,
        "_configure_core_profile",
        lambda *_args: (_ for _ in ()).throw(ValueError("stop")),
    )
    monkeypatch.setattr(installer.sys, "argv", ["install.py", "--only", "svc"])

    assert installer.main() == 1
    assert derived == [installer.ROOT]


def test_ensure_uv_prefers_bundled_wheel_and_install_cache(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    bootstrap = tmp_path / "assets" / "wheels" / "bootstrap"
    bootstrap.mkdir(parents=True)
    wheel = bootstrap / "uv-1.0.0-py3-none-win_amd64.whl"
    executable_name = installer._uv_exe_name()
    with installer.zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(f"uv-1.0.0.data/scripts/{executable_name}", b"managed uv")
    monkeypatch.setenv("XB_WHEELHOUSE", str(tmp_path / "assets" / "wheels"))
    monkeypatch.setattr(
        installer.shutil,
        "which",
        lambda _name: str(tmp_path / "external-python310" / executable_name),
    )
    monkeypatch.setenv("UV_CACHE_DIR", r"C:\Users\tester\AppData\Local\uv\cache")
    monkeypatch.delenv("XB_UV_CACHE_DIR", raising=False)
    monkeypatch.delenv("XB_RUNTIME_TEMP", raising=False)
    installer._derive_paths(tmp_path)

    selected = Path(installer.ensure_uv())

    assert selected == tmp_path / ".tmp" / "uv-tools" / executable_name
    assert selected.read_bytes() == b"managed uv"
    assert installer.os.environ["UV_CACHE_DIR"] == str(tmp_path / ".tmp" / "uv-cache")
    expected_temp = str((tmp_path / ".tmp" / "runtime-temp").resolve())
    assert installer.os.environ["TEMP"] == expected_temp
    assert installer.os.environ["TMP"] == expected_temp
    assert installer.tempfile.gettempdir() == expected_temp

    monkeypatch.delenv("XB_WHEELHOUSE")
    assert Path(installer.ensure_uv()) == selected


def test_rocm_shared_repair_requires_the_full_group(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    monkeypatch.setattr(installer.sys, "argv", ["install.py", "--rocm10", "--only", "svc"])
    monkeypatch.setattr(installer, "ensure_uv", lambda: pytest.fail("runtime changed"))

    assert installer.main() == 2


def test_rocm_shared_probe_defers_dependency_check_and_routes(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    installer._configure_runtime_layout(consolidated=False, gpu_stack=installer.ROCM_STACK)
    commands = []
    monkeypatch.setattr(installer, "run", lambda command, **_kwargs: commands.append(command))
    monkeypatch.setattr(installer, "_verify_rocm_torch", lambda *_args: None)
    monkeypatch.setattr(installer, "check_runtime_dependencies", lambda *_args: pytest.fail("early pip check"))
    monkeypatch.setattr(installer, "update_runtime_manifest_routes", lambda *_args, **_kwargs: pytest.fail("early route"))

    installer._activate_shared_cuda_runtime(
        "uv", component="svc", venv=installer.SVC_VENV,
        imports=("math",), gpu_stack=installer.ROCM_STACK,
    )

    assert len(commands) == 1
    assert commands[0][1] == "-c"
    assert "importlib.import_module" in commands[0][2]


def test_rocm_shared_install_checks_dependencies_before_publishing_routes(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    monkeypatch.setattr(
        installer.sys, "argv", ["install.py", "--rocm10", "--only", "svc", "rvc", "vocal"]
    )
    events = []
    monkeypatch.setattr(installer, "ensure_uv", lambda: "uv")
    monkeypatch.setattr(installer, "_guard_runtime_mutation", lambda *_args: None)
    monkeypatch.setattr(installer, "_preflight_consolidated_runtime", lambda *_args: None)
    monkeypatch.setattr(
        installer, "STEPS",
        {name: (lambda _uv, _stack, component=name: events.append(component)) for name in installer.SVC_COMPONENTS},
    )
    monkeypatch.setattr(installer, "check_runtime_dependencies", lambda *_args: events.append("check"))
    monkeypatch.setattr(installer, "write_rocm_shared_runtime_manifest", lambda *_args: events.append("routes"))
    monkeypatch.setattr(installer, "cleanup_rocm_legacy_runtimes", lambda *_args: events.append("cleanup"))

    assert installer.main() == 0
    assert events == ["svc", "rvc", "vocal", "check", "routes", "cleanup"]


def test_runtime_dependency_check_reports_uv_conflicts(monkeypatch) -> None:
    installer = _load_install_module()
    conflict = "The package `fastapi` requires `starlette>=0.46.0`, but `0.19.1` is installed"
    monkeypatch.setattr(
        installer.subprocess, "run",
        lambda command, **_kwargs: subprocess.CompletedProcess(command, 1, stdout="", stderr=conflict),
    )

    with pytest.raises(RuntimeError, match="fastapi.*starlette"):
        installer.check_runtime_dependencies("uv", "python.exe")


def test_rocm_vocal_resolves_packaging_after_removing_wheel(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    installer._configure_runtime_layout(consolidated=False, gpu_stack=installer.ROCM_STACK)
    installer.VOCAL_MODELS_DIR.mkdir(parents=True)
    events = []
    monkeypatch.setattr(installer, "ensure_venv", lambda *_args: None)
    monkeypatch.setattr(installer, "make_pip", lambda *_args, **_kwargs: lambda *specs, **_kw: events.append(("pip", specs)))
    monkeypatch.setattr(installer, "run", lambda command, **_kwargs: events.append(("run", command)))
    monkeypatch.setattr(installer, "_reaffirm_rocm_runtime", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(installer, "_prepare_vocal_deepfilter_model", lambda *_args: tmp_path)
    monkeypatch.setattr(installer, "_activate_shared_cuda_runtime", lambda *_args, **_kwargs: None)

    installer.step_vocal("uv", installer.ROCM_STACK)

    wheel_removal = next(i for i, (kind, args) in enumerate(events) if kind == "run" and args[-1] == "wheel")
    vocal_deps = next(i for i, (kind, args) in enumerate(events) if kind == "pip" and "deepfilternet[soundfile]==0.5.6" in args)
    assert wheel_removal < vocal_deps
    assert "packaging==23.2" in events[vocal_deps][1]


def test_cu128_nonconsolidated_mode_keeps_legacy_engine_environments(tmp_path: Path) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)

    installer._configure_runtime_layout(consolidated=False, gpu_stack="cu128")

    assert installer.SVC_VENV == tmp_path / ".venv-svc"
    assert installer.RVC_VENV == tmp_path / ".venv-rvc"
    assert installer.VOCAL_VENV == tmp_path / ".venv-vocal"
    assert installer.SVC_VENV != installer.CORE_VENV
    assert installer.RVC_VENV != installer.CORE_VENV


def test_isolated_route_merge_preserves_core_routes(tmp_path: Path) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    core = tmp_path / "runtimes" / "core-cu128" / "Scripts" / "python.exe"
    svc = tmp_path / "runtimes" / "svc-cu128" / "Scripts" / "python.exe"
    core.parent.mkdir(parents=True)
    svc.parent.mkdir(parents=True)
    core.touch()
    svc.touch()
    installer.RUNTIME_MANIFEST.write_text(json.dumps({
        "version": 1,
        "layout": "consolidated",
        "stack": "cu128",
        "python": {"seedvc": "runtimes/core-cu128/Scripts/python.exe"},
    }), encoding="utf-8")

    installer.update_runtime_manifest_routes("cu128", {"svc": svc})

    payload = json.loads(installer.RUNTIME_MANIFEST.read_text(encoding="utf-8"))
    assert payload["layout"] == "consolidated"
    assert payload["python"]["seedvc"] == "runtimes/core-cu128/Scripts/python.exe"
    assert payload["python"]["svc"] == "runtimes/svc-cu128/Scripts/python.exe"


def test_fetch_sovits_preserves_pretrain_when_source_is_missing(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    model = installer.PRETRAIN_DIR / "keep.pt"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"model")

    monkeypatch.setattr(installer, "have", lambda name: name == "git")

    def fake_run(command, cwd=None, env=None):
        staging = Path(command[-1])
        marker = staging / "inference" / "infer_tool.py"
        marker.parent.mkdir(parents=True)
        marker.write_text("# source", encoding="utf-8")

    monkeypatch.setattr(installer, "run", fake_run)
    installer.fetch_sovits()

    assert model.read_bytes() == b"model"
    assert (installer.SOVITS_DIR / "inference" / "infer_tool.py").is_file()


def test_svc_fcpe_verification_skips_project_module_when_payload_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    installer = _load_install_module()
    monkeypatch.setattr(installer, "engine_payload_present", lambda _component: False)
    calls: list[tuple[list[str], object]] = []

    def fake_run(command, cwd=None, env=None):
        calls.append((list(command), cwd))

    monkeypatch.setattr(installer, "run", fake_run)
    installer._verify_svc_fcpe_runtime("py")

    assert calls
    assert "modules.F0Predictor" not in calls[0][0][-1]
    assert calls[0][1] is None


def test_models_step_skips_svc_base_weights_when_svc_payload_is_absent(
    tmp_path: Path, monkeypatch,
) -> None:
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    monkeypatch.setattr(installer, "engine_payload_present", lambda _component: False)
    monkeypatch.setattr(installer, "copy_bundled", lambda _rel, _dest: True)
    monkeypatch.setattr(
        installer, "download",
        lambda *_args, **_kwargs: pytest.fail("unexpected SVC/UVR download"),
    )
    monkeypatch.setattr(
        installer, "run",
        lambda *_args, **_kwargs: pytest.fail("unexpected UVR model command"),
    )

    installer.step_models("uv")

    assert not installer.PRETRAIN_DIR.exists()


def test_consolidated_runtime_selects_py312_uvr_as_candidate(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    uvr = tmp_path / ".venv-uvr"
    python = uvr / "Scripts" / "python.exe"
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="ascii")
    monkeypatch.setattr(installer, "UVR_VENV", uvr)
    monkeypatch.setattr(installer, "_python_minor_version", lambda path: "3.12")

    installer._configure_runtime_layout(consolidated=True, gpu_stack="cu128")

    assert installer.CORE_VENV == uvr
    assert installer.CORE_VENV_REUSED is True


def _shared_fixture(tmp_path, monkeypatch):
    installer = _load_install_module()
    installer._derive_paths(tmp_path)
    installer._configure_runtime_layout(consolidated=True, gpu_stack="cu128")
    for directory in (installer.SEEDVC_DIR, installer.DDSP_DIR):
        directory.mkdir(parents=True)
        (directory / "requirements.txt").write_text("numpy==1.26.4\n", encoding="utf-8")
    monkeypatch.setattr(installer, "_wheelhouse_dirs", lambda **kwargs: [])
    return installer


def test_shared_manifest_partial_install_does_not_activate(tmp_path, monkeypatch):
    installer = _shared_fixture(tmp_path, monkeypatch)
    installer.write_runtime_manifest("cu128", {"uvr"})
    assert not installer.RUNTIME_MANIFEST.exists()
    installer.write_runtime_manifest("cu128", {"svc", "rvc"})
    assert not installer.RUNTIME_MANIFEST.exists()


def test_shared_manifest_routes_both_complete_runtime_groups(tmp_path, monkeypatch):
    installer = _shared_fixture(tmp_path, monkeypatch)
    for venv in (installer.CORE_VENV, installer.SVC_VENV):
        python = installer.venv_python(venv)
        python.parent.mkdir(parents=True)
        python.touch()

    installer.write_runtime_manifest("cu128", installer.CORE_COMPONENTS | installer.SVC_COMPONENTS)

    payload = json.loads(installer.RUNTIME_MANIFEST.read_text(encoding="utf-8"))
    assert payload["layout"] == "consolidated"
    assert payload["python"] == {
        **{component: "runtimes/core-cu128/Scripts/python.exe" for component in installer.CORE_COMPONENTS},
        **{component: "runtimes/svc-cu128/Scripts/python.exe" for component in installer.SVC_COMPONENTS},
    }


def test_shared_manifest_svc_repair_preserves_core_routes(tmp_path, monkeypatch):
    installer = _shared_fixture(tmp_path, monkeypatch)
    python = installer.venv_python(installer.SVC_VENV)
    python.parent.mkdir(parents=True)
    python.touch()
    installer.RUNTIME_MANIFEST.write_text(json.dumps({
        "version": 1,
        "layout": "consolidated",
        "python": {"uvr": "runtimes/core-cu128/Scripts/python.exe"},
    }), encoding="utf-8")

    installer.write_runtime_manifest("cu128", installer.SVC_COMPONENTS)

    payload = json.loads(installer.RUNTIME_MANIFEST.read_text(encoding="utf-8"))
    assert payload["python"]["uvr"] == "runtimes/core-cu128/Scripts/python.exe"
    assert all(
        payload["python"][component] == "runtimes/svc-cu128/Scripts/python.exe"
        for component in installer.SVC_COMPONENTS
    )


def test_shared_manifest_preserves_other_components_and_invalid_files(tmp_path, monkeypatch):
    installer = _shared_fixture(tmp_path, monkeypatch)
    python = installer.venv_python(installer.CORE_VENV)
    python.parent.mkdir(parents=True)
    python.touch()
    installer.RUNTIME_MANIFEST.write_text(json.dumps({
        "version": 1, "custom": "keep", "python": {"plugins": "plugins/python.exe"},
    }), encoding="utf-8")
    installer.write_runtime_manifest("cu128", installer.CORE_COMPONENTS)
    payload = json.loads(installer.RUNTIME_MANIFEST.read_text(encoding="utf-8"))
    assert payload["custom"] == "keep"
    assert payload["python"]["plugins"] == "plugins/python.exe"
    assert payload["python"]["uvr"] == "runtimes/core-cu128/Scripts/python.exe"
    installer.RUNTIME_MANIFEST.write_text("[]", encoding="utf-8")
    with pytest.raises(RuntimeError):
        installer.write_runtime_manifest("cu128", installer.CORE_COMPONENTS)
    assert installer.RUNTIME_MANIFEST.read_text(encoding="utf-8") == "[]"


def test_shared_preflight_only_compiles_and_preserves_source_requirements(tmp_path, monkeypatch):
    installer = _shared_fixture(tmp_path, monkeypatch)
    commands = []

    def fake_run(command):
        commands.append(command)
        assert command[1:3] == ["pip", "compile"]
        combined = Path(command[3]).read_text(encoding="utf-8")
        assert "audio-separator[gpu]==0.44.2" in combined
        assert "torch==2.7.1+cu128" in combined
        assert "torchvision==0.22.1+cu128" in combined
        assert "numpy==1.26.4" in combined
        Path(command[command.index("--output-file") + 1]).write_text("numpy==1.26.4\n")

    monkeypatch.setattr(installer, "run", fake_run)
    installer._preflight_consolidated_runtime("uv", installer.CORE_COMPONENTS, "cu128")
    assert len(commands) == 1
    assert installer.CORE_CONSTRAINTS.is_file()
    assert not installer.RUNTIME_MANIFEST.exists()
    assert not installer.CORE_VENV.exists()
    assert not (installer.SEEDVC_DIR / "requirements_xb.txt").exists()


def test_shared_cu126_skips_profile_check_when_no_profile_is_selected():
    source = (ROOT / "install" / "install_shared.py").read_text(encoding="utf-8")
    assert "impl._configure_core_compatibility_materials()" in source
    assert (
        "if impl.CORE_PROFILE is not None:\n"
        "                    recipe_check = impl._recipe_module().check_environment("
    ) in source


def test_shared_preflight_rejects_partial_groups(tmp_path, monkeypatch):
    installer = _shared_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(installer, "run", lambda cmd: pytest.fail("unexpected install"))
    with pytest.raises(RuntimeError, match="一起验证"):
        installer._preflight_consolidated_runtime("uv", {"uvr"}, "cu128")


def test_shared_cu126_preflight_passes_candidate_and_compat_links(tmp_path, monkeypatch):
    installer = _shared_fixture(tmp_path, monkeypatch)
    candidate = tmp_path / "runtime" / "candidate"
    compat = tmp_path / "runtime" / "compat"
    candidate.mkdir(parents=True)
    compat.mkdir(parents=True)
    compatibility_wheel = compat / "descript_audiotools-0.7.2+xb1-py3-none-any.whl"
    compatibility_wheel.write_bytes(b"test wheel")

    monkeypatch.setattr(installer, "CORE_COMPAT_WHEEL", compatibility_wheel)
    monkeypatch.setattr(installer, "CORE_COMPAT_WHEEL_DIRS", (candidate, compat))
    monkeypatch.setattr(installer, "_validate_core_compat_wheel", lambda path: None)
    commands = []

    def fake_run(command):
        commands.append(command)
        output = Path(command[command.index("--output-file") + 1])
        output.write_text("numpy==2.2.6\n", encoding="utf-8")

    monkeypatch.setattr(installer, "run", fake_run)
    installer._preflight_consolidated_runtime("uv", installer.CORE_COMPONENTS, "cu126")

    assert len(commands) == 1
    command = commands[0]
    links = {
        Path(command[index + 1]).resolve()
        for index, value in enumerate(command)
        if value == "--find-links"
    }
    assert candidate.resolve() in links
    assert compat.resolve() in links


def test_main_stops_before_install_on_shared_resolution_failure(tmp_path, monkeypatch):
    installer = _shared_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(installer.sys, "argv", ["install.py", "--cpu", "--consolidated", "--only", "uvr", "seedvc", "ddsp"])
    monkeypatch.setattr(installer, "ensure_uv", lambda: "uv")
    monkeypatch.setattr(installer, "STEPS", {name: lambda *args: pytest.fail("environment mutated")
                                            for name in installer.ORDER})

    def fail_compile(command):
        assert command[1:3] == ["pip", "compile"]
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(installer, "run", fail_compile)
    assert installer.main() == 1
    assert not installer.CORE_VENV.exists()
    assert installer.CORE_CONSTRAINTS is None
    assert not installer.RUNTIME_MANIFEST.exists()


def test_legacy_repair_cannot_modify_shared_uvr(tmp_path, monkeypatch):
    installer = _shared_fixture(tmp_path, monkeypatch)
    installer._configure_runtime_layout(consolidated=False, gpu_stack="cu128")
    installer.RUNTIME_MANIFEST.write_text(json.dumps({"version": 1, "python": {
        name: ".venv-uvr/Scripts/python.exe" for name in installer.CORE_COMPONENTS
    }}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="不能单独修复"):
        installer._guard_shared_runtime_repair({"uvr"})
    with pytest.raises(RuntimeError, match="不能单独修复"):
        installer._guard_shared_runtime_repair({"seedvc"})
    with pytest.raises(RuntimeError, match="不能单独修复"):
        installer._guard_shared_runtime_repair({"ddsp"})
    installer._guard_shared_runtime_repair({"models"})


def test_correct_importable_torch_is_not_reinstalled(monkeypatch):
    installer = _load_install_module()
    monkeypatch.setattr(installer, "_torch_runtime_matches", lambda *args: True)
    monkeypatch.setattr(installer, "uv_pip_install", lambda *args, **kwargs: pytest.fail("Torch reinstalled"))
    installer._reaffirm_torch_wheels("uv", "python", ["torch==2.7.1", "torchaudio==2.7.1"],
                                    installer.TORCH_BLACKWELL_INDEX, "cu128",
                                    component="uvr", gpu_stack="cu128", python_version="3.12")


def test_torch_import_check_requires_exact_cuda_build(monkeypatch):
    installer = _load_install_module()

    def fake_run(command, **kwargs):
        assert json.loads(command[-1]) == {"torch": "2.7.1+cu128", "torchaudio": "2.7.1+cu128"}
        assert "import_module" in command[2]
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(installer.subprocess, "run", fake_run)
    assert installer._torch_runtime_matches("python", ["torch==2.7.1", "torchaudio==2.7.1+cu128"], "cu128")


def test_shared_install_retries_keep_constraints_without_reinstall(tmp_path, monkeypatch):
    installer = _shared_fixture(tmp_path, monkeypatch)
    lock = tmp_path / "core.txt"
    lock.write_text("torch==2.7.1+cu128\n")
    installer.CORE_CONSTRAINTS = lock
    monkeypatch.setattr(installer, "_wheelhouse_args", lambda **kwargs: [])
    calls = []

    def fail(command):
        calls.append(command)
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(installer, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        installer.uv_pip_install("uv", "python", "numpy", component="seedvc", gpu_stack="cu128", python_version="3.12")
    assert calls
    assert len(calls) <= 2
    for command in calls:
        assert "--reinstall" not in command
        assert command[command.index("-c") + 1] == str(lock)


def test_inno_routes_by_manifest_not_leftover_core_directory():
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    function = script[script.index("function RuntimePython("):script.index("function ValidateUvrRuntime(")]
    assert "runtime_manifest.py" in function
    assert "GpuStackName()" not in function
    assert "runtimes\\core-" not in function


def test_large_bundled_model_reuses_same_volume_storage(tmp_path: Path, monkeypatch) -> None:
    installer = _load_install_module()
    assets = tmp_path / "assets"
    source = assets / "pretrain" / "large.pt"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"x" * (32 * 1024 * 1024))
    monkeypatch.setattr(installer, "ASSETS_MODELS_DIR", assets)

    destination = tmp_path / "runtime" / "large.pt"
    assert installer.copy_bundled("pretrain/large.pt", destination)
    assert destination.is_file()
    assert source.samefile(destination)


def test_same_size_different_model_is_preserved(tmp_path, monkeypatch):
    installer = _load_install_module()
    monkeypatch.setattr(installer, "ASSETS_MODELS_DIR", tmp_path / "assets")
    monkeypatch.setattr(installer, "_is_large_model_file", lambda path: True)
    source = installer.ASSETS_MODELS_DIR / "model.pt"
    source.parent.mkdir()
    source.write_bytes(b"original")
    destination = tmp_path / "model.pt"
    destination.write_bytes(b"modified")
    assert installer.copy_bundled("model.pt", destination)
    assert destination.read_bytes() == b"modified"
    assert not source.samefile(destination)


def test_deepfilter_runtime_log_is_not_deployed(tmp_path, monkeypatch):
    installer = _load_install_module()
    assets = tmp_path / "assets"
    source = (
        assets / "vocal-enhancement" / "DeepFilterNet" / "DeepFilterNet"
        / "Cache" / "DeepFilterNet3" / "enhance.log"
    )
    source.parent.mkdir(parents=True)
    source.write_text("runtime log", encoding="utf-8")
    destination = tmp_path / "models" / "vocal-enhancement" / "DeepFilterNet3" / "enhance.log"
    monkeypatch.setattr(installer, "ASSETS_MODELS_DIR", assets)

    assert installer.copy_bundled(
        "vocal-enhancement/DeepFilterNet/DeepFilterNet/Cache/DeepFilterNet3/enhance.log",
        destination,
    )
    assert not destination.exists()


def test_same_size_unreadable_model_is_redeployed(tmp_path, monkeypatch):
    installer = _load_install_module()
    assets = tmp_path / "assets"
    source = assets / "model.ini"
    source.parent.mkdir(parents=True)
    source.write_text("new", encoding="utf-8")
    destination = tmp_path / "model.ini"
    destination.write_text("old", encoding="utf-8")
    monkeypatch.setattr(installer, "ASSETS_MODELS_DIR", assets)
    monkeypatch.setattr(installer, "_is_readable_file", lambda _path: False)

    assert installer.copy_bundled("model.ini", destination)
    assert destination.read_text(encoding="utf-8") == "new"


def test_directory_redeployment_detaches_existing_hardlink(tmp_path, monkeypatch):
    installer = _load_install_module()
    monkeypatch.setattr(installer, "ASSETS_MODELS_DIR", tmp_path / "assets")
    source = installer.ASSETS_MODELS_DIR / "group" / "model.pt"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"new bundled data")
    destination = tmp_path / "deployed"
    destination.mkdir()
    original = tmp_path / "old-payload.pt"
    original.write_bytes(b"old")
    os.link(original, destination / "model.pt")
    assert installer.copy_bundled("group", destination)
    assert original.read_bytes() == b"old"
    assert (destination / "model.pt").read_bytes() == source.read_bytes()
    assert not original.samefile(destination / "model.pt")


def test_model_hardlink_failure_falls_back_to_copy(tmp_path, monkeypatch):
    installer = _load_install_module()
    source = tmp_path / "source.pt"
    destination = tmp_path / "target.pt"
    source.write_bytes(b"weights")

    def cannot_link(*args):
        raise OSError("Cross-device link")

    monkeypatch.setattr(installer.os, "link", cannot_link)
    installer._link_or_copy_model(source, destination)
    assert destination.read_bytes() == b"weights"
    assert not source.samefile(destination)
    assert not list(tmp_path.glob(".xb-model-*"))


def test_ensure_venv_rebuilds_an_unreadable_existing_environment(
    tmp_path: Path, monkeypatch
) -> None:
    installer = _load_install_module()
    venv_dir = tmp_path / ".venv-vocal"
    venv_python = installer.venv_python(venv_dir)
    venv_python.parent.mkdir(parents=True)
    venv_python.write_text("", encoding="ascii")
    commands: list[list[str]] = []

    monkeypatch.setattr(installer, "_python_minor_version", lambda path: None)
    monkeypatch.setattr(
        installer,
        "python_spec_for_venv",
        lambda uv, version: r"C:\Python312\python.exe",
    )
    monkeypatch.setattr(installer, "run", lambda cmd: commands.append(cmd))

    installer.ensure_venv("uv.exe", venv_dir, "3.12")

    assert not venv_dir.exists()
    assert commands == [
        [
            "uv.exe",
            "venv",
            "--python",
            r"C:\Python312\python.exe",
            str(venv_dir),
        ]
    ]


def test_installer_env_batch_escape_handles_percent_and_caret() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")

    assert "StringChangeEx(Result, '^', '^^', True);" in script
    assert "StringChangeEx(Result, '%', '%%', True);" in script


def test_setup_env_uses_install_py_as_the_single_progress_source() -> None:
    setup_env = (ROOT / "setup_env.bat").read_text(encoding="utf-8")
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")

    assert "[XB-PROGRESS] 3 正在查找 Python 运行时" not in setup_env
    assert "[XB-PROGRESS] 10 已找到 Python，准备创建隔离环境" not in setup_env
    assert "[XB-PROGRESS] 18 正在执行运行环境安装脚本" not in setup_env
    assert "if Target < EnvProgressCurrent then" in script


def test_installer_does_not_expand_app_constant_during_wizard_initialization() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    initialize = script[script.index("procedure InitializeWizard()"):script.index("function RequestedGpuStackName()")]

    assert "ExpandConstant('{app}" not in initialize


def test_setup_batch_keeps_inno_responsive_while_waiting_for_process() -> None:
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    start = script.index("function RunSetupBatch(")
    end = script.index("procedure AppendInstallValidation", start)
    runner = script[start:end]

    assert "ewNoWait" in runner
    assert "MarkerPath := LogDir + '\\' + StepName + '.exitcode'" in runner
    assert "echo !errorlevel!" in runner
    assert "until FileExists(MarkerPath);" in runner
    assert "ReadInstallLogDelta(LogPath, SeenText, PendingLine)" in runner
    assert "StrToIntDef(MarkerText, -1)" in runner
    assert "ExecAndLogOutput" not in runner


def test_setup_env_failure_hint_matches_gpu_stack() -> None:
    setup_env = (ROOT / "setup_env.bat").read_text(encoding="utf-8")

    assert "ROCm repair: setup_env.bat --rocm10 --only svc rvc vocal" in setup_env
    assert "DirectML repair: setup_env.bat --directml --only svc rvc vocal" in setup_env
    assert "CUDA core repair: setup_env.bat --cu126 --only uvr seedvc ddsp" in setup_env
    assert "CUDA core repair: setup_env.bat --cu128 --only uvr seedvc ddsp" in setup_env


def test_vocal_runtime_avoids_wheel_packaging_conflict() -> None:
    source = (ROOT / "install" / "install.py").read_text(encoding="utf-8")
    vocal = source[source.index("def step_vocal"):source.index("def step_hub")]

    assert "deepfilternet==0.5.6 requires packaging<24" in vocal
    assert 'pip("setuptools<81")' in vocal
    assert 'pip("setuptools<81", "wheel")' not in vocal
    assert 'pip("setuptools<81", "wheel")' in source


def test_installer_packages_and_uses_bundled_wheelhouse() -> None:
    setup_env = (ROOT / "setup_env.bat").read_text(encoding="utf-8")
    prereqs = (ROOT / "install_prereqs.bat").read_text(encoding="utf-8")
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8")
    build = (ROOT / "installer" / "build.ps1").read_text(encoding="utf-8")

    assert 'Source: "..\\.tmp\\installer-wheelhouse\\*"' in script
    assert "assets\\wheels\\wheelhouse.json" in script
    assert 'set "XB_WHEELHOUSE=' in script
    assert 'set "XB_WHEELHOUSE_STRICT=1"' in script
    assert 'set "XB_WHEELHOUSE=%~dp0assets\\wheels"' in setup_env
    assert 'set "XB_WHEELHOUSE=%~dp0assets\\wheels"' in prereqs
    assert "--no-index --find-links" in prereqs
    assert "install\\prepare_wheelhouse.py" in build
    assert "installer\\stage_wheelhouse.py" in build
    assert '"/DXB_PACKAGE_STACK=$packageStack"' in build
    assert '$selectedStacks = @(' in build
    assert '$selectedStacks = if (' not in build
    assert '[string]($selectedStacks[0])' in build
    assert '[string]$selectedStacks[0]' not in build
    assert '[string]($outputBaseNames[$packageStack])' in build
    assert '[string]($outputBaseNames[$validateStack])' in build
    assert '[string]$outputBaseNames[' not in build
    assert "--clean" in build
    assert "assets\\wheels\\wheelhouse.json" in build
    assert "CleanupBundledWheelhouse();" in script
    assert "if DelTree(WheelhouseDir, True, True, True) then" in script
    assert 'set "XB_WHEELHOUSE="' in setup_env
    assert 'set "XB_WHEELHOUSE_STRICT=0"' in setup_env
    assert "assets\\runtime\\core-cu128\\candidate\\protobuf-7.36.0-cp310-abi3-win_amd64.whl" in script
    assert "assets\\runtime\\core-cu128\\candidate\\onnx_weekly-1.23.0.dev20260831-cp312-abi3-win_amd64.whl" in script
    assert "assets\\runtime\\core-cu128\\compat\\descript_audiotools-0.7.2+xb1-py3-none-any.whl" in script


def test_release_builder_enforces_current_runtime_materials_and_app_build() -> None:
    build = (ROOT / "installer" / "build.ps1").read_text(encoding="utf-8")
    build_all = (ROOT / "installer" / "build-all-packages.ps1").read_text(encoding="utf-8")

    assert "function Assert-CoreRuntimeAssets" in build
    assert "CORE_COMPAT_WHEEL_DIRS: tuple[Path, ...] = ()" in build
    assert "onnx-weekly==1.23.0.dev20260831" in build
    assert "Get-FileHash" in build
    assert "assets/runtime/core-cu128/candidate/protobuf-7.36.0" in build
    assert "assets/runtime/core-cu128/candidate/onnx_weekly-1.23.0.dev20260831" in build
    assert "[string]$RuntimeAssets" in build
    assert "Ensure-CoreRuntimeAssets $RuntimeAssets" in build
    assert "[string]$RuntimeAssets" in build_all
    assert "RuntimeAssets = $RuntimeAssets" in build_all
    assert "[switch]$ReuseBuildOutputs" in build_all
    assert "$refreshApp = (-not $ReuseBuildOutputs) -or $RebuildApp" in build_all
    assert "function Get-IncompleteWheelhouseStacks" in build_all
    assert "Preparing missing wheelhouse stacks" in build_all
    assert "Get-IncompleteWheelhouseStacks" in build_all


def test_wheelhouse_binary_download_uses_managed_tool_python(
    tmp_path: Path, monkeypatch
) -> None:
    wheelhouse = _load_wheelhouse_module()
    tool_py = tmp_path / "tools" / "Scripts" / "python.exe"
    commands: list[list[str]] = []

    class Installer:
        PYPI_MIRROR = ""
        PYPI_FALLBACK_INDEX = "https://example.invalid/simple"

    monkeypatch.setattr(wheelhouse, "_ensure_tool_python", lambda root, installer: tool_py)
    monkeypatch.setattr(wheelhouse, "_run", lambda cmd: commands.append(cmd))

    batch = wheelhouse.DownloadBatch(
        "bootstrap uv",
        tmp_path / "assets" / "wheels" / "bootstrap",
        "3.12",
        ("uv",),
    )
    wheelhouse._download_batch(tmp_path, Installer, batch)

    assert commands
    assert commands[0][:4] == [str(tool_py), "-m", "pip", "download"]


def test_wheelhouse_tool_python_only_bootstraps_pip(
    tmp_path: Path, monkeypatch
) -> None:
    wheelhouse = _load_wheelhouse_module()
    tool_py = tmp_path / ".tmp" / "wheelhouse-tools" / "Scripts" / "python.exe"
    tool_py.parent.mkdir(parents=True, exist_ok=True)
    tool_py.write_bytes(b"")
    ensured: list[Path] = []
    commands: list[list[str]] = []

    class Installer:
        PYPI_MIRROR = ""
        PYPI_FALLBACK_INDEX = "https://example.invalid/simple"

    monkeypatch.setattr(wheelhouse, "_TOOL_PYTHON", None)
    monkeypatch.setattr(wheelhouse, "_python_works", lambda py: py == tool_py)
    monkeypatch.setattr(wheelhouse, "_ensure_pip", lambda py: ensured.append(py))
    monkeypatch.setattr(wheelhouse, "_run", lambda cmd: commands.append(cmd))

    result = wheelhouse._ensure_tool_python(tmp_path, Installer)

    assert result == tool_py
    assert ensured == [tool_py]
    assert commands == []


def test_wheelhouse_tool_python_recreates_stale_venv(
    tmp_path: Path, monkeypatch
) -> None:
    wheelhouse = _load_wheelhouse_module()
    venv = tmp_path / ".tmp" / "wheelhouse-tools"
    tool_py = venv / "Scripts" / "python.exe"
    tool_py.parent.mkdir(parents=True)
    tool_py.write_bytes(b"stale")
    (venv / "pyvenv.cfg").write_text(
        "home = C:\\removed\\python312\nversion = 3.12.21\n",
        encoding="utf-8",
    )
    commands: list[list[str]] = []
    ensured: list[Path] = []

    def python_works(py: Path) -> bool:
        return py == tool_py and py.exists() and py.read_bytes() == b"recreated"

    def run(command: list[str]) -> None:
        commands.append(command)
        if command[:3] == [sys.executable, "-m", "venv"]:
            tool_py.parent.mkdir(parents=True)
            tool_py.write_bytes(b"recreated")

    monkeypatch.setattr(wheelhouse, "_TOOL_PYTHON", None)
    monkeypatch.setattr(wheelhouse, "_python_works", python_works)
    monkeypatch.setattr(wheelhouse, "_ensure_pip", lambda py: ensured.append(py))
    monkeypatch.setattr(wheelhouse, "_run", run)

    result = wheelhouse._ensure_tool_python(tmp_path, object())

    assert result == tool_py
    assert commands == [[sys.executable, "-m", "venv", str(venv)]]
    assert ensured == [tool_py]
    assert not (venv / "pyvenv.cfg").exists()


def test_wheelhouse_build_python_recreates_stale_matching_version(
    tmp_path: Path, monkeypatch
) -> None:
    wheelhouse = _load_wheelhouse_module()
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    venv = tmp_path / ".tmp" / "wheelhouse-build-envs" / f"py{version.replace('.', '')}"
    build_py = venv / "Scripts" / "python.exe"
    build_py.parent.mkdir(parents=True)
    build_py.write_bytes(b"stale")
    commands: list[list[str]] = []

    def python_works(py: Path) -> bool:
        return py == build_py and py.exists() and py.read_bytes() == b"recreated"

    def run(command: list[str]) -> None:
        commands.append(command)
        if command[:3] == [sys.executable, "-m", "venv"]:
            build_py.parent.mkdir(parents=True)
            build_py.write_bytes(b"recreated")

    monkeypatch.setattr(wheelhouse, "_BUILD_PYTHONS", {})
    monkeypatch.setattr(wheelhouse, "_python_works", python_works)
    monkeypatch.setattr(wheelhouse, "_ensure_pip", lambda _py: None)
    monkeypatch.setattr(wheelhouse, "_run", run)

    class Installer:
        PYPI_MIRROR = ""
        PYPI_FALLBACK_INDEX = "https://example.invalid/simple"

    result = wheelhouse._ensure_build_python(tmp_path, Installer, version)

    assert result == build_py
    assert commands[0] == [sys.executable, "-m", "venv", str(venv)]
    assert commands[1][:6] == [str(build_py), "-m", "pip", "install", "--upgrade", "pip==24.0"]


def test_wheelhouse_build_python_skips_satisfied_toolchain_upgrade(
    tmp_path: Path, monkeypatch
) -> None:
    wheelhouse = _load_wheelhouse_module()
    build_py = tmp_path / ".tmp" / "wheelhouse-build-envs" / "py312" / "Scripts" / "python.exe"
    build_py.parent.mkdir(parents=True)
    build_py.write_bytes(b"ready")
    commands: list[list[str]] = []

    monkeypatch.setattr(wheelhouse, "_BUILD_PYTHONS", {})
    monkeypatch.setattr(wheelhouse, "_python_works", lambda py: py == build_py)
    monkeypatch.setattr(wheelhouse, "_ensure_pip", lambda _py: None)
    monkeypatch.setattr(wheelhouse, "_build_toolchain_ready", lambda py: py == build_py)
    monkeypatch.setattr(wheelhouse, "_run", commands.append)

    result = wheelhouse._ensure_build_python(
        tmp_path,
        SimpleNamespace(PYPI_MIRROR="", PYPI_FALLBACK_INDEX="https://pypi.org/simple"),
        "3.12",
    )

    assert result == build_py
    assert commands == []


def test_wheelhouse_download_can_skip_dependency_resolution(tmp_path: Path, monkeypatch) -> None:
    wheelhouse = _load_wheelhouse_module()
    tool_py = tmp_path / "tools" / "Scripts" / "python.exe"
    commands: list[list[str]] = []

    class Installer:
        PYPI_MIRROR = ""
        PYPI_FALLBACK_INDEX = "https://example.invalid/simple"

    monkeypatch.setattr(wheelhouse, "_ensure_tool_python", lambda root, installer: tool_py)
    monkeypatch.setattr(wheelhouse, "_run", lambda cmd: commands.append(cmd))

    batch = wheelhouse.DownloadBatch(
        "matplotlib",
        tmp_path / "assets" / "wheels" / "svc" / "py312" / "cpu",
        "3.12",
        ("matplotlib==3.7.5",),
        no_deps=True,
    )
    wheelhouse._download_batch(tmp_path, Installer, batch)

    assert commands
    assert "--no-deps" in commands[0]


def test_wheelhouse_requirements_always_use_wheel_builder(
    tmp_path: Path, monkeypatch
) -> None:
    wheelhouse = _load_wheelhouse_module()
    requirements = tmp_path / "seedvc.txt"
    requirements.write_text("funasr==1.1.5\n", encoding="utf-8")
    built: list[object] = []

    monkeypatch.setattr(
        wheelhouse,
        "_build_wheels",
        lambda root, installer, batch: built.append(batch),
    )

    def unexpected_binary_download(root, installer):
        raise AssertionError("requirements used binary-only download")

    monkeypatch.setattr(
        wheelhouse,
        "_ensure_tool_python",
        unexpected_binary_download,
    )

    batch = wheelhouse.DownloadBatch(
        "seedvc requirements",
        tmp_path / "assets" / "wheels" / "py312" / "cpu",
        "3.12",
        requirements=requirements,
    )
    wheelhouse._download_batch(tmp_path, object(), batch)

    assert built == [batch]


def test_wheelhouse_clean_runs_before_generating_requirements(
    tmp_path: Path, monkeypatch
) -> None:
    wheelhouse = _load_wheelhouse_module()
    old_wheel = tmp_path / "assets" / "wheels" / "old.whl"
    old_wheel.parent.mkdir(parents=True)
    old_wheel.write_bytes(b"stale")
    old_requirements = tmp_path / ".tmp" / "wheelhouse-requirements" / "seedvc.txt"
    old_requirements.parent.mkdir(parents=True)
    old_requirements.write_text("stale\n", encoding="utf-8")

    fresh_requirements = old_requirements

    def fake_build_plan(root, stacks):
        fresh_requirements.parent.mkdir(parents=True, exist_ok=True)
        fresh_requirements.write_text("fresh\n", encoding="utf-8")
        return []

    monkeypatch.setattr(wheelhouse, "_load_installer", lambda root: object())
    monkeypatch.setattr(wheelhouse, "build_plan", fake_build_plan)
    monkeypatch.setattr(wheelhouse, "_write_manifest", lambda root, batches, profiles: None)
    monkeypatch.setattr(
        wheelhouse.sys,
        "argv",
        ["prepare_wheelhouse.py", "--root", str(tmp_path), "--clean"],
    )

    assert wheelhouse.main() == 0
    assert not old_wheel.exists()
    assert fresh_requirements.read_text(encoding="utf-8") == "fresh\n"




def test_pymss_installer_uses_the_same_isolated_runtime(
    tmp_path: Path, monkeypatch
) -> None:
    installer = _load_install_module()
    pip_calls: list[tuple[tuple[str, ...], str | None]] = []
    make_pip_calls: list[dict[str, str]] = []

    def fake_pip(*packages: str, index: str | None = None) -> None:
        pip_calls.append((packages, index))

    def fake_make_pip(uv: str, py: str, **kwargs: str):
        make_pip_calls.append(kwargs)
        return fake_pip

    monkeypatch.setattr(installer, "PYMSS_VENV", tmp_path / ".venv-pymss")
    monkeypatch.setattr(installer, "ensure_venv", lambda *args, **kwargs: None)
    monkeypatch.setattr(installer, "venv_python", lambda path: path / "Scripts" / "python.exe")
    monkeypatch.setattr(installer, "make_pip", fake_make_pip)
    monkeypatch.setattr(installer, "hr", lambda message: None)

    for stack in ("cpu", "directml", "cu126", "cu128"):
        pip_calls.clear()
        make_pip_calls.clear()
        installer.step_pymss("uv", stack)

        expected_pymss_stack = "cpu" if stack == "directml" else stack
        assert make_pip_calls == [
            {
                "component": "pymss",
                "gpu_stack": expected_pymss_stack,
                "python_version": "3.12",
            }
        ]
        expected_index = (
            installer.TORCH_BLACKWELL_INDEX
            if expected_pymss_stack == "cu128"
            else installer.TORCH_PYMSS_CUDA_INDEX
            if expected_pymss_stack == "cu126"
            else installer.TORCH_CPU_INDEX
        )
        assert pip_calls == [
            (("torch==2.7.1", "torchaudio==2.7.1"), expected_index),
            (("pymss==2.0.18",), None),
        ]


def test_install_gpu_detection_distinguishes_blackwell_from_older_nvidia(monkeypatch) -> None:
    installer = _load_install_module()
    caps = iter(("6.1\n", "12.0\n"))
    names = iter(("NVIDIA GeForce RTX 4090\n", "NVIDIA GeForce RTX 5060 Ti\n"))

    monkeypatch.setattr(installer, "find_nvidia_smi", lambda: "nvidia-smi")

    def fake_run(cmd, **kwargs):
        if cmd == ["nvidia-smi"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if cmd == ["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=next(caps), stderr="")
        if cmd == ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=next(names), stderr="")
        raise AssertionError(f"unexpected command: {cmd!r}")

    monkeypatch.setattr(installer.subprocess, "run", fake_run)

    assert installer.detect_gpu_stack() == "cu126"
    assert installer.detect_gpu_stack() == "cu128"


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell installer build")
@pytest.mark.parametrize("flag", ["-Help", "-h", "--help"])
def test_installer_build_help_exits_before_build_checks(tmp_path: Path, flag: str) -> None:
    script = tmp_path / "build.ps1"
    script.write_bytes((ROOT / "installer" / "build.ps1").read_bytes())

    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), flag],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Usage: .\\installer\\build.ps1" in result.stdout
    assert "-Stacks directml" in result.stdout
    assert "-SkipWheelhouse" in result.stdout
    assert "Release version:" not in result.stdout


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell installer build")
@pytest.mark.parametrize("flag", ["-Help", "-h", "--help"])
def test_installer_build_all_help_exits_before_build_checks(tmp_path: Path, flag: str) -> None:
    script = tmp_path / "build-all-packages.ps1"
    script.write_bytes((ROOT / "installer" / "build-all-packages.ps1").read_bytes())

    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), flag],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Usage: .\\installer\\build-all-packages.ps1" in result.stdout
    assert "-RebuildWheelhouse" in result.stdout
    assert "-CleanWheelhouse" in result.stdout
    assert "Validating all five installer configurations" not in result.stdout
