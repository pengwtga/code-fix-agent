#!/usr/bin/env python3
"""Collect candidate code-fix tasks from merged GitHub PRs.

A candidate is a merged PR that changes both source (.py, non-test) and tests.
It is NOT yet a valid task: you must still verify that the changed tests fail at
base_commit and pass after the gold patch. See docs/01-concepts.md.

Usage:
    export GITHUB_TOKEN=ghp_xxx     # strongly recommended (60 req/h without it)
    python3 tools/collect_candidates.py --repo encode/httpx --limit 10
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
RE_FIXES = re.compile(r"(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?)\s*:?\s*#(\d+)", re.I)


def is_test(path):
    parts = path.split("/")
    name = parts[-1]
    return (
        any(p in ("tests", "test", "testing") for p in parts[:-1])
        or name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
    )


def get(url, retries=2):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "cfa-collector"}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as r:
                remaining = r.headers.get("X-RateLimit-Remaining")
                if remaining is not None:
                    get.remaining = int(remaining)
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                reset = e.headers.get("X-RateLimit-Reset")
                when = time.strftime("%H:%M:%S", time.localtime(int(reset))) if reset else "?"
                sys.exit("Rate limited (HTTP %d). Reset at %s. Set GITHUB_TOKEN." % (e.code, when))
            if attempt == retries:
                raise
            time.sleep(2)
        except urllib.error.URLError:
            if attempt == retries:
                raise
            time.sleep(2)


get.remaining = 999


def search_prs(repo, label, title, since):
    q = "repo:%s is:pr is:merged" % repo
    if label:
        q += " label:%s" % label
    if title:
        q += " %s in:title" % title
    if since:
        q += " merged:>=%s" % since
    url = "%s/search/issues?q=%s&per_page=100&sort=updated" % (API, urllib.parse.quote(q))
    data = get(url)
    return data.get("items", []), data.get("total_count", 0)


def candidate(repo, number, with_issue):
    pr = get("%s/repos/%s/pulls/%d" % (API, repo, number))
    if not pr.get("merged_at"):
        return None
    files = get("%s/repos/%s/pulls/%d/files?per_page=100" % (API, repo, number))
    src = [f for f in files if f["filename"].endswith(".py") and not is_test(f["filename"])]
    tst = [f for f in files if is_test(f["filename"])]
    total = sum(f.get("additions", 0) + f.get("deletions", 0) for f in files)
    if not src or not tst or len(files) > 15 or total > 600:
        return None

    issue_nums = []
    for m in RE_FIXES.finditer(pr.get("body") or ""):
        n = int(m.group(1))
        if n not in issue_nums:
            issue_nums.append(n)

    issue_body = None
    if with_issue and issue_nums:
        try:
            issue = get("%s/repos/%s/issues/%d" % (API, repo, issue_nums[0]))
            issue_body = issue.get("body")
        except Exception:
            issue_body = None

    return {
        "id": "%s-%d" % (repo.split("/")[-1], number),
        "repo": repo,
        "pr": number,
        "title": pr["title"],
        "merged_at": pr["merged_at"][:10],
        "base_commit": pr["base"]["sha"],
        "merge_commit": pr.get("merge_commit_sha"),
        "issue_numbers": issue_nums,
        "problem_statement": issue_body,
        "test_files": [f["filename"] for f in tst],
        "source_files": [f["filename"] for f in src],
        "diff_lines": total,
        "files_changed": len(files),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", action="append", required=True, help="owner/name, repeatable")
    ap.add_argument("--label", default="", help="PR label to filter on (optional)")
    ap.add_argument("--title", default="fix", help="word that must appear in the PR title (default: fix)")
    ap.add_argument("--since", default="2023-01-01", help="merged since (YYYY-MM-DD)")
    ap.add_argument("--limit", type=int, default=10, help="max candidates per repo")
    ap.add_argument("--with-issue", action="store_true", help="also fetch the linked issue body")
    ap.add_argument("--out", default="data/candidates")
    args = ap.parse_args()

    if not TOKEN:
        print("! GITHUB_TOKEN not set; unauthenticated limit is 60/hour.", file=sys.stderr)

    os.makedirs(args.out, exist_ok=True)
    all_rows = []
    for repo in args.repo:
        items, total = search_prs(repo, args.label, args.title, args.since)
        print("\n== %s: %d merged PRs matching since %s" % (repo, total, args.since))
        rows = []
        for item in items:
            if len(rows) >= args.limit:
                break
            try:
                row = candidate(repo, item["number"], args.with_issue)
            except Exception as e:  # keep going on a single bad PR
                print("  ! #%s: %s" % (item["number"], e), file=sys.stderr)
                continue
            if row:
                rows.append(row)
                print("  + #%-5d %s  +%d/-  %s" % (
                    row["pr"], row["merged_at"], row["diff_lines"], row["title"][:60]))
                print("      test: %s" % ", ".join(row["test_files"][:3]))
                if row["issue_numbers"]:
                    print("      issue: #%s" % row["issue_numbers"][0])
        all_rows.extend(rows)
        path = os.path.join(args.out, repo.replace("/", "__") + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
        print("  -> %d candidates, saved to %s" % (len(rows), path))

    print("\nTotal candidates: %d (API remaining: %s)" % (len(all_rows), get.remaining))


if __name__ == "__main__":
    main()
