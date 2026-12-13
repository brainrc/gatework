# Sizing

Ceremony scales with risk. Score the work item on each signal, take the **highest**
tier any signal reaches, and state it in one line:
`Size: small (1 file, no new deps, behavior is clear). Say "resize <tier>" to override.`

| Tier | Files touched | New dependency / contract | Ambiguity |
|---|---|---|---|
| trivial | 1 file, a few lines | none | none, the change is obvious |
| small | 1–2 files | none | clear once the code is read |
| standard | 3–10 files | maybe an internal module | at least one real design choice |
| large | many / cross-cutting | new external dep, public API, migration | several open questions |

**Changed lines** temper the Files column only. Roughly 30 changed lines or fewer score at most
`small` on that column, however many files they touch. New self-contained example or doc files
(nothing else imports them) and test lines count about half. The other columns still apply, so a short diff
with a real design choice is still `standard`.

**Floors:** at least `standard` for anything touching a security trigger (see the
[brainrc-security-checklist](../../brainrc-security-checklist/SKILL.md) skill), a public API, IAM/RBAC, network
exposure, shared Terraform modules or charts, prod environment config, GitOps prod paths, or
schema migrations.

## Risk

Size says how much work; risk says how much harm a mistake can do. brainrc grades it from one
table of path classes (its docs/guardrails.md, Review by risk): what runs or installs code on a
machine (hooks, guard rules, install, CI and release, secrets, the pack schema) is high; dependencies,
templates and other code are medium; docs, tests and examples are low. Gatework never keeps a list
of its own.

1. **At sizing**, list the paths the work will touch and run `brainrc risk --json <path>...`.
   Save the output as `.runs/risk.json` and its `level` as `state.risk`, and add it to the size
   line: `Size: trivial, risk low (docs).` No brainrc risk (an older core, or it fails): risk
   `unknown`, which counts as medium.
2. **Pick the stage mask** with `python3 <skill>/scripts/risk_gates.py mask <size> --risk
   .runs/risk.json`. A **high** risk gets at least the standard mask, so a one-line hook change
   still goes through Spec, Plan and Deliver; low and medium follow the size. Low risk also lets
   watch fixes push without the Push gate (`watch.md` § Push gate).
3. **Before Deliver**, grade the branch's diff: `brainrc risk --json --base <state.base>`. If it
   is higher than `state.risk`, save it over `.runs/risk.json` (watch fixes read the run's risk
   from that file), raise `state.risk`, rerun `mask`, and present each gate the new mask adds that
   the run skipped, in order, before the Deliver gate. Say what raised it.

## Stage mask

The mask for the size, before risk (`risk_gates.py mask` applies the high-risk floor):

| Tier | Stages | Gates |
|---|---|---|
| trivial | intake → implement → verify → deliver → done | Deliver |
| small | intake → spec (light) → implement → verify → document → deliver → done | Spec, Deliver |
| standard | all | Spec, Plan, Deliver |
| large | intake → spec, then **propose a split** into smaller tickets | Spec, then stop |

- **Light spec** (small): 1–3 acceptance criteria, no plan stage. The engine writes a
  one-task `plan.md` itself and runs it inline (no subagents, unless [efficiency.md](efficiency.md)
  Overrides set the mode).
- **Trivial**: the engine still writes a one-line `spec.md` (the criterion) and a one-task
  `plan.md`, so verify and retro work the same way. There is no document stage, so before the
  Deliver gate the engine writes a short `pr-body.md` and `ticket-comment.md` itself from the
  templates. Runs inline, no subagents, unless efficiency.md Overrides set the mode.
- **Large**: after the Spec gate, write proposed child tickets (title + criteria each) in
  `spec.md` under "Proposed split". Create them only on approval (outward action).
- Record skipped gates as `"skipped"` in `state.gates`.
