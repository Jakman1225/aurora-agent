"""Check the existing public distribution record before either package index is used."""
from __future__ import annotations

import os
from pathlib import Path
import runpy
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def check(text: str, version: str, ref: str) -> None:
    expected = {
        "Package": "aurora-agent",
        "Approved version": version,
        "Approved release tag": "v" + version,
        "License": "Apache License, Version 2.0 (SPDX: Apache-2.0)",
    }
    if ref != "refs/tags/v" + version:
        raise ValueError("The workflow must run on the exact release tag")
    for field, value in expected.items():
        matches = [line for line in text.splitlines() if line.strip().startswith(field + ":")]
        if matches != [f"{field}: {value}"]:
            raise ValueError(f"Approval missing, ambiguous or mismatched for {field} ({version})")


if __name__ == "__main__":
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    if project["name"] != "aurora-agent" or project["license"] != "Apache-2.0":
        raise SystemExit("Package or license changed")
    version = runpy.run_path(str(ROOT / "src/aurora_agent/_version.py"))["__version__"]
    try:
        check((ROOT / "DISTRIBUTION_APPROVAL.txt").read_text("utf-8"),
              version, os.environ["GITHUB_REF"])
    except (ValueError, KeyError) as error:
        raise SystemExit(str(error)) from None
