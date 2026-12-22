"""Release napari-skopkit to PyPI, if it needs it.

    uv run python bin/release.py           # release it, if it needs it
    uv run python bin/release.py --check   # only say what it would do

Its version in pyproject.toml is compared with the newest on PyPI:

- The same, and nothing it ships has changed since: nothing to do.
- The same, but what it ships has changed: its version goes up one dev
  release (0.1.0.dev0 -> 0.1.0.dev1), committed as "Release napari-skopkit
  <version>", then it is released.
- Newer, so not on PyPI yet -- bumped by an earlier run whose upload failed,
  or by hand: released as it is, without another bump.
- Older than PyPI's: something is off, and it stops.

Releasing it first raises its floors on scikit-ops' packages to the newest
each has on PyPI -- so an install gets today's ops, and environments pinned
to the same scikit-ops -- and refreshes uv.lock; both go in the release
commit. Then it builds, asks, prompts for a PyPI token (each time, and again
if an upload is refused), uploads, tags napari-skopkit-v<version>, and
offers to push.

It will not start from uncommitted changes in what it ships, or from a main
that is behind GitHub's. scikit-ops' own packages are released from
scikit-ops, with its bin/release.py.
"""

import argparse
import getpass
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

from packaging.version import Version

ROOT = Path(__file__).resolve().parent.parent
NAME = "napari-skopkit"

#: What of the repo the package ships; changes elsewhere need no release.
SHIPS = ["src/napari_skopkit", "pyproject.toml", "README-pypi.md"]

#: scikit-ops' packages, whose floors move up to PyPI's newest on a release.
UPSTREAM = ["opspec", "ophelper", "oprunner", "scikit-ops"]


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout.strip()


def pyproject():
    return ROOT / "pyproject.toml"


def version_of():
    with open(pyproject(), "rb") as f:
        return tomllib.load(f)["project"]["version"]


def on_pypi(name):
    """Every version of *name* PyPI has, with when it was first uploaded."""
    try:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=30) as r:
            releases = json.load(r)["releases"]
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return {}
        raise
    return {version: min((f["upload_time_iso_8601"] for f in files), default=None)
            for version, files in releases.items()}


def newest(name):
    versions = on_pypi(name)
    return max(versions, key=Version) if versions else None


def released_at(version, uploaded):
    """The commit *version* was released from: its tag, or failing that (early
    releases were not tagged), main as it was when PyPI got the upload."""
    tag = f"{NAME}-v{version}"
    if git("tag", "--list", tag):
        return tag
    return git("rev-list", "-1", f"--before={uploaded}", "HEAD")


def next_dev(version):
    """0.1.0.dev4 -> 0.1.0.dev5; None for a version that is not a dev release."""
    v = Version(version)
    return f"{v.base_version}.dev{v.dev + 1}" if v.is_devrelease else None


def set_version(old, new):
    path = pyproject()
    path.write_text(path.read_text().replace(f'version = "{old}"', f'version = "{new}"', 1))


def raise_floors():
    """Raises the floors on scikit-ops' packages to PyPI's newest; what it raised."""
    path = pyproject()
    text = path.read_text()
    raised = []
    for name in UPSTREAM:
        pattern = re.compile(rf'(["\']{re.escape(name)}>=)([^,"\';\s]+)')
        match = pattern.search(text)
        latest = newest(name) if match else None
        if latest and Version(latest) > Version(match.group(2)):
            text = pattern.sub(rf"\g<1>{latest}", text, count=1)
            raised.append(f"{name}>={latest}")
    path.write_text(text)
    return raised


def refresh_lock():
    """Runs `uv lock`; whether uv.lock now differs from what is committed."""
    subprocess.run(["uv", "lock"], cwd=ROOT, check=True, capture_output=True)
    return subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "uv.lock"],
                          cwd=ROOT).returncode != 0


def build_and_upload(version):
    """True once uploaded; False if the user said no."""
    with tempfile.TemporaryDirectory() as out:
        subprocess.run(["uv", "build", "--no-sources", "--out-dir", out, str(ROOT)],
                       check=True, capture_output=True)
        files = sorted(str(p) for p in Path(out).iterdir())
        for f in files:
            print(f"  built {Path(f).name}")
        if input(f"  Upload {NAME} {version} to PyPI? [y/N] ").strip().lower() != "y":
            return False
        while True:
            token = getpass.getpass(f"  PyPI token for {NAME}: ")
            env = dict(os.environ, UV_PUBLISH_TOKEN=token)
            if subprocess.run(["uv", "publish", *files], env=env).returncode == 0:
                return True
            if input("  The upload failed. Try another token? [y/N] ").strip().lower() != "y":
                raise SystemExit(f"Stopped. {NAME} {version} is committed but not on PyPI; "
                                 "the next run uploads it without bumping it again.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only say what it would do")
    check_only = parser.parse_args().check

    git("fetch", "-q", "origin")
    if int(git("rev-list", "--count", "HEAD..origin/main")):
        raise SystemExit("main is behind GitHub's: pull first.")
    dirty = git("status", "--porcelain", "--", *SHIPS)
    if dirty and not check_only:
        raise SystemExit(f"Uncommitted changes in what it ships:\n{dirty}")

    version = version_of()
    pypi = on_pypi(NAME)
    latest = max(pypi, key=Version) if pypi else None
    print(f"{NAME} {version} (newest on PyPI: {latest or 'none'})")

    if latest and Version(version) < Version(latest):
        raise SystemExit(f"  {version} is older than PyPI's {latest}: sort that out by hand.")

    if version in pypi:
        base = released_at(version, pypi[version])
        changes = git("log", "--format=%h %s", f"{base}..HEAD", "--", *SHIPS)
        if not changes:
            print("  unchanged since it was released: nothing to do")
            return
        print("\n".join("    " + line for line in changes.splitlines()))
        bumped = next_dev(version)
        if bumped is None:
            raise SystemExit(f"  changed, but {version} is not a dev release: choose its "
                             "next version by hand.")
        print(f"  changed since {version}: goes up to {bumped}")
        if check_only:
            return
        set_version(version, bumped)
        version = bumped
        reason = f"Release {NAME} {version}"
    else:
        print("  not on PyPI yet: released as it is")
        if check_only:
            return
        reason = None

    raised = raise_floors()
    if raised:
        print(f"  needs {', '.join(raised)}")
    locked = refresh_lock()
    if reason or raised or locked:
        git("add", str(pyproject()), *(["uv.lock"] if locked else []))
        message = (reason or (f"Raise {NAME}'s floors" if raised else None)
                   or "Refresh uv.lock")
        if raised:
            message += f"\n\nNeeds {', '.join(raised)}, the newest on PyPI."
        git("commit", "-q", "-m", message)

    if not build_and_upload(version):
        raise SystemExit(f"Stopped before uploading {NAME} {version}; it is committed, "
                         "and the next run releases it without bumping it again.")
    tag = f"{NAME}-v{version}"
    git("tag", tag)
    print(f"  uploaded, and tagged {tag}")
    if input("\nPush the release commit and tag to GitHub? [y/N] ").strip().lower() == "y":
        subprocess.run(["git", "push", "origin", "main", tag], cwd=ROOT, check=True)


if __name__ == "__main__":
    sys.exit(main())
