import os
import secrets

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from backend.auth import COOKIE_NAME, hash_token
from backend.database import get_db
from backend.main import app
from backend.models import (
    AdminSession,
    AnalyticsEvent,
    ProfessionalIntroduction,
)
from backend import maintenance
from backend.security import (
    introduction_attempts,
    introduction_deletion_attempts,
)


PUBLIC_ORIGIN = "http://localhost:8000"
ADMIN_ORIGIN = "http://localhost:8001"


@pytest.fixture
def environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DASHBOARD_ORIGIN", ADMIN_ORIGIN)

    url = make_url(os.environ["TEST_DATABASE_URL"])

    assert url.host in {"localhost", "127.0.0.1"}
    assert url.database == "portfoliopulse_test"

    engine = create_engine(url)
    connection = engine.connect()
    transaction = connection.begin()

    TestSession = sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    def override_db():
        with TestSession() as db:
            yield db

    previous = app.dependency_overrides.get(get_db)

    app.dependency_overrides[get_db] = override_db

    monkeypatch.setattr(
        maintenance, "SessionLocal", TestSession
    )

    introduction_attempts.clear()
    introduction_deletion_attempts.clear()

    token = secrets.token_urlsafe(32)

    with TestSession() as db:
        db.add(AdminSession(
            token_hash=hash_token(token),
            expires_at=(
                datetime.now(timezone.utc)
                + timedelta(hours=1)
            ),
        ))
        db.commit()

    try:
        with TestClient(app) as client:
            yield client, TestSession, token

    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous

        introduction_attempts.clear()
        introduction_deletion_attempts.clear()

        transaction.rollback()
        connection.close()
        engine.dispose()


def payload(**overrides):
    return {
        "organization": "Synthetic Example AI",
        "professional_role": "engineer",
        "organization_domain": "example.com",
        "storage_consent": True,
        "consent_version": "1.0",
        **overrides,
    }


def submit(client, **overrides):
    return client.post(
        "/introductions",
        json=payload(**overrides),
        headers={"Origin": PUBLIC_ORIGIN},
    )


def authenticate(client, token):
    client.cookies.set(COOKIE_NAME, token)


def record_event(db_factory, session_id, when=None):
    with db_factory() as db:
        event = AnalyticsEvent(
            session_id=session_id,
            event_type="page_view",
            page_path="/personal-portfolio-saee/",
            device_type="desktop",
            created_at=when or datetime.now(timezone.utc),
        )

        db.add(event)
        db.flush()
        event_id = event.id
        db.commit()

    return event_id


def stored_introduction(db_factory, code):
    with db_factory() as db:
        return db.scalar(
            select(ProfessionalIntroduction).where(
                ProfessionalIntroduction.deletion_token_hash
                == hash_token(code)
            )
        )


def test_standalone_creation(environment):
    client, db_factory, _ = environment

    response = submit(client)

    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"

    receipt = response.json()
    assert receipt["associated_event_count"] == 0

    introduction = stored_introduction(
        db_factory, receipt["deletion_code"]
    )

    assert introduction.organization == "Synthetic Example AI"
    assert introduction.associated_event_ids == []
    assert introduction.association_consented is False
    assert introduction.deletion_token_hash != receipt["deletion_code"]

    assert (
        introduction.expires_at - introduction.created_at
    ) == timedelta(days=30)


def test_captured_events_are_not_extended(environment):
    client, db_factory, token = environment

    session_id = uuid4()

    existing_event = record_event(db_factory, session_id)
    record_event(db_factory, uuid4())

    response = submit(
        client,
        association_consent=True,
        session_id=str(session_id),
    )

    assert response.status_code == 201
    assert response.json()["associated_event_count"] == 1

    introduction = stored_introduction(
        db_factory, response.json()["deletion_code"]
    )

    assert introduction.associated_event_ids == [existing_event]

    # Future event and delayed, backdated event.
    record_event(db_factory, session_id)

    record_event(
        db_factory,
        session_id,
        introduction.created_at - timedelta(seconds=1),
    )

    authenticate(client, token)

    activity = client.get(
        f"/analytics/introductions/{introduction.id}/activity"
    )

    assert activity.status_code == 200

    data = activity.json()

    assert data["captured_event_count"] == 1
    assert data["retained_event_count"] == 1
    assert len(data["events"]) == 1

    assert "session_id" not in data
    assert "associated_event_ids" not in data
    assert "deletion_token_hash" not in activity.text
    assert "deletion_code" not in activity.text


