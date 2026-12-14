import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sifarnik.matcher import Matcher  # noqa: E402
from sifarnik.sifarnik import ucitaj  # noqa: E402


@pytest.fixture(scope="session")
def m():
    """Jedan matcher za sve testove (šifarnik se učita jednom)."""
    return Matcher(ucitaj())
