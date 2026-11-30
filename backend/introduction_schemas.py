import re
import unicodedata
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
    model_validator,
)


CONSENT_VERSION = "1.0"
INTRODUCTION_RETENTION_DAYS = 30
MAX_ASSOCIATED_EVENTS = 500

ProfessionalRole = Literal[
    "recruiter",
    "hiring_manager",
    "engineer",
    "researcher",
    "student",
    "other_professional",
    "prefer_not_to_say",
]


class IntroductionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization: str = Field(min_length=2, max_length=120)

    professional_role: ProfessionalRole | None = None

    organization_domain: str | None = Field(
        default=None, max_length=253
    )

    storage_consent: StrictBool

    consent_version: Literal["1.0"]

    association_consent: StrictBool = False

    session_id: UUID | None = None

    @field_validator("organization")
    @classmethod
    def validate_organization(cls, value):
        if any(
            unicodedata.category(char).startswith("C")
            for char in value
        ):
            raise ValueError("Invalid organization")

        value = unicodedata.normalize("NFKC", value).strip()

        if not 2 <= len(value) <= 120:
            raise ValueError("Invalid organization")

        if not any(char.isalpha() for char in value):
            raise ValueError("Invalid organization")

        permitted = " &.,-'’()"

        if any(
            not (
                char.isalpha()
                or char.isdigit()
                or char in permitted
            )
            for char in value
        ):
            raise ValueError("Invalid organization")

        if re.search(r"\d{7,}", value):
            raise ValueError("Invalid organization")

        if re.search(
            r"(?:\d[\s().-]*){7,}", value
        ):
            raise ValueError("Invalid organization")

        if re.search(
            r"\b(?:https?|mailto|www)\b",
            value,
            flags=re.IGNORECASE,
        ):
            raise ValueError("Invalid organization")

        return " ".join(value.split())

    @field_validator("organization_domain")
    @classmethod
    def validate_domain(cls, value):
        if value is None:
            return None

        value = value.strip().lower()

        if not value:
            return None

        labels = value.split(".")

        if len(labels) < 2 or len(value) > 253:
            raise ValueError("Invalid organization domain")

        for label in labels:
            if not re.fullmatch(
                r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",
                label,
            ):
                raise ValueError("Invalid organization domain")

        if not re.fullmatch(r"[a-z]{2,63}", labels[-1]):
            raise ValueError("Invalid organization domain")

        if value.endswith((
            ".local",
            ".localhost",
            ".internal",
            ".invalid",
        )):
            raise ValueError("Invalid organization domain")

        if value in {
            "gmail.com",
            "yahoo.com",
            "outlook.com",
            "hotmail.com",
            "icloud.com",
            "proton.me",
            "protonmail.com",
            "aol.com",
        }:
            raise ValueError("Provide an organization domain")

        return value

    @model_validator(mode="after")
    def validate_consent(self):
        if self.storage_consent is not True:
            raise ValueError("Storage consent required")

        if self.association_consent and self.session_id is None:
            raise ValueError("Session reference required")

        if not self.association_consent and self.session_id is not None:
            raise ValueError("Session association requires consent")

        return self


class IntroductionDeletion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deletion_code: str = Field(
        min_length=47,
        max_length=47,
        pattern=r"^ppi_[A-Za-z0-9_-]{43}$",
        repr=False,
    )


class IntroductionReceipt(BaseModel):
    deletion_code: str = Field(repr=False)
    expires_at: datetime
    associated_event_count: int


class IntroductionResponse(BaseModel):
    id: UUID
    organization: str
    professional_role: ProfessionalRole | None
    organization_domain: str | None
    consent_version: str
    association_consented: bool
    associated_event_count: int
    created_at: datetime
    expires_at: datetime

    identity_status: Literal["self_reported_unverified"] = (
        "self_reported_unverified"
    )


class IntroductionActivityEvent(BaseModel):
    recorded_at: datetime
    event_type: str
    event_target: str | None
    scroll_depth: int | None
    active_seconds: int | None
    campaign_company: str | None
    campaign_role: str | None


class IntroductionActivityResponse(BaseModel):
    introduction_id: UUID
    association_consented: bool
    association_cutoff: datetime
    captured_event_count: int
    retained_event_count: int
    events: list[IntroductionActivityEvent]


class IntroductionListResponse(BaseModel):
    limit: int
    offset: int
    has_more: bool
    introductions: list[IntroductionResponse]
