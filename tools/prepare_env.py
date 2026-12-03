#!/usr/bin/env python3
"""Prepare a reusable work dir for one task: src snapshot + venv.

Usage: python3 tools/prepare_env.py data/tasks/werkzeug-3129.json [--work work/werkzeug-3129]
"""

import argparse
import json
import pathlib
import shutil
import sys
import tarfile

from validate_task import REPOS, download, extract, run as sh

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("task")
    ap.add_argument("--work", default=None)
    args = ap.parse_args()

    task = json.loads(pathlib.Path(args.task).read_text())
    repo = task["repo"]
    if repo not in REPOS:
        sys.exit("no env recipe for " + repo)

    work = (pathlib.Path(args.work) if args.work else ROOT / "work" / task["id"]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    tgz = work / "src.tgz"
    src = work / "src"

    if not tgz.exists() or tgz.stat().st_size < 1000:
        print("download", repo, task["base_commit"][:8])
        download(repo, task["base_commit"], tgz)

    if src.exists():
        shutil.rmtree(src)
    src.mkdir()
    extract(tgz, src)

    venv = work / ".venv"
    if not (venv / "bin" / "python").exists():
        r = sh(["uv", "venv", str(venv), "--python", REPOS[repo]["python"]], work)
        if r.returncode:
            sys.exit(r.stderr)

    r = sh(["uv", "pip", "install", "-q"] + REPOS[repo]["install"], src, timeout=900,
           env={"VIRTUAL_ENV": str(venv)})
    if r.returncode:
        print("online install failed, retrying offline")
        r = sh(["uv", "pip", "install", "--offline", "-q"] + REPOS[repo]["install"], src,
               timeout=300, env={"VIRTUAL_ENV": str(venv)})
        if r.returncode:
            sys.exit("install failed:\n" + r.stdout + r.stderr)
    print("ready", work)


if __name__ == "__main__":
    main()
