# Spec: <title>

Ticket: <ref> · Size: <tier, set by the engine> · Status: draft | approved

## Problem
<Who is affected, what is wrong or missing, and why it matters. 2–5 sentences.
Describe the need, not the implementation.>

## Goals
- <outcome 1>

## Non-goals
- <explicitly out of scope, to stop scope creep>

## Acceptance criteria
Each criterion must be testable. Verify maps every one to evidence.

- **AC1**: Given <context>, when <action>, then <observable result>.
- **AC2**: ...

## Success measures
<!-- How we'll know it worked once released (references/measure.md). `None.` when the ticket
states no outcome (refactor, tests, docs). Baseline `unknown` unless the ticket or a source read
at the Spec stage gives it. -->

| Measure | Baseline | Target | Source | Check |
|---|---|---|---|---|
| <metric> | <value (source, date) or unknown> | <comparison with unit, e.g. < 1 s> | dashboard / query / log search / manual: <what to read> | <N days after deploy> |

## Constraints
<Compatibility, performance, security, and dependency limits. "None known" is fine.>

## Requirement changes
<!-- How the living specs (specs/living/<area>.md) change. `None.` only if observable behavior
doesn't change (refactor, tests, docs). New behavior with no living file for its area (or no
specs/living/ yet) creates the area: `Purpose:` and only ADDED. MODIFIED and REMOVED name an
existing requirement. -->

### Area: <area>
Purpose: <one line, only for a new area>
#### ADDED: <requirement name>
<The system SHALL …> (AC1)
#### MODIFIED: <existing requirement name>
<the full new text> (AC2)
#### REMOVED: <existing requirement name>
Why: <reason>

## Open questions
Numbered. Must be empty (or explicitly deferred) before the Spec gate is approved.
1. <question>, *why it matters*

## Proposed split
(large only) Child tickets, each with a title and its criteria.
