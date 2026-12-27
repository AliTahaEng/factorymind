"""Test fixtures for API service."""
import os

import pytest
from confluent_kafka import Producer
from httpx import ASGITransport, AsyncClient

from api_service import container as _container_module
from api_service.config import Settings
from api_service.container import ServiceContainer
from api_service.interfaces.i_token_store import ITokenStore
from api_service.main import create_app
from api_service.models.db_models import Base, User
from api_service.services.auth_service import AuthService

# The S3 client wants credentials even where a test answers for it
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")


@pytest.fixture(autouse=True)
def reset_container():
    _container_module._container = None
    yield
    _container_module._container = None


class MemoryTokenStore(ITokenStore):
    def __init__(self):
        self._tokens = set()

    async def blacklist(self, token: str, ttl_seconds: int) -> None:
        self._tokens.add(token)

    async def is_blacklisted(self, token: str) -> bool:
        return token in self._tokens


@pytest.fixture
async def container(tmp_path, reset_container):
    """The real container over a fresh database: SQLite, or the empty Postgres in TEST_DATABASE_URL."""
    settings = Settings(
        database_url=os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path}/test.db",
        jwt_secret_key="test-secret-key-that-is-long-enough",
    )
    container = ServiceContainer(settings)
    container.auth_service = AuthService(settings, MemoryTokenStore())
    async with container._engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    _container_module._container = container
    yield container
    await container._engine.dispose()


@pytest.fixture
def broker(container):
    """The mock broker that ships inside librdkafka."""
    producer = Producer({"test.mock.num.brokers": "1", "bootstrap.servers": "unused"})
    address = next(iter(producer.list_topics(timeout=5).brokers.values()))
    container.settings.kafka_bootstrap_servers = f"{address.host}:{address.port}"
    yield producer


@pytest.fixture
async def client(container):
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as ac:
        yield ac


@pytest.fixture
def sign_in(container):
    """Create a user with a role and return the headers of a signed-in request."""
    async def _sign_in(role: str = "admin", password: str = "correct-horse") -> dict[str, str]:
        async with container.session_factory() as session:
            user = User(
                username=role, role=role, hashed_password=container.auth_service.hash_password(password)
            )
            session.add(user)
            await session.commit()
        token, _ = container.auth_service.create_access_token(str(user.id), role)
        return {"Authorization": f"Bearer {token}"}
    return _sign_in
