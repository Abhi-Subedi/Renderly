# ADR-0003: Defer real authentication to Stage 7; design `user_id` now

Status: Accepted (Stage 1, per owner decision)

## Context

Projects/history (Stage 7) need users. Building full auth (sign-up, sessions,
password reset, email verification) in Stage 1 would delay validating the
core upload→render flow, which is the product risk.

## Decision

- Stage 1 ships a `users` table and a development stub user setting
  (`DEV_STUB_USER_EMAIL`). No login UI or session flow yet.
- **Every future owned entity** (projects, model assets, render jobs,
  outputs) gets a `user_id` foreign key to `users.id` from its first
  migration — retrofitting ownership later is expensive and error-prone.
- Real authentication (provider choice: Clerk/Auth0/NextAuth/custom) is
  decided and implemented in Stage 7. Authorization checks are added with
  it, before any multi-user exposure.

## Consequences

- Local dev has a single implicit owner; no auth code to maintain yet.
- Stage 7 swaps the stub identity for real sessions without schema rewrites.
- Until Stage 7, the stack must not be exposed publicly with real user data.
