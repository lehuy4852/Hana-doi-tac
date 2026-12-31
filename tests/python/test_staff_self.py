"""Self-run staff: one person's own area (2026-12-27). HANA_STAFF_SELF_BRAINS narrows it to one brain here.

    python tests/run.py staff_self      (no network, no Zalo CLI)

Pins staff_self.py: the brain rule at creation and at every use, areas closed to each other, the two reading levels,
staff Zalo accounts kept out of the owner's tools, and bots stopped when the account is locked or deleted.
"""
from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import shutil
import tempfile
from pathlib import Path

os.environ["JAVIS_STATE_DIR"] = tempfile.mkdtemp(prefix="javis-self-test-")
os.environ["JAVIS_REQUIRE_LOGIN"] = "1"
os.environ.pop("JAVIS_ADMIN_PASSWORD", None)
os.environ.pop("HANA_STAFF_SELF_BRAINS", None)

from fastapi.testclient import TestClient   # noqa: E402
import config as c   # noqa: E402
import main          # noqa: E402
import channel_accounts  # noqa: E402
import chatbot_runtime  # noqa: E402
import chatbot_store  # noqa: E402
import mcp_store     # noqa: E402
import staff_accounts  # noqa: E402
import zalo_cli      # noqa: E402
import zalo_login    # noqa: E402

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


def client():
    return TestClient(main.app, base_url="http://localhost:7777")


started, stopped = [], []
chatbot_runtime.start_bot = lambda bid: (started.append(bid) or True, "")
chatbot_runtime.stop_bot = lambda bid, *a, **k: stopped.append(bid)

chatbot_runtime._deps.update(brain_root=main._brain_root,
                             read_agent=lambda b, slug: main._read_md(main._agents_dir(b) / f"{slug}.md"))
base = Path(tempfile.mkdtemp(prefix="javis-self-brains-"))
TCT, OTHER = str(base / "TCT"), str(base / "Salon")
for b in (TCT, OTHER):
    (Path(b) / "agents").mkdir(parents=True)

owner = client()
owner.post("/auth/login", data={"username": "admin", "password": PW}, headers=H)

# 1. which brain
os.environ.pop("HANA_STAFF_SELF_BRAINS", None)
check("open to every brain by default, never to an empty one", staff_accounts.self_brain(OTHER) and not staff_accounts.self_brain(""))
os.environ["HANA_STAFF_SELF_BRAINS"] = "tct"
check("TCT folder counts", staff_accounts.self_brain(TCT))
check("another brain does not", not staff_accounts.self_brain(OTHER))
check("a name that only contains the letters does not", not staff_accounts.self_brain(str(base / "TCTX")))
check("no brain does not", not staff_accounts.self_brain(""))
new = lambda u, b: owner.post("/auth/staff/self", data={"username": u, "password": "nhansu123", "brain": b, "name": u.title()}, headers=H)
check("owner page offers it for TCT only", owner.get("/auth/staff", params={"brain": TCT}).json()["self_ok"] is True
      and owner.get("/auth/staff", params={"brain": OTHER}).json()["self_ok"] is False)
check("refused in another brain", new("lan", OTHER).status_code == 400 and not staff_accounts.list_teams())
r = new("lan", TCT)
check("created in TCT", r.status_code == 200)
lan_acc = r.json()["account"]
check("second person created", new("minh", TCT).status_code == 200)
check("a taken name leaves no empty area", new("lan", TCT).status_code == 400 and len(staff_accounts.list_teams()) == 2)


def sign_in(u):
    s = client()
    assert s.post("/staff/login", data={"username": u, "password": "nhansu123"}, headers=H).status_code == 200
    return s


lan, minh = sign_in("lan"), sign_in("minh")
check("me says self", lan.get("/staff/me").json()["self"] is True)
check("staff cannot create staff", lan.post("/auth/staff/self", data={"username": "x1", "password": "nhansu123", "brain": TCT}, headers=H).status_code == 403)
check("staff cannot open the owner's view", lan.get("/auth/staff/self/view?team=x").status_code == 403)

