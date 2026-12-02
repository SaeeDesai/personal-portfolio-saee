# PortfolioPulse — Continuation Checkpoint

## Current stopping point

December 1, 2026.

P2.4 deployed and recurring scheduler installed.
Manual production acceptance passed.

P2.5 Groups A, B and C implemented locally.
Weekly report generation, shared claiming,
acknowledgement and scheduler compatibility verified.

Combined regression: 481 passed, followed by one
additional permanent scheduler compatibility test.
Expected final automated inventory: 482.

Production still runs P2.4.
Weekly reporting remains disabled.

Next: release candidate commit, independent source
review, GitHub Actions and guarded backend deployment.

First automatic P2.4 trigger execution and sustained
resource consumption remain operational observations.
Do not repeat completed manual acceptance.

## Verified release baseline

- Production backend: `119a0ed26602e3661231a460877c8b18122de809`
- Backend rollback: `0f735bac11b3bde31339724b31f7a70048e8fd32`
- Frontend merge: `30b095452475b119de28f2986142e354a8683e75`
- Backend branch: `feature/portfoliopulse-analytics`
- Frontend branch: `main`
- Production and local database revision: `a91e4c7b2d60`
- Previous database revision: `f3a82c19d604`
- P2.4 regression: 427/427.
- P2.4 release candidate CI: passed.
- Production scheduler: active, one 30-minute trigger.

No frontend deployment required for P2.4.
Keep the additive migration during ordinary backend rollback.

See `PORTFOLIOPULSE_P24_RELEASE.md` for the production
release record, acceptance results and limitations.

## Completed verification

P2.3: 356 automated tests, 12 local UX checks,
123 production acceptance checks, verified backup and
isolated recovery, guarded production migration,
restricted permissions, both deployment components,
consent and opt-out verification, both deletion mechanisms
and independent synthetic introduction cleanup.

J29 resolved and documented in `adfde99`.

Do not unnecessarily repeat these completed procedures.

P2.4 MailApp delivery proof:

- Google account authorization succeeded.
- Synthetic email received.
- Observed recipient quota: 100 before, 99 after.
- Execution duration: 1,174 milliseconds.
- No production data transmitted or modified.
- No recurring trigger installed.

## Approved P2.4/P2.5 architecture

Google Apps Script plus MailApp, polling every 30 minutes.

Campaign-attributed resume clicks and voluntary introductions
enabled as notification categories. Ordinary resume clicks
configurable and disabled initially.

Ten interaction emails per America/Chicago calendar day,
with a separate weekly report allowance.

Persistent deduplication, atomic claiming, narrowly scoped
scheduler authentication and explicit ambiguous-delivery
handling. Never automatically resend a possibly delivered
email.

Derive candidates from committed source records during
polling, independently of ingestion.

No historical notification flood. Bounded lookback and
retry behavior. No unnecessary external infrastructure.

Do not transmit raw session identifiers, deletion codes,
campaign tokens, personal information or inferred identities.
Keep introduction details out of email messages.

Shared delivery state contains no email bodies or recipient
addresses. Use keyed opaque deduplication identifiers.

The master notification switch is disabled by default.

Group A implemented a single email_deliveries table, independent
scheduler and deduplication secrets, 120-minute interaction
lookback, 15-minute claim timeout, three maximum attempts
for confirmed pre-send failures and 90-day delivery retention.

Group B implemented and tested atomic state transitions,
daily reservations, privacy filtering, bounded selection,
retry behavior and delivery-state cleanup.

Rotating the deduplication secret requires careful handling
because existing deduplication keys depend on it.

Actual manual scheduler execution and Render cold starts
verified. Initial provider usage recorded. Sustained usage
and first automatic trigger execution remain to be observed.

## P2.5 requirements

Reuse existing P2.4 infrastructure.

Approved weekly delivery policy:

- Completed Monday-Sunday periods in America/Chicago.
- First eligible poll on Monday from 8 AM Central.
- Same-week catch-up if Monday delivery is missed.
- No replay of older reporting periods.
- Send a report even for zero recorded activity.
- Independent weekly allowance.
- Persistent calendar-week deduplication.
- Maximum three confirmed pre-send attempts.
- Never automatically resend ambiguous deliveries.

Report contents:

- Recorded sessions and page views.
- Resume, project, publication, GitHub and contact clicks.
- Engaged session rate.
- Estimated active time.
- Week-over-week comparisons.
- Explicit handling of zero comparison baselines.
- Engagement-rate changes expressed in percentage points.
- Top ten managed campaigns with recorded activity.
- Campaign resume conversion based on distinct sessions.
- Top five projects by recorded clicks.
- Archived campaign history included.
- No professional introduction records.

Calendar boundaries use half-open UTC intervals derived
from Central calendar weeks, including daylight saving.

No new migration, trigger or scheduler credential.

## Pending changes and next step

P2.5 local implementation and regression complete.

Prepare release candidate, inspect committed source
and verify GitHub Actions.

Deploy backend with WEEKLY_REPORTS_ENABLED=false.
Preserve existing production interaction notifications,
credentials and activation timestamp.

Do not change the installed Apps Script source.
Do not install another recurring trigger.

Production weekly reporting acceptance and activation
require separate authorization.

Do not manipulate the production clock or create an
uncontrolled historical report backlog.

Verify first automatic P2.4 execution when available.
Monitor provider usage after sustained polling.

## P2.6 scope

Consolidate scroll milestones in Session Activity and
consented introduction snapshots.

