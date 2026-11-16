import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings


def test_development_can_start_without_m2m_pepper() -> None:
    settings = Settings(database_url="sqlite://", environment="development")

    assert settings.m2m_pepper_keys is None
    assert settings.m2m_current_pepper_version is None


def test_production_requires_pepper_keyring_and_current_version() -> None:
    with pytest.raises(ValidationError, match="both required in production"):
        Settings(database_url="sqlite://", environment="production")


@pytest.mark.parametrize("version", ["", "V1", " v1", "v1 ", "v.1", "-v1"])
def test_pepper_versions_must_be_canonical(version: str) -> None:
    with pytest.raises(ValidationError):
        Settings(
            database_url="sqlite://",
            m2m_pepper_keys={version: "a" * 64},
            m2m_current_pepper_version=version,
        )


def test_keyring_validates_keys_and_current_version() -> None:
    with pytest.raises(ValidationError):
        Settings(
            database_url="sqlite://",
            m2m_pepper_keys={"v1": "not-hex"},
            m2m_current_pepper_version="v1",
        )

    with pytest.raises(ValidationError):
        Settings(
            database_url="sqlite://",
            m2m_pepper_keys={"v1": "a" * 64},
            m2m_current_pepper_version="v2",
        )


def test_pepper_secrets_and_csrf_secret_are_redacted_and_distinct() -> None:
    secret = "a" * 64
    settings = Settings(
        database_url="sqlite://",
        m2m_pepper_keys={"v1": secret},
        m2m_current_pepper_version="v1",
        csrf_secret_key="b" * 64,
    )
    assert isinstance(settings.csrf_secret_key, SecretStr)
    assert secret not in repr(settings)

    with pytest.raises(ValidationError):
        Settings(
            database_url="sqlite://",
            m2m_pepper_keys={"v1": secret},
            m2m_current_pepper_version="v1",
            csrf_secret_key=secret,
        )
