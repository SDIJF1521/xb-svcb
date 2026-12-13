"""插件市场纯规则：下载白名单、镜像候选与镜像地址归一化。

这些函数不读文件、不发网络，因此可以完全离线断言；镜像顺序直接决定
「国内 GitHub 被污染时」的回退行为，属于容易被改坏的关键逻辑。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from application.plugin_market import (
    is_github_url,
    is_mirror_url,
    is_trusted_url,
    jsdelivr_url,
    mirror_candidates,
    normalise_market_item,
)

RAW_INDEX = "https://raw.githubusercontent.com/owner/repo/master/market.json"
RELEASE_ASSET = "https://github.com/owner/repo/releases/download/v1/demo.xbplugin"


def test_trusted_url_covers_github_and_known_mirrors() -> None:
    assert is_github_url(RAW_INDEX)
    assert is_github_url(RELEASE_ASSET)
    assert is_trusted_url(RAW_INDEX)
    assert is_trusted_url("https://ghproxy.net/" + RAW_INDEX)
    assert is_trusted_url("https://cdn.jsdelivr.net/gh/owner/repo@master/market.json")
    # 非 HTTPS / 未知站点 / 伪装域名都不在白名单里
    assert not is_trusted_url("http://raw.githubusercontent.com/owner/repo/master/market.json")
    assert not is_trusted_url("https://evil.example/market.json")
    assert not is_trusted_url("https://ghproxy.net.evil.example/" + RAW_INDEX)
    assert not is_mirror_url(RAW_INDEX)
    assert is_mirror_url("https://ghproxy.net/" + RAW_INDEX)


def test_jsdelivr_maps_only_raw_github_files() -> None:
    assert jsdelivr_url(RAW_INDEX) == (
        "https://cdn.jsdelivr.net/gh/owner/repo@master/market.json"
    )
    assert jsdelivr_url(RELEASE_ASSET) is None
    assert jsdelivr_url("") is None


def test_mirror_candidates_keep_direct_first_and_dedupe() -> None:
    prefixes = ("", "https://ghproxy.net/", "https://ghproxy.net/", "https://ghfast.top")
    candidates = mirror_candidates(RAW_INDEX, prefixes, include_jsdelivr=True)
    assert candidates[0] == RAW_INDEX
    assert candidates[1] == "https://ghproxy.net/" + RAW_INDEX
    assert candidates[2] == "https://ghfast.top/" + RAW_INDEX
    assert candidates[-1] == "https://cdn.jsdelivr.net/gh/owner/repo@master/market.json"
    assert len(candidates) == len(set(candidates))


def test_mirror_candidates_do_not_double_prefix_mirror_urls() -> None:
    mirrored = "https://ghproxy.net/" + RELEASE_ASSET
    assert mirror_candidates(mirrored, ("https://ghproxy.net/",)) == [mirrored]
    assert mirror_candidates("", ("https://ghproxy.net/",)) == []


def test_normalised_bundle_url_keeps_mirror_and_drops_unknown_hosts() -> None:
    mirrored = normalise_market_item(
        {"id": "example.mirror", "bundle_url": "https://ghproxy.net/" + RELEASE_ASSET}
    )
    assert mirrored is not None
    assert mirrored["bundle_url"] == "https://ghproxy.net/" + RELEASE_ASSET

    untrusted = normalise_market_item(
        {"id": "example.bad", "bundle_url": "https://evil.example/demo.xbplugin"}
    )
    assert untrusted is not None
    assert untrusted["bundle_url"] == ""
