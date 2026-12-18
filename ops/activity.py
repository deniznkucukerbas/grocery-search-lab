"""Synthetic team activity coupled to the candidate checkout and branch diff."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode()


def release():
    for ref in ("refs/heads/release/142", "refs/remotes/origin/release/142"):
        if subprocess.run(["git", "show-ref", "--verify", "-q", ref], cwd=ROOT).returncode == 0:
            return ref
    raise ValueError("Missing release/142. Restore the release branch.")


def proposal_diff():
    return git("diff", "lab-base", release(), "--", "grocery/release.go", "grocery/release_test.go")


def assess(paths, teammate_active=True):
    changed = set()
    for path in paths:
        normalized = (ROOT / path).resolve()
        if not normalized.is_relative_to(ROOT):
            raise ValueError("Use repository-relative paths")
        changed.add(normalized.relative_to(ROOT).as_posix())
    work = [
        dict(
            id=142,
            team="Grocery relevance",
            files=["grocery/release.go", "grocery/release_test.go"],
        )
    ]
    if teammate_active:
        work.append(dict(id=157, team="Search reliability", files=["grocery/search.go"]))
    conflicts = [
        dict(id=item["id"], team=item["team"], files=sorted(changed.intersection(item["files"])))
        for item in work
        if changed.intersection(item["files"])
    ]
    return dict(
        source="Simulated open changes",
        open=work,
        checked=sorted(changed),
        overlap=conflicts,
        advice="Coordinate with the owner first"
        if conflicts
        else "No overlapping edits in the fixture",
    )


def checkout(teammate_active=True):
    ref = release()
    # A checkout of main does not yet carry the proposed change.
    base = (
        ref
        if subprocess.run(["git", "merge-base", "--is-ancestor", ref, "HEAD"], cwd=ROOT).returncode
        == 0
        else "HEAD"
    )
    paths = git("diff", "--name-only", "-z", base, "--", "bleve", "grocery").split("\0")
    paths += git(
        "ls-files", "--others", "--exclude-standard", "-z", "--", "bleve", "grocery"
    ).split("\0")
    if base == "HEAD":
        paths += git("diff", "--name-only", "-z", "main...HEAD", "--", "bleve", "grocery").split(
            "\0"
        )
    return assess([p for p in paths if p], teammate_active)