Preserve collector and Overview aggregates. Summarize
maximum scroll and milestone count. Exclude scroll milestones
from displayed interaction timelines, counts and pagination.
Preserve raw captured and retained counts.

Improve Session Activity cards:

- First recorded date and time for unattributed headings.
- Device and referrer as secondary metadata.
- Referrer unavailable wording.
- Prominent campaign attribution.
- Preserve mixed-campaign classification.
- Subtle meaningful-interaction indicators.
- Distinguish estimated active time and recorded activity span.
- Preserve lavender theme and privacy model.

No new tracking or visitor identification.

Implement only after P2.4 and P2.5 close.

## Analytics reset

After final Phase 2 production acceptance, separately plan
and authorize controlled analytics reset. Preserve schema,
application configuration and authentication functionality.

Campaign and delivery-state treatment remains to be agreed.

## Engineering incidents

Preserve existing J1-J29 journal and comprehensive
development handover.

J29 resolved and permanently documented.

No new incidents during P2.4 implementation, migration
or manual production acceptance.

J30: incorrect nested newline escaping in the weekly
report label-normalization test fixture.

What broke:
One test supplied a literal backslash and n instead of
newline whitespace. Initial Group A run: 30/31 passed.

Why it broke:
Nested source-generation escaping changed the intended
Python string literal.

How we fixed it:
Corrected the test fixture without changing the weekly
report implementation. Focused regression: 31/31.

Production impact: none.
Status: resolved.

## Phase 3 commitments

After Phase 2 closure, prepare comprehensive masterclass
handover grounded in actual final committed source.

Teacher/student walkthrough, system design, architecture,
interactive questions, debugging, behavioral interview
stories, truthful resume positioning and LinkedIn launch.

Synthetic data only in public materials.

## Continuity rules

Update after P2.4, P2.5 and P2.6, and before any
conversation transition.

Include exact commits, migrations, deployments, pending
changes, next executable step, completed verification,
decisions, limitations and incidents.

Never replace comprehensive project history with this file.
No production modifications without explicit authorization.


## P2.4 implementation history

Groups A, B and C completed on December 1, 2026.

- Both local databases migrated to `a91e4c7b2d60`.
- Group A combined regression: 326 Python tests passed.
- Focused notification regression: 45 tests passed.
- Five additional backend tests passed.
- Independent PostgreSQL connections verified concurrent
  claim exclusion.
- Simulated scheduler database failure did not interrupt
  analytics ingestion.
- Expired delivery-state cleanup verified.
- Batch size and visitor identifier exclusion verified.
- Isolated test records removed.
- Scheduler simulations: 21 passed.

All changes committed in `119a0ed`.
Full production acceptance recorded in the P2.4 release file.

## P2.4 final release verification

December 1, 2026.

- Python: 363 passed.
- JavaScript: 64 passed.
- Combined: 427 passed.
- New tests since P2.3: 71.
- Release candidate GitHub Actions: passed.
- Production backup and isolated restore: passed.
- Guarded additive migration: passed.
- Existing five application tables preserved.
- Production compatibility: 27/27.
- Private configuration: 8/8.
- Scheduler installation: 7/7.
- Enabled-state authentication: 4/4.
- Authenticated empty poll: passed.
- Actual consolidated email acceptance: 8/8.
- Persistent delivery verification: 8/8.
- Confirmed cold-start execution: 18.827 seconds.
- Recurring scheduler activation: 6/6.

One consolidated email received during controlled testing.
One subsequent empty poll verified deduplication.
Three persistent delivery records, all sent.

Synthetic QA campaign archived and synthetic introduction
deleted during cleanup. Retain synthetic analytics events
and delivery records until the separately authorized reset.

Render and Neon resource snapshots show substantial
remaining allowances. Sustained usage is not yet measured.

First automatic trigger execution still requires observation.

All P2.5, P2.6, analytics-reset and Phase 3 commitments
remain intact.


## P2.5 local implementation record

December 1, 2026.

Group A:

- New backend/weekly_reports.py module.
- Weekly aggregation and plain-text email formatting.
- Central calendar boundaries and DST handling.
- 31 focused tests passed.

Group B:

- Weekly delivery integrated in backend/notifications.py.
- Shared advisory lock and existing claim protocol.
- One unresolved claim across both delivery categories.
- Weekly report priority when eligible.
- Daily interaction reservations remain independent.
- Weekly acknowledgement and retry semantics.
- 18 additional integration tests.
- Combined focused regression: 99 passed.

Group C:

- Five additional integration tests.
- Weekly HTTP claim and acknowledgement roundtrip.
- Interaction and weekly claim exclusion.
- Expired weekly claim recovery.
- Weekly-toggle acknowledgement compatibility.
- Future activation cutoff enforcement.
- Full Python regression: 417 passed in 34.58 seconds.
- Existing JavaScript regression: 64 passed.
- Standalone Apps Script weekly compatibility: passed.
- Added one permanent weekly scheduler simulation.
- Final automated inventory expected: 482.

Known limitations:

- Weekly delivery can delay interaction delivery by a poll.
- Unresolved claims can delay both delivery categories
  until acknowledgement or the existing claim timeout.
- Retry reports are regenerated from retained data.
- Deleted or expired records may alter retry aggregates.
- No guarantee of exactly 8 AM delivery.
- Weekly eligibility excludes periods completed before
  the existing notification activation timestamp.
- Same-week catch-up does not replay earlier missed weeks.
- Report metrics describe recorded activity, not people.
- Campaign labels are administrator-provided metadata.

Production remains unchanged.

P2.6, final analytics reset and all Phase 3 commitments
remain intact.
