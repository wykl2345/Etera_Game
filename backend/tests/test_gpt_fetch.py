"""`tools/gpt_fetch.py` 的离线单测：会话资产解析 / 文件名清洗 / cookie 解密 / 挑选逻辑。

不联网、不碰浏览器配置：只测纯函数，取文件那一段靠人工回归（见 tools/README.md）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("gpt_fetch", REPO_ROOT / "tools" / "gpt_fetch.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


gpt_fetch = _load()


# --------------------------------------------------------------------------- 夹具


def _msg(mid: str, role: str, parts, ts: float, metadata=None, ctype="text"):
    return {
        "message": {
            "id": mid,
            "author": {"role": role},
            "create_time": ts,
            "content": {"content_type": ctype, "parts": parts},
            "metadata": metadata or {},
        }
    }


def _image_part(fid: str, w=1536, h=1024, size=1234):
    return {
        "content_type": "image_asset_pointer",
        "asset_pointer": f"sediment://{fid}",
        "width": w,
        "height": h,
        "size_bytes": size,
        "mime_type": "image/png",
    }


@pytest.fixture
def conversation():
    """模拟真实会话：生成图 → assistant 正文引用 sandbox wav → 用户消息回显同一张图。"""
    return {
        "mapping": {
            "n3": _msg(
                "m3",
                "user",
                ["用这张继续"],
                300.0,
                {"dalle": {}},
                "multimodal_text",
            ),
            "n1": _msg(
                "m1",
                "tool",
                [_image_part("file_aaa")],
                100.0,
                {"image_gen_title": "神社晴日"},
                "multimodal_text",
            ),
            "n2": _msg(
                "m2",
                "assistant",
                [
                    "做好了。\n\n[下载 WAV](sandbox:/mnt/data/shrine.wav)\n\n"
                    "代码里的路径 `/mnt/data/other.wav` 只是注释里的，不算下载链接。"
                ],
                200.0,
            ),
            "n4": _msg(
                "m4",
                "assistant",
                ["这张图也可以再取一次：" + "![img](sediment://file_bbb)"],
                400.0,
            ),
        }
    }


# --------------------------------------------------------------------------- 资产解析


def test_collect_assets_orders_and_dedupes(conversation):
    assets = gpt_fetch.collect_assets(conversation)
    ids = [a["id"] for a in assets]
    # 只认 sandbox 链接（注释里的 /mnt/data 不算）；图片按时间顺序、不重复
    assert ids == ["file_aaa", "/mnt/data/shrine.wav"]
    image, wav = assets
    assert image["kind"] == "image"
    assert image["source"] == "generated"
    assert (image["w"], image["h"]) == (1536, 1024)
    assert image["title"] == "神社晴日"
    assert wav["kind"] == "file"
    assert wav["message_id"] == "m2"
    assert wav["name"] == "shrine.wav"


def test_collect_assets_marks_uploaded_images(conversation):
    conversation["mapping"]["n5"] = _msg(
        "m5",
        "user",
        [{"asset_pointer": "file-service://file_ccc", "width": 512, "height": 512}],
        500.0,
        ctype="multimodal_text",
    )
    assets = gpt_fetch.collect_assets(conversation)
    uploaded = [a for a in assets if a["id"] == "file_ccc"]
    assert uploaded and uploaded[0]["source"] == "uploaded"


def test_collect_assets_empty_mapping():
    assert gpt_fetch.collect_assets({"mapping": {}}) == []
    assert gpt_fetch.collect_assets({}) == []


# --------------------------------------------------------------------------- 文件名 / 后缀


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("../../etc/passwd", "passwd"),
        ("Vermilion Torii Above Quiet Autumn Hills.png", "Vermilion Torii Above Quiet Autumn Hills.png"),
        ("神社 晴日.png", "神社 晴日.png"),
        ("a:b*c?.png", "a_b_c_.png"),
        ("  .hidden  ", "hidden"),  # 不留隐藏文件
        ("", "fallback.png"),
    ],
)
def test_safe_name(raw, expected):
    assert gpt_fetch.safe_name(raw, "fallback.png") == expected


def test_safe_name_unquotes_percent_encoding():
    assert gpt_fetch.safe_name("Vermilion%20Torii.png", "x.png") == "Vermilion Torii.png"


@pytest.mark.parametrize(
    "head,expected",
    [
        (b"\x89PNG\r\n\x1a\n" + b"0" * 8, ".png"),
        (b"\xff\xd8\xff\xe0" + b"0" * 8, ".jpg"),
        (b"RIFF\x00\x00\x00\x00WAVEfmt ", ".wav"),
        (b"ID3\x03\x00", ".mp3"),
        (b"unknown", ""),
    ],
)
def test_guess_ext(head, expected):
    assert gpt_fetch.guess_ext(head, "") == expected


def test_guess_ext_falls_back():
    assert gpt_fetch.guess_ext(b"unknown", ".bin") == ".bin"


def test_human_size():
    assert gpt_fetch._human_size(0) == "?"
    assert gpt_fetch._human_size(900) == "900B"
    assert gpt_fetch._human_size(1536) == "1.5KB"


# --------------------------------------------------------------------------- cookie


def test_decode_cookie_strips_host_digest(monkeypatch):
    host = "chatgpt.example"
    digest = hashlib.sha256(host.encode()).digest()
    monkeypatch.setattr(gpt_fetch, "_aes_cbc_decrypt", lambda key, iv, payload: digest + b"token123")
    assert gpt_fetch._decode_cookie_value(host, b"v10" + b"cipher", b"k" * 16) == "token123"


def test_decode_cookie_keeps_plain_when_no_digest(monkeypatch):
    monkeypatch.setattr(gpt_fetch, "_aes_cbc_decrypt", lambda key, iv, payload: b"plain-value")
    assert gpt_fetch._decode_cookie_value("h", b"v11zz", b"k" * 16) == "plain-value"


def test_decode_cookie_unencrypted_passthrough():
    assert gpt_fetch._decode_cookie_value("h", b"raw-value", b"k" * 16) == "raw-value"


# --------------------------------------------------------------------------- 挑选


def _args(**kwargs):
    base = {"all": False, "images": False, "files": False, "image": None, "file": None}
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_pick_assets_all_dedupes(conversation):
    assets = gpt_fetch.collect_assets(conversation)
    picked = gpt_fetch._pick_assets(assets, _args(all=True, images=True, files=True))
    assert [a["id"] for a in picked] == ["file_aaa", "/mnt/data/shrine.wav"]


def test_pick_assets_by_short_id(conversation):
    assets = gpt_fetch.collect_assets(conversation)
    picked = gpt_fetch._pick_assets(assets, _args(image=["aaa"]))
    assert [a["id"] for a in picked] == ["file_aaa"]


def test_pick_assets_by_sandbox_basename(conversation):
    assets = gpt_fetch.collect_assets(conversation)
    picked = gpt_fetch._pick_assets(assets, _args(file=["shrine.wav"]))
    assert [a["id"] for a in picked] == ["/mnt/data/shrine.wav"]


def test_pick_assets_unknown_id_raises(conversation):
    assets = gpt_fetch.collect_assets(conversation)
    with pytest.raises(gpt_fetch.FetchError):
        gpt_fetch._pick_assets(assets, _args(image=["nope"]))


# --------------------------------------------------------------------------- 会话列表


def test_list_conversations_accepts_both_shapes():
    class FakeApi:
        def json(self, path):
            assert "order=updated" in path
            return {"items": [{"id": "c1", "title": "  ", "update_time": "2026-11-14T03:07:00Z"}]}

    rows = gpt_fetch.list_conversations(FakeApi(), 5)
    assert rows == [{"id": "c1", "title": "(无标题)", "updated": "2026-11-14T03:07:00Z"}]


def test_fmt_ts_handles_three_formats():
    assert gpt_fetch._fmt_ts(None) == "—"
    assert gpt_fetch._fmt_ts("2026-11-14T03:07:00Z").startswith("2026-11-14 03:07")
    assert gpt_fetch._fmt_ts(1_800_000_000).startswith("20")
    assert gpt_fetch._fmt_ts(1_800_000_000_000).startswith("20")
