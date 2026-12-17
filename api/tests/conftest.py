import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def no_live_model(monkeypatch):
    """Tests never spend model calls; the ones that need a key set a fake one themselves."""
    import app  # noqa: F401  (loads .env first)
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
