"""Pytest fixtures local to ``python/tests/cli`` (no helper imports from conftest)."""
import pytest


@pytest.fixture(autouse=True)
def _cli_no_bytecode_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure spawned child interpreters never write ``__pycache__`` into any tree."""
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
