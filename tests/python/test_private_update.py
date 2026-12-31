"""Private code repository (2026-12-31): the update panel reads its files from the public install repository, and
still finds the newest version from the image tags when those files cannot be read.
Chạy:  python tests/run.py private_update    (KHÔNG mạng)."""
from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile, asyncio
os.environ["JAVIS_STATE_DIR"] = tempfile.mkdtemp(prefix="javis-private-update-")
os.environ["HANA_UPDATE_REPO"] = "lehuy4852/Hana-doi-tac"
os.environ.pop("HANA_UPDATE_INFO_REPO", None)

_fails = []
def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        _fails.append(name)

import httpx  # noqa: E402
calls, state = [], {"raw": 200}


class _Resp:
    def __init__(self, code, data=None, text=""):
        self.status_code, self._d, self.text = code, data, text
    def json(self):
        return self._d


class _Client:
    def __init__(self, *a, **k):
        pass
    async def __aenter__(self):
        return self
    async def __aexit__(self, *a):
        return False
    async def get(self, url, headers=None, **k):
        calls.append(url)
        if "raw.githubusercontent.com" in url:
            if "/Hana-doi-tac/" in url:
                return _Resp(404)                       # the code repository is private
            if url.endswith("/VERSION"):
                return _Resp(state["raw"], text="1.3.0\n")
            return _Resp(404)
        if url.startswith("https://ghcr.io/token"):
            return _Resp(200, {"token": "anon"})
        if "/tags/list" in url:
            return _Resp(200, {"tags": ["latest", "1.2.0", "1.10.0", "1.9.9", "sha-abc", "1.11.0-rc1"]})
        return _Resp(404)


httpx.AsyncClient = _Client
import main  # noqa: E402


async def _no_rel(refresh=False):
    return [], "HTTP 404"
main._cl_remote_releases = _no_rel

check("update files come from the public install repository", main._info_repo() == "lehuy4852/Hana-cai-dat")
latest, err = asyncio.run(main._latest_remote_version("1.2.0"))
check("VERSION read from Hana-cai-dat", latest == "1.3.0" and any("/Hana-cai-dat/main/VERSION" in u for u in calls))
check("never asks the private code repository", not any("/Hana-doi-tac/" in u for u in calls))
state["raw"] = 404
calls.clear()
latest2, err2 = asyncio.run(main._latest_remote_version("1.2.0"))
check("VERSION missing: newest x.y.z image tag instead", latest2 == "1.10.0" and err2 is None)
check("tags asked of the image (lower case)", any("ghcr.io/v2/lehuy4852/hana-doi-tac/tags/list" in u for u in calls))

if _fails:
    print(f"\nFAIL - {len(_fails)} check(s)")
    sys.exit(1)
print("\nOK: private update")
