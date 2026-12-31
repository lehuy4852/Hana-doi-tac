"""The user guides, opened inside Hana at /guide/<file>.

The guides ship in the image. Links used to point at a GitHub page, which breaks when the repository moves or goes
private; served from here they always match the running version. The route is not in the public list, so a login is
needed. Only the user guides are readable (an allow list), never another file of the code tree.
"""
import html
import posixpath
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_ALLOWED = re.compile(r"(?:docs/(?:en/)?(?:[0-9]{2}-[a-z0-9-]+|README)|DEPLOY(?:\.en)?|QUICKSTART(?:\.en)?|"
                      r"HUONG-DAN-CAI-HANA|PRIVACY|SECURITY)\.md")

_CSS = """
:root{color-scheme:light dark;--bg:#fbfaff;--fg:#1e1b3a;--mut:#5b5680;--line:#dcd8f0;--box:#f1effb;--link:#534ab7}
@media(prefers-color-scheme:dark){:root{--bg:#17152a;--fg:#ebe9f8;--mut:#aaa5cc;--line:#37335a;--box:#221f3b;--link:#a9a1ff}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.65 'Be Vietnam Pro',system-ui,-apple-system,'Segoe UI',Arial,sans-serif}
main{max-width:820px;margin:0 auto;padding:28px 20px 80px;overflow-wrap:break-word}
nav{font-size:14px;margin-bottom:20px}a{color:var(--link)}h1{font-size:30px;line-height:1.25}h2{margin-top:40px;font-size:23px}
h3{margin-top:28px;font-size:18px}code{background:var(--box);padding:2px 5px;border-radius:5px;font-size:.9em}
pre{background:var(--box);padding:14px 16px;border-radius:10px;overflow-x:auto}pre code{padding:0;background:none}
blockquote{margin:16px 0;padding:2px 16px;border-left:3px solid var(--link);background:var(--box);border-radius:0 8px 8px 0}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}
th{background:var(--box)}hr{border:0;border-top:1px solid var(--line);margin:28px 0}
"""


def resolve(name: str):
    """The guide file for a /guide/ path, or None when it is not one of the guides."""
    if not _ALLOWED.fullmatch(name or ""):
        return None
    p = ROOT / name
    return p if p.is_file() else None


def _slug(text: str) -> str:
    """The heading anchor GitHub makes, so links written as page.md#section keep working."""
    return "".join(c for c in text.strip().lower() if c.isalnum() or c in "-_ ").replace(" ", "-")


def _fix_links(tokens, folder: str) -> None:
    """Outside links open a new tab. A link to a file that is not a guide becomes plain text, not a dead link."""
    for tok in tokens:
        if tok.type != "inline":
            continue
        dropped = []
        for t in tok.children or []:
            if t.type == "link_open":
                href = t.attrGet("href") or ""
                outside = bool(re.match(r"(?:https?:|mailto:)", href))
                target = posixpath.normpath(posixpath.join(folder, href.split("#")[0]))
                ok = outside or href.startswith("#") or resolve(target) is not None
                dropped.append(not ok)
                if outside:
                    t.attrSet("target", "_blank")
                    t.attrSet("rel", "noopener")
                if not ok:
                    t.type, t.tag, t.attrs, t.content = "text", "", {}, ""
            elif t.type == "link_close" and dropped and dropped.pop():
                t.type, t.tag, t.content = "text", "", ""


def _body(text: str, folder: str) -> str:
    try:
        from markdown_it import MarkdownIt
    except ImportError:   # an install updated without its libraries: the guide still reads as plain text
        return f"<pre style='white-space:pre-wrap'>{html.escape(text)}</pre>"
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = md.parse(text)
    seen = {}
    for i, t in enumerate(tokens):
        if t.type == "heading_open":
            s = _slug("".join(c.content for c in tokens[i + 1].children or []))
            n = seen.get(s, 0)
            seen[s] = n + 1
            t.attrSet("id", s if not n else f"{s}-{n}")
    _fix_links(tokens, folder)
    out = md.renderer.render(tokens, md.options, {})
    return out.replace("<table>", '<div class="tbl"><table>').replace("</table>", "</table></div>")


def page(name: str):
    """The guide as an HTML page, or None when there is no such guide."""
    p = resolve(name)
    if p is None:
        return None
    text = re.sub(r"<!--.*?-->", "", p.read_text(encoding="utf-8"), flags=re.S)
    english = name.startswith("docs/en/") or name.endswith(".en.md") or name in ("PRIVACY.md", "SECURITY.md")
    lang, home, label = (("en", "docs/en/README.md", "All guides") if english
                         else ("vi", "docs/README.md", "Tất cả hướng dẫn"))
    m = re.search(r"^#\s+(.+)$", text, re.M)
    title = html.escape(re.sub(r"[`*]", "", m.group(1)) if m else "Hana")
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>'
            f'<style>{_CSS}</style></head><body><main><nav><a href="/guide/{home}">{label}</a></nav>'
            f'{_body(text, posixpath.dirname(name))}</main></body></html>')
