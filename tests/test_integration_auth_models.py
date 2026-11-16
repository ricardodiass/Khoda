from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import Base
from app.modules.integration_auth.models import (
    IntegrationClient,
    IntegrationCredential,
    IntegrationCredentialScope,
)


@pytest.fixture
def db_engine():
    engine = create_engine("sqlite:///:memory:")
    event.listen(
        engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON")
    )
    Base.metadata.create_all(
        engine,
        tables=[
            IntegrationClient.__table__,
            IntegrationCredential.__table__,
            IntegrationCredentialScope.__table__,
        ],
    )
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
    yield engine
    engine.dispose()


def client(code: str = "warehouse") -> IntegrationClient:
    return IntegrationClient(code=code, name="Warehouse")


def credential(client_id, *, expires_at=None, **kwargs) -> IntegrationCredential:
    created = datetime.now(UTC).replace(tzinfo=None)
    return IntegrationCredential(
        integration_client_id=client_id,
        key_id=kwargs.pop("key_id", "key-1"),
        secret_hash=kwargs.pop("secret_hash", b"h" * 32),
        pepper_version=kwargs.pop("pepper_version", "v1"),
        label="test",
        created_at=created,
        expires_at=expires_at or created + timedelta(days=1),
        **kwargs,
    )


def test_models_are_registered_with_uuid_relationships(db_engine) -> None:
    assert {
        "integration_clients",
        "integration_credentials",
        "integration_credential_scopes",
    } <= set(Base.metadata.tables)
    with Session(db_engine) as session:
        integration = client()
        session.add(integration)
        session.flush()
        cred = credential(integration.id)
        cred.scopes.append(IntegrationCredentialScope(scope="orders:read"))
        session.add(cred)
        session.flush()
        assert isinstance(integration.id, type(uuid4()))
        assert cred.client is integration
        assert cred.scopes[0].credential is cred


def test_unique_client_key_id_and_scope_constraints(db_engine) -> None:
    with Session(db_engine) as session:
        integration = client()
        session.add(integration)
        session.flush()
        session.add(client())
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    with Session(db_engine) as session:
        integration = client()
        session.add(integration)
        session.flush()
        session.add_all([credential(integration.id), credential(integration.id)])
        with pytest.raises(IntegrityError):
            session.flush()


def test_duplicate_credential_scope_is_rejected(db_engine) -> None:
    with Session(db_engine) as session:
        integration = client()
        session.add(integration)
        session.flush()
        cred = credential(integration.id)
        session.add(cred)
        session.flush()
        session.add(
            IntegrationCredentialScope(
                credential_id=cred.id,
                scope="orders:read",
            )
        )
        session.flush()
        session.add(
            IntegrationCredentialScope(
                credential_id=cred.id,
                scope="orders:read",
            )
        )
        with pytest.raises(IntegrityError):
            session.flush()


@pytest.mark.parametrize(
    "values",
    [
        {"secret_hash": b"short"},
        {"expires_at": datetime(2000, 1, 1)},
        {"revoked_at": datetime(2000, 1, 1)},
    ],
)
def test_credential_integrity_constraints(db_engine, values) -> None:
    with Session(db_engine) as session:
        integration = client()
        session.add(integration)
        session.flush()
        session.add(credential(integration.id, **values))
        with pytest.raises(IntegrityError):
            session.flush()


@pytest.mark.parametrize("code", ["Upper", " padded "])
def test_client_code_normalization_constraints(db_engine, code) -> None:
    with Session(db_engine) as session:
        session.add(client(code))
        with pytest.raises(IntegrityError):
            session.flush()


def test_client_code_cannot_be_empty_or_whitespace(db_engine) -> None:
    with Session(db_engine) as session:
        for code in ("", "   "):
            session.add(client(code))
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()


@pytest.mark.parametrize(
    "values", [{"key_id": ""}, {"pepper_version": ""}, {"pepper_version": "  v1  "}]
)
def test_credential_identifiers_cannot_be_empty_or_noncanonical(
    db_engine, values
) -> None:
    with Session(db_engine) as session:
        integration = client()
        session.add(integration)
        session.flush()
        session.add(credential(integration.id, **values))
        with pytest.raises(IntegrityError):
            session.flush()


@pytest.mark.parametrize("scope", ["", "read ", "Read"])
def test_scope_normalization_constraints(db_engine, scope) -> None:
    with Session(db_engine) as session:
        integration = client()
        session.add(integration)
        session.flush()
        cred = credential(integration.id)
        cred.scopes.append(IntegrationCredentialScope(scope=scope))
        session.add(cred)
        with pytest.raises(IntegrityError):
            session.flush()


def test_delete_restricts_clients_and_cascades_credential_scopes(db_engine) -> None:
    from sqlalchemy import delete

    with Session(db_engine) as session:
        integration = client()
        session.add(integration)
        session.flush()
        cred = credential(integration.id)
        cred.scopes.append(IntegrationCredentialScope(scope="orders:read"))
        session.add(cred)
        session.commit()
        credential_id = cred.id

        with pytest.raises(IntegrityError):
            session.execute(
                delete(IntegrationClient).where(IntegrationClient.id == integration.id)
            )
        session.rollback()

        session.execute(
            delete(IntegrationCredential).where(
                IntegrationCredential.id == credential_id
            )
        )
        assert session.scalar(select(IntegrationCredentialScope)) is None


def test_m2m_settings_validation_and_secret_redaction() -> None:
    from pydantic import SecretStr, ValidationError

    from app.core.config import Settings

    common = {"database_url": "sqlite://"}
    valid = Settings(
        **common,
        m2m_pepper_keys={"v1": "a" * 64},
        m2m_current_pepper_version="v1",
    )
    assert isinstance(valid.m2m_pepper_keys["v1"], SecretStr)
    assert "a" * 64 not in repr(valid)
    assert "**********" in repr(valid.m2m_pepper_keys["v1"])
    Settings(**common)
    Settings(
        **common,
        environment="production",
        m2m_pepper_keys={"v1": "a" * 64},
        m2m_current_pepper_version="v1",
    )

    invalid = [
        {"environment": "production"},
        {"m2m_pepper_keys": {"v1": "x" * 64}, "m2m_current_pepper_version": "v2"},
        {"m2m_pepper_keys": {"v1": "not-hex"}, "m2m_current_pepper_version": "v1"},
        {
            "m2m_pepper_keys": {"v1": "b" * 64},
            "m2m_current_pepper_version": "v1",
            "csrf_secret_key": "b" * 64,
        },
    ]
    for overrides in invalid:
        with pytest.raises(ValidationError):
            Settings(**common, **overrides)
