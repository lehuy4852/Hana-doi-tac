"""Page assistant -> Zalo group (owner 2026-12-25): when a customer complains on a Page, or asks what the assistant
cannot answer, Hana sends the customer a holding line, hands the chat to staff and posts a fixed message to one Zalo
group. The assistant only marks the message (chatbot_runtime [BAO_CHU]); it never sends to Zalo itself.

Off until the owner picks a group: with no group, chatbots answer exactly as before.
"""
from __future__ import annotations

import asyncio
import difflib
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from fastapi import Request
from fastapi.responses import JSONResponse

import config as cfgmod
import localefmt
import page_autopost
from localefmt import chu as say

GAP_S = 1800                 # one alert per customer per 30 minutes: five angry messages in a row ring once
MAX_ALERTS = 200
_LOCK = threading.RLock()
_TASKS: set = set()


def default_replies() -> Dict[str, str]:
    return {"complaint_reply": say("Dạ {page} rất xin lỗi mình về trải nghiệm chưa tốt ạ. Quản lý sẽ liên hệ lại mình ngay "
                                   "để hỗ trợ ạ.", "We are very sorry about this experience. A manager of {page} will "
                                                   "contact you right away."),
            "handoff_reply": say("Dạ câu này em xin phép chuyển quản lý trả lời mình ngay ạ, mình chờ em một chút nhé.",
                                 "Let me pass this to a manager who will answer you shortly.")}


def _path() -> Path:
    return Path(cfgmod.STATE_DIR) / "page_alerts.json"


def load() -> dict:
    with _LOCK:
        try:
            d = json.loads(_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        d.setdefault("alerts", [])
        return d


def save(d: dict) -> None:
    with _LOCK:
        p = _path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, p)


def _clean(s: Any, cap: int) -> str:
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", str(s or "")).split())[:cap]


def active(d: dict) -> bool:
    return bool(d.get("on") and d.get("group_id") and d.get("conn_id"))


# ---------------------------------------------------------------- Zalo (module functions so tests replace them)
def nicks() -> List[dict]:
    try:
        import zalo_cli
        return [{"id": c["id"], "name": c["label"]} for c in zalo_cli.connections()]
    except Exception:  # noqa: BLE001
        return []


async def zalo_groups(conn_id: str) -> Tuple[List[dict], str]:
    import zalo_cli
    conn, why = zalo_cli.pick_connection(zalo_cli.connections(), conn_id)
    if conn is None:
        return [], why
    ok, data, err = await zalo_cli.run_cli(conn, ["group", "list"], timeout=60)
    if not ok:
        return ([], "") if "no groups" in (err or "").lower() else ([], (err or "Zalo")[:300])
    rows = [{"id": re.sub(r"\D", "", str(g.get("threadId") or "")), "name": _clean(g.get("name"), 80) or "?",
             "members": int(g.get("memberCount") or 0)} for g in (data if isinstance(data, list) else []) if isinstance(g, dict)]
    return sorted([g for g in rows if g["id"]], key=lambda g: g["name"].lower()), ""


async def zalo_send(conn_id: str, group_id: str, text: str) -> Tuple[bool, str]:
    import zalo_cli
    conn, why = zalo_cli.pick_connection(zalo_cli.connections(), conn_id)
    if conn is None:
        return False, say("Nick Zalo đã chọn không còn bật: ", "The chosen Zalo account is off: ") + why
    ok, _data, err = await zalo_cli.run_cli(conn, ["msg", "send"], [group_id, text], ["-t", "1"], timeout=40)
    return ok, "" if ok else (err or say("Zalo không gửi được", "Zalo did not send"))[:300]


# ---------------------------------------------------------------- chatbot_runtime hook
def _account(cfg: dict, meta: dict) -> str:
    aid = str((meta or {}).get("account_id") or "")
    accounts = (cfg or {}).get("accounts") or []
    if not aid and accounts:
        aid = str((accounts[0].get("id") if isinstance(accounts[0], dict) else accounts[0]) or "")
    return aid


def _page_name(account_id: str) -> str:
    return next((str(p["name"] or "") for p in page_autopost.pages() if p["id"] == account_id), "")


def scope(cfg: dict, meta: dict) -> bool:
    """A PRIVATE chat on a connected Page, while a Zalo group is set."""
    if str((meta or {}).get("chat_type") or "private") != "private" or not active(load()):
        return False
    return _account(cfg, meta) in {p["id"] for p in page_autopost.pages()}


def _split_note(note: str) -> Tuple[str, str]:
    t = " ".join(str(note or "").split())
    for kind, heads in (("complaint", ("PHÀN NÀN", "PHAN NAN")), ("handoff", ("CẦN NGƯỜI", "CAN NGUOI"))):
        for h in heads:
            if t.upper().startswith(h):
                return kind, t[len(h):].lstrip(" :-–").strip()
    return "handoff", t


def alert_text(a: dict) -> str:
    """The fixed message for the Zalo group. The assistant writes only its one-line summary."""
    when = datetime.fromtimestamp(a["at"], localefmt.tz()).strftime("%H:%M %d/%m")
    head = (say("⚠️ KHÁCH PHÀN NÀN", "⚠️ CUSTOMER COMPLAINT") if a["kind"] == "complaint"
            else say("❓ CẦN NGƯỜI TRẢ LỜI", "❓ NEEDS A PERSON"))
    lines = [f"{head} ({a.get('page_name') or 'Page'})", f"{say('Khách', 'Customer')}: {a.get('customer')}",
             f"{say('Lúc', 'At')}: {when}", f"{say('Khách nhắn', 'Message')}: \"{a.get('message') or ''}\""]
    if a.get("summary"):
        lines.append(f"{say('Tóm tắt', 'Summary')}: {a['summary']}")
    lines.append(say("Trợ lý đã dừng ở cuộc chat này, vào Hộp thư của Hana để trả lời khách.",
                     "The assistant has stopped in this chat. Answer the customer in Hana's inbox."))
    return "\n".join(lines)


