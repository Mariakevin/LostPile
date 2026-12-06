"""Fail CI when Linux package or module version metadata drifts from pyproject.toml."""

from __future__ import annotations

import os
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = project["project"]["version"]
    release_tag = os.environ.get("GITHUB_REF_NAME", "")
    expected = {
        "Package __version__": (
            ROOT / "ledgepill/__init__.py",
            r'^\s*__version__\s*=\s*"([^"]+)"',
        ),
        "Arch PKGBUILD pkgver": (
            ROOT / "packaging/PKGBUILD",
            r"^\s*pkgver\s*=\s*([^\s#]+)",
        ),
        "RPM spec Version": (
            ROOT / "packaging/ledge-pill.spec",
            r"^\s*Version:\s*([^\s]+)",
        ),
    }

    errors: list[str] = []
    for name, (path, pattern) in expected.items():
        match = re.search(pattern, path.read_text(encoding="utf-8"), re.MULTILINE)
        actual = match.group(1) if match else "missing"
        if actual != version:
            errors.append(f"{name}: expected {version}, got {actual}")

    if release_tag.startswith("v") and release_tag[1:] != version:
        errors.append(
            f"release tag {release_tag} does not match project version {version}"
        )

    if errors:
        print("Version check failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(f"Versions agree with pyproject.toml: {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