@pytest.mark.parametrize("header", ["Sec-GPC", "DNT"])
def test_privacy_header_prevents_association(
    environment, header
):
    client, db_factory, _ = environment

    session_id = uuid4()
    record_event(db_factory, session_id)

    response = client.post(
        "/introductions",
        json=payload(
            association_consent=True,
            session_id=str(session_id),
        ),
        headers={
            "Origin": PUBLIC_ORIGIN,
            header: "1",
        },
    )

    assert response.status_code == 201
    assert response.json()["associated_event_count"] == 0

    introduction = stored_introduction(
        db_factory, response.json()["deletion_code"]
    )

    assert introduction.associated_event_ids == []


def test_unknown_session_does_not_create_link(environment):
    client, _, _ = environment

    response = submit(
        client,
        association_consent=True,
        session_id=str(uuid4()),
    )

    assert response.status_code == 201
    assert response.json()["associated_event_count"] == 0


def test_no_consent_no_link(environment):
    client, _, _ = environment

    response = submit(client, session_id=str(uuid4()))

    assert response.status_code == 422


def test_validation_does_not_echo_sensitive_input(environment):
    client, _, _ = environment

    sensitive = "private@example.com"

    response = submit(client, organization=sensitive)

    assert response.status_code == 422
    assert sensitive not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_public_origin_required(environment):
    client, _, _ = environment

    response = client.post(
        "/introductions",
        json=payload(),
        headers={"Origin": "https://untrusted.example"},
    )

    assert response.status_code == 403


