import base64
import csv
import hashlib
import io
import json
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config
from application.plugin_service import PluginService
from infrastructure.plugin_environment import PluginEnvironmentManager
from infrastructure.storage import SettingsStore


MANIFEST = {
    "id": "example.quick-cover",
    "name": "Quick Cover",
    "version": "1.0.0",
    "pages": [{"id": "start", "title": "Start", "fields": []}],
    "actions": [{
        "id": "create", "label": "Create", "type": "create_work",
        "payload": {"title": "{{title}}", "params": {"pitch": "{{pitch}}"}},
    }],
    "workflow": {"before_create": {"params": {"f0_method": "rmvpe", "unknown": "no"}}},
}

HYBRID_MANIFEST = {
    "id": "example.hybrid-plugin",
    "name": "Hybrid Plugin",
    "version": "1.0.0",
    "runtime": "hybrid",
    "python": {"entry": "plugin.py"},
    "permissions": ["python.execute", "filesystem.data"],
    "pages": [{"id": "home", "title": "Home", "fields": []}],
    "actions": [{"id": "hello", "label": "Hello", "type": "python", "handler": "hello"}],
}

FRONTEND_MANIFEST = {
    "id": "example.frontend-page",
    "name": "Frontend Page",
    "version": "1.0.0",
    "runtime": "frontend",
    "frontend": {"entry": "frontend/index.html"},
    "permissions": [],
    "pages": [],
    "actions": [{"id": "hello", "label": "Hello", "type": "message", "message": "hello {{name}}"}],
}


