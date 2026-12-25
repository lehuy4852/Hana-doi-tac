"""Auto-posting to Facebook Pages from Google Drive links (owner 2026-12-25): one Drive folder per Page, one sub-folder
per post. Paste the link once; Hana reads the folder on its own and posts each sub-folder at the time in its name.

    📁 Posts of <Page>               <- its link is pasted once on the Posts page
       📁 18-12 19h00 <any words>    <- one post; the NAME is when it goes out (day-month, 24-hour time)
           🖼 1.jpg 2.jpg …  or  🎬 1 video.mp4
           📄 caption                <- Google Docs or .txt: the exact text of the post
       📁 ĐÃ ĐĂNG                    <- optional, skipped

The folder is shared as "anyone with the link can view" (its photos are going on a public Page anyway) and Hana reads it
with one Google API key the owner makes once. The Pages are those connected on the Facebook Messenger card: the same
sign-in answers messages and posts.

Safety rules, each pinned by tests/python/test_page_autopost.py:
- A post whose time had already passed when Hana first saw it is NEVER posted on its own: pasting the link of a folder
  full of last month's posts must not flood the Page. The owner can still press "Post now".
- A post with any problem (no time, no caption, no media, photos and video mixed, too many photos) is not posted; the
  page says why and the fix is made on Drive.
- Once posted, a post is never posted again, whatever happens on Drive.
- Hana stopped in the middle of a post: never guess, a person checks the Page first.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse, Response

import config as cfgmod
import localefmt
from localefmt import chu as say

API = "https://www.googleapis.com/drive/v3"
FOLDER = "application/vnd.google-apps.folder"
GDOC = "application/vnd.google-apps.document"
PHOTO_TYPES = ("image/jpeg", "image/png", "image/gif")
MAX_PHOTOS = 10
MAX_PHOTO = 15 << 20
MAX_VIDEO = 300 << 20
MAX_CAPTION = 5000
SCAN_EVERY_S = 900
MANUAL_GAP_S = 15             # "Scan now" pressed twice
LATE_OK_S = 2 * 3600          # Hana was off at the post's time: still post it within 2 hours, never later
OLD_DAYS = 14                 # folders older than this are not even opened
KEEP_DONE_DAYS = 60
MAX_POST_FOLDERS = 300
REEL_MIN_MS, REEL_MAX_MS = 3000, 90000
FIELDS = ("files(id,name,mimeType,size,modifiedTime,thumbnailLink,videoMediaMetadata(width,height,durationMillis)),"
          "nextPageToken")
STUCK_S = 1800
STATES = ("waiting", "posting", "posted", "failed", "missed", "held")

_FILE_LOCK = threading.RLock()
_SCAN_LOCK: Dict[int, asyncio.Lock] = {}
_LAST_SCAN = {"at": 0.0}
_THUMBS: Dict[str, Tuple[float, bytes, str]] = {}


# ---------------------------------------------------------------- the book: STATE_DIR/page_autopost.json
def _path() -> Path:
    return Path(cfgmod.STATE_DIR) / "page_autopost.json"


def load() -> dict:
    with _FILE_LOCK:
        p = _path()
        d: Any = {}
        if p.is_file():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                # Never start over on an unreadable file: that would forget which posts already went out.
                raise RuntimeError(f"page_autopost.json unreadable: {e}") from e
        d = d if isinstance(d, dict) else {}
        d.setdefault("folders", {})
        d.setdefault("posts", {})
        return d


def save(d: dict) -> None:
    with _FILE_LOCK:
        p = _path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)     # it holds the Google key
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(d, ensure_ascii=False, indent=1))
        os.replace(tmp, p)


def _lock() -> asyncio.Lock:
    """One scan/post decision at a time, per event loop (tests run several loops)."""
    return _SCAN_LOCK.setdefault(id(asyncio.get_running_loop()), asyncio.Lock())


def api_key() -> str:
    return str(load().get("api_key") or "")


def save_api_key(key: Any) -> str:
    key = str(key or "").strip()
    if not re.fullmatch(r"[\w-]{20,80}", key):
        return say("Khoá API Google không đúng dạng (thường bắt đầu bằng AIza…).",
                   "This does not look like a Google API key (it usually starts with AIza…).")
    with _FILE_LOCK:
        d = load()
        d["api_key"] = key
        save(d)
    return ""


# ---------------------------------------------------------------- the Pages connected on the Messenger card
def pages() -> List[dict]:
    import channel_accounts
    return [{"id": a["id"], "name": (a.get("meta") or {}).get("bot_name") or a.get("label") or a.get("external_id"),
             "page_id": a.get("external_id") or ""}
            for a in channel_accounts.list_accounts("messenger")]


def _page_token(account_id: str) -> str:
    import channel_accounts
    import messenger_bot
    return messenger_bot.split_credentials(channel_accounts.get_token(account_id) or "").get("access_token") or ""


def _facebook_error(err: dict, status: int) -> str:
    msg = str(err.get("message") or "")
    if err.get("code") in (3, 10, 190, 200) or "permission" in msg.lower():
        return say("Page chưa cho Hana đăng bài. Vào Kết nối → Facebook Messenger, đăng nhập lại và tích quyền quản lý "
                   "bài viết.", "This Page does not let Hana post. Open Connections → Facebook Messenger, sign in again "
                                "and allow managing posts.")
    return say("Facebook từ chối: ", "Facebook refused: ") + (msg or f"HTTP {status}")[:200]


async def graph_post(path: str, data: dict, files: Optional[dict] = None) -> dict:
    """One Graph API POST. Replaced in tests (no network)."""
    import messenger_bot
    async with httpx.AsyncClient(timeout=600 if files else 60) as client:
        r = await client.post(f"{messenger_bot.GRAPH}/{path}", data=data, files=files)
    try:
        j = r.json()
    except ValueError:
        j = {}
    if not isinstance(j, dict):
        j = {}
    if r.status_code >= 400 or "error" in j:
        raise RuntimeError(_facebook_error(j.get("error") or {}, r.status_code))
    return j


async def rupload(url: str, token: str, data: bytes) -> dict:
    """Send a Reel's bytes to Facebook's upload host. Replaced in tests."""
    async with httpx.AsyncClient(timeout=600) as client:
        r = await client.post(url, content=data, headers={"Authorization": f"OAuth {token}", "offset": "0",
                                                          "file_size": str(len(data))})
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code >= 400 or (isinstance(j, dict) and j.get("error")):
        raise RuntimeError(_facebook_error((j.get("error") if isinstance(j, dict) else None) or {}, r.status_code))
    return j


# ---------------------------------------------------------------- reading Drive
def folder_id(link: Any) -> str:
    """The folder id in a Drive link (…/folders/<id>, ?id=<id>) or a bare id. "" when it is not one."""
    s = str(link or "").strip()
    m = re.search(r"/folders/([\w-]{10,100})", s) or re.search(r"[?&]id=([\w-]{10,100})", s)
    if m:
        return m.group(1)
    return s if re.fullmatch(r"[\w-]{10,100}", s) else ""


async def drive_get(path: str, params: dict) -> Tuple[int, bytes, str]:
    """GET from the Drive API with the API key: (status, body, content type). Replaced in tests (no network)."""
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        r = await client.get(f"{API}/{path}", params=params, headers={"X-Goog-Api-Key": api_key()})
    return r.status_code, r.content, r.headers.get("content-type", "")


async def url_get(url: str) -> Tuple[int, bytes, str]:
    """GET a Google thumbnail URL. Replaced in tests."""
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        r = await client.get(url)
    return r.status_code, r.content, r.headers.get("content-type", "")


def _no_key() -> str:
    return say("Chưa nhập khoá API Google để đọc thư mục Drive.", "The Google API key for reading Drive is not set yet.")


def _drive_error(st: int, body: bytes) -> str:
    try:
        err = (json.loads(body or b"{}").get("error") or {})
    except (ValueError, AttributeError):
        err = {}
    reasons = " ".join(str(x.get("reason") or "") for x in err.get("errors") or []) + " " + str(err.get("message") or "")
    if "accessNotConfigured" in reasons or "has not been used" in reasons or "disabled" in reasons:
        return say("Dự án Google của khoá này chưa bật Google Drive API.",
                   "The Google project of this key has not enabled the Google Drive API.")
    if (st == 400 and "key" in reasons.lower()) or "keyInvalid" in reasons:
        return say("Khoá API Google không đúng. Kiểm tra lại khoá.", "The Google API key is wrong. Check it again.")
    if st in (403, 404):
        return say("Hana chưa mở được thư mục này. Trên Drive: chuột phải thư mục → Chia sẻ → Quyền truy cập chung: "
                   "Bất kỳ ai có đường liên kết → Người xem.",
                   "Hana cannot open this folder. On Drive: right-click the folder → Share → General access: Anyone with "
                   "the link → Viewer.")
    if st == 429:
        return say("Google đang giới hạn lượt đọc, Hana sẽ thử lại sau.", "Google is limiting reads, Hana will try later.")
    return say(f"Google Drive trả lỗi {st}.", f"Google Drive answered error {st}.")


async def children(fid: str) -> Tuple[List[dict], str]:
    """Everything directly inside one folder (not in the bin)."""
    if not api_key():
        return [], _no_key()
    out: List[dict] = []
    token = ""
    for _page in range(5):
        params = {"q": f"'{fid}' in parents and trashed=false", "fields": FIELDS, "pageSize": "200",
                  "supportsAllDrives": "true", "includeItemsFromAllDrives": "true", "orderBy": "name"}
        if token:
            params["pageToken"] = token
        st, body, _ct = await drive_get("files", params)
        if st != 200:
            return [], _drive_error(st, body)
        j = json.loads(body or b"{}")
        out += [x for x in j.get("files") or [] if isinstance(x, dict)]
        token = j.get("nextPageToken") or ""
        if not token:
            break
    return out, ""


async def folder_name(fid: str) -> Tuple[str, str]:
    """(folder name, error): the link must open and be a folder."""
    if not api_key():
        return "", _no_key()
    st, body, _ct = await drive_get(f"files/{fid}", {"fields": "id,name,mimeType", "supportsAllDrives": "true"})
    if st != 200:
        return "", _drive_error(st, body)
    meta = json.loads(body or b"{}")
    if meta.get("mimeType") != FOLDER:
        return "", say("Link này là một file, không phải thư mục. Dán link của THƯ MỤC lớn của Page.",
                       "This link is a file, not a folder. Paste the link of the Page's main FOLDER.")
    return str(meta.get("name") or "")[:120], ""


async def read_caption(f: dict) -> Tuple[str, str]:
    if f.get("mimeType") == GDOC:
        st, body, _ct = await drive_get(f"files/{f['id']}/export", {"mimeType": "text/plain"})
    else:
        if int(f.get("size") or 0) > 200_000:
            return "", say("File caption quá dài.", "The caption file is too long.")
        st, body, _ct = await drive_get(f"files/{f['id']}", {"alt": "media", "supportsAllDrives": "true"})
    if st != 200:
        return "", say("Không đọc được file caption.", "The caption file cannot be read.")
    text = body.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x09\x0b-\x1f]", " ", text).strip()
    if len(text) > MAX_CAPTION:           # never post half a caption
        return "", say(f"Caption dài quá {MAX_CAPTION} ký tự.", f"The caption is over {MAX_CAPTION} characters.")
    return text, ""


async def download(f: dict) -> Tuple[bytes, str]:
    st, body, _ct = await drive_get(f"files/{f['id']}", {"alt": "media", "supportsAllDrives": "true"})
    if st != 200 or not body:
        return b"", say(f"Không tải được \"{f.get('name')}\" từ Drive.", f"\"{f.get('name')}\" cannot be downloaded from Drive.")
    return body, ""


# ---------------------------------------------------------------- the folder name -> the time
def _plain(s: Any) -> str:
    s = unicodedata.normalize("NFD", str(s or "")).replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower().strip()


_NAME = re.compile(r"^\s*(\d{1,2})\s*-\s*(\d{1,2})(?:\s*-\s*(\d{4}))?(?:\s+(\d{1,2})\s*[hH:]\s*(\d{0,2}))?(?=\s|$)")


def when_of(name: str, now: datetime) -> Tuple[int, str]:
    """"18-12 19h00 words" -> (unix time, ""), in the timezone set in Hana. The year is this year, or next year when that
    date is long gone (a "05-01" folder made in December means January). "18-12-2027 19h00" is taken as written."""
    m = _NAME.match(str(name or ""))
    if not m:
        return 0, say("Tên thư mục chưa có ngày giờ. Đặt tên kiểu 18-12 19h00.",
                      "The folder name has no date and time. Name it like 18-12 19h00 (day-month time).")
    day, month, year, hour, minute = m.groups()
    if hour is None:
        want = f"{int(day):02d}-{int(month):02d} 19h00"
        return 0, say(f"Tên thư mục thiếu giờ. Đổi thành {want} (giờ muốn đăng).",
                      f"The folder name has no time. Rename it to {want} (the time to post).")
    h, mi = int(hour), int(minute or 0)
    if h > 23 or mi > 59:
        return 0, say("Giờ trong tên thư mục không có thật (giờ từ 0h00 đến 23h59).",
                      "The time in the folder name does not exist (0h00 to 23h59).")
    y = int(year) if year else now.year
    try:
        at = datetime(y, int(month), int(day), h, mi, tzinfo=now.tzinfo)
        if not year and at < now - timedelta(days=60):
            at = at.replace(year=y + 1)
    except ValueError:
        return 0, say("Ngày trong tên thư mục không có thật.", "The date in the folder name does not exist.")
    return int(at.timestamp()), ""


def _skip_folder(name: str) -> bool:
    return _plain(name).startswith(("da dang", "luu tru", "nhap", "posted", "archive", "draft"))


def _natural(name: str):
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", _plain(name)) if x]


def classify(items: List[dict]) -> dict:
    """What one post folder holds and what is wrong with it."""
    photos, videos, caption, bad_type, errs = [], [], None, [], []
    for f in sorted(items, key=lambda x: _natural(x.get("name") or "")):
        mime = str(f.get("mimeType") or "")
        stem = _plain(re.sub(r"\.[a-z0-9]{1,5}$", "", str(f.get("name") or ""), flags=re.I))
        if stem in ("caption", "noi dung", "content") and (mime == GDOC or mime.startswith("text/")):
            caption = caption or f
        elif mime in PHOTO_TYPES:
            photos.append(f)
        elif mime.startswith("video/"):
            videos.append(f)
        elif mime.startswith("image/"):
            bad_type.append(say(f"Ảnh \"{f.get('name')}\" ({mime.split('/')[-1]}) Facebook không nhận, lưu lại dạng JPG.",
                                f"Facebook does not take \"{f.get('name')}\" ({mime.split('/')[-1]}), save it as JPG."))
        # anything else (notes, .DS_Store) is ignored
    if not caption:
        errs.append(say("Chưa có file caption (Google Docs hoặc .txt tên là caption).",
                        "No caption file (a Google Doc or .txt named caption)."))
    if not photos and not videos:
        errs.append(say("Chưa có ảnh hoặc video.", "No photo or video."))
    if photos and videos:
        errs.append(say("Vừa có ảnh vừa có video. Một bài chỉ để ảnh, hoặc chỉ 1 video.",
                        "Photos and video together. A post holds photos only, or 1 video only."))
    if len(videos) > 1:
        errs.append(say("Có nhiều hơn 1 video. Một bài chỉ để 1 video.", "More than 1 video. A post holds 1 video only."))
    if len(photos) > MAX_PHOTOS:
        errs.append(say(f"Quá {MAX_PHOTOS} ảnh ({len(photos)} ảnh).", f"Over {MAX_PHOTOS} photos ({len(photos)})."))
    for group, cap in ((photos, MAX_PHOTO), (videos, MAX_VIDEO)):
        for f in group:
            if int(f.get("size") or 0) > cap:
                errs.append(say(f"\"{f.get('name')}\" nặng quá {cap >> 20} MB.", f"\"{f.get('name')}\" is over {cap >> 20} MB."))
    return {"photos": photos, "videos": videos, "caption": caption, "errors": errs + bad_type}


def is_reel(v: dict) -> bool:
    m = v.get("videoMediaMetadata") or {}
    w, h, ms = int(m.get("width") or 0), int(m.get("height") or 0), int(m.get("durationMillis") or 0)
    return h > w > 0 and REEL_MIN_MS <= ms <= REEL_MAX_MS


async def read_post(sub: dict, now: datetime) -> dict:
    """One post folder -> its fields (time, media, caption, problems)."""
    when, err = when_of(sub.get("name") or "", now)
    out: Dict[str, Any] = {"folder_id": sub["id"], "folder_name": str(sub.get("name") or "")[:120], "at": when,
                           "photos": [], "video": None, "caption": "", "errors": [err] if err else [],
                           "name_error": err, "sig": ""}
    items, drive_err = await children(sub["id"])
    if drive_err:
        out["errors"].append(drive_err)
        return out
    c = classify(items)
    out["errors"] += c["errors"]
    if c["caption"]:
        text, text_err = await read_caption(c["caption"])
        out["caption"] = text
        if text_err or not text:
            out["errors"].append(text_err or say("File caption đang trống.", "The caption file is empty."))
    out["photos"] = [{"id": f["id"], "name": str(f.get("name") or "")[:120], "mime": f.get("mimeType"),
                      "thumb": f.get("thumbnailLink") or ""} for f in c["photos"][:MAX_PHOTOS]]
    if c["videos"]:
        v = c["videos"][0]
        out["video"] = {"id": v["id"], "name": str(v.get("name") or "")[:120], "mime": v.get("mimeType"),
                        "thumb": v.get("thumbnailLink") or "", "reel": is_reel(v)}
    parts = [f"{f['id']}:{f.get('modifiedTime')}" for f in c["photos"] + c["videos"]] + [out["caption"]]
    out["sig"] = hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]
    return out


# ---------------------------------------------------------------- scan
def _merge(old: Optional[dict], new: dict, page: dict, now_ts: int, first_scan: bool) -> dict:
    """The stored post after a scan. Posted (or being posted) posts are frozen."""
    if old and old.get("state") in ("posted", "posting"):
        return old
    p = {**(old or {}), **new, "page": page["id"], "page_name": page["name"]}
    st = (old or {}).get("state")
    if st in ("held", "missed", "failed") and (old or {}).get("at") == new["at"]:
        if st == "failed" and (old or {}).get("sig") != new["sig"]:
            st = "waiting"                              # fixed on Drive after a failed post: try again
        p["state"] = st
    elif new["at"] and new["at"] <= now_ts and (first_scan or old is None and new["at"] < now_ts - SCAN_EVERY_S * 2):
        p["state"] = "missed"                           # already past when Hana first saw it: never auto-post
    elif new["at"] and new["at"] < now_ts - LATE_OK_S:
        p["state"] = "missed"
    else:
        p["state"] = "waiting"
    if p["state"] != "failed":
        p.pop("post_error", None)
    return p


async def scan(now: Optional[datetime] = None) -> dict:
    """Read every linked folder and refresh the post list. Returns {seen, error}."""
    now = now or localefmt.now()
    now_ts = int(now.timestamp())
    _LAST_SCAN["at"] = time.time()
    by_id = {p["id"]: p for p in pages()}
    results: Dict[str, Tuple[dict, List[dict], str]] = {}
    async with _lock():
        book = load()
        for pid, conf in list(book["folders"].items()):
            if pid not in by_id or not conf.get("id"):
                continue
            subs, err = await children(conf["id"])
            posts = []
            if not err:
                subs = [s for s in subs if s.get("mimeType") == FOLDER and not _skip_folder(s.get("name") or "")]
                for s in subs[:MAX_POST_FOLDERS]:
                    when, _e = when_of(s.get("name") or "", now)
                    old = book["posts"].get(f"{pid}:{s['id']}")
                    if when and when < now_ts - OLD_DAYS * 86400 and not old:
                        continue                        # old folder never seen: do not even open it
                    if old and old.get("state") in ("posted", "posting"):
                        posts.append(old)
                    else:
                        posts.append(await read_post(s, now))
            results[pid] = (conf, posts, err)
        seen = 0
        with _FILE_LOCK:
            book = load()
            for pid, (conf, posts, err) in results.items():
                c = book["folders"].get(pid)
                if not c or c.get("id") != conf.get("id"):
                    continue                            # link changed while reading
                c.update({"scanned_at": now_ts, "error": err})
                if err:
                    continue
                first = bool(c.get("first", True))
                c["first"] = False
                keep = set()
                for p in posts:
                    key = f"{pid}:{p['folder_id']}"
                    keep.add(key)
                    book["posts"][key] = _merge(book["posts"].get(key), p, by_id[pid], now_ts, first)
                    seen += 1
                for key in [k for k in book["posts"] if k.startswith(pid + ":") and k not in keep]:
                    if book["posts"][key].get("state") not in ("posted", "posting"):
                        book["posts"].pop(key)          # folder deleted or moved away before posting
            cut = now_ts - KEEP_DONE_DAYS * 86400
            book["posts"] = {k: v for k, v in book["posts"].items()
                             if not (v.get("state") == "posted" and (v.get("posted_at") or 0) < cut)}
            book["scanned_at"] = now_ts
            save(book)
    return {"seen": seen, "error": next((e for _c, _p, e in results.values() if e), "")}


# ---------------------------------------------------------------- posting
async def send(page: dict, post: dict) -> Tuple[str, str]:
    """Put one post on its Page now. (Facebook id, error)."""
    token = _page_token(page["id"])
    if not token or not page.get("page_id"):
        return "", say("Page chưa có mã kết nối. Vào Kết nối → Facebook Messenger và đăng nhập lại.",
                       "This Page has no access token. Open Connections → Facebook Messenger and sign in again.")
    text, pid = post.get("caption") or "", page["page_id"]
    try:
        if post.get("video"):
            v = post["video"]
            data, err = await download(v)
            if err:
                return "", err
            if v.get("reel"):
                start = await graph_post(f"{pid}/video_reels", {"upload_phase": "start", "access_token": token})
                vid = start.get("video_id")
                await rupload(start.get("upload_url") or f"https://rupload.facebook.com/video-upload/v23.0/{vid}", token, data)
                await graph_post(f"{pid}/video_reels", {"upload_phase": "finish", "video_id": vid, "description": text,
                                                        "video_state": "PUBLISHED", "access_token": token})
                return str(vid or ""), ""
            res = await graph_post(f"{pid}/videos", {"description": text, "access_token": token},
                                   {"source": (v.get("name") or "video.mp4", data, v.get("mime") or "video/mp4")})
            return str(res.get("id") or ""), ""
        body: Dict[str, Any] = {"message": text, "access_token": token}
        for i, f in enumerate(post.get("photos") or []):
            data, err = await download(f)
            if err:
                return "", err
            res = await graph_post(f"{pid}/photos", {"published": "false", "access_token": token},
                                   {"source": (f.get("name") or "photo.jpg", data, f.get("mime") or "image/jpeg")})
            body[f"attached_media[{i}]"] = json.dumps({"media_fbid": str(res["id"])})
        res = await graph_post(f"{pid}/feed", body)
        return str(res.get("id") or ""), ""
    except httpx.TimeoutException:
        # The answer was lost, not the post: Facebook may have taken it. A person looks before trying again.
        return "", say("Facebook không trả lời kịp. Xem Page đã có bài chưa rồi mới bấm Đăng ngay.",
                       "Facebook did not answer in time. Check the Page for the post before pressing Post now.")
    except Exception as e:  # noqa: BLE001
        # Never the raw text of a network error: it can carry the request URL.
        return "", str(e)[:300] if isinstance(e, RuntimeError) else f"{say('Lỗi mạng', 'Network error')}: {type(e).__name__}"


def _set(key: str, **fields) -> Optional[dict]:
    with _FILE_LOCK:
        book = load()
        p = book["posts"].get(key)
        if not p:
            return None
        p.update(fields)
        save(book)
        return dict(p)


async def post_one(key: str, now: Optional[datetime] = None, manual: bool = False) -> Tuple[dict, str]:
    """Read the post folder once more, then post it. Used by the loop and by "Post now"."""
    now = now or localefmt.now()
    async with _lock():
        p = load()["posts"].get(key)
        if not p:
            return {}, say("Không tìm thấy bài.", "Post not found.")
        if p.get("state") == "posted":
            return p, say("Bài này đã đăng rồi.", "This post is already on the Page.")
        if p.get("state") == "posting":
            return p, say("Bài đang được đăng.", "This post is being sent.")
        page = {x["id"]: x for x in pages()}.get(p.get("page"))
        if not page:
            return p, say("Page này không còn nối với Hana.", "This Page is no longer connected to Hana.")
        fresh = await read_post({"id": p["folder_id"], "name": p.get("folder_name")}, now)
        media = {k: fresh[k] for k in ("photos", "video", "caption", "sig")}
        # "Post now" may send a folder whose NAME has no time: the time only matters for posting on its own.
        real = [e for e in fresh["errors"] if not (manual and e == fresh["name_error"])]
        if real:
            return _set(key, errors=fresh["errors"], name_error=fresh["name_error"], **media) or p, real[0]
        _set(key, state="posting", started_at=int(time.time()), errors=[], name_error="", **media)
        p = {**p, **media}
    fb_id, err = await send(page, p)
    if err:
        return _set(key, state="failed", post_error=err) or p, err
    return _set(key, state="posted", fb_id=fb_id, posted_at=int(time.time()), manual=manual, post_error="") or p, ""


def due(book: dict, now_ts: int) -> List[str]:
    return [k for k, p in sorted(book["posts"].items(), key=lambda kv: kv[1].get("at") or 0)
            if p.get("state") == "waiting" and not p.get("errors") and p.get("at")
            and p["at"] <= now_ts <= p["at"] + LATE_OK_S]


async def tick(now: Optional[datetime] = None) -> None:
    """One pass: scan when a scan is due, post what is due, mark what was missed or cut off."""
    now = now or localefmt.now()
    now_ts = int(now.timestamp())
    if not load()["folders"]:
        return
    if time.time() - _LAST_SCAN["at"] >= SCAN_EVERY_S:
        try:
            await scan(now)
        except Exception as e:  # noqa: BLE001
            print(f"[page autopost] scan: {type(e).__name__}: {e}")
    linked = load()["folders"]
    for key in due(load(), now_ts):
        if key.split(":", 1)[0] in linked:
            await post_one(key, now=now)
    for key, p in load()["posts"].items():
        if p.get("state") == "waiting" and p.get("at") and p["at"] + LATE_OK_S < now_ts:
            _set(key, state="missed")
        elif p.get("state") == "posting" and (p.get("started_at") or 0) < now_ts - STUCK_S:
            _set(key, state="failed", post_error=say(
                "Hana bị ngắt giữa lúc đăng. Xem Page đã có bài chưa rồi mới bấm Đăng ngay.",
                "Hana stopped while posting. Check the Page for the post before pressing Post now."))


async def _loop() -> None:
    await asyncio.sleep(40)
    while True:
        try:
            await tick()
        except Exception as e:  # noqa: BLE001 - the loop must outlive one bad pass
            print(f"[page autopost] loop: {type(e).__name__}: {e}")
        await asyncio.sleep(60)


# ---------------------------------------------------------------- view
def view() -> dict:
    book = load()
    posts = sorted(book["posts"].items(), key=lambda kv: kv[1].get("at") or 9e12)
    cards = []
    for p in pages():
        c = book["folders"].get(p["id"]) or {}
        mine = [x for _k, x in posts if x.get("page") == p["id"]]
        cards.append({"id": p["id"], "name": p["name"], "link": c.get("link") or "", "folder_name": c.get("name") or "",
                      "error": c.get("error") or "",
                      "waiting": sum(1 for x in mine if x.get("state") == "waiting" and not x.get("errors")),
                      "to_fix": sum(1 for x in mine if x.get("state") == "waiting" and x.get("errors")),
                      "posted": sum(1 for x in mine if x.get("state") == "posted")})

    def small(f: Optional[dict]) -> Optional[dict]:
        return {k: f.get(k) for k in ("id", "name", "reel") if k in f} if f else None
    return {"ok": True, "has_key": bool(book.get("api_key")), "pages": cards, "scanned_at": book.get("scanned_at") or 0,
            "scan_minutes": SCAN_EVERY_S // 60, "tz": localefmt.ten_tz(),
            "posts": [{**{k: p.get(k) for k in ("page", "page_name", "folder_id", "folder_name", "at", "caption", "errors",
                                                "state", "post_error", "fb_id", "posted_at", "manual")},
                       "key": key, "photos": [small(a) for a in p.get("photos") or []], "video": small(p.get("video"))}
                      for key, p in posts]}


def _thumb_of(fid: str) -> str:
    for p in load()["posts"].values():
        for f in (p.get("photos") or []) + ([p["video"]] if p.get("video") else []):
            if f.get("id") == fid:
                return f.get("thumb") or ""
    return ""


# ---------------------------------------------------------------- routes (behind the dashboard sign-in, _auth_guard)
def _bad(msg: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=code)


async def _body(request: Request) -> dict:
    try:
        raw = await request.body()
        j = json.loads(raw.decode("utf-8") or "{}") if len(raw) <= 64 * 1024 else {}
    except (ValueError, UnicodeDecodeError):
        j = {}
    return j if isinstance(j, dict) else {}


def _forget_unposted(book: dict, pid: str) -> None:
    book["posts"] = {k: v for k, v in book["posts"].items()
                     if not k.startswith(pid + ":") or v.get("state") in ("posted", "posting")}


def register(app) -> None:
    @app.get("/page-posts")
    def page_posts_view():
        return view()

    @app.post("/page-posts/key")
    async def page_posts_key(request: Request):
        err = save_api_key((await _body(request)).get("api_key"))
        return _bad(err) if err else view()

    @app.post("/page-posts/folder")
    async def page_posts_folder(request: Request):
        """Paste (or clear) the Drive folder of one Page. The folder must open right away."""
        body = await _body(request)
        pid, link = str(body.get("page") or ""), str(body.get("link") or "").strip()[:500]
        if pid not in {p["id"] for p in pages()}:
            return _bad(say("Page này chưa nối với Hana.", "This Page is not connected to Hana."))
        if not link:
            async with _lock():
                with _FILE_LOCK:
                    book = load()
                    book["folders"].pop(pid, None)
                    _forget_unposted(book, pid)
                    save(book)
            return view()
        fid = folder_id(link)
        if not fid:
            return _bad(say("Link chưa đúng. Trên Drive bấm chuột phải thư mục → Chia sẻ → Sao chép đường liên kết.",
                            "This link is not right. On Drive right-click the folder → Share → Copy link."))
        name, err = await folder_name(fid)
        if err:
            return _bad(err)
        async with _lock():
            with _FILE_LOCK:
                book = load()
                old = book["folders"].get(pid) or {}
                same = old.get("id") == fid
                if not same:
                    _forget_unposted(book, pid)
                book["folders"][pid] = {"id": fid, "link": link, "name": name, "error": "",
                                        "first": old.get("first", True) if same else True}
                save(book)
        await scan()
        return view()

    @app.post("/page-posts/scan")
    async def page_posts_scan():
        if time.time() - _LAST_SCAN["at"] >= MANUAL_GAP_S:
            await scan()
        return view()

    @app.post("/page-posts/act")
    async def page_posts_act(request: Request):
        """On one post: post_now, hold (Hana will not post it), unhold (back to waiting)."""
        body = await _body(request)
        key, act = str(body.get("key") or ""), str(body.get("act") or "")
        if act == "post_now":
            p, err = await post_one(key, manual=True)
            return _bad(err, 400 if not p or p.get("errors") else 502) if err else view()
        if act not in ("hold", "unhold"):
            return _bad(say("Việc không hợp lệ.", "Unknown action."))
        async with _lock():
            p = load()["posts"].get(key)
            if not p:
                return _bad(say("Không tìm thấy bài (bấm Quét lại).", "Post not found (press Scan now)."), 404)
            if p.get("state") in ("posted", "posting"):
                return _bad(say("Bài này đã đăng rồi.", "This post is already on the Page."))
            late = (p.get("at") or 0) < time.time() if p.get("at") else False
            _set(key, state="held" if act == "hold" else ("missed" if late else "waiting"))
        return view()

    @app.get("/page-posts/thumb/{fid}")
    async def page_posts_thumb(fid: str):
        """A small picture of one photo/video of a scanned post. Only ids in the book: not an open proxy."""
        url = _thumb_of(fid)
        host = urlparse(url).hostname or ""
        if not url or not (host.endswith(".googleusercontent.com") or host.endswith(".google.com")):
            return Response(status_code=404)
        hit = _THUMBS.get(url)
        if not hit or time.time() - hit[0] > 1800:
            st, data, ct = await url_get(re.sub(r"=s\d+$", "=s400", url))
            if st != 200 or not ct.startswith("image/"):
                return Response(status_code=404)
            if len(_THUMBS) > 400:
                _THUMBS.clear()
            hit = _THUMBS[url] = (time.time(), data, ct)
        return Response(hit[1], media_type=hit[2], headers={"Cache-Control": "private, max-age=1800"})

    @app.on_event("startup")
    async def _page_autopost_start():
        asyncio.get_running_loop().create_task(_loop())
