"""Posts page (2026-12-25): auto-posting from Google Drive links (page_autopost.py) and Page chats that need a person
announced in a Zalo group (page_alerts.py).

    python tests/run.py page_autopost      (no network: Drive, Facebook and Zalo are stubbed)
"""
from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import sys
import tempfile
from datetime import timedelta

os.environ["JAVIS_STATE_DIR"] = tempfile.mkdtemp(prefix="javis-page-autopost-")
os.environ["JAVIS_REQUIRE_LOGIN"] = "1"
os.environ.pop("JAVIS_ADMIN_PASSWORD", None)

import httpx                                # noqa: E402
from fastapi.testclient import TestClient   # noqa: E402
import config as c          # noqa: E402
import main                 # noqa: E402
import channel_accounts     # noqa: E402
import chatbot_runtime      # noqa: E402
import localefmt            # noqa: E402
import page_alerts as pa    # noqa: E402
import page_autopost as pp  # noqa: E402

_fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        _fails.append(name)


PW = "matkhau123"
cfg = c.read_settings()
cfg["auth"] = {"username": "admin", **dict(zip(("password_hash", "salt"), c.hash_password(PW)))}
c.write_settings(cfg)
H = {"origin": "http://localhost:7777"}
cl = TestClient(main.app, base_url="http://localhost:7777")
cl.post("/auth/login", data={"username": "admin", "password": PW}, headers=H)
anon = TestClient(main.app, base_url="http://localhost:7777")
for path in ("/page-posts", "/page-posts/thumb/x", "/page-alerts", "/page-alerts/groups"):
    check(f"sign-in needed: {path}", anon.get(path).status_code == 401)

NOW = localefmt.now().replace(second=0, microsecond=0)
at = lambda dt: int(dt.timestamp())  # noqa: E731
name_of = lambda dt: dt.strftime("%d-%m %Hh%M")  # noqa: E731

# ---- the folder name is the time
base = NOW.replace(year=2026, month=12, day=16, hour=10, minute=0)
check("18-12 19h00", pp.when_of("18-12 19h00 uốn", base)[0] == at(base.replace(day=18, hour=19)))
check("19:30 too", pp.when_of("18-12 19:30", base)[0] == at(base.replace(day=18, hour=19, minute=30)))
check("January made in December = next year", pp.when_of("5-1 8h30", base)[0] == at(base.replace(year=2027, month=1, day=5, hour=8, minute=30)))
for bad in ("18-12", "uốn sóng", "31-02 10h00", "18-12 25h00", "18/12 7 giờ tối", "29-2 10h00"):
    ts, err = pp.when_of(bad, base)
    check(f"refused with a reason: {bad}", ts == 0 and err)
check("link -> id", pp.folder_id("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMn?usp=sharing") == "1AbCdEfGhIjKlMn")
check("not a link", pp.folder_id("xin chào") == "")

# ---- stubs
META, KIDS, DATA, PRIVATE = {}, {}, {}, set()


def mk(fid, name, mime, parent=None, data=b"", **extra):
    META[fid] = {"id": fid, "name": name, "mimeType": mime, "size": str(len(data)), "modifiedTime": "1",
                 "thumbnailLink": f"https://lh3.googleusercontent.com/{fid}=s220", **extra}
    DATA[fid] = data
    if parent:
        KIDS.setdefault(parent, []).append(fid)


async def drive_get(path, params):
    missing = (404, b'{"error":{"message":"File not found"}}', "application/json")
    if path == "files":
        parent = params["q"].split("'")[1]
        return missing if parent in PRIVATE else (200, json.dumps({"files": [META[x] for x in KIDS.get(parent, [])]}).encode(), "")
    parts = path.split("/")
    if parts[1] in PRIVATE or parts[1] not in META:
        return missing
    if len(parts) == 3 or params.get("alt") == "media":
        return 200, DATA[parts[1]], META[parts[1]]["mimeType"]
    return 200, json.dumps(META[parts[1]]).encode(), ""

calls, uploads, sent = [], [], []
trouble = {"fb": None}


