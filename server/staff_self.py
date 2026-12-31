"""Self-run staff: one person's own area inside the owner's Hana (2026-12-27).

Owner: each employee of the maths centre signs in, connects their own Zalo, makes and trains assistants and switches
bots on, all inside the owner's Hana so the owner keeps control.

An area is a staff team (`staff_accounts.create_self`, flag `self`) with one account. The training, inbox, group and
schedule tabs are the ordinary staff routes: they already see only the bots of the account's team. This module adds what
those lack, and each rule sits on the server:
1. The brain and the team come from the account, never from the request; the brain must pass `staff_accounts.self_brain`.
2. A Zalo account carries `config.staff_team`. It is usable by that area's bots only, and is no tool of any assistant.
3. A new assistant is an Agent file plus its bot, made together and switched OFF. A bot reads its own Agent's documents.
4. A staff member picks between the two reading levels. "auto" and "full" would hand a stranger on Zalo the owner's
   connections or shell, so only the owner's screens can set them.
5. Locking or deleting the account stops the area's bots, or they would keep answering with nobody behind them.
"""
from __future__ import annotations

import asyncio
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, List, Optional

from fastapi import File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

import chatbot_log
import chatbot_runtime
import chatbot_store
import mcp_store
import staff_accounts
import zalo_login

MAX_ZALO = 5
MAX_BOTS = 10
MAX_FILE = 10 * 1024 * 1024
LEVELS = ("read_docs", "suggest")
FILE_KINDS = (".docx", ".xlsx", ".pdf", ".txt", ".md", ".csv")


@dataclass
class SelfDeps:
    staff_of: Callable            # request -> account or None
    refuse: Callable              # () -> 401 response
    no_perm: Callable             # () -> 403 response
    staff_bot: Callable           # (account, bot_id) -> (bot, brain, slug)
    log: Callable                 # (request, account, event, detail)
    owner: Callable               # request -> is it the owner's browser
    sec: Callable                 # (request, event, user=, detail=)
    brain_root: Callable
    brain_label: Callable
    agents_dir: Callable
    ascii_slug: Callable
    core_slug: Callable           # slug -> is it reserved for Hana Core
    save_agent: Callable          # async POST /agents
    delete_agent: Callable        # async POST /agents/delete
    enable_bot: Callable          # async POST /chatbots/<id>/enable
    delete_bot: Callable          # async POST /chatbots/<id>/delete
    save_doc: Callable            # async POST /staff/doc
    history: Callable             # (team_id) -> rows


D: Optional[SelfDeps] = None


def _bad(msg: str, code: int = 400):
    return JSONResponse({"error": msg}, status_code=code)


def _team_bots(team: dict) -> List[dict]:
    return [b for b in (chatbot_store.get_bot(i) for i in (team.get("bots") or [])) if b]


def _zalo_of(tid: str) -> List[dict]:
    """The Zalo connections signed in from this area, on or off."""
    if not tid:
        return []
    return [c for c in mcp_store.resolved(enabled_only=False)
            if c.get("connector_id") == "zalo" and mcp_store.staff_team_of(c) == tid]


def _zalo_rows(tid: str) -> List[dict]:
    import zalo_personal_channel as zc
    out = []
    for c in _zalo_of(tid):
        held = chatbot_store.bots_using_account(c["id"])
        err = str((zc._TT.get(c["id"]) or {}).get("loi") or "")
        out.append({"id": c["id"], "label": c.get("label") or "Zalo", "error": zc.mo_ta_loi(err) if err else "",
                    "bot_id": held[0]["id"] if held else "", "bot": held[0].get("name") if held else ""})
    return out


def _bot_row(b: dict) -> dict:
    return {"id": b["id"], "name": b.get("name"), "enabled": bool(b.get("enabled")),
            "level": b.get("muc_quyen") or "suggest", "level_label": chatbot_store.nhan_muc(b.get("muc_quyen") or "suggest"),
            "accounts": chatbot_store.account_ids_of(b), "audience": b.get("audience") or "nhom",
            "state": str((chatbot_runtime.status(b["id"]) or {}).get("state") or "off")}


def _err_of(res: Any) -> str:
    """The error text of a main.py route called directly: a dict on success, a JSONResponse when refused."""
    if isinstance(res, JSONResponse):
        try:
            import json
            return str(json.loads(res.body).get("error") or "Không làm được.")
        except Exception:  # noqa: BLE001
            return "Không làm được."
    return "" if not isinstance(res, dict) or res.get("ok", True) else str(res.get("error") or "Không làm được.")


