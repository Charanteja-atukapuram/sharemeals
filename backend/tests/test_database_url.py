import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    ("database_url", "expected"),
    [
        ("postgres://user:pass@host:5432/sharemeal", "postgresql+psycopg://user:pass@host:5432/sharemeal"),
        ("postgresql://user:pass@host:5432/sharemeal", "postgresql+psycopg://user:pass@host:5432/sharemeal"),
        ("postgresql+psycopg://user:pass@host:5432/sharemeal", "postgresql+psycopg://user:pass@host:5432/sharemeal"),
        ("sqlite:///./sharemeal.db", "sqlite:///./sharemeal.db"),
    ],
)
def test_database_urls_use_the_installed_postgres_driver(database_url, expected):
    assert Settings(database_url=database_url).sqlalchemy_database_url == expected