def test_public_body_limit(environment):
    client, _, _ = environment

    response = client.post(
        "/introductions",
        content="a" * 9000,
        headers={
            "Origin": PUBLIC_ORIGIN,
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 413


def test_private_endpoints_require_authentication(environment):
    client, _, _ = environment

    introduction_id = uuid4()

    responses = [
        client.get("/analytics/introductions"),
        client.get(
            f"/analytics/introductions/{introduction_id}/activity"
        ),
        client.delete(
            f"/analytics/introductions/{introduction_id}",
            headers={"Origin": ADMIN_ORIGIN},
        ),
    ]

    for response in responses:
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"


def test_admin_response_excludes_credentials(environment):
    client, _, token = environment

    receipt = submit(client).json()

    authenticate(client, token)

    response = client.get("/analytics/introductions")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"

    data = response.json()["introductions"]

    assert any(
        row["organization"] == "Synthetic Example AI"
        for row in data
    )

    assert receipt["deletion_code"] not in response.text
    assert "deletion_token_hash" not in response.text
    assert "associated_event_ids" not in response.text

    assert all(
        row["identity_status"] == "self_reported_unverified"
        for row in data
    )


def test_visitor_deletion_is_idempotent(environment):
    client, db_factory, _ = environment

    code = submit(client).json()["deletion_code"]

    for _ in range(2):
        response = client.post(
            "/introductions/delete",
            json={"deletion_code": code},
            headers={"Origin": PUBLIC_ORIGIN},
        )

        assert response.status_code == 204
        assert response.headers["cache-control"] == "no-store"

    assert stored_introduction(db_factory, code) is None


def test_incorrect_deletion_code_cannot_delete(environment):
    client, db_factory, _ = environment

    code = submit(client).json()["deletion_code"]

    response = client.post(
        "/introductions/delete",
        json={"deletion_code": "ppi_" + "a" * 43},
        headers={"Origin": PUBLIC_ORIGIN},
    )

    assert response.status_code == 204
    assert stored_introduction(db_factory, code) is not None


def test_invalid_deletion_code_not_echoed(environment):
    client, _, _ = environment

    invalid = "private-invalid-credential"

    response = client.post(
        "/introductions/delete",
        json={"deletion_code": invalid},
        headers={"Origin": PUBLIC_ORIGIN},
    )

    assert response.status_code == 422
    assert invalid not in response.text


def test_admin_deletion_requires_origin(environment):
    client, db_factory, token = environment

    code = submit(client).json()["deletion_code"]

    introduction = stored_introduction(db_factory, code)

    authenticate(client, token)

    url = f"/analytics/introductions/{introduction.id}"

    assert client.delete(url).status_code == 403

    assert stored_introduction(db_factory, code) is not None

    response = client.delete(
        url,
        headers={"Origin": ADMIN_ORIGIN},
    )

    assert response.status_code == 204
    assert stored_introduction(db_factory, code) is None


def test_expiration_and_physical_cleanup(environment):
    client, db_factory, token = environment

    code = submit(client).json()["deletion_code"]

    introduction = stored_introduction(db_factory, code)

    with db_factory() as db:
        record = db.get(
            ProfessionalIntroduction, introduction.id
        )

        now = datetime.now(timezone.utc)

        record.created_at = now - timedelta(days=31)
        record.expires_at = now - timedelta(days=1)

        db.commit()

    authenticate(client, token)

    response = client.get("/analytics/introductions")

    assert response.status_code == 200

    assert all(
        item["id"] != str(introduction.id)
        for item in response.json()["introductions"]
    )

    assert client.get(
        f"/analytics/introductions/{introduction.id}/activity"
    ).status_code == 404

    assert stored_introduction(db_factory, code) is not None

    maintenance.cleanup()

    assert stored_introduction(db_factory, code) is None


def test_submission_rate_limit(environment):
    client, _, _ = environment

    for _ in range(10):
        assert submit(client).status_code == 201

    response = submit(client)

    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"


def test_deletion_does_not_remove_analytics_events(environment):
    client, db_factory, _ = environment

    session_id = uuid4()
    event_id = record_event(db_factory, session_id)

    receipt = submit(
        client,
        association_consent=True,
        session_id=str(session_id),
    ).json()

    response = client.post(
        "/introductions/delete",
        json={
            "deletion_code": receipt["deletion_code"]
        },
        headers={"Origin": PUBLIC_ORIGIN},
    )

    assert response.status_code == 204

    with db_factory() as db:
        assert db.get(AnalyticsEvent, event_id) is not None


def test_visitor_deletion_requires_origin(environment):
    client, db_factory, _ = environment

    code = submit(client).json()["deletion_code"]

    response = client.post(
        "/introductions/delete",
        json={"deletion_code": code},
        headers={"Origin": "https://untrusted.example"},
    )

    assert response.status_code == 403
    assert stored_introduction(db_factory, code) is not None


def test_deletion_rate_limit(environment):
    client, _, _ = environment

    for _ in range(30):
        response = client.post(
            "/introductions/delete",
            json={"deletion_code": "ppi_" + "a" * 43},
            headers={"Origin": PUBLIC_ORIGIN},
        )

        assert response.status_code == 204

    response = client.post(
        "/introductions/delete",
        json={"deletion_code": "ppi_" + "a" * 43},
        headers={"Origin": PUBLIC_ORIGIN},
    )

    assert response.status_code == 429


def test_association_is_bounded(environment):
    client, db_factory, _ = environment

    session_id = uuid4()
    now = datetime.now(timezone.utc)

    with db_factory() as db:
        db.add_all([
            AnalyticsEvent(
                session_id=session_id,
                event_type="page_view",
                page_path="/personal-portfolio-saee/",
                device_type="desktop",
                created_at=now - timedelta(seconds=600-i),
            )
            for i in range(501)
        ])

        db.commit()

    response = submit(
        client,
        association_consent=True,
        session_id=str(session_id),
    )

    assert response.status_code == 201
    assert response.json()["associated_event_count"] == 500


def test_old_events_excluded_from_association(environment):
    client, db_factory, _ = environment

    session_id = uuid4()

    record_event(
        db_factory,
        session_id,
        datetime.now(timezone.utc) - timedelta(days=91),
    )

    response = submit(
        client,
        association_consent=True,
        session_id=str(session_id),
    )

    assert response.status_code == 201
    assert response.json()["associated_event_count"] == 0


def test_deletion_body_limit(environment):
    client, _, _ = environment

    response = client.post(
        "/introductions/delete",
        content="a" * 9000,
        headers={
            "Origin": PUBLIC_ORIGIN,
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 413



def test_introductions_excluded_from_csv(environment):
    import csv
    from io import StringIO

    client, db_factory, token = environment

    record_event(db_factory, uuid4())

    authenticate(client, token)

    baseline = client.get("/analytics/export?days=7")

    assert baseline.status_code == 200

    response = submit(
        client,
        organization="Synthetic Export Isolation Lab",
        organization_domain="export-isolation.example.com",
        professional_role="researcher",
    )

    assert response.status_code == 201

    code = response.json()["deletion_code"]

    introduction = stored_introduction(db_factory, code)

    exported = client.get("/analytics/export?days=7")

    assert exported.status_code == 200
    assert exported.headers["cache-control"] == "no-store"

    # Submitting an introduction must not modify the
    # independently recorded analytics export.
    assert exported.content == baseline.content

    reader = csv.reader(StringIO(exported.text))

    assert next(reader) == [
        "event_type",
        "event_target",
        "referrer_domain",
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "device_type",
        "scroll_depth",
        "active_seconds",
        "created_at_utc",
    ]

    for sensitive in [
        "Synthetic Export Isolation Lab",
        "export-isolation.example.com",
        code,
        hash_token(code),
        str(introduction.id),
        "deletion_token_hash",
        "associated_event_ids",
        "association_consented",
    ]:
        assert sensitive not in exported.text


def test_duplicate_submissions_are_independently_deletable(
    environment
):
    client, db_factory, _ = environment

    first = submit(client)
    second = submit(client)

    assert first.status_code == 201
    assert second.status_code == 201

    first_code = first.json()["deletion_code"]
    second_code = second.json()["deletion_code"]

    first_record = stored_introduction(
        db_factory, first_code
    )

    second_record = stored_introduction(
        db_factory, second_code
    )

    assert first_record.id != second_record.id
    assert first_code != second_code

    response = client.post(
        "/introductions/delete",
        json={"deletion_code": first_code},
        headers={"Origin": PUBLIC_ORIGIN},
    )

    assert response.status_code == 204
    assert stored_introduction(db_factory, first_code) is None
    assert stored_introduction(db_factory, second_code) is not None


def test_deletion_credentials_are_unique(environment):
    client, db_factory, _ = environment

    receipts = [submit(client).json() for _ in range(3)]

    codes = [item["deletion_code"] for item in receipts]

    assert len(set(codes)) == 3

    for code in codes:
        assert len(code) == 47
        assert code.startswith("ppi_")

        record = stored_introduction(db_factory, code)

        assert record.deletion_token_hash == hash_token(code)
        assert record.deletion_token_hash != code


def test_unexpected_sensitive_fields_are_not_reflected(
    environment
):
    client, _, _ = environment

    sensitive = "synthetic-private@example.com"

    response = submit(
        client,
        email=sensitive,
        message=sensitive,
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Invalid introduction request"
    }

    assert sensitive not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_database_engine_hides_bound_parameters():
    from backend.database import engine
    from sqlalchemy.exc import StatementError

    assert engine.hide_parameters is True

    sensitive = "synthetic-sensitive-parameter"

    error = StatementError(
        "Synthetic database error",
        "SELECT :value",
        {"value": sensitive},
        Exception("Synthetic driver error"),
        hide_parameters=engine.hide_parameters,
    )

    assert sensitive not in str(error)


def test_oversized_deletion_request_is_not_reflected(
    environment
):
    client, _, _ = environment

    sensitive = "synthetic-private-credential-" * 400

    response = client.post(
        "/introductions/delete",
        content=sensitive,
        headers={
            "Origin": PUBLIC_ORIGIN,
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 413
    assert sensitive not in response.text
    assert response.headers["cache-control"] == "no-store"
