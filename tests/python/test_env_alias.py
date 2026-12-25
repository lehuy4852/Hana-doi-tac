"""HANA_* env names (shown on screen) really work, and no screen text names the old product.

    python tests/python/test_env_alias.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server"))
import bot_gateway  # noqa: E402
import env_alias  # noqa: E402

bad = []


def check(name, ok, extra=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  {extra}" if not ok else ""))
    if not ok:
        bad.append(name)


e = {"HANA_ADMIN_PASSWORD": "mat-khau-moi", "JAVIS_ADMIN_PASSWORD": "", "HANA_TERMINAL": "0", "PATH": "/bin"}
env_alias.apply(e)
check("a blank JAVIS_ name is filled from HANA_", e["JAVIS_ADMIN_PASSWORD"] == "mat-khau-moi" and e["JAVIS_TERMINAL"] == "0", e)
check("the password is kept under one name only", "HANA_ADMIN_PASSWORD" not in e)
e = {"HANA_ADMIN_USER": "moi", "JAVIS_ADMIN_USER": "cu"}
env_alias.apply(e)
check("HANA_ wins over a preset JAVIS_ value", e["JAVIS_ADMIN_USER"] == "moi")
e = {"JAVIS_ADMIN_USER": "cu", "JAVIS_CODEX_SANDBOX": "off"}
check("an old install without HANA_ names is untouched", env_alias.apply(e) == [] and e == {"JAVIS_ADMIN_USER": "cu", "JAVIS_CODEX_SANDBOX": "off"})
e = {"HANA_ADMIN_USER": "  "}
check("a blank HANA_ value fills nothing", env_alias.apply(e) == [] and "JAVIS_ADMIN_USER" not in e)

for lang in ("vi", "en"):
    d = json.loads((ROOT / "dashboard" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    left = [k for k, v in d.items() if re.search("javis", str(v), re.I)]
    check(f"no interface text ({lang}) names the old product", not left, left)
check("the installer's sample settings carry the product name",
      "javis" not in (ROOT / "env.example").read_text(encoding="utf-8").lower())
check("a bot's progress line shows hana_, not the internal name",
      bot_gateway.ten_tool("⚙ Đang gọi: mcp__javis__javis_schedule") == "hana_schedule",
      bot_gateway.ten_tool("⚙ Đang gọi: mcp__javis__javis_schedule"))
sys.exit(1 if bad else 0)