# an ordinary team member never gets the new permissions, even when they are written on the account
t, _ = staff_accounts.create_team("Team thường", TCT)
a, _ = staff_accounts.create_account("thuong", "nhansu123", team=t["id"], role="lead", perms=list(staff_accounts.PERMS))
th = sign_in("thuong")
check("ordinary team: no self area", th.get("/staff/self").status_code == 403
      and not set(staff_accounts.SELF_PERMS) & set(th.get("/staff/me").json()["perms"]))

# 2. Zalo

def fake_done(team, replace=""):
    sid = f"s{len(zalo_login._sessions)}"
    zalo_login._sessions[sid] = {"state": "starting", "qr": "", "label": "t", "conn_id": "", "error": "", "proc": None,
                                 "home": tempfile.mkdtemp(), "ts": 0, "staff_team": team, "replace": replace}
    return sid


calls = []
zalo_login.start = lambda label=None, staff_team="", replace="": (calls.append((staff_team, replace)) or {"ok": True, "sid": fake_done(staff_team, replace)})
sid = lan.post("/staff/self/zalo/start", data={}, headers=H).json()["sid"]
check("sign-in is tied to the area", calls[-1] == (lan_acc["team"], ""))
check("the owner of the QR sees it", lan.get("/staff/self/zalo/status?sid=" + sid).status_code == 200)
check("another person does not", minh.get("/staff/self/zalo/status?sid=" + sid).status_code == 404)

own_id, _ = mcp_store.add_connection("zalo", {"label": "Nick chủ", "config": {"home_dir": tempfile.mkdtemp()}})
ns_before = [x["namespace"] for x in mcp_store.resolved() if x["id"] == own_id]
lan_z, _ = mcp_store.add_connection("zalo", {"label": "Nick Lan", "config": {"home_dir": tempfile.mkdtemp(), "staff_team": lan_acc["team"]}})
check("owner's Zalo tools keep their name", [x["namespace"] for x in mcp_store.resolved() if x["id"] == own_id] == ns_before)
check("staff Zalo is not the default", not next(x for x in mcp_store.resolved() if x["id"] == lan_z).get("is_default"))
check("staff Zalo is hidden from the owner's Zalo tools", [x["id"] for x in zalo_cli.connections()] == [own_id])
in_tct = [x["id"] for x in channel_accounts.virtual_accounts_for(TCT)]
in_other = [x["id"] for x in channel_accounts.virtual_accounts_for(OTHER)]
check("bot form: staff Zalo in TCT only", lan_z in in_tct and lan_z not in in_other and own_id in in_tct and own_id in in_other)
check("conversations: staff Zalo hidden in another brain", any(k.endswith(":" + lan_z) for k in channel_accounts.keys_of_other_brains(OTHER))
      and not any(k.endswith(":" + lan_z) for k in channel_accounts.keys_of_other_brains(TCT)))
check("each person lists their own nicks", [z["id"] for z in lan.get("/staff/self").json()["zalo"]] == [lan_z]
      and minh.get("/staff/self").json()["zalo"] == [])
check("cannot re-scan someone else's", minh.post("/staff/self/zalo/start", data={"replace": lan_z}, headers=H).status_code == 404)
check("cannot re-scan the owner's", lan.post("/staff/self/zalo/start", data={"replace": own_id}, headers=H).status_code == 404)
check("cannot remove someone else's", minh.post("/staff/self/zalo/delete", data={"id": lan_z}, headers=H).status_code == 404
      and lan.post("/staff/self/zalo/delete", data={"id": own_id}, headers=H).status_code == 404)

# 3. assistants
r = lan.post("/staff/self/agent/create", data={"name": "Tuyển sinh", "prompt": "Xưng em."}, headers=H)
check("assistant created", r.status_code == 200)
bid = r.json()["id"]
bot = chatbot_store.get_bot(bid)
slug = (bot.get("agent") or {}).get("slug")
check("its bot is off, reads documents, sits in TCT", not bot["enabled"] and bot["muc_quyen"] == "read_docs" and bot["brain"] == TCT)
check("agent file in TCT", (Path(TCT) / "agents" / f"{slug}.md").is_file())
r2 = lan.post("/staff/self/agent/create", data={"name": "Tuyển sinh", "prompt": "Khác."}, headers=H)
check("same name again gets its own file", r2.status_code == 200 and "Xưng em." in (Path(TCT) / "agents" / f"{slug}.md").read_text(encoding="utf-8"))
mb = minh.post("/staff/self/agent/create", data={"name": "Hana Core", "prompt": "x"}, headers=H).json()["id"]
check("people see only their own", {b["id"] for b in lan.get("/staff/bots").json()["bots"]} == {bid, r2.json()["id"]}
      and minh.get("/staff/agent?bot_id=" + bid).status_code == 404)
