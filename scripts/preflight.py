"""Release gate: run `python scripts/preflight.py` before every push.

Fails (exit 1) if any of these is true:
  * tracked files exceed the size budget
  * more than one branch exists (locally or on origin)
  * a secret, .env, database, node_modules, virtualenv or build folder is tracked
  * gitleaks (when installed) finds a secret anywhere in the git history
  * a commit is authored by anyone other than the project owner
  * a commit message carries co-author or tool attribution lines
  * ruff, mypy (strict, app/) or the test suite fails
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_TRACKED_BYTES = 8 * 1024 * 1024
EXPECTED_AUTHOR = "ShriyaP1966 <shriyapatil1966@gmail.com>"
ALLOWED_REFS = {"refs/heads/main", "refs/remotes/origin/main", "refs/remotes/origin/HEAD"}
FORBIDDEN_PATH = re.compile(
    r"(^|/)(\.env(\.(?!example$)[^/]*)?|node_modules|\.venv|venv|dist|build|__pycache__)(/|$)"
    r"|\.(db|sqlite3?|pem|key|p12|pkl|joblib)$",
    re.IGNORECASE,
)
FORBIDDEN_MESSAGE = re.compile(r"co-authored|claude|generated with", re.IGNORECASE)

failures: list[str] = []


def git(*args: str, check: bool = True) -> str:
    """Run git in the repo and return stdout."""
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=60)
    if check and result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def check(name: str, ok: bool, detail: str = "") -> None:
    """Print a PASS/FAIL line and remember failures."""
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}{(': ' + detail) if detail and not ok else ''}")
    if not ok:
        failures.append(name)


def has_commits() -> bool:
    """True once the repo has at least one commit."""
    return (
        subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT, capture_output=True, timeout=30
        ).returncode
        == 0
    )


def check_readme_badges(pytest_output: str) -> None:
    """The README's test-count and coverage badges must match this run, so they can never drift."""
    passed = re.search(r"(\d+) passed", pytest_output)
    skipped = re.search(r"(\d+) skipped", pytest_output)
    cov = re.search(r"Total coverage: (\d+\.\d+)%", pytest_output)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if skipped:
        print("  [WARN] some tests were skipped; README badge counts not compared (install a browser)")
        return
    if passed:
        n = passed.group(1)
        check(f"README test count matches ({n})", f"tests-{n}%20passing" in readme and f"{n} tests" in readme)
    if cov:
        pct = f"{float(cov.group(1)):.1f}"
        check(f"README coverage matches ({pct}%)", f"coverage-{pct}%25" in readme and f"{pct}%" in readme)


def main() -> int:
    """Run every check and return the exit code."""
    print("Tripwire preflight")

    tracked = [p for p in git("ls-files", "-z").split("\0") if p]
    total = sum((ROOT / p).stat().st_size for p in tracked if (ROOT / p).is_file())
    check("tracked size under 8 MB", total <= MAX_TRACKED_BYTES, f"{total / 1e6:.2f} MB")
    print(f"         tracked files: {len(tracked)}, {total / 1024:.0f} KB")

    bad = [p for p in tracked if FORBIDDEN_PATH.search(p)]
    check("no secrets, env, db, deps or build output tracked", not bad, ", ".join(bad[:10]))

    refs = {r for r in git("for-each-ref", "--format=%(refname)").split() if r.startswith("refs/")}
    refs = {r for r in refs if not r.startswith("refs/tags/")}
    extra = sorted(refs - ALLOWED_REFS)
    check("single local branch: main", not extra, ", ".join(extra))
    current = git("symbolic-ref", "--short", "HEAD", check=False).strip()
    check("on branch main", current == "main", current)

    remote = subprocess.run(
        ["git", "ls-remote", "--heads", "origin"], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    if remote.returncode == 0:
        heads = [line.split("\t")[1] for line in remote.stdout.splitlines() if "\t" in line]
        extra_remote = [h for h in heads if h != "refs/heads/main"]
        check("single remote branch: main", not extra_remote, ", ".join(extra_remote))
    else:
        print("  [WARN] could not reach origin to list remote branches")

    if has_commits():
        authors = set(git("log", "--format=%an <%ae>").splitlines())
        committers = set(git("log", "--format=%cn <%ce>").splitlines())
        check("all commit authors are the owner", authors == {EXPECTED_AUTHOR}, ", ".join(sorted(authors)))
        check("all committers are the owner", committers == {EXPECTED_AUTHOR}, ", ".join(sorted(committers)))
        messages = git("log", "--format=%B")
        hits = [line for line in messages.splitlines() if FORBIDDEN_MESSAGE.search(line)]
        check("no attribution lines in commit messages", not hits, "; ".join(hits[:5]))
    else:
        print("  [INFO] no commits yet, history checks skipped")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # CI runners make no commits and have no user config; the history checks above still apply.
        print("  [INFO] CI run: local git identity check skipped")
    else:
        name = git("config", "user.name", check=False).strip()
        email = git("config", "user.email", check=False).strip()
        configured = f"{name} <{email}>"
        check("git identity configured as owner", configured == EXPECTED_AUTHOR, configured)

    gitleaks = shutil.which("gitleaks")
    if gitleaks:
        leaks = subprocess.run(
            [gitleaks, "git", "--redact", "--no-banner", "."], cwd=ROOT, capture_output=True, text=True
        )
        check("gitleaks: no secrets in git history", leaks.returncode == 0, leaks.stderr.strip()[-400:])
    else:
        print("  [INFO] gitleaks not installed locally; CI scans the full history on every push")

    ruff = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "."], cwd=ROOT, capture_output=True, text=True
    )
    check("ruff clean", ruff.returncode == 0, ruff.stdout.strip()[-800:])

    mypy = subprocess.run([sys.executable, "-m", "mypy"], cwd=ROOT, capture_output=True, text=True)
    check("mypy --strict clean on app/", mypy.returncode == 0, mypy.stdout.strip()[-800:])

    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "--cov", "--cov-report=term"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    out = tests.stdout.strip()
    summary = out.splitlines()[-1] if out else tests.stderr.strip()[-400:]
    check("tests pass", tests.returncode == 0, summary)
    print(f"         pytest: {summary}")
    check_readme_badges(out)

    if failures:
        print(f"\nPREFLIGHT FAILED ({len(failures)}): {', '.join(failures)}")
        return 1
    print("\nPREFLIGHT PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
