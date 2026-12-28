import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.common import DATA, load_json  # noqa: E402
from tools.style import profile  # noqa: E402


@pytest.fixture(scope="session")
def style():
    return profile([f.read_text() for f in sorted((DATA / "style_samples").glob("*.md"))])


@pytest.fixture(scope="session")
def facts():
    return load_json("facts.json")


@pytest.fixture(scope="session")
def brand():
    return load_json("brand.json")
