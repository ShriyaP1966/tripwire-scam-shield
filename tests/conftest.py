import pytest
from fastapi.testclient import TestClient

from app.engine import analyzer
from app.engine.knowledge import get_knowledge
from app.main import app
from app.schemas import AnalyzeRequest


@pytest.fixture(scope="session")
def kb():
    return get_knowledge()


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


def run(text: str, **kw):
    """Analyse without the result cache, so every call recomputes."""
    req = AnalyzeRequest(text=text, **kw)
    kb = get_knowledge()
    ctx = analyzer.resolve_context(kb, req.context.model_dump())
    return analyzer._analyse(kb, req, ctx)


@pytest.fixture
def analyse():
    return run
