"""Her PRs, from GitHub through `gh`: how many she's merged today, for the
status line's progress bar, and which ones a focus session worked on.

The count is her PRs merged since local midnight, in every repo.
A PR in one of HALF_WEIGHT_REPOS counts as half: Bod changes are small and
she tests them by using them, the same rule pick-up-ticket uses.
"""

import json
import os
import subprocess
from datetime import datetime, timedelta, timezone

# Repos whose PRs count as half a PR.
HALF_WEIGHT_REPOS = {"claude-bod"}
# The gh command; tests point it somewhere that doesn't exist so they never
# reach GitHub.
GH = os.environ.get("BOD_GH") or "gh"
# Long enough for a slow network, short enough that a tick never hangs.
GH_TIMEOUT_SECONDS = 15


def weight(repo_name):
    return 0.5 if repo_name in HALF_WEIGHT_REPOS else 1


def count(prs, midnight):
    """Today's weighted count from `gh search prs` results."""
    return sum(
        weight(pr["repository"]["name"])
        for pr in prs
        if pr.get("closedAt") and parse(pr["closedAt"]) >= midnight
    )


def parse(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def merged_today(now):
    """Today's weighted count, or None when `gh` can't say (not installed,
    not logged in, offline): a missing bar beats a broken tick."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    # `merged:>=` compares in UTC, so search from a day early and cut at
    # local midnight here.
    since = (midnight - timedelta(days=1)).date().isoformat()
    try:
        prs = search(["--merged"], "repository,closedAt", f"merged:>={since}")
        return None if prs is None else count(prs, midnight)
    except (ValueError, KeyError, TypeError):
        return None


def search(filters, fields, query):
    """Her PRs that match, or None when `gh` can't say."""
    try:
        found = subprocess.run(
            [GH, "search", "prs", "--author", "@me", *filters, "--limit", "100", "--json", fields, "--", query],
            capture_output=True, text=True, timeout=GH_TIMEOUT_SECONDS,
        )
        return json.loads(found.stdout) if found.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def worked_on(started, ended):
    """The PRs worked on between the two times: merged then, or still open and
    changed since it started. Merged first, each as {title, url, merged}. []
    when there are none or `gh` can't say."""
    since = started.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prs = search([], "title,url,state,closedAt", f"updated:>={since}") or []
    merged = [pr for pr in prs if pr["state"] == "merged" and started <= parse(pr["closedAt"]) <= ended]
    in_progress = [pr for pr in prs if pr["state"] == "open"]
    return [
        {"title": pr["title"], "url": pr["url"], "merged": pr["state"] == "merged"}
        for pr in sorted(merged, key=lambda pr: pr["closedAt"]) + in_progress
    ]
