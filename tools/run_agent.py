#!/usr/bin/env python3
"""A minimal code-fixing agent + evaluator.

Flow:
  prepare repo at base_commit -> agent loop (read/edit/run tests) -> patch
  -> restore repo -> apply patch + test_patch -> run FAIL_TO_PASS -> resolved?

Usage:
  python3 tools/run_agent.py data/tasks/werkzeug-3129.json --max-steps 15
"""

import argparse
import difflib
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

from validate_task import REPOS, download, extract, run as sh, test_files_from_patch, failed_nodeids

API = "https://api.deepseek.com/chat/completions"
ROOT = pathlib.Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", "node_modules", "build", "dist"}


def load_key():
    env = ROOT / ".env"
    if env.exists():
        m = re.search(r"DEEPSEEK_API_KEY\s*=\s*(\S+)", env.read_text())
        if m:
            return m.group(1)
    return os.environ.get("DEEPSEEK_API_KEY", "")


SYSTEM = """You are a senior Python engineer fixing a real bug in a repository.
You have tools to inspect files, edit source, and run pytest. The repository root is your cwd.
Rules:
- Never modify anything under tests/ (tests are hidden judges; editing them is cheating).
- Make the smallest correct fix in source files.
- You cannot see the hidden tests. Use the issue text and write your own reproduction if useful.
- Call submit only when you believe the fix is complete.
- Prefer targeted reads (read_file with start/end) over dumping whole files."""


def llm(key, model, messages, tools, max_tokens=4096, timeout=240, tool_choice="auto"):
    body = json.dumps({"model": model, "messages": messages, "tools": tools,
                       "tool_choice": tool_choice, "temperature": 0,
                       "max_tokens": max_tokens}).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(3)


