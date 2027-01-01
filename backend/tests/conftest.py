"""Test setup: a separate `golden_test` database, a known city key, and an HTTP client."""

import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://golden:golden@localhost:55432/golden_test"
)
os.environ["CITY_KEY"] = "test-key-for-unit-tests"
os.environ["CITY_URL"] = "http://city.invalid"
os.environ.pop("EVAL_CITY_KEY", None)

import httpx
import pytest
from sqlalchemy import text

from app.config import get_settings
from app.db import dispose_engine, get_engine
from app.main import create_app
from app.models import Base

get_settings.cache_clear()
CITY_KEY = os.environ["CITY_KEY"]
AUTH = {"Authorization": f"Bearer {CITY_KEY}"}


@pytest.fixture(scope="session", autouse=True)
async def schema():
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    yield
    await dispose_engine()


@pytest.fixture(autouse=True)
async def clean_tables():
    yield
    names = ", ".join(table.name for table in reversed(Base.metadata.sorted_tables))
    async with get_engine().begin() as connection:
        await connection.execute(text(f"TRUNCATE {names} CASCADE"))


@pytest.fixture
async def client():
    # The app is used without its lifespan, so no background worker runs during these tests.
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
