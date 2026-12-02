# PortfolioPulse P2.6 — Session Presentation and Final Acceptance

## Release record

December 1, 2026.

Implementation, deployment and production acceptance complete.

Backend release:
887ff1d6c85775b04e82fa00b2567a83d4978340

Rollback backend:
b538cf2f754057afdad55a63102521bc551e2f07

Database revision:
a91e4c7b2d60

Public frontend unchanged:
30b095452475b119de28f2986142e354a8683e75

## Implementation

Session Activity now distinguishes raw recorded events,
individual timeline interactions, summarized scroll
milestones and summarized active-duration reports.

Scroll and duration events are excluded before server-side
timeline pagination.

Raw analytics storage and Overview aggregates are unchanged.

New session summary fields:

- scroll_event_count
- duration_event_count
- recorded_span_seconds
- campaigns

Recorded activity span measures the difference between the
first and last recorded event in the selected window.
It does not measure continuous visitor attention.

Estimated active time retains its existing interpretation.

Campaign metadata is retrieved in a bounded page-level query,
using partitioned ranking with a maximum of 100 associations
per session.

All recorded event types continue contributing to attribution.

Mixed attribution is preserved, including sessions with
both campaign-attributed and unattributed activity.

Archived campaign associations remain available while
their corresponding analytics records are retained.

## Dashboard presentation

- First recorded date and time for unattributed headings.
- Prominent company and role for single-campaign sessions.
- Mixed campaign activity explicitly identified.
- Up to three campaign labels previewed on mixed cards.
- Device and referral information displayed as metadata.
- Referrer unavailable wording.
- Resume interaction indicator.
- Separate estimated active time and recorded activity span.
- Consolidated maximum scroll and milestone counts.
- Raw event counts retained in expanded details.
- Responsive layout and existing lavender theme preserved.

Professional introduction snapshots consolidate scroll
and duration reports in the presentation layer.

Original captured and retained event counts remain intact.
Association consent, captured identifiers, expiration,
deletion and API behavior are unchanged.

Snapshot activity span describes retained snapshot events,
not the complete historical visitor session.

## Asset versions

style.css: 2.6.0
sessions.js: 2.6.0
introductions.js: 2.6.0
dashboard.js: 2.3.0
campaigns.js: 2.3.0
login.js: 2.1.1
favicon.svg: 2.1.1

## Verification

Focused backend regression: 84/84.

Full Python regression: 422/422.
Full JavaScript regression: 65/65.
Combined automated regression: 487/487.

Five additional automated tests since P2.5.

Local visual acceptance: 10/10.
Production acceptance: 10/10.
Release source review completed.
Release candidate GitHub Actions passed.
Production deployment and health verified.

No new migration, collector deployment, notification
configuration change or additional scheduler trigger.

## Engineering incidents

J22 recurrence:
Local login returned HTTP 403 when the browser used
127.0.0.1 instead of the configured localhost origin.

Resolved by using the configured origin.
No application implementation change.
No production impact.

J31:
Dashboard asset version expectations were not updated
when modified assets were versioned to 2.6.0.

Initial full Python regression: 420 passed, 2 failed.

Corrected the test version mapping while retaining
the existing security, content and reference assertions.

Final Python regression: 422/422.
Resolved before release.
No production impact.

## Controlled production analytics reset

Explicitly authorized after production feature acceptance.

Reset boundary:
2026-12-02T02:53:27.769904+00:00

December 1, 2026, 8:53:27 PM Central.

Pre-reset backup:

- PostgreSQL custom-format archive.
- Size: 22,270 bytes.
- SHA-256:
  4e066a2092323ebd4d4a716f85e704d3e057bc5e191c06e7e418beefadce124e
- Private file permissions: 600.
- Private directory permissions: 700.
- Strict TLS certificate verification.
- All seven application tables restored successfully.
- Disposable network-isolated recovery database removed.

The backup, exact deletion manifest and transaction
receipt are retained privately outside the repository.

Encryption at rest has not been independently established.

The guarded deletion transaction coordinated with the
existing notification advisory lock and locked relevant
tables against concurrent writes.

Exact verified synthetic campaign identifiers were used.

Results:

- 234 analytics events deleted.
- 21 historical recorded sessions cleared.
- Three archived synthetic QA campaigns removed.
- Zero professional introductions present.
- Three email delivery records preserved.
- One admin session preserved.
- One login-attempt record preserved.
- Migration revision preserved.
- Protected records unchanged at commit.
- Database sequences were not reset.
- No application or scheduler configuration changes.

Independent read-only verification:

- Analytics events: 0.
- Recorded sessions: 0.
- Campaigns: 0.
- Professional introductions: 0.
- Email delivery records: 3.
- Admin sessions: 1.
- Login attempts: 1.
- Synthetic campaign references remaining: 0.
- Orphaned campaign references: 0.
- Revision: a91e4c7b2d60.

Final empty-state dashboard acceptance: 5/5.

This establishes the genuine operational analytics baseline.
Do not repeat the reset.

New visits can naturally create new analytics records.

## Known limitations

Session summaries and campaign metadata are retrieved
through separate database queries. They do not establish
an immutable snapshot.

Dashboard presentation behavior was manually verified;
dedicated automated DOM-rendering tests were not added.

The application records activity rather than establishing
visitor identity, completed downloads or recruitment intent.

First naturally scheduled weekly email acceptance remains
pending until December 7, 2026.

Weekly comparisons spanning the reset reflect retained
records rather than the original development history.

Sustained provider usage and long-term delivery reliability
remain operational observations.

## Phase 2 status

All seven planned development milestones are implemented,
deployed and accepted.

Controlled analytics reset and empty-state acceptance
are complete.

Final comprehensive documentation reconciliation and
Phase 3 handover follow.

No additional feature development is planned.
