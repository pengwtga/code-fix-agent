#!/usr/bin/env python3
"""Validate one task end to end.

Rules:
  1. base + test_patch        -> the FAIL_TO_PASS tests MUST fail
  2. base + test_patch + gold -> the same tests MUST pass

Only tasks passing both rules are usable for evaluation. Validation is what
separates a real benchmark from a pile of PRs that "look like bugs".

Usage:
    python3 tools/validate_task.py data/tasks/werkzeug-3129.json
"""

import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

UV_CACHE = "/tmp/cfa-uv-cache"

# Repo-specific environment recipes. Keep this small; one entry per source repo.
REPOS = {
    "pallets/werkzeug": {
        "python": "3.12",
        "install": ["-e", ".", "pytest", "ephemeral-port-reserve", "pytest-xprocess"],
    },
    "pallets/flask": {
        "python": "3.12",
        "install": ["-e", ".", "pytest<9"],
    },
    "encode/httpx": {
        "python": "3.12",
        "install": ["-e", ".", "pytest", "pytest-asyncio", "trio", "anyio"],
    },
}


def run(cmd, cwd, timeout=600, env=None):
    e = os.environ.copy()
    e.setdefault("UV_CACHE_DIR", UV_CACHE)
    e.setdefault("UV_HTTP_TIMEOUT", "180")
    e.setdefault("UV_HTTP_RETRIES", "5")
    if env:
        e.update(env)
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          timeout=timeout, env=e)


def download(repo, sha, dest, retries=5):
    url = "https://codeload.github.com/%s/tar.gz/%s" % (repo, sha)
    for i in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=90) as r, open(dest, "wb") as f:
                shutil.copyfileobj(r, f)
            if dest.stat().st_size > 1000:
                return
        except Exception:
            if i == retries - 1:
                raise
            time.sleep(3)


def test_files_from_patch(patch_text):
    """Return the b/ paths of test files touched by a unified diff."""
    files = []
    for line in patch_text.splitlines():
        if line.startswith("+++ b/"):
            path = line[6:].strip()
            name = path.split("/")[-1]
            if (name.startswith("test_") or name.endswith("_test.py")) and path not in files:
                files.append(path)
    return files


def added_test_names(patch_text):
    """Names of tests added (or touched) by the patch, used to target collection."""
    names = []
    for line in patch_text.splitlines():
        m = re.match(r"^\+\s*def (test_\w+)", line)
        if m and m.group(1) not in names:
            names.append(m.group(1))
    if not names:
        for line in patch_text.splitlines():
            if line.startswith("@@"):
                m = re.search(r"@@ .* @@ def (test_\w+)", line)
                if m and m.group(1) not in names:
                    names.append(m.group(1))
    return names


def failed_nodeids(output):
    ids = []
    for line in output.splitlines():
        m = re.match(r"^FAILED\s+(\S+)", line)
        if m and m.group(1) not in ids:
            ids.append(m.group(1))
    return ids