async def graph_post(path, data, files=None):
    calls.append((path, dict(data), files))
    if trouble["fb"]:
        raise trouble["fb"]
    if path.endswith("/video_reels"):
        return {"video_id": "reel99", "upload_url": "https://rupload.facebook.com/x"}
    return {"id": path.split("/")[-1] + str(len(calls))}


async def rupload(url, token, data):
    uploads.append((token, len(data)))
    return {}


async def url_get(url):
    return 200, b"PNG", "image/png"

pp.drive_get, pp.graph_post, pp.rupload, pp.url_get = drive_get, graph_post, rupload, url_get
TOKEN = "EAA" + "x" * 60
aid, _ = channel_accounts.create_account({"channel": "messenger", "token": f"123456 {TOKEN} {'a' * 32}", "external_id": "123456",
                                          "label": "Shop A", "brain": "/b"})
aid2, _ = channel_accounts.create_account({"channel": "messenger", "token": f"777777 {TOKEN}B {'b' * 32}", "external_id": "777777",
                                           "label": "Shop B", "brain": "/b"})
post = lambda path, body: cl.post(path, json=body, headers=H)  # noqa: E731
view = lambda: {p["folder_id"]: p for p in cl.get("/page-posts").json()["posts"]}  # noqa: E731
FOLDER, GDOC = pp.FOLDER, pp.GDOC


def folder(fid, name, parent, photos=2, caption="Nội dung", video=None):
    mk(fid, name, FOLDER, parent)
    for i in range(photos):
        mk(f"{fid}p{i}", f"{i + 1}.jpg", "image/jpeg", fid, b"\xff\xd8\xff" + bytes([i]))
    if video:
        mk(f"{fid}v", "video.mp4", "video/mp4", fid, b"0" * 5000, videoMediaMetadata=video)
    if caption is not None:
        mk(f"{fid}c", "caption", GDOC, fid, caption.encode())


# ---- key and links
A, B = "ROOTshopA0000001", "ROOTshopB0000001"
mk(A, "ĐĂNG BÀI - A", FOLDER)
mk(B, "ĐĂNG BÀI - B", FOLDER)
mk("PRIVATE00000001", "riêng", FOLDER)
PRIVATE.add("PRIVATE00000001")
mk("JUSTAFILE000001", "a.jpg", "image/jpeg")
check("no key yet -> says so", post("/page-posts/folder", {"page": aid, "link": A}).status_code == 400)
check("bad key refused", post("/page-posts/key", {"api_key": "abc"}).status_code == 400)
check("key saved, never sent back", post("/page-posts/key", {"api_key": "AIza" + "k" * 35}).json()["has_key"]
      and "kkkkk" not in cl.get("/page-posts").text)
check("unknown Page refused", post("/page-posts/folder", {"page": "zzz", "link": A}).status_code == 400)
check("a file link refused", post("/page-posts/folder", {"page": aid, "link": "JUSTAFILE000001"}).status_code == 400)
check("a private folder -> how to share it", "Bất kỳ ai" in post("/page-posts/folder", {"page": aid, "link": "PRIVATE00000001"}).json()["error"])

soon = NOW + timedelta(days=1)
folder("OLD0000000000001", name_of(NOW - timedelta(hours=1)), A)
folder("NEXT000000000001", name_of(soon), A)
folder("NOCAP00000000001", name_of(soon), A, caption=None)
folder("MIX0000000000001", name_of(soon), A, video={"width": 1})
folder("NOTIME0000000001", soon.strftime("%d-%m"), A)
folder("LONG000000000001", name_of(soon), A, caption="x" * 5001)
folder("DONE000000000001", "ĐÃ ĐĂNG", A)
r = post("/page-posts/folder", {"page": aid, "link": f"https://drive.google.com/drive/folders/{A}?usp=sharing"})
v = view()
check("link pasted, folder read", r.status_code == 200 and r.json()["pages"][0]["folder_name"] == "ĐĂNG BÀI - A")
check("ĐÃ ĐĂNG skipped", "DONE000000000001" not in v)
check("past when the link was pasted (even 1 h) -> never auto-posted", v["OLD0000000000001"]["state"] == "missed")
check("tomorrow waits", v["NEXT000000000001"]["state"] == "waiting" and not v["NEXT000000000001"]["errors"])
check("problems are named", all(v[x]["errors"] for x in ("NOCAP00000000001", "MIX0000000000001", "NOTIME0000000001", "LONG000000000001")))
check("reading posts nothing", calls == [])