check("cannot delete someone else's", minh.post("/staff/self/agent/delete", data={"bot_id": bid}, headers=H).status_code == 404)

# taught answers and documents stay with the assistant
for s, b, n in ((lan, bid, "Học phí Lan"), (minh, mb, "Học phí Minh")):
    s.post("/staff/doc", data={"bot_id": b, "title": n, "content": "nội dung " + n}, headers=H)
fl = chatbot_runtime.bot_doc_files_by_id(bid)
check("a bot reads only its own assistant's documents", any("lan" in x for x in fl) and not any("minh" in x for x in fl))
r = lan.post("/staff/self/doc-file", data={"bot_id": bid}, files={"file": ("lich-hoc.txt", "Lớp 5A: thứ 2".encode())}, headers=H)
check("file becomes a document", r.status_code == 200 and "Lớp 5A" in lan.get(f"/staff/doc?bot_id={bid}&slug={r.json()['slug']}").json()["content"])
check("odd file refused", lan.post("/staff/self/doc-file", data={"bot_id": bid}, files={"file": ("a.exe", b"x")}, headers=H).status_code == 400)
check("file into someone else's bot refused", minh.post("/staff/self/doc-file", data={"bot_id": bid}, files={"file": ("a.txt", b"x")}, headers=H).status_code == 404)

# 4. the bot
setb = lambda s, **k: s.post("/staff/self/bot", data=k, headers=H)
check("no nick, no switch-on", setb(lan, bot_id=bid, on="1").status_code == 400)
for lv in ("auto", "full", "x"):
    check(f"level {lv} refused", setb(lan, bot_id=bid, level=lv).status_code == 403 and chatbot_store.get_bot(bid)["muc_quyen"] == "read_docs")
check("owner's nick refused", setb(lan, bot_id=bid, account=own_id).status_code == 404)
check("someone else's nick refused", setb(minh, bot_id=mb, account=lan_z).status_code == 404)
check("own nick accepted", setb(lan, bot_id=bid, account=lan_z).status_code == 200 and chatbot_store.account_ids_of(chatbot_store.get_bot(bid)) == [lan_z])
r = setb(lan, bot_id=bid, on="1")
check("switched on", r.status_code == 200 and chatbot_store.get_bot(bid)["enabled"] and bid in started)
check("someone else's bot refused", setb(minh, bot_id=bid, on="0").status_code == 404 and chatbot_store.get_bot(bid)["enabled"])

import conversations  # noqa: E402
conversations.ghi_su_kien({"channel": "zalo_personal", "account_id": lan_z, "bot_id": bid, "external_chat_id": "g5a", "chat_type": "group",
                           "chat_title": "Lop 5A", "sender_type": "customer", "sender_id": "p1", "sender_name": "Me Na", "text": "alo"})
g = lan.get("/staff/groups", params={"bot_id": bid}).json()["chats"]
check("groups tab lists the chats of the bot's nick", [(x["id"], x["name"], x["type"]) for x in g] == [("g5a", "Lop 5A", "group")])