def extract(tgz, dest):
    with tarfile.open(tgz) as t:
        members = [m for m in t.getmembers() if m.name.count("/") >= 1]
        for m in members:
            m.name = m.name.split("/", 1)[1]
        t.extractall(dest, members=members)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("task")
    ap.add_argument("--work", default=None, help="work dir (default: temp)")
    ap.add_argument("--keep", action="store_true", help="keep the work dir")
    ap.add_argument("--python", default=None, help="shared venv python; skip install and use PYTHONPATH")
    args = ap.parse_args()

    task_path = pathlib.Path(args.task)
    task = json.loads(task_path.read_text())
    repo = task["repo"]
    if repo not in REPOS:
        sys.exit("No env recipe for %s; add one to REPOS." % repo)

    work = pathlib.Path(args.work or tempfile.mkdtemp(prefix="cfa-%s-" % task["id"]))
    if work.exists() and any(work.iterdir()):
        if args.keep:
            pass
        else:
            shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)

    print("== %s  %s @ %s" % (task["id"], repo, task["base_commit"][:10]))
    print("-- download base snapshot")
    tgz = work / "src.tgz"
    download(repo, task["base_commit"], tgz)
    src = work / "src"
    src.mkdir(exist_ok=True)
    extract(tgz, src)

    if args.python:
        py = pathlib.Path(os.path.abspath(args.python))
        pkg = src / "src" if (src / "src").is_dir() else src
        os.environ["PYTHONPATH"] = str(pkg)
        print("-- shared python:", py)
    else:
        print("-- create env")
        venv = work / ".venv"
        r = run(["uv", "venv", str(venv), "--python", REPOS[repo]["python"]], work)
        if r.returncode:
            sys.exit(r.stderr)
        py = venv / "bin" / "python"
        r = run(["uv", "pip", "install", "-q"] + REPOS[repo]["install"], src, timeout=900)
        if r.returncode:
            sys.exit("install failed:\n" + r.stdout + r.stderr)

    print("-- apply test_patch")
    test_patch = work / "test.patch"
    test_patch.write_text(task["test_patch"])
    r = run(["patch", "-p1", "-i", str(test_patch)], src)
    if r.returncode:
        sys.exit("test patch failed:\n" + r.stdout + r.stderr)

    tests = task.get("fail_to_pass") or []
    r1 = None
    if not tests:
        # Auto-discover: run the touched test files at base and collect failures.
        files = test_files_from_patch(task["test_patch"])
        if not files:
            sys.exit("cannot discover tests: no test files in test_patch")
        print("-- discover FAIL_TO_PASS from %s" % ", ".join(files))
        names = added_test_names(task["test_patch"])
        targets = files
        if names:
            cr = run([str(py), "-m", "pytest", "--collect-only", "-q"] + files, src, timeout=180)
            nodes = [ln.strip() for ln in (cr.stdout + cr.stderr).splitlines() if "::" in ln]
            sel = [n for n in nodes if n.split("::")[-1].split("[")[0] in names]
            if sel:
                targets = sel
                print("   targeting: %s" % sel)
        r = run([str(py), "-m", "pytest", "-q", "--tb=no"] + targets, src, timeout=240)
        tests = failed_nodeids(r.stdout + r.stderr)
        if not tests:
            tail = (r.stdout + r.stderr).strip()[-900:]
            if r.returncode == 2 or "ImportError" in tail or "ERROR" in tail:
                sys.exit("\nENV ERROR while discovering tests:\n" + tail)
            sys.exit("\nINVALID: no failing test found after applying test_patch.")
        task["fail_to_pass"] = tests
        print("   discovered: %s" % tests)

    print("-- run before fix (expect FAIL)")
    if r1 is None:
        r1 = run([str(py), "-m", "pytest", "-q"] + tests, src, timeout=300)
    print((r1.stdout + r1.stderr).strip()[-700:])
    if r1.returncode == 0:
        sys.exit("\nINVALID: tests passed without the fix (they do not reproduce the bug).")

    print("-- apply gold_patch")
    gold_patch = work / "gold.patch"
    gold_patch.write_text(task["gold_patch"])
    r = run(["patch", "-p1", "-i", str(gold_patch)], src)
    if r.returncode:
        sys.exit("gold patch failed:\n" + r.stdout + r.stderr)

    print("-- run after fix (expect PASS)")
    r2 = run([str(py), "-m", "pytest", "-q"] + tests, src, timeout=300)
    print((r2.stdout + r2.stderr).strip()[-800:])
    ok = r2.returncode == 0

    task.setdefault("meta", {})["validation"] = {
        "before_fix": "failed" if r1.returncode else "passed",
        "after_fix": "passed" if ok else "failed",
        "python": REPOS[repo]["python"],
        "validated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    task["meta"]["validated"] = ok
    task_path.write_text(json.dumps(task, ensure_ascii=False, indent=2))

    print("\n%s: %s" % (task["id"], "VALID" if ok else "INVALID"))
    if not args.keep:
        shutil.rmtree(work, ignore_errors=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