async def stop_team(tid: str) -> int:
    """Switch every bot of an area off. Returns how many were on."""
    n = 0
    for b in _team_bots(staff_accounts.get_team(tid) or {}):
        if b.get("enabled"):
            await D.enable_bot(b["id"], "0")
            n += 1
    return n


async def stop_if_alone(account: Optional[dict]) -> int:
    """After an account was locked or deleted: stop its area's bots unless another enabled person is in the area."""
    t = staff_accounts.team_of(account or {})
    if not t or not t.get("self"):
        return 0
    if any(a.get("team") == t["id"] and not a.get("disabled") and a.get("id") != account.get("id")
           for a in staff_accounts.list_accounts()):
        return 0
    return await stop_team(t["id"])


def closed(bot_id: str) -> bool:
    """Is this the bot of a self-run area with no enabled account left? Its scheduled messages must stop too."""
    t = next((x for x in staff_accounts.list_teams() if x.get("self") and bot_id in (x.get("bots") or [])), None)
    return bool(t) and not any(a.get("team") == t["id"] and not a.get("disabled") for a in staff_accounts.list_accounts())


def register(app, deps: SelfDeps) -> None:
    global D
    D = deps
    staff_accounts.BRAIN_NAMES = lambda br: [Path(deps.brain_root(br)).name, deps.brain_label(br)]

    def gate(request: Request, *perms: str):
        """(account, team, None) for a person running their own area, else (None, None, refusal)."""
        st = deps.staff_of(request)
        if not st:
            return None, None, deps.refuse()
        if not staff_accounts.self_ok(st) or (perms and not any(staff_accounts.has_perm(st, p) for p in perms)):
            return None, None, deps.no_perm()
        return st, staff_accounts.team_of(st), None

    @app.get("/staff/self")
    async def staff_self_view(request: Request):
        st, t, r = gate(request)
        if r:
            return r
        zalo = await asyncio.to_thread(_zalo_rows, t["id"])
        return {"ok": True, "zalo": zalo, "bots": [_bot_row(b) for b in _team_bots(t)],
                "levels": [{"id": x, "label": chatbot_store.nhan_muc(x)} for x in LEVELS],
                "max_zalo": MAX_ZALO, "max_bots": MAX_BOTS}

    # -- Zalo --
    @app.post("/staff/self/zalo/start")
    async def staff_self_zalo_start(request: Request, replace: str = Form("")):
        st, t, r = gate(request, "zalo")
        if r:
            return r
        mine = await asyncio.to_thread(_zalo_of, t["id"])
        if replace and replace not in {c["id"] for c in mine}:
            return _bad("Không tìm thấy nick Zalo này.", 404)
        if not replace and len(mine) >= MAX_ZALO:
            return _bad(f"Tối đa {MAX_ZALO} nick Zalo.")
        res = await asyncio.to_thread(zalo_login.start, str(st.get("user") or "zalo"), t["id"], replace)
        if not res.get("ok"):
            return _bad(res.get("error") or "Không mở được mã QR.")
        return {"ok": True, "sid": res["sid"]}

    @app.get("/staff/self/zalo/status")
    async def staff_self_zalo_status(request: Request, sid: str = ""):
        st, t, r = gate(request, "zalo")
        if r:
            return r
        if zalo_login.team_of(sid) != t["id"]:
            return _bad("Phiên quét mã đã hết hạn, bấm Nối nick Zalo lại.", 404)
        s = zalo_login.status(sid)
        if s.get("state") == "done" and not zalo_login._sessions[sid].get("logged"):
            zalo_login._sessions[sid]["logged"] = True
            deps.log(request, st, "staff_zalo_connected", s.get("label") or "")
        return {"ok": True, "state": s.get("state"), "qr": s.get("qr") or "", "label": s.get("label") or "",
                "error": s.get("error") or ""}

    @app.post("/staff/self/zalo/cancel")
    async def staff_self_zalo_cancel(request: Request, sid: str = Form("")):
        _st, t, r = gate(request, "zalo")
        if r:
            return r
        if zalo_login.team_of(sid) == t["id"]:
            await asyncio.to_thread(zalo_login.cancel, sid)
        return {"ok": True}

    @app.post("/staff/self/zalo/delete")
    async def staff_self_zalo_delete(request: Request, id: str = Form(...)):
        st, t, r = gate(request, "zalo")
        if r:
            return r
        c = next((x for x in await asyncio.to_thread(_zalo_of, t["id"]) if x["id"] == id), None)
        if not c:
            return _bad("Không tìm thấy nick Zalo này.", 404)
        for b in chatbot_store.bots_using_account(id):
            await deps.enable_bot(b["id"], "0")
            chatbot_store.update_bot(b["id"], {"account_ids": [x for x in chatbot_store.account_ids_of(b) if x != id]})
        import purge
        res = await purge.purge_connection(id, mode="trash")   # kept 30 days, like the owner's Delete
        if not res.get("ok"):
            return _bad(res.get("error") or "Không ngắt được.")
        deps.log(request, st, "staff_zalo_removed", c.get("label") or "")
        return {"ok": True}

    # -- assistants (an Agent and its bot) --
    @app.post("/staff/self/agent/create")
    async def staff_self_agent_create(request: Request, name: str = Form(...), prompt: str = Form("")):
        st, t, r = gate(request, "agents")
        if r:
            return r
        name = " ".join(str(name or "").split())[:60]
        text = str(prompt or "").replace("\r\n", "\n").strip()
        if not name or not text:
            return _bad("Cần có tên và lời dặn cho trợ lý.")
        if len(text) > 60_000:
            return _bad("Lời dặn quá dài (tối đa 60.000 ký tự).")
        if len(_team_bots(t)) >= MAX_BOTS:
            return _bad(f"Tối đa {MAX_BOTS} trợ lý.")
        brain = t["brain"]
        # "nv-" keeps the name clear of the owner's assistants and of the reserved one.
        base = deps.ascii_slug(f"nv-{st.get('user')}-{name}")[:70].strip("-")
        slug, n = base, 2
        while (Path(deps.agents_dir(brain)) / f"{slug}.md").exists():
            slug, n = f"{base}-{n}", n + 1
        if deps.core_slug(slug):
            return _bad("Đặt tên khác cho trợ lý.")
        err = _err_of(await deps.save_agent(
            slug=slug, name=name, prompt=text, brain=brain, role="", skills="", model="", model_provider="", group=None,
            avatar_shape=None, avatar_palette=None, avatar_color=None, avatar_eye=None, avatar_eye_color=None,
            avatar_eye_size=None, avatar_image=None, tags=None, reasoning=None, chatgpt_voice=None))
        if err:
            return _bad(err)
        bid, err = await asyncio.to_thread(chatbot_store.create_bot, {
            "name": name, "slug": slug, "agent_slug": slug, "agent_brain": brain, "brain": brain, "channel": "zalo_personal",
            "muc_quyen": "read_docs", "audience": "nhom"})
        if err:
            await deps.delete_agent(slug=slug, brain=brain)
            return _bad(err)
        staff_accounts.team_add_agent(t["id"], slug)
        staff_accounts.team_add_bot(t["id"], bid)
        deps.log(request, st, "staff_agent_created", name)
        return {"ok": True, "id": bid}

    @app.post("/staff/self/agent/delete")
    async def staff_self_agent_delete(request: Request, bot_id: str = Form(...)):
        st, t, r = gate(request, "agents")
        if r:
            return r
        bot, brain, slug = deps.staff_bot(st, bot_id)
        if not bot or slug not in (t.get("agents") or []):
            return _bad("Chỉ xoá được trợ lý do bạn tạo.", 404)
        if [b for b in chatbot_store.bots_using_agent(brain, slug) if b["id"] != bot["id"]]:
            return _bad("Trợ lý này đang được bot khác dùng. Nhờ chủ Hana xử lý.")
        f = Path(deps.agents_dir(brain)) / f"{slug}.md"
        if f.is_file():     # the owner can bring it back
            bk = f.parent / ".backup"
            bk.mkdir(exist_ok=True)
            await asyncio.to_thread(shutil.copy2, f, bk / f"{slug}.{time.strftime('%Y%m%d-%H%M%S')}.md")
        err = _err_of(await deps.delete_bot(bot["id"])) or _err_of(await deps.delete_agent(slug=slug, brain=brain))
        if err:
            return _bad(err)
        staff_accounts.team_drop_bot(t["id"], bot["id"])
        staff_accounts.team_drop_agent(t["id"], slug)
        deps.log(request, st, "staff_agent_deleted", bot.get("name") or "")
        return {"ok": True}

    # -- the bot: which Zalo, which level, on or off --
    @app.post("/staff/self/bot")
    async def staff_self_bot(request: Request, bot_id: str = Form(...), account: str = Form(None),
                             level: str = Form(None), on: str = Form(None)):
        st, t, r = gate(request, "bots")
        if r:
            return r
        bot, _brain, _slug = deps.staff_bot(st, bot_id)
        if not bot:
            return _bad("Không tìm thấy bot.", 404)
        patch, said = {}, []
        if level is not None:
            if level not in LEVELS:
                return _bad("Mức này chỉ chủ Hana đặt được.", 403)
            patch["muc_quyen"] = level
            said.append("quyền: " + chatbot_store.nhan_muc(level))
        if account is not None:
            if account and account not in {c["id"] for c in await asyncio.to_thread(_zalo_of, t["id"])}:
                return _bad("Không tìm thấy nick Zalo này.", 404)
            patch["account_ids"] = [account] if account else []
            said.append("đổi nick Zalo")
        if patch:
            ok, err = await asyncio.to_thread(chatbot_store.update_bot, bot["id"], patch)
            if not ok:
                return _bad(err)
            if account == "":
                on = "0"
            elif on is None and bot["id"] in chatbot_runtime._RUNNING:
                chatbot_runtime.start_bot(bot["id"])     # a running bot reads its settings only when it starts
        if on is not None:
            want = on.strip().lower() in ("1", "true", "on")
            if want and not chatbot_store.account_ids_of(chatbot_store.get_bot(bot["id"]) or {}):
                return _bad("Chọn nick Zalo cho bot trước khi bật.")
            err = _err_of(await deps.enable_bot(bot["id"], "1" if want else "0"))
            if err:
                return _bad(err)
            said.append("bật" if want else "tắt")
        deps.log(request, st, "staff_bot_changed", f"{bot.get('name')}: {', '.join(said) or 'không đổi'}")
        return {"ok": True, "bot": _bot_row(chatbot_store.get_bot(bot["id"]))}

    # -- a file from the computer becomes a text document the person can still edit --
    @app.post("/staff/self/doc-file")
    async def staff_self_doc_file(request: Request, bot_id: str = Form(...), file: UploadFile = File(...)):
        st, t, r = gate(request, "teach")
        if r:
            return r
        name = Path(str(file.filename or "").replace("\\", "/")).name
        kind = Path(name).suffix.lower()
        if kind not in FILE_KINDS:
            return _bad("Chỉ nhận file Word (.docx), Excel (.xlsx), PDF hoặc .txt.")
        data = await file.read(MAX_FILE + 1)
        if len(data) > MAX_FILE:
            return _bad("File quá lớn (tối đa 10 MB).")

        def read() -> str:
            if kind in (".txt", ".md", ".csv"):
                return data.decode("utf-8-sig", errors="replace")
            import doc_text
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / ("tep" + kind)
                p.write_bytes(data)
                return doc_text.extract(p).replace(f"'{p.name}'", f"'{name}'")
        text = (await asyncio.to_thread(read)).strip()
        if text.startswith("ERROR"):
            return _bad(text.split(":", 1)[-1].strip() or "Không đọc được file.")
        if not text:
            return _bad("File không có chữ để đọc (có thể là ảnh chụp).")
        res = await deps.save_doc(request, bot_id=bot_id, title=Path(name).stem[:120], content=text, slug="")
        return res

    # ---- owner side ----
    def owner_only(request: Request):
        return None if deps.owner(request) else _bad("Chỉ chủ Hana (đăng nhập trên trình duyệt) quản lý nhân sự.", 403)

    @app.post("/auth/staff/self")
    async def auth_staff_self_create(request: Request, username: str = Form(...), password: str = Form(...),
                                     brain: str = Form(...), name: str = Form("")):
        if (r := owner_only(request)):
            return r
        a, err = await asyncio.to_thread(staff_accounts.create_self, username, password, brain, name)
        if err:
            return _bad(err)
        deps.sec(request, "staff_created", user=a["user"], detail="tự chủ, " + deps.brain_label(brain))
        return {"ok": True, "account": a}

    @app.post("/auth/staff/self/stop")
    async def auth_staff_self_stop(request: Request, team: str = Form(...)):
        if (r := owner_only(request)):
            return r
        t = staff_accounts.get_team(team)
        if not t:
            return _bad("Không tìm thấy team.", 404)
        n = await stop_team(team)
        deps.sec(request, "staff_bots_stopped", detail=f"{t.get('name')}: {n}")
        return {"ok": True, "stopped": n}

    @app.get("/auth/staff/self/view")
    async def auth_staff_self_view(request: Request, team: str = ""):
        """What one area holds: Zalo accounts, bots with their answer counts, and what the person changed."""
        if (r := owner_only(request)):
            return r
        t = staff_accounts.get_team(team)
        if not t:
            return _bad("Không tìm thấy team.", 404)

        def build():
            bots = []
            for b in _team_bots(t):
                s = chatbot_log.tom_tat(b["id"])
                bots.append({**_bot_row(b), "turns": s["luot"], "last": s["lan_cuoi"]})
            return {"ok": True, "zalo": _zalo_rows(t["id"]), "bots": bots, "history": deps.history(t["id"])[:50]}
        return await asyncio.to_thread(build)
