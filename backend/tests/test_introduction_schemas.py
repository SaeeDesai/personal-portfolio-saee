import pytest

from pydantic import ValidationError
from uuid import uuid4

from backend.introduction_schemas import (
    IntroductionCreate,
    IntroductionDeletion,
)


def valid_payload(**overrides):
    return {
        "organization": "Example Research Lab",
        "storage_consent": True,
        "consent_version": "1.0",
        **overrides,
    }


def test_minimal_introduction():
    result = IntroductionCreate(**valid_payload())

    assert result.organization == "Example Research Lab"
    assert result.session_id is None
    assert result.association_consent is False


def test_normalization():
    result = IntroductionCreate(**valid_payload(
        organization="  Example   AI  ",
        organization_domain="  EXAMPLE.COM  ",
        professional_role="engineer",
    ))

    assert result.organization == "Example AI"
    assert result.organization_domain == "example.com"


@pytest.mark.parametrize("value", [
    "",
    " ",
    "A",
    "person@example.com",
    "https://example.com",
    "www.example.com",
    "<script>alert(1)</script>",
    "1234567890",
    "Call 123-456-7890",
    "Company\nAnother Company",
    "Company\tAnother Company",
    "Company\u200b",
    "A" * 121,
])
def test_rejected_organizations(value):
    with pytest.raises(ValidationError):
        IntroductionCreate(**valid_payload(
            organization=value
        ))


@pytest.mark.parametrize("value", [
    "person@example.com",
    "https://example.com",
    "example.com/path",
    "example.com:443",
    "example.com?secret=value",
    "example.com#fragment",
    "127.0.0.1",
    "localhost",
    "example.local",
    "-example.com",
    "example-.com",
    "example..com",
    "gmail.com",
    "example.com.",
    "a" * 64 + ".com",
])
def test_rejected_domains(value):
    with pytest.raises(ValidationError):
        IntroductionCreate(**valid_payload(
            organization_domain=value
        ))


@pytest.mark.parametrize("role", [
    "recruiter",
    "hiring_manager",
    "engineer",
    "researcher",
    "student",
    "other_professional",
    "prefer_not_to_say",
])
def test_predefined_roles(role):
    result = IntroductionCreate(**valid_payload(
        professional_role=role
    ))

    assert result.professional_role == role


def test_arbitrary_role_rejected():
    with pytest.raises(ValidationError):
        IntroductionCreate(**valid_payload(
            professional_role="Private personal information"
        ))


@pytest.mark.parametrize("consent", [False, "true", 1])
def test_explicit_storage_consent(consent):
    with pytest.raises(ValidationError):
        IntroductionCreate(**valid_payload(
            storage_consent=consent
        ))


def test_wrong_consent_version_rejected():
    with pytest.raises(ValidationError):
        IntroductionCreate(**valid_payload(
            consent_version="unknown"
        ))


def test_session_without_consent_rejected():
    with pytest.raises(ValidationError):
        IntroductionCreate(**valid_payload(
            session_id=uuid4()
        ))


def test_consent_without_session_rejected():
    with pytest.raises(ValidationError):
        IntroductionCreate(**valid_payload(
            association_consent=True
        ))


def test_explicit_association():
    session_id = uuid4()

    result = IntroductionCreate(**valid_payload(
        session_id=session_id,
        association_consent=True,
    ))

    assert result.session_id == session_id
    assert result.association_consent is True


@pytest.mark.parametrize("field", [
    "email",
    "name",
    "phone",
    "message",
    "campaign_token",
    "event_ids",
    "created_at",
    "expires_at",
    "deletion_token_hash",
])
def test_unexpected_fields_rejected(field):
    with pytest.raises(ValidationError):
        IntroductionCreate(**valid_payload(
            **{field: "unexpected"}
        ))


def test_deletion_credential_format():
    code = "ppi_" + "a" * 43

    result = IntroductionDeletion(deletion_code=code)

    assert result.deletion_code == code
    assert code not in repr(result)


@pytest.mark.parametrize("code", [
    "",
    "ppi_short",
    "pp_" + "a" * 43,
    "ppi_" + "@" * 43,
    "ppi_" + "a" * 44,
])
def test_invalid_deletion_credentials(code):
    with pytest.raises(ValidationError):
        IntroductionDeletion(deletion_code=code)
