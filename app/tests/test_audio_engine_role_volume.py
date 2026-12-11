"""角色音量在渲染层的取值规则。"""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from infrastructure.audio_engine import FFmpegEngine  # noqa: E402


def test_role_volume_defaults_and_clamps() -> None:
    assert FFmpegEngine._role_volume(None) == 1.0
    assert FFmpegEngine._role_volume({}) == 1.0
    assert FFmpegEngine._role_volume({"volume": 0.25}) == 0.25
    assert FFmpegEngine._role_volume({"volume": 9}) == 2.0
    assert FFmpegEngine._role_volume({"volume": -3}) == 0.0
    assert FFmpegEngine._role_volume({"volume": "bad"}) == 1.0
