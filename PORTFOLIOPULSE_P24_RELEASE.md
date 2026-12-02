# PortfolioPulse P2.4 — Interaction Notifications

## Release record

Date: December 1, 2026.

Implementation deployed and recurring trigger installed.
Manual production acceptance passed.
Automatic execution observation and sustained resource
monitoring remain outstanding.

Backend:
`119a0ed26602e3661231a460877c8b18122de809`

Rollback backend:
`0f735bac11b3bde31339724b31f7a70048e8fd32`

Frontend unchanged:
`30b095452475b119de28f2986142e354a8683e75`

Database revision:
`a91e4c7b2d60`

Previous revision:
`f3a82c19d604`

## Architecture

Google Apps Script polls the FastAPI backend every
30 minutes using a dedicated bearer credential.

Existing ingestion remains independent of notification
delivery. The backend selects recent eligible interactions
from committed records.

PostgreSQL transaction-level advisory locking serializes
claiming and acknowledgement operations.

The email_deliveries table stores opaque HMAC-SHA256
deduplication identifiers and delivery-state metadata.

The scheduler sends consolidated messages through MailApp
and acknowledges delivery outcomes.

Independent authentication and deduplication secrets
are stored privately. Do not include values in documentation.

## Active policy

- Campaign resume clicks: enabled.
- Voluntary professional introductions: enabled.
- Ordinary resume clicks: disabled.
- Weekly reports: disabled until P2.5.
- Poll interval: 30 minutes.
- Maximum interaction batch reservations: 10 per Central
  calendar day.
- Candidate lookback: 120 minutes.
- Candidate cap: 100 per category.
- Maximum batch members: 20.
- Claim timeout: 15 minutes.
- Pre-send elapsed-time threshold: five minutes.
- Maximum confirmed pre-send attempts: three.
- Delivery-state retention: 90 days.
- Exactly one time-driven trigger installed.
- Immediate Apps Script failure notifications configured.

## Automated verification

363 Python tests passed.
64 JavaScript tests passed.
427 total automated tests.
71 tests added since P2.3.

Permanent scheduler regression included in backend CI.
Release candidate GitHub Actions passed.

## Production backup and migration

Backup filename:
portfoliopulse-pre-notifications-20261201T204808Z.dump

Stored outside the repository in the restricted private
backup directory.

Archive size: 18,365 bytes.

SHA-256:
cdb262f1320b3e6ae197e8f540a0c3b29bb96d102c3305e73bf9abcd31a5a55a

PostgreSQL 18.7 backup and restore tooling.
Strict certificate verification with negotiated TLS 1.3.
Six pre-migration tables successfully restored into an
isolated disposable container.

Backup excludes ownership and privileges.
Filesystem restrictions do not establish encryption at rest.

Guarded additive migration independently verified.
Existing application fingerprints matched within the
migration transaction.

Preserved inventory at migration:

- Analytics events: 207.
- Recorded sessions: 17.
- Campaigns: 2.
- Administrator sessions: 1.
- Login attempts: 0.
- Professional introductions: 0.

New delivery table initially empty.
Primary key, four checks and three additional indexes
verified.

Runtime role granted SELECT, INSERT, UPDATE and DELETE.
TRUNCATE, REFERENCES, TRIGGER and MAINTAIN denied.
No PUBLIC privileges.

## Production acceptance

- HTTP compatibility: 22/22.
- Authenticated dashboard: 5/5.
- Private configuration: 8/8.
- Scheduler installation: 7/7.
- Enabled-state authentication: 4/4.
- Actual consolidated delivery: 8/8.
- Persistent delivery verification: 8/8.
- Recurring activation: 6/6.

Additional successful manual authenticated empty poll
and confirmed post-idle execution.

The synthetic acceptance test generated three resume clicks
from one campaign session and one voluntary introduction.

One consolidated email received, with one campaign resume
item and one generic introduction count.

Introduction organization details, raw session IDs and
credentials were absent from the received email.

One repeated scheduler poll returned no eligible delivery.

Persistent database verification established three sent
records: one batch, one campaign member and one
introduction member. All belonged to one claim and each
had one recorded attempt and a completion timestamp.

No failed, ambiguous or unresolved records during
the controlled test.

This is observed deduplication, not a general exactly-once
email delivery guarantee.

## Performance observations

Warm backend health response: 195 ms.
First authenticated empty poll: 2.111 seconds.
Post-delivery empty poll: 1.484 seconds.
Confirmed cold-start poll: 18.827 seconds.

Cold-start timeline, Central Time:

- 5:48:01 PM: Apps Script execution started.
- 5:48:16 PM: Render application startup.
- 5:48:20 PM: Apps Script completed successfully.

One successful cold-start observation, not a latency
distribution or availability guarantee.

## Provider resource snapshot

Render:

- Free instance hours: 3.35 / 750.
- Included bandwidth: 0 MB / 5 GB displayed.
- Pipeline minutes: 0 / 500.
- Month-to-date charges: USD 0.00.

Neon:

- Compute: 0.46 CU-hours.
- Free-plan compute allowance: 100 CU-hours.
- Storage: 32.77 MB.
- History: 1.58 MB.
- Transfer: 924.4 kB.
- Production autoscaling: 0.25 to 2 CU.
- Compute observed idle.
- Current subscription: USD 0/month.

Exact database inactivity timeout not independently verified.

At 48 polls daily, sustained provider consumption must be
monitored. No guarantee of indefinitely free operation.
Current measurements precede sustained recurring polling.

## Known limitations and operational decisions

- Polling introduces notification latency and can be delayed
  by provider scheduling.
- Bounded candidate selection before deduplication can
  starve older candidates during heavy activity.
- The two-hour lookback may omit events during long outages.
- Daily reservations include unsuccessful attempts and
  do not establish exact inbox delivery timing.
- MailApp success does not guarantee inbox receipt.
- Late acknowledgements do not reopen expired claims.
- Potentially sent emails are never automatically resent.
- Deduplication is bounded by retention and secret stability.
- Rotating the deduplication secret can invalidate existing
  key relationships.
- Cleanup depends on scheduler execution.
- Administrator campaign labels may contain arbitrary text;
  keep personal contact information out of those labels.
- Previously prepared generic alerts cannot be retracted
  by subsequent introduction deletion.
- Notification failure-isolation testing did not simulate
  a complete shared database outage.
- Focused source review is not a comprehensive security audit.

## Cleanup and pending observations

QA Notification Test campaign archived.
QA Notification Introduction deleted.
Synthetic analytics and three delivery records retained.

Do not perform destructive cleanup until separately
authorized after P2.6.

First automatic trigger execution still to be verified.
Monitor actual Render and Neon usage after recurring
operation.

If necessary, remove the recurring trigger and disable
notifications. Preserve delivery records and database
schema during ordinary operational rollback.

## Engineering incidents

No new incidents observed during P2.4 implementation,
migration or manual acceptance.

Preserve existing J1-J29 history.

## Next phase

P2.5 Weekly Email Reports.

Reuse the existing scheduler, credentials and delivery
infrastructure. Completed Monday-Sunday periods in
America/Chicago, aggregate engagement, campaign metrics,
popular projects and explicit zero-baseline comparisons.

Do not install another trigger or enable weekly reporting
before implementation and acceptance.

P2.6 presentation improvements and final separately
authorized analytics reset follow P2.5.

Phase 3 masterclass, interview preparation, truthful resume
positioning and LinkedIn launch remain committed.
Use synthetic data for public materials.