async def _push(alert_id: str) -> None:
    d = load()
    a = next((x for x in d["alerts"] if x.get("id") == alert_id), None)
    if a is None or not active(d):
        return
    try:
        ok, err = await zalo_send(d["conn_id"], d["group_id"], alert_text(a))
    except Exception as e:  # noqa: BLE001
        ok, err = False, type(e).__name__
    with _LOCK:
        d = load()
        for x in d["alerts"]:
            if x.get("id") == alert_id:
                x["zalo"], x["zalo_error"] = ("sent", "") if ok else ("failed", err)
        save(d)


def _reply(d: dict, kind: str, page_name: str) -> str:
    key = "complaint_reply" if kind == "complaint" else "handoff_reply"
    return (d.get(key) or default_replies()[key]).replace("{page}", page_name or say("shop", "the shop"))


def handle(cfg: dict, meta: dict, text: str, note: str, ctx: dict) -> dict:
    """Write the alert, start the Zalo message, give back the holding line and hand the chat to staff."""
    aid = _account(cfg, meta)
    name = _page_name(aid)
    kind, summary = _split_note(note)
    chat = f"{aid}:{(ctx or {}).get('chat_id') or (meta or {}).get('chat_id') or ''}"
    now = int(time.time())
    with _LOCK:
        d = load()
        if not active(d):
            return {}
        # A complaint after a plain question still rings: only the same or a lighter kind is held back.
        recent = any(x.get("chat") == chat and now - int(x.get("at") or 0) < GAP_S
                     and (x.get("kind") == "complaint" or kind != "complaint") for x in d["alerts"])
        new = None
        if not recent:
            new = {"id": secrets.token_hex(5), "kind": kind, "at": now, "chat": chat, "page_name": _clean(name, 80),
                   "customer": _clean((meta or {}).get("user_name"), 80) or say("Khách", "Customer"),
                   "message": _clean(text, 400), "summary": _clean(summary, 300), "zalo": "sending", "zalo_error": ""}
            d["alerts"] = ([new] + d["alerts"])[:MAX_ALERTS]
            save(d)
    if new:
        try:
            task = asyncio.get_running_loop().create_task(_push(new["id"]))
            _TASKS.add(task)
            task.add_done_callback(_TASKS.discard)
        except RuntimeError:
            pass
    return {"reply": _reply(d, kind, name), "human": True}


def _loose(t: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", str(t or "").lower()).split())


def holding(cfg: dict, meta: dict, reply: str) -> str:
    """The assistant wrote the holding line itself instead of the marker: still an alert. "" for an ordinary answer."""
    d, name, got = load(), _page_name(_account(cfg, meta)), _loose(reply)
    if not got:
        return ""
    for kind, head in (("complaint", "PHÀN NÀN"), ("handoff", "CẦN NGƯỜI")):
        want = _loose(_reply(d, kind, name))
        if want and (want in got or difflib.SequenceMatcher(None, want, got).ratio() >= 0.8):
            return f"{head}: " + say("trợ lý tự gửi câu xin chờ, cần người xem tin khách",
                                     "the assistant sent the holding line itself, please read the customer's message")
    return ""


# ---------------------------------------------------------------- view and routes
def view() -> dict:
    d = load()
    base = default_replies()
    return {"ok": True, "on": active(d), "conn_id": d.get("conn_id") or "", "group_id": d.get("group_id") or "",
            "group_name": d.get("group_name") or "", "nicks": nicks(),
            **{k: d.get(k) or base[k] for k in base},
            "alerts": [{k: a.get(k) for k in ("id", "kind", "at", "page_name", "customer", "message", "summary", "zalo",
                                              "zalo_error")} for a in d["alerts"][:10]]}


def register(app) -> None:
    @app.get("/page-alerts")
    def page_alerts_view():
        return view()

    @app.get("/page-alerts/groups")
    async def page_alerts_groups(conn_id: str = ""):
        rows, err = await zalo_groups(conn_id)
        if err:
            return JSONResponse({"error": say("Chưa lấy được danh sách nhóm: ", "Cannot list the groups: ") + err},
                                status_code=502)
        return {"ok": True, "groups": rows}

    @app.post("/page-alerts/settings")
    async def page_alerts_settings(request: Request):
        body = await page_autopost._body(request)
        with _LOCK:
            d = load()
            if body.get("on") is False:
                d["on"] = False
                save(d)
                return view()
            conn_id, gid = str(body.get("conn_id") or ""), re.sub(r"\D", "", str(body.get("group_id") or ""))[:30]
            if conn_id not in {n["id"] for n in nicks()} or not gid:
                return JSONResponse({"error": say("Chọn nick Zalo và nhóm nhận thông báo.",
                                                  "Pick the Zalo account and the group.")}, status_code=400)
            d.update({"on": True, "conn_id": conn_id, "group_id": gid, "group_name": _clean(body.get("group_name"), 80)})
            for k in default_replies():
                if k in body:
                    d[k] = _clean(body.get(k), 500)
            save(d)
        ok, err = await zalo_send(conn_id, gid, say(
            "✅ Hana đã nối nhóm này để báo khi khách phàn nàn hoặc cần người trả lời trên Page.",
            "✅ Hana will post here when a customer complains or needs a person on the Page."))
        if not ok:
            return JSONResponse({"error": say("Đã lưu nhưng gửi thử không được: ", "Saved, but the test message failed: ")
                                 + err, **view()}, status_code=502)
        return view()

    import chatbot_runtime
    chatbot_runtime.add_escalation_hook(scope, handle, holding)
