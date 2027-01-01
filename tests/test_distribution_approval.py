import runpy
from pathlib import Path

import pytest

check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/check_distribution_approval.py"))["check"]
RECORD = """Package: aurora-agent
Approved version: 1.2.3
Approved release tag: v1.2.3
License: Apache License, Version 2.0 (SPDX: Apache-2.0)
"""


def test_approved_tag():
    check(RECORD, "1.2.3", "refs/tags/v1.2.3")


@pytest.mark.parametrize("record,version,ref", [
    (RECORD, "1.2.4", "refs/tags/v1.2.4"),
    (RECORD, "1.2.3", "refs/heads/main"),
    (RECORD + "Approved version: 1.2.3", "1.2.3", "refs/tags/v1.2.3"),
    (RECORD.replace("v1.2.3", "v1.2.2"), "1.2.3", "refs/tags/v1.2.3"),
    (RECORD.replace("aurora-agent", "other"), "1.2.3", "refs/tags/v1.2.3"),
])
def test_denied_release(record, version, ref):
    with pytest.raises(ValueError):
        check(record, version, ref)
