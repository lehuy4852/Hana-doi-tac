"""The Docker image ships compiled code only (2026-12-31, owner: stop others reading the code).

docker/build_protect.py turns every .py of server/ and cli/ into a .pyc next to it and removes the .py. It also keeps
the start fast (speed review 2026-11-23): the read-only /app means the running server can never write a .pyc, and
`import main` took 20.4 s from source against 7.2 s with bytecode on a 2 vCPU machine.

Expected:
  - the Dockerfile runs the step after the source is copied in and before it drops to the unprivileged user;
  - the dashboard scripts are minified in their own build stage and copied over the readable ones;
  - on a throwaway package: no .py left, a script started by path stays source, and the import still works.

Run:
    python tests/run.py image_bytecode
"""
from _paths import ROOT  # noqa: E402,F401  - also points the temp dir at a private folder
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# Comment lines are dropped first: a step that is only described in a comment must not count as present.
lines = [ln for ln in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("#")]
body = "\n".join(lines)
step = re.search(r"^RUN\s+python\s+docker/build_protect\.py\b", body, re.M)
copy = re.search(r"^COPY \. \.$", body, re.M)
web = re.search(r"^COPY --from=web /w/dashboard/ /app/dashboard/$", body, re.M)
user = re.search(r"^USER\s+javis\b", body, re.M)
check("the Dockerfile has the build_protect step", bool(step))
check("the step runs after the source is copied in", bool(step and copy and copy.start() < step.start()))
check("the step runs before the image drops to the unprivileged user (root owns /app)",
      bool(step and user and step.start() < user.start()))
check("minified dashboard copied over the readable one", bool(web and copy and copy.start() < web.start()))
check("minify stage runs docker/minify_dashboard.js", "RUN node minify_dashboard.js dashboard" in body)
check("the image still stops the running server writing bytecode", "PYTHONDONTWRITEBYTECODE=1" in body)
ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
check("tests and owner tools stay out of the image", "tests/" in ignore and "tools/" in ignore)

# The step itself, on a throwaway tree.
tmp = Path(tempfile.mkdtemp(prefix="javis-image-bytecode-"))
pkg = tmp / "server"
(pkg / "offline_ear").mkdir(parents=True)
(tmp / "cli").mkdir()
(pkg / "sample_module.py").write_text("VALUE = 41 + 1\n", encoding="utf-8")
(pkg / "offline_ear" / "worker.py").write_text("print('worker')\n", encoding="utf-8")
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
env.pop("PYTHONPYCACHEPREFIX", None)
done = subprocess.run([sys.executable, str(ROOT / "docker" / "build_protect.py"), str(tmp)], env=env,
                      capture_output=True, text=True)
check("build_protect exits 0", done.returncode == 0)
check("no readable module left", not (pkg / "sample_module.py").exists() and (pkg / "sample_module.pyc").is_file())
check("a script started by path stays source", (pkg / "offline_ear" / "worker.py").is_file())
probe = subprocess.run([sys.executable, "-c", "import sample_module; print(sample_module.VALUE)"],
                       cwd=str(pkg), env=env, capture_output=True, text=True)
check(f"the compiled module imports without its source ({probe.stdout.strip()!r})",
      probe.returncode == 0 and probe.stdout.strip() == "42")

print()
if fails:
    print(f"FAIL {len(fails)}: " + ", ".join(fails))
    sys.exit(1)
print("ALL PASS")