def dependency_wheel(value: str) -> bytes:
    distribution = "plugin_env_probe-1.0.0.dist-info"
    files = {
        "plugin_env_probe.py": f"VALUE = {value!r}\n".encode(),
        f"{distribution}/METADATA": b"Metadata-Version: 2.1\nName: plugin-env-probe\nVersion: 1.0.0\n",
        f"{distribution}/WHEEL": b"Wheel-Version: 1.0\nGenerator: XB-SVCB tests\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    for name, content in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=").decode()
        writer.writerow((name, f"sha256={digest}", len(content)))
    writer.writerow((f"{distribution}/RECORD", "", ""))
    files[f"{distribution}/RECORD"] = output.getvalue().encode()
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(archive_bytes, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return archive_bytes.getvalue()


class PluginServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.plugins = Path(self.temp.name) / "plugins"
        self.plugins.mkdir()
        self.settings = SettingsStore(Path(self.temp.name) / "settings.json")
        self.patch = patch.object(config, "PLUGINS_DIR", self.plugins)
        self.data_patch = patch.object(config, "PLUGIN_DATA_DIR", Path(self.temp.name) / "plugin-data")
        self.env_patch = patch.object(config, "PLUGIN_ENVS_DIR", Path(self.temp.name) / "plugin-environments")
        self.python_patch = patch.object(config, "PLUGIN_PYTHON", Path(sys.executable))
        self.patch.start()
        self.data_patch.start()
        self.env_patch.start()
        self.python_patch.start()
        self.service = PluginService(self.settings)

    def tearDown(self):
        self.patch.stop()
        self.data_patch.stop()
        self.env_patch.stop()
        self.python_patch.stop()
        self.temp.cleanup()

    def install_manifest(self):
        bundle = Path(self.temp.name) / "plugin.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(MANIFEST))
        result = self.service.install_bundle(str(bundle))
        self.assertTrue(result["ok"])

    def install_dependency_plugin(self, plugin_id: str, value: str):
        manifest = {
            **HYBRID_MANIFEST,
            "id": plugin_id,
            "python": {
                "entry": "plugin.py",
                "requirements": "requirements.txt",
                "environment": "isolated",
            },
        }
        source = """
import importlib.util
import sys
from plugin_env_probe import VALUE
from xb_svcb_plugin import Plugin

plugin = Plugin(PLUGIN_ID)

@plugin.action("hello")
def hello(ctx, values):
    return {
        "type": "analysis",
        "payload": {
            "value": VALUE,
            "prefix": sys.prefix,
            "executable": sys.executable,
            "environment_dir": str(ctx.environment_dir),
            "python_executable": str(ctx.python_executable),
            "host_httpx_visible": importlib.util.find_spec("httpx") is not None,
        },
    }
""".replace("PLUGIN_ID", repr(plugin_id))
        bundle = Path(self.temp.name) / f"{plugin_id}.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(manifest))
            archive.writestr("plugin.py", source)
            archive.writestr(
                "requirements.txt",
                "--no-index\n--find-links=wheels\nplugin-env-probe==1.0.0\n",
            )
            archive.writestr("wheels/plugin_env_probe-1.0.0-py3-none-any.whl", dependency_wheel(value))
        result = self.service.install_bundle(str(bundle))
        self.assertTrue(result["ok"], result)
        return result

    def test_install_bundle_uses_manifest_id_directory(self):
        bundle = Path(self.temp.name) / "plugin.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(MANIFEST))
        result = self.service.install_bundle(str(bundle))
        self.assertTrue(result["ok"], result)
        target = self.plugins / MANIFEST["id"]
        self.assertEqual(Path(result["plugin"]["path"]), target)
        self.assertTrue((target / "xb-svcb-plugin.json").is_file())
        self.assertIn(str(target), result["message"])

    def test_install_bundle_bytes_uses_same_install_flow(self):
        bundle = Path(self.temp.name) / "plugin.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(MANIFEST))
        result = self.service.install_bundle_bytes("upload.xbplugin", bundle.read_bytes())
        self.assertTrue(result["ok"], result)
        self.assertTrue((self.plugins / MANIFEST["id"] / "xb-svcb-plugin.json").is_file())

    def test_plugin_requires_global_and_individual_enablement(self):
        self.install_manifest()
        self.assertFalse(self.service.list()[0]["enabled"])
        self.assertFalse(self.service.run_action("example.quick-cover", "create", {})["ok"])
        self.service.configure({"enabled": True})
        self.service.set_enabled("example.quick-cover", True)
        result = self.service.run_action("example.quick-cover", "create", {"title": "A \"quote\"", "pitch": 3})
        self.assertTrue(result["ok"])
        self.assertEqual(result["payload"]["title"], "A \"quote\"")
        self.assertEqual(result["payload"]["params"]["pitch"], 3)

    def test_workflow_only_adds_allowlisted_missing_params(self):
        self.install_manifest()
        self.service.configure({"enabled": True})
        self.service.set_enabled("example.quick-cover", True)
        payload = self.service.apply_before_create({"params": {"f0_method": "harvest"}})
        self.assertEqual(payload["params"]["f0_method"], "harvest")
        self.assertNotIn("unknown", payload["params"])

    def test_rejects_zip_path_traversal(self):
        bundle = Path(self.temp.name) / "unsafe.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(MANIFEST))
            archive.writestr("../outside.txt", "bad")
        result = self.service.install_bundle(str(bundle))
        self.assertFalse(result["ok"])

    def test_frontend_entry_and_assets_are_served_after_enablement(self):
        bundle = Path(self.temp.name) / "frontend.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(FRONTEND_MANIFEST))
            archive.writestr("frontend/index.html", "<h1>custom page</h1>")
            archive.writestr("frontend/style.css", "body { color: red; }")
        result = self.service.install_bundle(str(bundle))
        self.assertTrue(result["ok"], result)
        self.service.configure({"enabled": True})
        self.assertTrue(self.service.set_enabled("example.frontend-page", True))
        document = self.service.frontend_document("example.frontend-page")
        self.assertTrue(document["ok"], document)
        self.assertIn("custom page", document["html"])
        asset = self.service.frontend_asset_data("example.frontend-page", "frontend/style.css")
        self.assertTrue(asset["ok"], asset)
        self.assertEqual(asset["mime"], "text/css")
        self.assertTrue(asset["data"].startswith("data:text/css;base64,"))
        self.assertFalse(self.service.frontend_asset_data("example.frontend-page", "../settings.json")["ok"])

    def test_frontend_entry_must_exist_when_installing(self):
        bundle = Path(self.temp.name) / "missing-frontend.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(FRONTEND_MANIFEST))
        result = self.service.install_bundle(str(bundle))
        self.assertFalse(result["ok"])

    def test_python_entry_must_exist_when_installing(self):
        bundle = Path(self.temp.name) / "missing-python.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(HYBRID_MANIFEST))
        result = self.service.install_bundle(str(bundle))
        self.assertFalse(result["ok"])
        self.assertIn("Python 插件入口不存在", result["error"])

    def test_failed_python_update_keeps_previous_plugin_files(self):
        valid = Path(self.temp.name) / "valid-python.xbplugin"
        with zipfile.ZipFile(valid, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(HYBRID_MANIFEST))
            archive.writestr(
                "plugin.py",
                "from xb_svcb_plugin import Plugin\nplugin = Plugin('example.hybrid-plugin')\n",
            )
        self.assertTrue(self.service.install_bundle(str(valid))["ok"])

        broken = Path(self.temp.name) / "broken-update.xbplugin"
        with zipfile.ZipFile(broken, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(HYBRID_MANIFEST))
        result = self.service.install_bundle(str(broken))

        self.assertFalse(result["ok"])
        installed_entry = self.plugins / "example.hybrid-plugin" / "plugin.py"
        self.assertTrue(installed_entry.is_file())
        self.assertIn("Plugin('example.hybrid-plugin')", installed_entry.read_text(encoding="utf-8"))

    def test_market_defaults_to_builtin_index(self):
        """没配置市场地址时使用内置默认商城，并暴露给界面用于「恢复默认」。"""
        status = self.service.status()
        self.assertEqual(status["market_url"], config.PLUGIN_MARKET_DEFAULT_URL)
        self.assertEqual(status["market_default"], config.PLUGIN_MARKET_DEFAULT_URL)
        self.assertFalse(status["market_custom"])
        self.assertTrue(status["mirrors"])

    def test_configure_accepts_trusted_mirror_market_url(self):
        proxy = "https://ghproxy.net/https://raw.githubusercontent.com/example/repo/main/market.json"
        result = self.service.configure({"market_url": proxy})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["market_url"], proxy)
        self.assertTrue(result["market_custom"])

        rejected = self.service.configure({"market_url": "https://evil.example/market.json"})
        self.assertFalse(rejected["ok"])
        self.assertEqual(self.service.status()["market_url"], proxy)

    def test_fetch_market_falls_back_to_mirror_when_direct_fails(self):
        """直连被 DNS 污染时自动换镜像，并回报实际使用的地址。"""
        payload = json.dumps(
            {
                "plugins": [
                    {
                        "id": "example.one",
                        "name": "One",
                        "bundle_url": "https://github.com/example/repo/releases/download/v1/one.xbplugin",
                    }
                ]
            }
        )
        calls = []

        class Response:
            def __init__(self, url):
                self.url = url
                self.text = payload

            def raise_for_status(self):
                return None

        def fake_get(url, **_kwargs):
            calls.append(url)
            if len(calls) == 1:
                raise httpx.ConnectError("getaddrinfo failed")
            return Response(url)

        with patch("application.plugin_service.httpx.get", side_effect=fake_get):
            result = self.service.fetch_market()

        self.assertTrue(result["ok"], result)
        self.assertEqual(result["total"], 1)
        self.assertTrue(result["mirrored"])
        self.assertTrue(result["source_url"].startswith("https://ghproxy.net/https://"))
        self.assertEqual(len(result["attempts"]), 1)
        self.assertIn("网络错误", result["attempts"][0]["error"])

    def test_fetch_market_reports_every_failed_candidate(self):
        with patch(
            "application.plugin_service.httpx.get",
            side_effect=httpx.ConnectTimeout("timeout"),
        ):
            result = self.service.fetch_market()

        self.assertFalse(result["ok"])
        self.assertEqual(result["items"], [])
        self.assertIn("读取插件市场失败", result["error"])
        self.assertGreaterEqual(len(result["attempts"]), 2)

    def test_market_install_runs_in_background_with_progress(self):
        """商城插件包下载走后台任务：先返回 key，进度写进任务，完成态可清理。"""
        bundle_url = "https://github.com/example/repo/releases/download/v1/demo.xbplugin"

        def fake_install(url, *, on_progress=None):  # noqa: ANN001
            self.assertEqual(url, bundle_url)
            if on_progress:
                on_progress(512 * 1024, 1024 * 1024)
            return {"ok": True, "plugin": {"id": "example.one"}, "message": "插件已安装到：X"}

        with patch.object(self.service, "install_from_market", side_effect=fake_install):
            started = self.service.start_market_install(bundle_url, "Demo 插件")
            self.assertTrue(started["ok"], started)
            key = started["key"]
            self.assertTrue(key.startswith("plugin:"))

            deadline = time.time() + 5
            job = {}
            while time.time() < deadline:
                jobs = {item["key"]: item for item in self.service.download_jobs()}
                job = jobs.get(key, {})
                if job.get("status") != "running":
                    break
                time.sleep(0.02)

        self.assertEqual(job.get("status"), "done", job)
        self.assertEqual(job.get("pct"), 100)
        self.assertEqual(job.get("kind"), "download")
        self.assertEqual(job.get("phase"), "plugin-download")
        self.assertIn("Demo 插件", job.get("title", ""))
        self.assertEqual(job.get("result", {}).get("plugin_id"), "example.one")
        # 进度接口与清理：完成的任务可清，清完后再次清理返回 False。
        self.assertEqual(self.service.download_progress(key)["status"], "done")
        self.assertTrue(self.service.clear_download_job(key))
        self.assertFalse(self.service.clear_download_job(key))

    def test_market_install_job_reports_failure(self):
        bundle_url = "https://github.com/example/repo/releases/download/v1/broken.xbplugin"
        with patch.object(
            self.service,
            "install_from_market",
            return_value={"ok": False, "error": "下载插件包失败（已尝试 4 个地址）：timeout"},
        ):
            started = self.service.start_market_install(bundle_url)
            key = started["key"]
            deadline = time.time() + 5
            job = {}
            while time.time() < deadline:
                jobs = {item["key"]: item for item in self.service.download_jobs()}
                job = jobs.get(key, {})
                if job.get("status") != "running":
                    break
                time.sleep(0.02)

        self.assertEqual(job.get("status"), "failed", job)
        self.assertIn("下载插件包失败", job.get("error", ""))

    def test_market_install_rejects_untrusted_bundle_url(self):
        started = self.service.start_market_install("https://evil.example/demo.xbplugin")
        self.assertFalse(started["ok"])
        self.assertEqual(self.service.download_jobs(), [])

    def test_fetch_market_accepts_nonebot2_style_json5(self):
        self.settings.set(
            "plugin_market_url",
            "https://raw.githubusercontent.com/example/repo/main/assets/plugins.json5",
        )
        payload = """
        [
          {
            "module_name": "xb_plugin_demo",
            "project_link": "xb-plugin-demo",
            "author_id": 42,
            "desc": "Demo plugin",
            "tags": [{"label": "cover", "color": "#00f0ff"}],
            "is_official": true,
            "bundle_url": "https://github.com/example/repo/releases/download/v1/demo.xbplugin",
          },
        ]
        """

        class Response:
            url = "https://raw.githubusercontent.com/example/repo/main/assets/plugins.json5"
            text = payload

            def raise_for_status(self):
                return None

        with patch("application.plugin_service.httpx.get", return_value=Response()):
            result = self.service.fetch_market()

        self.assertTrue(result["ok"], result)
        self.assertEqual(len(result["items"]), 1)
        item = result["items"][0]
        self.assertEqual(item["id"], "xb_plugin_demo")
        self.assertEqual(item["module_name"], "xb_plugin_demo")
        self.assertEqual(item["project_link"], "xb-plugin-demo")
        self.assertEqual(item["description"], "Demo plugin")
        self.assertEqual(item["author"], "42")
        self.assertTrue(item["is_official"])
        self.assertEqual(item["tags"][0]["label"], "cover")
        self.assertTrue(item["bundle_url"].endswith("demo.xbplugin"))

    def test_hybrid_plugin_runs_python_action_and_hook(self):
        bundle = Path(self.temp.name) / "hybrid.xbplugin"
        source = """
from xb_svcb_plugin import ActionResult, Plugin

plugin = Plugin("example.hybrid-plugin")

@plugin.action("hello")
def hello(ctx, values):
    ctx.config["calls"] = int(ctx.config.get("calls", 0)) + 1
    ctx.save_config()
    return ActionResult.message_result(f"hello {values.get('name')} #{ctx.config['calls']}")

@plugin.before_create
def add_defaults(ctx, payload):
    payload.setdefault("params", {}).setdefault("pitch", 2)
    return payload
"""
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(HYBRID_MANIFEST))
            archive.writestr("plugin.py", source)
        result = self.service.install_bundle(str(bundle))
        self.assertTrue(result["ok"], result)
        self.service.configure({"enabled": True})
        self.assertTrue(self.service.set_enabled("example.hybrid-plugin", True))
        action = self.service.run_action("example.hybrid-plugin", "hello", {"name": "XB"})
        self.assertTrue(action["ok"], action)
        self.assertEqual(action["message"], "hello XB #1")
        payload = self.service.apply_before_create({"params": {}})
        self.assertEqual(payload["params"]["pitch"], 2)

    def test_python_plugin_with_broken_entry_cannot_be_enabled(self):
        broken = {**HYBRID_MANIFEST, "id": "example.broken-plugin"}
        bundle = Path(self.temp.name) / "broken.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(broken))
            archive.writestr("plugin.py", "raise RuntimeError('broken plugin')")
        self.assertTrue(self.service.install_bundle(str(bundle))["ok"])
        self.service.configure({"enabled": True})
        self.assertFalse(self.service.set_enabled("example.broken-plugin", True))
        item = next(item for item in self.service.list() if item["id"] == "example.broken-plugin")
        self.assertFalse(item["enabled"])

    def test_python_package_entry_supports_relative_imports(self):
        manifest = {
            **HYBRID_MANIFEST,
            "id": "example.package-plugin",
            "python": {"entry": "package_plugin/__init__.py"},
        }
        bundle = Path(self.temp.name) / "package.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(manifest))
            archive.writestr("package_plugin/message.py", "TEXT = 'package works'")
            archive.writestr(
                "package_plugin/__init__.py",
                "from xb_svcb_plugin import Plugin\nfrom .message import TEXT\n"
                "plugin = Plugin('example.package-plugin')\n"
                "@plugin.action('hello')\ndef hello(ctx, values): return TEXT\n",
            )
        self.assertTrue(self.service.install_bundle(str(bundle))["ok"])
        self.service.configure({"enabled": True})
        self.assertTrue(self.service.set_enabled("example.package-plugin", True))
        result = self.service.run_action("example.package-plugin", "hello", {})
        self.assertEqual(result.get("message"), "package works")

    def test_python_plugin_loads_bundled_vendor_dependency(self):
        manifest = {
            **HYBRID_MANIFEST,
            "id": "example.vendor-plugin",
            "python": {
                "entry": "backend/__init__.py",
                "requirements": "requirements.txt",
                "vendor": "vendor",
            },
        }
        bundle = Path(self.temp.name) / "vendor.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(manifest))
            archive.writestr("requirements.txt", "portable-dependency==1.0\n")
            archive.writestr("vendor/portable_dependency.py", "VALUE = 'bundled works'\n")
            archive.writestr(
                "backend/__init__.py",
                "from xb_svcb_plugin import Plugin\n"
                "from portable_dependency import VALUE\n"
                "plugin = Plugin('example.vendor-plugin')\n"
                "@plugin.action('hello')\ndef hello(ctx, values): return VALUE\n",
            )
        self.assertTrue(self.service.install_bundle(str(bundle))["ok"])
        self.service.configure({"enabled": True})
        self.assertTrue(self.service.set_enabled("example.vendor-plugin", True))
        result = self.service.run_action("example.vendor-plugin", "hello", {})
        self.assertEqual(result.get("message"), "bundled works")

    def test_python_plugin_cannot_borrow_host_site_packages(self):
        manifest = {**HYBRID_MANIFEST, "id": "example.ambient-plugin"}
        bundle = Path(self.temp.name) / "ambient.xbplugin"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(manifest))
            archive.writestr(
                "plugin.py",
                "import httpx\n"
                "from xb_svcb_plugin import Plugin\n"
                "plugin = Plugin('example.ambient-plugin')\n",
            )
        self.assertTrue(self.service.install_bundle(str(bundle))["ok"])
        self.service.configure({"enabled": True})
        self.assertFalse(self.service.set_enabled("example.ambient-plugin", True))
        item = next(item for item in self.service.list() if item["id"] == "example.ambient-plugin")
        self.assertFalse(item["enabled"])
        self.assertIn("httpx", item["last_error"])

    def test_dependency_environments_are_isolated_and_uninstall_is_targeted(self):
        first_id = "example.environment-first"
        second_id = "example.environment-second"
        self.install_dependency_plugin(first_id, "first")
        self.install_dependency_plugin(second_id, "second")
        self.service.configure({"enabled": True})
        self.assertTrue(self.service.set_enabled(first_id, True))
        self.assertTrue(self.service.set_enabled(second_id, True))

        first = self.service.run_action(first_id, "hello", {})
        second = self.service.run_action(second_id, "hello", {})
        self.assertTrue(first["ok"], first)
        self.assertTrue(second["ok"], second)
        self.assertEqual(first["payload"]["value"], "first")
        self.assertEqual(second["payload"]["value"], "second")
        self.assertFalse(first["payload"]["host_httpx_visible"])
        self.assertFalse(second["payload"]["host_httpx_visible"])
        first_environment = Path(first["payload"]["prefix"])
        second_environment = Path(second["payload"]["prefix"])
        self.assertNotEqual(first_environment, second_environment)
        self.assertEqual(first_environment.parent, Path(self.temp.name) / "plugin-environments" / first_id)
        self.assertEqual(second_environment.parent, Path(self.temp.name) / "plugin-environments" / second_id)
        self.assertEqual(Path(first["payload"]["environment_dir"]), first_environment)
        self.assertEqual(Path(first["payload"]["python_executable"]), Path(first["payload"]["executable"]))

        self.assertTrue(self.service.uninstall(first_id))
        self.assertFalse(first_environment.parent.exists())
        self.assertFalse((Path(self.temp.name) / "plugin-data" / first_id).exists())
        self.assertTrue(second_environment.is_dir())
        remaining = self.service.run_action(second_id, "hello", {})
        self.assertTrue(remaining["ok"], remaining)
        self.assertEqual(remaining["payload"]["value"], "second")

    def test_updating_python_plugin_to_frontend_removes_environment(self):
        plugin_id = HYBRID_MANIFEST["id"]
        python_bundle = Path(self.temp.name) / "python-before-frontend.xbplugin"
        with zipfile.ZipFile(python_bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(HYBRID_MANIFEST))
            archive.writestr(
                "plugin.py",
                "from xb_svcb_plugin import Plugin\nplugin = Plugin('example.hybrid-plugin')\n",
            )
        installed = self.service.install_bundle(str(python_bundle))
        self.assertTrue(installed["ok"], installed)
        environment = Path(installed["plugin"]["runtime_status"]["path"])
        self.assertTrue((environment / "venv").is_dir())

        frontend = {**FRONTEND_MANIFEST, "id": plugin_id}
        frontend_bundle = Path(self.temp.name) / "frontend-update.xbplugin"
        with zipfile.ZipFile(frontend_bundle, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(frontend))
            archive.writestr("frontend/index.html", "<h1>frontend only</h1>")
        updated = self.service.install_bundle(str(frontend_bundle))

        self.assertTrue(updated["ok"], updated)
        self.assertEqual(updated["plugin"]["runtime_status"]["mode"], "none")
        self.assertFalse(environment.exists())
        self.assertFalse((self.plugins / plugin_id / "plugin.py").exists())
        self.assertTrue((self.plugins / plugin_id / "frontend" / "index.html").is_file())

    def test_environment_prepare_failure_keeps_original_error(self):
        manager = PluginEnvironmentManager(
            root=Path(self.temp.name) / "prepare-environments",
            python=Path(sys.executable),
        )
        with (
            patch.object(manager, "_probe_bootstrap", return_value="3.12.9"),
            patch.object(manager, "_create_environment", side_effect=RuntimeError("依赖安装失败")),
            patch.object(manager, "_remove_path", side_effect=OSError("文件被占用")),
        ):
            result = manager.prepare("example.prepare-failure", self.plugins, HYBRID_MANIFEST)
        self.assertFalse(result["ok"])
        self.assertIn("依赖安装失败", result["error"])
        self.assertIn("文件被占用", result["error"])

    def test_failed_dependency_update_restores_previous_plugin_and_environment(self):
        plugin_id = "example.environment-rollback"
        self.install_dependency_plugin(plugin_id, "stable")
        self.service.configure({"enabled": True})
        self.assertTrue(self.service.set_enabled(plugin_id, True))
        environment = Path(self.temp.name) / "plugin-environments" / plugin_id
        metadata = (environment / "environment.json").read_bytes()

        broken = Path(self.temp.name) / "broken-environment.xbplugin"
        manifest = {
            **HYBRID_MANIFEST,
            "id": plugin_id,
            "python": {
                "entry": "plugin.py",
                "requirements": "requirements.txt",
                "environment": "isolated",
            },
        }
        with zipfile.ZipFile(broken, "w") as archive:
            archive.writestr("xb-svcb-plugin.json", json.dumps(manifest))
            archive.writestr("plugin.py", "raise RuntimeError('new code must not replace stable code')\n")
            archive.writestr("requirements.txt", "--no-index\nmissing-plugin-dependency==9.9.9\n")
        result = self.service.install_bundle(str(broken))

        self.assertFalse(result["ok"])
        self.assertIn("环境配置失败", result["error"])
        self.assertEqual((environment / "environment.json").read_bytes(), metadata)
        self.assertNotIn("new code must not replace", (self.plugins / plugin_id / "plugin.py").read_text(encoding="utf-8"))
        current = self.service.run_action(plugin_id, "hello", {})
        self.assertTrue(current["ok"], current)
        self.assertEqual(current["payload"]["value"], "stable")

    def test_uninstall_environment_failure_keeps_plugin_and_reports_error(self):
        self.install_manifest()
        plugin_id = MANIFEST["id"]
        with patch.object(
            self.service._environments,
            "remove",
            return_value={"ok": False, "error": "环境正被占用"},
        ):
            self.assertFalse(self.service.uninstall(plugin_id))
        self.assertTrue((self.plugins / plugin_id).is_dir())
        self.assertIn("环境正被占用", self.service.list()[0]["last_error"])


if __name__ == "__main__":
    unittest.main()
