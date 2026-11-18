import pytest
from fastapi.testclient import TestClient

from app.clock import reset_clock
from app.main import app


@pytest.fixture(autouse=True)
def clean_clock():
    reset_clock()
    yield
    reset_clock()


@pytest.fixture
def client():
    return TestClient(app, base_url="https://testserver")