# ---- posting at the time
DATA["NEXT000000000001c"] = "Sửa phút chót".encode()
asyncio.run(pp.tick(soon - timedelta(minutes=2)))
check("nothing before its time", calls == [])
asyncio.run(pp.tick(soon + timedelta(minutes=1)))
feed = [x for x in calls if x[0] == "123456/feed"]
check("posted once with both photos and the caption on Drive now", len(feed) == 1 and feed[0][1]["message"] == "Sửa phút chót"
      and "attached_media[1]" in feed[0][1] and feed[0][1]["access_token"] == TOKEN)
check("marked posted", view()["NEXT000000000001"]["state"] == "posted")
n = len(calls)
pp._LAST_SCAN["at"] = 0
asyncio.run(pp.tick(soon + timedelta(minutes=2)))
check("never twice, even after a rescan", len(calls) == n)
r = post("/page-posts/act", {"key": f"{aid}:NEXT000000000001", "act": "post_now"})
check("post now on a posted one refused, nothing sent", r.status_code >= 400 and len(calls) == n)

# ---- folders added later: a little late is posted, very late is not
folder("LATE000000000001", name_of(NOW - timedelta(minutes=10)), A, caption="Sát giờ")
folder("VLATE00000000001", name_of(NOW - timedelta(hours=1, minutes=30)), A, caption="Quá muộn")
asyncio.run(pp.scan(NOW))
asyncio.run(pp.tick(NOW))
msgs = [x[1].get("message") for x in calls]
check("10 minutes late is posted, 90 minutes is not", "Sát giờ" in msgs and "Quá muộn" not in msgs)

# ---- videos, hold, failures
folder("REEL000000000001", name_of(soon), B, photos=0, caption="Reel", video={"width": "1080", "height": "1920", "durationMillis": "30000"})
folder("WIDE000000000001", name_of(soon), B, photos=0, caption="Ngang", video={"width": "1920", "height": "1080", "durationMillis": "30000"})
post("/page-posts/folder", {"page": aid2, "link": B})
reel, wide = f"{aid2}:REEL000000000001", f"{aid2}:WIDE000000000001"
check("post now: a Reel", post("/page-posts/act", {"key": reel, "act": "post_now"}).status_code == 200
      and uploads == [(TOKEN + "B", 5000)] and calls[-1][1]["description"] == "Reel" and calls[-1][1]["video_state"] == "PUBLISHED")
post("/page-posts/act", {"key": wide, "act": "hold"})
n = len(calls)
asyncio.run(pp.scan(NOW))
asyncio.run(pp.tick(soon + timedelta(minutes=1)))
check("a held post stays, also after a rescan", len(calls) == n and view()["WIDE000000000001"]["state"] == "held")
post("/page-posts/act", {"key": wide, "act": "unhold"})
trouble["fb"] = httpx.ReadTimeout("https://graph.facebook.com/?access_token=" + TOKEN)
r = post("/page-posts/act", {"key": wide, "act": "post_now"})
check("no answer from Facebook -> a person checks, no token shown", r.status_code == 502 and TOKEN not in r.text
      and view()["WIDE000000000001"]["state"] == "failed")
trouble["fb"] = None
n = len(calls)
asyncio.run(pp.tick(soon + timedelta(minutes=3)))
check("a failed post is not retried on its own", len(calls) == n)
META["WIDE000000000001v"]["modifiedTime"] = "2"
asyncio.run(pp.scan(NOW))
check("changed on Drive -> back in line", view()["WIDE000000000001"]["state"] == "waiting")
pp._set(wide, state="posting", started_at=at(NOW) - 4000)
asyncio.run(pp.tick(NOW))
check("cut off mid-post -> failed, not posted again", view()["WIDE000000000001"]["state"] == "failed" and len(calls) == n)

