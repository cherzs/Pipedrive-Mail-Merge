# PipeMerge - One-Page Investor Brief

## What It Is

`PipeMerge` is a CRM-integrated outbound extension for Pipedrive users who need Gmail-based mail merge, personalized messaging, reliable queue sending, and clear engagement tracking without paying for oversized CRM plan upgrades.

## The Problem

SMB sales teams face three compounding issues:
- communication features are often gated behind higher CRM tiers,
- legacy/burst sending patterns hurt deliverability and reliability,
- outreach reporting is often noisy (especially open-rate-heavy analytics).

## The Product

PipeMerge combines:
- Pipedrive recipient import and dynamic template personalization,
- queue-based asynchronous delivery via Celery + Redis,
- API-native sending workflow aligned with modern OAuth security,
- and billing/quota orchestration through Lemon Squeezy webhooks.

## Why Now

- Sales teams must do more outreach with tighter budgets.
- Privacy and mailbox filtering make naive blast workflows less effective.
- CRM users increasingly adopt modular best-of-breed stacks over monolithic suites.

## Core Differentiation

- **Cost efficiency:** unlock high-value outreach workflows without mandatory full CRM tier jumps.
- **Operational resilience:** persistent campaign state, retries, idempotency controls.
- **Deliverability mindset:** paced sending and queue control vs simplistic burst behavior.
- **Practical analytics:** emphasis on actionable outcomes (click/reply orientation).

## Business Value

- Faster campaign execution with less manual effort.
- Better personalization at scale from existing CRM data.
- More stable sending operations for outreach-heavy teams.
- Clear upgrade path through quota-based monetization.

## Ideal Customer Profile

- SMB sales teams using Pipedrive + Gmail.
- Founder-led sales teams with limited RevOps resources.
- Agencies and outbound specialists needing reliable but lean infrastructure.

## Monetization Logic

- Tiered plans (Lite/Power/Enterprise style).
- Usage and quota-based value progression.
- Self-serve checkout and lifecycle sync via Lemon Squeezy.

## Current Validation Signals

- Authenticated API workflows functioning end-to-end.
- Campaign creation and queue-send path operational.
- Recipient import and idempotency controls validated.
- Billing status and plan endpoints integrated in product flow.

## Next Milestones

1. Pilot rollout with early adopters.
2. Convert campaign telemetry into outcome dashboard (reply/conversion-centric).
3. Strengthen onboarding wizard to reduce integration friction.
4. Expand deliverability automation and reputation guardrails.