# 5. owner's control
v = owner.get("/auth/staff/self/view", params={"team": lan_acc["team"]}).json()
check("owner sees nicks, bots, history", len(v["zalo"]) == 1 and len(v["bots"]) == 2 and any(h["event"] == "staff_bot_changed" for h in v["history"]))
check("stop all", owner.post("/auth/staff/self/stop", data={"team": lan_acc["team"]}, headers=H).json()["stopped"] == 1 and not chatbot_store.get_bot(bid)["enabled"])
p = [x for x in staff_accounts.PERMS if x != "bots"]
owner.post("/auth/staff/update", data={"id": lan_acc["id"], "perms": ",".join(p)}, headers=H)
check("unticked permission applies at once", setb(lan, bot_id=bid, on="1").status_code == 403)
owner.post("/auth/staff/update", data={"id": lan_acc["id"], "perms": ",".join(staff_accounts.PERMS)}, headers=H)
setb(lan, bot_id=bid, on="1")
owner.post("/auth/staff/update", data={"id": lan_acc["id"], "disabled": "1"}, headers=H)
import staff_self  # noqa: E402
check("locking stops scheduled messages too", staff_self.closed(bid) and not staff_self.closed(mb))
check("locking stops the bots", not chatbot_store.get_bot(bid)["enabled"] and lan.get("/staff/self").status_code == 401)
owner.post("/auth/staff/update", data={"id": lan_acc["id"], "disabled": "0"}, headers=H)
lan = sign_in("lan")

# the brain rule is checked at every use, not only at creation
os.environ["HANA_STAFF_SELF_BRAINS"] = "khac"
check("a brain taken off the list closes the area", lan.get("/staff/self").status_code == 403 and setb(lan, bot_id=bid, on="1").status_code == 403)
os.environ.pop("HANA_STAFF_SELF_BRAINS")

# 6. removal
setb(lan, bot_id=bid, on="1")
r = lan.post("/staff/self/zalo/delete", data={"id": lan_z}, headers=H)
b = chatbot_store.get_bot(bid)
check("removing a nick stops and frees its bot", r.status_code == 200 and not b["enabled"] and not chatbot_store.account_ids_of(b) and not mcp_store.get_connection(lan_z))
check("owner's nick untouched", bool(mcp_store.get_connection(own_id)))
r = lan.post("/staff/self/agent/delete", data={"bot_id": bid}, headers=H)
check("assistant deleted, copy kept", r.status_code == 200 and not chatbot_store.get_bot(bid) and any((Path(TCT) / "agents" / ".backup").glob(f"{slug}.*.md")))
mt = next(x for x in staff_accounts.list_accounts() if x["user"] == "minh")
owner.post("/auth/staff/teams/delete", data={"id": mt["team"]}, headers=H)
check("area deleted: the person sees no bot at all", minh.get("/staff/bots").status_code in (200, 401) and not (minh.get("/staff/bots").json().get("bots")))

# 7. zalo_login itself: ownership, re-scan keeps the id
real = {"home": tempfile.mkdtemp()}
zalo_login.account_ids = lambda home: set()
zalo_login._same_account = lambda own, home, skip="": None
sess = zalo_login._sessions[fake_done("tm_x")]
zalo_login._finish_ok(sess, {})
conn = mcp_store.get_connection(sess["conn_id"])
check("connection remembers its area", conn and mcp_store.staff_team_of(conn) == "tm_x")
s2 = zalo_login._sessions[fake_done("tm_x", conn["id"])]
zalo_login._finish_ok(s2, {})
c2 = mcp_store.get_connection(conn["id"])
check("re-scan keeps the id and the area, takes the new session", s2["conn_id"] == conn["id"] and mcp_store.staff_team_of(c2) == "tm_x" and next(x for x in mcp_store.resolved(enabled_only=False)
                          if x["id"] == conn["id"])["config"]["home_dir"] == s2["home"])


# 8. deleting one nick never takes the sign-in folder of a nick whose folder name starts the same
import purge  # noqa: E402
hd = purge.HOME_DIR
ids = {}
for lab, d in (("Minh", "zalo-aa-1"), ("Minh Anh", "zalo-minh-2")):
    (hd / d).mkdir(parents=True, exist_ok=True)
    ids[lab], _ = mcp_store.add_connection("zalo", {"label": lab, "config": {"home_dir": str(hd / d)}})
got = [p.name for p in purge._thu_muc_home(mcp_store.get_connection(ids["Minh"]))]
check("purge takes its own folder, not the neighbour's", got == ["zalo-aa-1"])

shutil.rmtree(base, ignore_errors=True)
if _fails:
    raise SystemExit(f"{len(_fails)} FAIL: " + "; ".join(_fails))
print("OK: self-run staff")
