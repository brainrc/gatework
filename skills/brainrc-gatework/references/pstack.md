# Optional pstack bridge

`brainrc/pstack` is an optional pack (`id = "brainrc/pstack"`, prefix `brainrc-pstack-`).
When it is not installed, skip this file. Gatework stages, gates, budgets, and scope
fences stay as they are. Load this file only when a pointer below applies and the
named skill is installed.

## Collision rule

- A Gatework run never invokes `brainrc-pstack-poteto-mode` or `poteto-mode`. That
  skill is user-invoked only.
- If a pstack skill points at poteto-mode for model choice, skip that pointer and
  keep Gatework's model tiering ([efficiency.md](efficiency.md)).
- Deliver keeps Gatework's `brainrc-blast-radius`. Do not also run
  `brainrc-pstack-blast-radius`.
- Optional pstack skills add work. They never replace a Gatework role, skip a gate,
  raise a budget, or widen a task's `files`.

## When each pointer applies

| Stage | Use when installed | Stays the same |
|---|---|---|
| Plan | `brainrc-pstack-architect`, or `brainrc-pstack-arena` for a contested design | output `plan.md`; Plan gate |
| Review | `brainrc-pstack-interrogate` as an extra advisory reviewer | `brainrc-code-reviewer` still runs; findings in Gatework severity format |
| Verify | `brainrc-pstack-principle-prove-it-works` | writes only `verify.md` |
| Retro | propose `brainrc-pstack-create-verification-skill` | do not write a verification skill during verify |
| Deliver | — | `brainrc-blast-radius` only |

## Plan

If `brainrc-pstack-architect` is installed, the architect may use it while writing
`plan.md`. For a contested design, it may use `brainrc-pstack-arena` instead. The
Plan gate still presents `plan.md`. No extra plan artifact.

## Review

At batched review, if `brainrc-pstack-interrogate` is installed, run it as an extra
advisory reviewer beside `brainrc-code-reviewer`. It never replaces that role.
Rewrite its findings as `SEVERITY file:line: problem → fix` (CRITICAL, HIGH, MEDIUM,
LOW). List them as advisory, the same way pack reviewers without veto are listed.
They do not by themselves send a task back or change `metrics.reviews`.

## Verify

If `brainrc-pstack-principle-prove-it-works` is installed, the verifier applies it:
check the real artifact, not a proxy. Still write only `verify.md` (and `.runs/`
logs). Do not generate a verification skill here.

## Retro

At retro, if the project has no scripted way to prove behavior and
`brainrc-pstack-create-verification-skill` is installed, propose that skill under
Proposed improvements. Do not run it unless the user asks after the run.
