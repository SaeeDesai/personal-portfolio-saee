# PortfolioPulse P2.5 — Weekly Email Reports

## Release record

Date: December 1, 2026.

Implementation and production deployment complete.
Weekly reporting enabled.

Actual naturally scheduled weekly email acceptance pending.

Backend release:
b538cf2f754057afdad55a63102521bc551e2f07

Rollback backend:
119a0ed26602e3661231a460877c8b18122de809

Database revision unchanged:
a91e4c7b2d60

Frontend unchanged:
30b095452475b119de28f2986142e354a8683e75

## Architecture

Weekly reporting extends the existing P2.4 notification
engine without introducing new infrastructure.

backend/weekly_reports.py implements calendar windows,
aggregate metrics, comparisons, campaign rankings,
project rankings and plain-text email formatting.

backend/notifications.py integrates weekly eligibility,
persistent calendar-week deduplication and acknowledgement.

Existing PostgreSQL advisory locking, email_deliveries
table, scheduler API, private credentials and Google Apps
Script MailApp implementation are reused.

No additional database migration.
No additional recurring trigger.

## Delivery policy

- Completed Monday-Sunday reporting periods.
- America/Chicago calendar boundaries.
- Eligible Monday from 8 AM Central.
- Same-week catch-up for missed delivery.
- No replay of older missed reporting periods.
- Zero-activity reports supported.
- Independent weekly delivery allowance.
- Weekly report priority when eligible.
- One unresolved claim across both delivery categories.
- Three maximum confirmed pre-send attempts.
- No automatic resend of ambiguous outcomes.
- Existing 90-day delivery-state retention.

Weekly reporting does not consume daily interaction batch
reservations.

The activation cutoff excludes reporting periods completed
before notification-system activation.

## Report metrics

- Recorded sessions.
- Page views.
- Resume, project, publication, GitHub and contact clicks.
- Engaged session rate.
- Estimated total and average active time.
- Week-over-week comparisons.
- Explicit zero-baseline handling.
- Engagement-rate changes in percentage points.
- Top ten managed campaigns by resume clicks and sessions.
- Resume conversion based on distinct sessions.
- Top five projects by recorded clicks.

Archived campaigns with retained activity are included.

Professional introduction records are excluded.
No raw session identifiers or campaign tokens included.

## Verification

417 Python tests.
65 JavaScript tests.
482 combined automated tests.
55 additional tests since P2.4.

Standalone weekly scheduler simulation passed.
Permanent weekly scheduler regression added.

Focused committed-source review completed.
Release candidate GitHub Actions passed.
Production HTTP compatibility: 15/15.

Verified existing scheduler authentication, acknowledgement
protection, dashboard access protection and private
analytics cache restrictions.

Render deployment successful with weekly reporting enabled.

No actual weekly email has yet been observed.

## P2.4 operational follow-up

Three consecutive automatic executions completed on
December 1, 2026, Central Time:

- 6:10:21 PM: 19.551 seconds.
- 6:40:20 PM: 21.994 seconds.
- 7:10:20 PM: 19.613 seconds.

Mean observed automatic execution: 20.386 seconds.

At 48 daily polls this implies approximately 16.3 minutes
of daily execution time, excluding workload variation.

This is a small observed sample, not a long-term
reliability or resource benchmark.

The earlier disabled-state failed execution was expected.

## Limitations

- Exact 8 AM delivery is not guaranteed.
- Weekly priority can delay interaction notifications.
- Shared unresolved claims can temporarily block both
  delivery categories.
- Multiple aggregation queries do not establish an
  immutable database snapshot.
- Retries regenerate reports from retained records.
- Retention and deletion may affect comparison values.
- A controlled analytics reset will affect historical
  comparison baselines.
- Recorded sessions do not represent unique people.
- Campaign labels are administrator-provided metadata.
- No general exactly-once email delivery guarantee.
- Sustained zero-cost operation remains to be verified.

## First scheduled report

December 7, 2026, from 8 AM America/Chicago.

Reporting period: November 30 through December 6.
Comparison period: November 23 through November 29.

Verify actual inbox receipt, report content, persistent
weekly sent state and absence of duplicate reports.

Do not manipulate production timestamps or introduce a
temporary production test endpoint.

## Engineering incidents

J30: incorrect newline escaping in the label-normalization
test fixture.

Initial result: 30/31.
Corrected test input: 31/31.
No implementation change required.
No production impact.
Resolved.

## Next milestone

P2.6 Session Activity and Professional Introduction
presentation improvements.

Preserve all existing tracking and notification behavior.

Final analytics reset requires separate authorization.

Phase 3 masterclass, technical interview preparation,
truthful resume positioning and LinkedIn launch remain
committed. Use synthetic data for public materials.