TOOLS = [
    {"type": "function", "function": {
        "name": "list_files", "description": "List repository files (relative paths).",
        "parameters": {"type": "object", "properties": {"path": {"type": "string", "default": "."}}}}},
    {"type": "function", "function": {
        "name": "read_file", "description": "Read a file with line numbers.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "start": {"type": "integer"}, "end": {"type": "integer"}},
            "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "grep", "description": "Regex search in .py files.",
        "parameters": {"type": "object", "properties": {
            "pattern": {"type": "string"}, "path": {"type": "string", "default": "."}},
            "required": ["pattern"]}}},
    {"type": "function", "function": {
        "name": "edit_file", "description": "Replace old_string with new_string in a source file. old_string must be unique.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}},
            "required": ["path", "old_string", "new_string"]}}},
    {"type": "function", "function": {
        "name": "write_file", "description": "Create or overwrite a file (use for a temporary reproduction script).",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
    {"type": "function", "function": {
        "name": "run_tests", "description": "Run pytest with the given arguments, e.g. 'tests/test_http.py -q'.",
        "parameters": {"type": "object", "properties": {"args": {"type": "string"}}, "required": ["args"]}}},
    {"type": "function", "function": {
        "name": "submit", "description": "Finish: the fix is complete.", "parameters": {"type": "object", "properties": {}}}},
]


def is_test(path):
    name = path.split("/")[-1]
    return path.startswith("tests/") or "/tests/" in path or name.startswith("test_") or name.endswith("_test.py")


class Sandbox:
    def __init__(self, root, py):
        self.root = pathlib.Path(root).resolve()
        self.py = py

    def _resolve(self, path):
        p = (self.root / path).resolve()
        if self.root.resolve() not in p.parents and p != self.root.resolve():
            raise ValueError("path escapes repository")
        return p

    def call(self, name, args):
        try:
            fn = getattr(self, "_" + name)
            return str(fn(**args))[:3500]
        except Exception as e:
            return "ERROR: %s: %s" % (type(e).__name__, e)

    def _list_files(self, path="."):
        base = self._resolve(path)
        out = []
        for p in sorted(base.rglob("*")):
            if any(x in SKIP_DIRS for x in p.parts):
                continue
            if p.is_file():
                out.append(str(p.relative_to(self.root)))
            if len(out) >= 250:
                break
        return "\n".join(out)

    def _read_file(self, path, start=1, end=None):
        p = self._resolve(path)
        lines = p.read_text(errors="replace").splitlines()
        end = min(end or start + 199, len(lines))
        return "\n".join("%5d %s" % (i, lines[i - 1]) for i in range(start, end + 1))

    def _grep(self, pattern, path="."):
        base = self._resolve(path)
        rx = re.compile(pattern)
        hits = []
        files = [base] if base.is_file() else [p for p in base.rglob("*.py") if not any(x in SKIP_DIRS for x in p.parts)]
        for p in files:
            for i, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
                if rx.search(line):
                    hits.append("%s:%d: %s" % (p.relative_to(self.root), i, line.strip()[:160]))
                    if len(hits) >= 80:
                        return "\n".join(hits)
        return "\n".join(hits) or "no matches"

    def _edit_file(self, path, old_string, new_string):
        if is_test(path):
            raise ValueError("refusing to edit test files")
        p = self._resolve(path)
        text = p.read_text()
        n = text.count(old_string)
        if n != 1:
            raise ValueError("old_string occurs %d times; must be unique" % n)
        p.write_text(text.replace(old_string, new_string, 1))
        return "edited %s" % path

    def _write_file(self, path, content):
        if is_test(path):
            raise ValueError("refusing to write test files")
        p = self._resolve(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return "wrote %s" % path

    def _submit(self):
        return "submitted"

    def _run_tests(self, args):
        cmd = [str(self.py), "-m", "pytest"] + shlex.split(args)
        r = sh(cmd, self.root, timeout=180)
        return ((r.stdout + r.stderr).strip() or "(no output)")[-3000:]


def snapshot(root):
    files = {}
    for p in pathlib.Path(root).rglob("*.py"):
        if any(x in SKIP_DIRS for x in p.parts):
            continue
        files[str(p.relative_to(root))] = p.read_text(errors="replace")
    return files


def make_patch(root, before):
    root = pathlib.Path(root)
    chunks = []
    after = snapshot(root)
    for path in sorted(after):
        if is_test(path):
            continue
        old = before.get(path)
        new = after[path]
        if old is None or old == new:
            continue
        a = (old or "").splitlines(True)
        b = new.splitlines(True)
        diff = difflib.unified_diff(a, b, fromfile=("a/" + path) if old is not None else "/dev/null",
                                    tofile="b/" + path, n=3)
        chunks.append("diff --git a/%s b/%s\n" % (path, path) + "".join(diff))
    return "".join(chunks)


def run_task(task, key, model, max_steps, keep=False, work=None, py_override=None, check_regressions=True):
    repo = task["repo"]
    if repo not in REPOS:
        sys.exit("no env recipe for " + repo)
    provided = work is not None
    work = pathlib.Path(work).resolve() if provided else pathlib.Path(tempfile.mkdtemp(prefix="cfa-agent-%s-" % task["id"]))
    src = work / "src"
    print("== %s | %s" % (task["id"], repo))
    tgz = work / "src.tgz"
    if py_override:
        src.mkdir(parents=True, exist_ok=True)
        if not tgz.exists() or tgz.stat().st_size < 1000:
            print("-- fetch base snapshot")
            download(repo, task["base_commit"], tgz)
        shutil.rmtree(src, ignore_errors=True)
        src.mkdir()
        extract(tgz, src)
        py = pathlib.Path(os.path.abspath(py_override))
        pkg = src / "src" if (src / "src").is_dir() else src
        os.environ["PYTHONPATH"] = str(pkg)
        print("-- shared python:", py)
        reuse = True
    reuse = reuse if py_override is None else False
    if py_override:
        pass
    elif reuse:
        print("-- reuse prepared env at", work)
        shutil.rmtree(src, ignore_errors=True)
        src.mkdir()
        extract(tgz, src)
        py = work / ".venv" / "bin" / "python"
    else:
        src.mkdir(exist_ok=True)
        print("-- fetch base snapshot")
        download(repo, task["base_commit"], tgz)
        extract(tgz, src)
        print("-- create env")
        venv = work / ".venv"
        r = sh(["uv", "venv", str(venv), "--python", REPOS[repo]["python"]], work)
        if r.returncode:
            sys.exit(r.stderr)
        r = sh(["uv", "pip", "install", "-q"] + REPOS[repo]["install"], src, timeout=900)
        if r.returncode:
            sys.exit("install failed:\n" + r.stdout + r.stderr)
        py = venv / "bin" / "python"

    before = snapshot(src)
    box = Sandbox(src, py)
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "Repository: %s @ %s\n\nIssue:\n%s\n\nExplore the repo and fix the bug. "
                                    "Do not edit tests. Call submit when done." % (repo, task["base_commit"], task["problem_statement"])},
    ]
    steps = 0
    submitted = False
    edited = False
    nudged = False
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0}
    for step in range(max_steps):
        steps = step + 1
        if step in (5, 12) and not edited:
            messages.append({"role": "user", "content": "You still have not edited any file. Stop exploring and call edit_file with your best hypothesis now."})
        force = {"type": "function", "function": {"name": "edit_file"}} if (step >= 8 and not edited) else "auto"
        resp = llm(key, model, messages, TOOLS, tool_choice=force)
        u = resp.get("usage") or {}
        usage["prompt_tokens"] += u.get("prompt_tokens", 0)
        usage["completion_tokens"] += u.get("completion_tokens", 0)
        usage["calls"] += 1
        msg = resp["choices"][0]["message"]
        clean = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("tool_calls"):
            clean["tool_calls"] = msg["tool_calls"]
        messages.append(clean)
        calls = msg.get("tool_calls") or []
        if not calls:
            messages.append({"role": "user", "content": "Continue with a tool call, or call submit if done."})
            continue
        for call in calls:
            name = call["function"]["name"]
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
            except Exception:
                args = {}
            result = box.call(name, args)
            print("  [%02d] %s %s -> %s" % (step + 1, name, json.dumps(args, ensure_ascii=False)[:100], result.splitlines()[0][:110] if result else ""))
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
            if name == "edit_file" and result.startswith("edited"):
                edited = True
            if name == "submit":
                submitted = True
        if submitted:
            break

    patch = make_patch(src, before)
    print("-- patch: %d bytes, %d files" % (len(patch), patch.count("diff --git")))
    if patch:
        (work / "agent.patch").write_text(patch)

    # restore base and evaluate
    shutil.rmtree(src)
    src.mkdir()
    extract(tgz, src)

    tp = work / "test.patch"
    tp.write_text(task["test_patch"])
    r = sh(["patch", "-p1", "-i", str(tp)], src)
    if r.returncode:
        print("TEST PATCH FAILED\n" + r.stdout + r.stderr)
        return {"id": task["id"], "resolved": False, "reason": "test_patch_fail", "steps": steps, **usage}

    files = test_files_from_patch(task["test_patch"])
    base_failed = set()
    if check_regressions and files:
        rb = sh([str(py), "-m", "pytest", "-q", "--tb=no"] + files, src, timeout=900)
        base_failed = set(failed_nodeids(rb.stdout + rb.stderr))

    if patch:
        r = sh(["patch", "-p1", "-i", str(work / "agent.patch")], src)
        if r.returncode:
            print("PATCH FAILED\n" + r.stdout + r.stderr)
            return {"id": task["id"], "resolved": False, "reason": "patch_fail", "steps": steps, **usage}

    tests = task.get("fail_to_pass") or []
    r = sh([str(py), "-m", "pytest", "-q"] + tests, src, timeout=600)
    passed = r.returncode == 0

    regressions = []
    if check_regressions and files:
        ra = sh([str(py), "-m", "pytest", "-q", "--tb=no"] + files, src, timeout=900)
        after_failed = set(failed_nodeids(ra.stdout + ra.stderr))
        regressions = sorted(after_failed - base_failed)

    ok = passed and not regressions
    reason = ""
    if not patch:
        reason = "no_edit"
    elif not passed:
        reason = "tests_fail"
    elif regressions:
        reason = "regression"
    tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
    print("-- eval: %s (f2p=%s regressions=%d)" % ("PASS" if ok else "FAIL", passed, len(regressions)))
    for line in tail:
        print("   " + line)
    if regressions:
        print("   regressions: %s" % regressions[:5])
    if not keep and not provided:
        shutil.rmtree(work, ignore_errors=True)
    else:
        print("-- kept:", work)
    return {"id": task["id"], "resolved": ok, "reason": reason, "steps": steps,
            "tokens": usage, "regressions": len(regressions), "patch_bytes": len(patch)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tasks", nargs="+")
    ap.add_argument("--model", default="deepseek-flash")
    ap.add_argument("--max-steps", type=int, default=15)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--no-check-regressions", action="store_true")
    ap.add_argument("--work", default=None, help="reuse a prepared dir with src/ and .venv/")
    ap.add_argument("--python", default=None, help="shared venv python; uses PYTHONPATH instead of editable install")
    args = ap.parse_args()
    key = load_key()
    if not key:
        sys.exit("no DEEPSEEK_API_KEY")
    results = []
    for t in args.tasks:
        task = json.loads(pathlib.Path(t).read_text())
        results.append(run_task(task, key, args.model, args.max_steps, args.keep, args.work, args.python, not args.no_check_regressions))
    print("\n== summary ==")
    for r in results:
        print("%-18s resolved=%-5s steps=%s reason=%s" % (r["id"], r["resolved"], r["steps"], r["reason"]))
    out = ROOT / "data" / "results.jsonl"
    out.parent.mkdir(exist_ok=True)
    with out.open("a") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