check("thumbnail of a known file only", cl.get("/page-posts/thumb/NEXT000000000001p0").content == b"PNG"
      and cl.get("/page-posts/thumb/JUSTAFILE000001").status_code == 404)
PRIVATE.add(A)
asyncio.run(pp.scan(NOW))
check("folder no longer shared: the card says so, posts kept", cl.get("/page-posts").json()["pages"][0]["error"] and "NOCAP00000000001" in view())
PRIVATE.discard(A)
post("/page-posts/folder", {"page": aid, "link": ""})
check("link removed: only posted history stays", {p["state"] for p in cl.get("/page-posts").json()["posts"] if p["page"] == aid} == {"posted"})
r = post("/page-posts/folder", {"page": aid, "link": A})
check("link pasted again: posted ones are not posted again", view()["NEXT000000000001"]["state"] == "posted")
pp._path().write_text("{broken", encoding="utf-8")
try:
    pp.load()
    check("a broken book is never treated as empty", False)
except RuntimeError:
    check("a broken book is never treated as empty", True)
pp._path().unlink()

# ---------------------------------------------------------------- page_alerts: a Zalo group is told
pa.nicks = lambda: [{"id": "z1", "name": "Nick shop"}]


async def zalo_send(conn, gid, text):
    sent.append((conn, gid, text))
    return True, ""


async def zalo_groups(conn):
    return [{"id": "555", "name": "Nhóm shop", "members": 4}], ""

pa.zalo_send, pa.zalo_groups = zalo_send, zalo_groups
bot, meta = {"id": "b1", "accounts": [aid]}, {"account_id": aid, "chat_id": "k1", "user_name": "Chị Lan", "chat_type": "private"}
check("no group yet: chatbots unchanged", not chatbot_runtime.escalation_scope(bot, meta))
check("groups listed", cl.get("/page-alerts/groups?conn_id=z1").json()["groups"][0]["id"] == "555")
check("an unknown nick refused", post("/page-alerts/settings", {"on": True, "conn_id": "hack", "group_id": "555"}).status_code == 400)
r = post("/page-alerts/settings", {"on": True, "conn_id": "z1", "group_id": "555", "group_name": "Nhóm shop"})
check("turned on with a test message", r.status_code == 200 and r.json()["on"] and len(sent) == 1)
check("private Page chat in scope", chatbot_runtime.escalation_scope(bot, meta))
check("a group chat or another channel is not", not pa.scope(bot, {**meta, "chat_type": "group"}) and not pa.scope(bot, {**meta, "account_id": "tele"}))
check("the assistant is taught the marker", "PHÀN NÀN:" in chatbot_runtime._COMPLAINT_PARAGRAPH)


async def turn(m, text, note):
    out = chatbot_runtime.run_escalation_hooks(bot, m, text, note, {"chat_id": m["chat_id"]})
    await asyncio.sleep(0.05)
    return out

out = asyncio.run(turn(meta, "giá sỉ bao nhiêu", "CẦN NGƯỜI: hỏi giá sỉ"))
check("question: holding line, handed to staff, group told", out["human"] and out["reply"] and len(sent) == 2 and "giá sỉ" in sent[-1][2])
out = asyncio.run(turn(meta, "hàng hỏng rồi", "PHÀN NÀN: hàng hỏng"))
check("a complaint right after still rings, with the Page name to the customer", len(sent) == 3 and "PHÀN NÀN" in sent[-1][2] and "Shop A" in out["reply"])
asyncio.run(turn(meta, "trả lời đi", "PHÀN NÀN: đang bực"))
check("five angry messages ring once", len(sent) == 3)
check("the holding line written by the assistant itself is caught", chatbot_runtime.escalation_holding(bot, meta, out["reply"])
      and not chatbot_runtime.escalation_holding(bot, meta, "Dạ áo còn size M ạ"))
check("alert kept as sent", cl.get("/page-alerts").json()["alerts"][0]["zalo"] == "sent")
post("/page-alerts/settings", {"on": False})
check("turned off: chatbots as before", not chatbot_runtime.escalation_scope(bot, meta))

print(f"\n{len(_fails)} lỗi" if _fails else "\nTẤT CẢ OK")
sys.exit(1 if _fails else 0)
