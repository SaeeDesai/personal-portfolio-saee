from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


AttributionType = Literal[
    "single_campaign",
    "mixed",
    "unattributed",
]

AttributionFilter = Literal[
    "all",
    "single_campaign",
    "mixed",
    "unattributed",
]


class SessionCampaign(BaseModel):
    campaign_id: UUID
    company: str
    role: str


class SessionSummary(BaseModel):
    session_id: UUID

    first_recorded_at: datetime
    last_recorded_at: datetime

    event_count: int
    timeline_event_count: int
    scroll_event_count: int
    duration_event_count: int
    recorded_span_seconds: float

    page_views: int
    resume_clicks: int
    project_clicks: int
    publication_clicks: int
    contact_clicks: int
    github_clicks: int

    active_seconds: int
    max_scroll_depth: int | None

    device_types: list[str]
    referral_sources: list[str]

    attribution: AttributionType
    campaign_count: int
    has_unattributed_activity: bool
    campaigns: list[SessionCampaign]


class SessionActivityEvent(BaseModel):
    recorded_at: datetime

    event_type: str
    event_target: str | None

    device_type: str | None
    referrer_domain: str | None

    utm_source: str | None
    utm_medium: str | None
    utm_campaign: str | None

    scroll_depth: int | None

    campaign: SessionCampaign | None


class SessionListResponse(BaseModel):
    days: int
    since: datetime
    as_of: datetime

    limit: int
    offset: int
    has_more: bool

    sessions: list[SessionSummary]


class SessionTimelineResponse(BaseModel):
    days: int
    since: datetime
    as_of: datetime

    limit: int
    offset: int
    has_more: bool

    summary: SessionSummary
    campaigns: list[SessionCampaign]

    duration_event_count: int

    events: list[SessionActivityEvent]