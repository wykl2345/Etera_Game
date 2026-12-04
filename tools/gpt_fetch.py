#!/usr/bin/env python3
"""从 ChatGPT 网页版会话里把生成好的图片 / 音频抓下来，再按项目规格归档。

用法（项目根执行）：
    # 1) 最近会话：id / 标题 / 资产数
    .venv/bin/python tools/gpt_fetch.py list [--limit 20] [--stats]

    # 2) 这个会话里有什么可取（图片 file_id + 尺寸 + 谁生成；音频 sandbox 路径）
    .venv/bin/python tools/gpt_fetch.py assets last [--json]

    # 3) 下载（默认落到 incoming/gpt-raw/<cid>/，incoming/ 已 gitignore）
    .venv/bin/python tools/gpt_fetch.py get last --images        # 全部图片
    .venv/bin/python tools/gpt_fetch.py get last --files         # 全部 sandbox 文件（wav 等）
    .venv/bin/python tools/gpt_fetch.py get <cid> --all          # 两者都要
    .venv/bin/python tools/gpt_fetch.py get last --image file_xxx
    .venv/bin/python tools/gpt_fetch.py get last --file /mnt/data/forest_shrine_fantasy_loop.wav

    # 4) 归档到 resources（内部调用 process_scene / process_sprite / bgm.py）
    .venv/bin/python tools/gpt_fetch.py place image --src incoming/gpt-raw/x/a.png \
        --kind background --name shrine
    .venv/bin/python tools/gpt_fetch.py place image --src .../a.png \
        --kind character --char reimu --expr normal
    .venv/bin/python tools/gpt_fetch.py place image --src .../a.png \
        --kind avatar --char marisa --expr normal
    .venv/bin/python tools/gpt_fetch.py place audio --src incoming/gpt-raw/x/a.wav --id shrine_day

    # 只打印要做什么，不真的落盘
    .venv/bin/python tools/gpt_fetch.py get last --images --dry-run

cookie 从浏览器配置目录读（默认 ~/.dsh/browser-profile），可覆盖：
    --profile <dir>    Chrome 用户目录（内含 Default/Cookies）
    --cookie-file <f>  直接用 Netscape 格式 cookie 文件（curl -b 那种）

⚠ 铁律：生成出来的资源属于「生成它的那个号」。站点「换号」或额度到期后，
`/backend-api/files/{id}/download` 回 403 user_mismatch，网页上显示
「This image was deleted」——到时候再回来捞是捞不到的。所以：
    **生成后当轮就筛选、下载、归档**，别攒着。
下载只是第一步，落位按 `docs/美术素材待办.md`（图）和 `docs/音频规范.md`（音频）走。

零第三方依赖：HTTP 用 urllib，cookie 解密用 openssl（系统自带）或 cryptography（有则优先）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HOST = "chatgpt.2233.ai"
DEFAULT_PROFILE = Path.home() / ".dsh" / "browser-profile"
DEFAULT_OUT = ROOT / "incoming" / "gpt-raw"

# Chrome/Linux 无 keyring 时用的固定口令（headless 下 Local State 里 os_crypt 为空）
_CHROME_PASSWORD = b"peanuts"
_CHROME_SALT = b"saltysalt"
_CHROME_IV = b" " * 16

_MAGIC = [
    (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"\xff\xd8\xff", ".jpg"),
    (b"GIF89a", ".gif"),
    (b"GIF87a", ".gif"),
    (b"ID3", ".mp3"),
    (b"OggS", ".ogg"),
    (b"fLaC", ".flac"),
    (b"\x1aE\xdf\xa3", ".webm"),
]

ASSET_KIND = {"image": "图片", "file": "文件"}


class FetchError(RuntimeError):
    """取不到东西（含 user_mismatch 这类需要人看懂的失败）。"""


# --------------------------------------------------------------------------- 输出


def _info(msg: str) -> None:
    print(msg, flush=True)


def _warn(msg: str) -> None:
    print(f"⚠ {msg}", file=sys.stderr, flush=True)


def _die(code: int, msg: str) -> None:
    print(f"[✗] {msg}", file=sys.stderr, flush=True)
    raise SystemExit(code)


def _human_size(n: int | None) -> str:
    if not n:
        return "?"
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f}{unit}" if unit == "B" else f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}GB"


def _fmt_ts(ts) -> str:
    """忍受三种时间格式：epoch 秒、毫秒、ISO 字符串。"""
    if ts in (None, "", 0):
        return "—"
    if isinstance(ts, str):
        cleaned = ts.replace("Z", "+00:00")
        try:
            from datetime import datetime

            return datetime.fromisoformat(cleaned).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            return ts[:16].replace("T", " ")
    value = float(ts)
    if value > 1e11:  # 毫秒
        value /= 1000.0
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(value))


# --------------------------------------------------------------------------- cookie


def _aes_cbc_decrypt(key: bytes, iv: bytes, payload: bytes) -> bytes:
    try:  # 有 cryptography 就别起子进程
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

        decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        return decryptor.update(payload) + decryptor.finalize()
    except ImportError:
        pass
    if not shutil.which("openssl"):
        raise FetchError("解密 cookie 需要 openssl 或 cryptography：sudo apt install openssl")
    proc = subprocess.run(
        [
            "openssl",
            "enc",
            "-d",
            "-aes-128-cbc",
            "-K",
            key.hex(),
            "-iv",
            iv.hex(),
        ],
        input=payload,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise FetchError(f"openssl 解密失败：{proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout


def _decode_cookie_value(host: str, blob: bytes, key: bytes) -> str:
    """Chrome v10/v11：AES-128-CBC(PBKDF2('peanuts'), IV=16 空格)，明文前 32 字节是 host 摘要。"""
    if not blob:
        return ""
    if blob[:3] not in (b"v10", b"v11"):
        return blob.decode("utf-8", "replace")  # 未加密（老版本 / 测试）
    plain = _aes_cbc_decrypt(key, _CHROME_IV, blob[3:])
    digest = hashlib.sha256(host.encode()).digest()
    if plain.startswith(digest):  # Chrome ≥ v130 加的绑定前缀
        plain = plain[len(digest):]
    return plain.decode("utf-8", "replace")


def load_cookies(profile: Path, host: str) -> dict[str, str]:
    """从 Chrome 配置目录解出 host 的 cookie。读不了就抛 FetchError。"""
    db = profile / "Default" / "Cookies"
    if not db.is_file():
        raise FetchError(
            f"找不到 cookie 库：{db}\n"
            "  先让 dsh 浏览器登录一次 ChatGPT，或用 --cookie-file 指定导出的 cookie 文件"
        )
    key = hashlib.pbkdf2_hmac("sha1", _CHROME_PASSWORD, _CHROME_SALT, 1, 16)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "Cookies"
        shutil.copyfile(db, copy)
        for suffix in ("-journal", "-wal"):
            side = db.with_name(db.name + suffix)
            if side.is_file():
                shutil.copyfile(side, copy.with_name(copy.name + suffix))
        con = sqlite3.connect(copy)
        try:
            rows = con.execute(
                "select host_key, name, value, encrypted_value from cookies "
                "where host_key = ? or host_key = ? or host_key like ?",
                (host, f".{host}", f"%.{host}"),
            ).fetchall()
        finally:
            con.close()
    cookies: dict[str, str] = {}
    for ck_host, name, value, enc in rows:
        try:
            cookies[name] = (value or "") if not enc else _decode_cookie_value(ck_host, enc, key)
        except Exception:  # 单条解不开不算致命
            continue
    if not cookies:
        raise FetchError(f"配置目录里没有 {host} 的 cookie（是不是没登录？）")
    return cookies


def load_cookie_file(path: Path) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 7:
            cookies[parts[5]] = parts[6]
    if not cookies:
        raise FetchError(f"{path} 里没解析出 cookie")
    return cookies


# --------------------------------------------------------------------------- HTTP


class Api:
    def __init__(self, host: str, cookies: dict[str, str], timeout: float = 90.0) -> None:
        self.host = host
        self.base = f"https://{host}"
        self.timeout = timeout
        self.cookie_header = "; ".join(f"{k}={v}" for k, v in cookies.items())

    def _open(self, url: str) -> urllib.response.addinfourl:  # type: ignore[name-defined]
        req = urllib.request.Request(
            url,
            headers={
                "cookie": self.cookie_header,
                "accept": "*/*",
                "user-agent": "Mozilla/5.0 (X11; Linux x86_64) gpt_fetch/1.0",
            },
        )
        try:
            return urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            body = exc.read()[:400].decode("utf-8", "replace")
            if "user_mismatch" in body:
                raise FetchError(
                    "403 user_mismatch：这个文件属于别的账号。\n"
                    "  站点「换号」或额度到期后，旧的生成物就取不回来了。\n"
                    "  正确做法：生成后当轮就下载归档；已归档的图在 git 里不受影响。"
                ) from None
            raise FetchError(f"HTTP {exc.code} {url}\n  {body}") from None
        except urllib.error.URLError as exc:
            raise FetchError(f"连不上 {url}：{exc.reason}") from None

    def json(self, path: str) -> dict:
        url = path if path.startswith("http") else self.base + path
        with self._open(url) as resp:
            raw = resp.read()
        text = raw.decode("utf-8", "replace")
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            raise FetchError(f"期望 JSON，拿到：{text[:200]}") from None
        if isinstance(data, str):  # 有的端点会把 JSON 再包一层字符串
            data = json.loads(data)
        return data

    def blob(self, url: str) -> tuple[bytes, str]:
        if not url.startswith("http"):
            url = self.base + url
        with self._open(url) as resp:
            return resp.read(), resp.headers.get("content-type", "")

    def download(self, cid: str, asset: dict) -> tuple[bytes, str, str]:
        """返回 (字节, 建议文件名, content-type)。"""
        if asset["kind"] == "image":
            fid = asset["id"]
            meta = self.json(f"/backend-api/files/{fid}/download")
            url = meta.get("download_url") or ""
            if not url:
                raise FetchError(f"{fid} 没有 download_url：{str(meta)[:200]}")
            name = meta.get("file_name") or asset.get("name") or f"{fid}.png"
        else:
            query = urllib.parse.urlencode(
                {
                    "download_intent": "true",
                    "message_id": asset["message_id"],
                    "sandbox_path": asset["id"],
                }
            )
            meta = self.json(f"/backend-api/conversation/{cid}/interpreter/download?{query}")
            url = meta.get("download_url") or ""
            if not url:
                raise FetchError(f"{asset['id']} 没有 download_url：{str(meta)[:200]}")
            name = Path(asset["id"]).name
        data, ctype = self.blob(url)
        if ctype.startswith("application/json") or data[:1] == b"{":
            raise FetchError(f"{name} 返回的不是文件：{data[:200]!r}")
        return data, name, ctype


# --------------------------------------------------------------------------- 会话解析


def guess_ext(data: bytes, fallback: str = "") -> str:
    for magic, ext in _MAGIC:
        if data.startswith(magic):
            return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return ".wav"
    if data[:4] == b"RIFF":
        return ".webm"
    return fallback


def safe_name(name: str, fallback: str) -> str:
    # 用跨平台路径切分，避免 Windows 把 "a:b.png" 里的 "a:" 当盘符截断
    base = re.split(r"[/\\]", name)[-1] if name else ""
    name = urllib.parse.unquote(base) or fallback
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .")
    return name or fallback


def list_conversations(api: Api, limit: int) -> list[dict]:
    data = api.json(f"/backend-api/conversations?offset=0&limit={limit}&order=updated")
    items = data.get("items") or data.get("conversations") or []
    return [
        {
            "id": it.get("id") or it.get("conversation_id"),
            "title": (it.get("title") or "").strip() or "(无标题)",
            "updated": it.get("update_time") or it.get("create_time"),
        }
        for it in items
    ]


def resolve_cid(api: Api, ref: str) -> str:
    if ref in ("last", "latest"):  # 最近更新的那个会话
        convos = list_conversations(api, 1)
        if not convos:
            raise FetchError("列表里没有会话")
        return convos[0]["id"]
    if ref in ("current", "now"):
        raise FetchError("--cid current 不支持，请用 list 里看到的 id 或 last")
    return ref


def collect_assets(conv: dict) -> list[dict]:
    """按时间顺序抽出会话里的图片与 sandbox 文件。"""
    nodes = []
    for node in (conv.get("mapping") or {}).values():
        msg = node.get("message") or {}
        if not msg:
            continue
        nodes.append((msg.get("create_time") or 0, msg))
    nodes.sort(key=lambda item: item[0])

    seen: set[str] = set()
    assets: list[dict] = []
    for _, msg in nodes:
        content = msg.get("content") or {}
        parts = content.get("parts") or []
        role = ((msg.get("author") or {}).get("role")) or ""
        meta = msg.get("metadata") or {}
        title = meta.get("image_gen_title") or ""
        for part in parts:
            if isinstance(part, dict) and part.get("asset_pointer"):
                ptr = str(part["asset_pointer"])
                fid = ptr.split("://", 1)[-1]
                if fid in seen:
                    continue
                seen.add(fid)
                kind = "generated" if ptr.startswith("sediment://") else "uploaded"
                assets.append(
                    {
                        "kind": "image",
                        "id": fid,
                        "source": kind,
                        "w": part.get("width"),
                        "h": part.get("height"),
                        "size": part.get("size_bytes"),
                        "mime": part.get("mime_type"),
                        "message_id": msg.get("id"),
                        "role": role,
                        "title": title,
                        "name": None,
                    }
                )
            elif isinstance(part, str):
                for hit in re.findall(r"sandbox:(/mnt/data/[^\s)\]]+)", part):
                    key = f"file:{hit}"
                    if key in seen:
                        continue
                    seen.add(key)
                    assets.append(
                        {
                            "kind": "file",
                            "id": hit,
                            "source": "sandbox",
                            "w": None,
                            "h": None,
                            "size": None,
                            "mime": None,
                            "message_id": msg.get("id"),
                            "role": role,
                            "title": "",
                            "name": Path(hit).name,
                        }
                    )
    return assets


def describe(asset: dict) -> str:
    if asset["kind"] == "image":
        dims = f"{asset['w']}×{asset['h']}" if asset.get("w") else "尺寸?"
        src = "生成" if asset["source"] == "generated" else "上传"
        title = f" · {asset['title']}" if asset.get("title") else ""
        return f"{asset['id']}  {dims}  {_human_size(asset.get('size'))}  [{src}]{title}"
    return f"{asset['id']}  (text/message {str(asset['message_id'])[:8]}…)"


# --------------------------------------------------------------------------- 子命令


def cmd_list(args: argparse.Namespace, api: Api) -> int:
    convos = list_conversations(api, args.limit)
    if not convos:
        _info("（没有会话）")
        return 0
    rows = []
    for convo in convos:
        images: int | None = None
        if args.stats:
            images = 0
            try:
                assets = collect_assets(api.json(f"/backend-api/conversation/{convo['id']}"))
                images = sum(1 for a in assets if a["kind"] == "image")
            except FetchError as exc:
                _warn(f"{convo['id']} 读不到：{exc}")
        rows.append(
            {
                "id": convo["id"],
                "title": convo["title"],
                "updated": convo["updated"],
                "images": images,
            }
        )
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    for row in rows:
        head = f"{row['id']}  {_fmt_ts(row['updated'])}  {row['title']}"
        if args.stats:
            head += f"  （图 {row['images']}）"
        _info(head)
    return 0


def cmd_assets(args: argparse.Namespace, api: Api) -> int:
    cid = resolve_cid(api, args.cid)
    conv = api.json(f"/backend-api/conversation/{cid}")
    assets = collect_assets(conv)
    if args.json:
        print(json.dumps({"cid": cid, "assets": assets}, ensure_ascii=False, indent=2))
        return 0
    _info(f"── {cid}  {conv.get('title') or ''}")
    if not assets:
        _info("   （没有可下载的图片或 sandbox 文件）")
        return 0
    for asset in assets:
        _info(f"  [{ASSET_KIND[asset['kind']]}] {describe(asset)}")
    images = sum(1 for a in assets if a["kind"] == "image")
    _info(f"   合计：图 {images} 张，文件 {len(assets) - images} 个")
    _info("   取全部：gpt_fetch.py get " + cid + " --all")
    return 0


def _pick_assets(assets: list[dict], args: argparse.Namespace) -> list[dict]:
    picked: list[dict] = []
    if args.all:
        picked = list(assets)
    if args.images:
        picked += [a for a in assets if a["kind"] == "image"]
    if args.files:
        picked += [a for a in assets if a["kind"] == "file"]
    for fid in args.image or []:
        match = [a for a in assets if a["kind"] == "image" and fid in a["id"]]
        if not match:
            raise FetchError(f"会话里没有这张图：{fid}")
        picked.append(match[0])
    for path in args.file or []:
        match = [a for a in assets if a["kind"] == "file" and (a["id"] == path or a["name"] == Path(path).name)]
        if not match:
            raise FetchError(f"会话里没有这个文件：{path}")
        picked.append(match[0])
    unique: list[dict] = []
    seen = set()
    for asset in picked:
        key = (asset["kind"], asset["id"])
        if key not in seen:
            seen.add(key)
            unique.append(asset)
    return unique


def cmd_get(args: argparse.Namespace, api: Api) -> int:
    cid = resolve_cid(api, args.cid)
    conv = api.json(f"/backend-api/conversation/{cid}")
    assets = collect_assets(conv)
    if args.kind:
        assets = [a for a in assets if a["kind"] == args.kind]
    picked = _pick_assets(assets, args)
    if not picked:
        _die(2, "没选要下什么：用 --all / --images / --files / --image <id> / --file <sandbox路径>")

    out_dir = Path(args.out) if args.out else DEFAULT_OUT / cid
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    _info(f"── {cid}  {conv.get('title') or ''}")
    _info(f"   输出目录：{out_dir.relative_to(ROOT) if out_dir.is_relative_to(ROOT) else out_dir}")

    results = []
    failed = 0
    for index, asset in enumerate(picked, 1):
        label = f"[{index}/{len(picked)}] {ASSET_KIND[asset['kind']]} {asset.get('name') or asset['id']}"
        try:
            if args.dry_run:
                _info(f"{label} → (dry-run 未下载)")
                continue
            data, name, ctype = api.download(cid, asset)
            ext = guess_ext(data, Path(name).suffix)
            stem = Path(name).stem if Path(name).suffix else name
            final = safe_name(stem + ext, f"{asset['id']}{ext}")
            target = out_dir / final
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and target.stat().st_size == len(data) and not args.force:
                _info(f"{label} → 已存在同一份：{target.name}（{_human_size(len(data))}）")
            else:
                target.write_bytes(data)
                _info(f"{label} → {target.name}（{_human_size(len(data))}，{ctype or ext}）")
            results.append({"asset": asset["id"], "kind": asset["kind"], "path": str(target), "bytes": len(data)})
        except FetchError as exc:
            failed += 1
            _warn(f"{label} 失败：{exc}")
    if args.json and results:
        print(json.dumps({"cid": cid, "files": results}, ensure_ascii=False, indent=2))
    if results:
        _info("")
        _info("下一步（别忘了：生成出来的东西当轮就要归档，换号后再也取不回）：")
        for item in results:
            rel = Path(item["path"]).relative_to(ROOT) if Path(item["path"]).is_relative_to(ROOT) else item["path"]
            if item["kind"] == "image":
                _info(f"  place image --src {rel} --kind background --name <名字>   # 或 --kind cg / character / avatar")
            else:
                _info(f"  place audio --src {rel} --id <曲名>")
    return 1 if failed else 0


def _run_place(argv: list[str], dry_run: bool) -> int:
    cmd = [sys.executable, *argv]
    printable = " ".join(str(x) for x in cmd[1:])
    if dry_run:
        _info(f"  (dry-run) {printable}")
        return 0
    _info(f"→ {printable}")
    return subprocess.run(cmd, cwd=ROOT).returncode


def cmd_place(args: argparse.Namespace) -> int:
    src = Path(args.src)
    if not src.is_absolute():
        src = ROOT / src
    if not src.is_file():
        _die(2, f"源文件不存在：{src}")

    if args.what == "image":
        if args.kind in ("background", "cg"):
            if not args.name:
                _die(2, "--kind background/cg 需要 --name <文件名>")
            argv = ["tools/process_scene.py", "--kind", args.kind, "--name", args.name, "--src", str(src)]
            if args.force:
                argv.append("--force")
            return _run_place(argv, args.dry_run)
        if args.kind in ("character", "avatar"):
            if not (args.char and args.expr):
                _die(2, "--kind character/avatar 需要 --char 与 --expr")
            argv = [
                "tools/process_sprite.py",
                "--char",
                args.char,
                "--expr",
                args.expr,
                "--src",
                str(src),
            ]
            if args.kind == "avatar":
                argv += [
                    "--out",
                    str(ROOT / "resources" / "images" / "avatars" / args.char),
                    "--size",
                    "512x512",
                    "--padding",
                    "8",
                ]
            if args.force:
                argv.append("--force")
            return _run_place(argv, args.dry_run)
        _die(2, f"未知 --kind：{args.kind}")

    if args.what == "audio":
        if not args.id:
            _die(2, "place audio 需要 --id <曲名/sfx 名>")
        subdir = "sfx" if args.sfx else "music"
        target = ROOT / "resources" / "audio" / subdir / f"{args.id}.wav"
        if target.exists() and not args.force:
            _die(1, f"{target.relative_to(ROOT)} 已存在，确认覆盖请加 --force")
        code = _run_place(["tools/bgm.py", "prepare", str(src), str(target)], args.dry_run)
        if code:
            return code
        # 处理完必须再体检一遍，全绿才算归档
        code = _run_place(["tools/bgm.py", "analyze", str(target)], args.dry_run)
        if code:
            return code
        if not args.dry_run and not args.sfx and shutil.which("ffmpeg"):
            mp3 = target.with_suffix(".mp3")
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(target), "-b:a", "192k", str(mp3)],
                cwd=ROOT,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if mp3.is_file():
                _info(f"  另存 mp3：{mp3.relative_to(ROOT)}（{_human_size(mp3.stat().st_size)}）")
        elif not args.dry_run and not args.sfx:
            _info("  （没装 ffmpeg，只留 wav；前端 audio.ts 会回退到 wav）")
        return 0

    _die(2, f"未知目标：{args.what}")


# --------------------------------------------------------------------------- 入口


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="从 ChatGPT 网页版会话抓取生成好的图片/音频，并按项目规格归档",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help=f"站点（默认 {DEFAULT_HOST}）")
    parser.add_argument("--profile", default=str(DEFAULT_PROFILE), help="Chrome 用户目录（读 Default/Cookies）")
    parser.add_argument("--cookie-file", default="", help="Netscape 格式 cookie 文件（给了就不用 --profile）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def global_opts(target: argparse.ArgumentParser) -> None:
        """让 --host/--profile/--cookie-file/--json 也能写在子命令后面。

        SUPPRESS 保证「子命令没给」时不会把上面已解析的值盖成默认值。
        """
        target.add_argument("--host", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
        target.add_argument("--profile", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
        target.add_argument("--cookie-file", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
        target.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="输出 JSON")

    p_list = sub.add_parser("list", help="列出最近会话")
    p_list.add_argument("--limit", type=int, default=20)
    p_list.add_argument("--stats", action="store_true", help="顺带统计每个会话的图片数（慢）")
    global_opts(p_list)

    p_assets = sub.add_parser("assets", help="列出会话里可下载的资产")
    p_assets.add_argument("cid", help="会话 id，或 last")
    global_opts(p_assets)

    p_get = sub.add_parser("get", help="下载资产")
    p_get.add_argument("cid", help="会话 id，或 last")
    p_get.add_argument("--all", action="store_true", help="图片 + sandbox 文件全要")
    p_get.add_argument("--images", action="store_true", help="全部图片")
    p_get.add_argument("--files", action="store_true", help="全部 sandbox 文件（wav 等）")
    p_get.add_argument("--image", action="append", help="只要这张图（file_id，可重复）")
    p_get.add_argument("--file", action="append", help="只要这个 sandbox 文件（/mnt/data/x.wav，可重复）")
    p_get.add_argument("--kind", choices=["image", "file"], help="先按类型过滤")
    p_get.add_argument("--out", default="", help="输出目录（默认 incoming/gpt-raw/<cid>）")
    p_get.add_argument("--force", action="store_true", help="同名也重下")
    p_get.add_argument("--dry-run", action="store_true", help="只列出要下什么")
    global_opts(p_get)

    p_place = sub.add_parser("place", help="按项目规格归档（调用现有后处理工具）")
    p_place.add_argument("what", choices=["image", "audio"])
    p_place.add_argument("--src", required=True)
    p_place.add_argument("--kind", choices=["background", "cg", "character", "avatar"])
    p_place.add_argument("--name", help="背景/CG 文件名（不含扩展名）")
    p_place.add_argument("--char")
    p_place.add_argument("--expr")
    p_place.add_argument("--id", help="音频 id（文件名，不含扩展名）")
    p_place.add_argument("--sfx", action="store_true", help="音频放到 resources/audio/sfx/")
    p_place.add_argument("--force", action="store_true")
    p_place.add_argument("--dry-run", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.cmd == "place":
        return cmd_place(args)

    if args.cookie_file:
        cookies = load_cookie_file(Path(args.cookie_file))
    else:
        cookies = load_cookies(Path(args.profile).expanduser(), args.host)
    api = Api(args.host, cookies)

    try:
        if args.cmd == "list":
            return cmd_list(args, api)
        if args.cmd == "assets":
            return cmd_assets(args, api)
        if args.cmd == "get":
            return cmd_get(args, api)
    except FetchError as exc:
        _die(1, str(exc))
    _die(2, f"未知命令：{args.cmd}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
