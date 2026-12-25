# Changelog

Gatework follows semver. While it is `0.x`, a change that breaks how packs extend it
(`[extensions.gatework]`) or removes a skill or agent name bumps MINOR; new skills, fixes and
docs bump PATCH. Each version pins the brainrc core versions it works with in `pack.toml`
(`requires_core`).

## 0.11.0 (2026-12-25)

- Runs grade their risk with `run_gates.py grade` (`brainrc risk`) and take their gates from size and risk (`run_gates.py mask`): a high-risk change goes through Spec, Plan and Deliver at any size, a low-risk standard run skips the Plan gate unless a sizing floor applies, an empty change is never low, and the diff is graded again before review and at Deliver, which stops an `auto` run when the risk is high or rose (brainrc #420).
- On a low-risk run, a fix push still waits for its Push gate, and `run_gates.py check-fix` checks it first: it passes only HEAD as the gate shows it, on the run's own branch against the PR's base, while the diff still grades low, every unpushed file is already in the PR and none is a dependency file, and it prints the `git push` for the engine to run, so the guard sees it. Pushing without the gate waits on brainrc #490 (part of brainrc #421).
- A reviewer's dispatch carries proof only (the diff, the verification output, the spec and its plan entry), never the implementer's account, and every finding comes back in one handoff; a high-risk run gets a second, independent code review, in a subagent or a new session at any size (brainrc #434).
- New skill `brainrc-blast-radius`: before a high-risk run's Deliver gate, it lists what depends on the changed code (callers, configs, harnesses, docs) and how each was checked, and the gate shows the summary and every unchecked row. Adapted from Cursor's pstack (MIT) (brainrc #435).

## 0.10.0 (2026-12-25)

- Connectors can implement an optional read-only `next`: the highest-ranked unassigned ready ticket (sprint or milestone first, then the ready backlog). GitHub, Jira and local implement it, and `/brainrc-work --next [github|jira|local:<dir>]` runs the ticket it returns; a connector without it says so and stops (#19).
- Run budgets: `--budget tokens=N,usd=X,minutes=N` on `/brainrc-work` (a campaign's with `--campaign`), or `budget` in a pack's or this machine's `[extensions.gatework]`; the default is 240 minutes. `run_budget.py` checks it before every stage and dispatch, and a reached budget stops the run (`--oneshot`: a draft `[blocked]` PR) (#20).
- Specs gain an optional `## Success measures` table, drafted by the analyst and shown at the Spec gate. After release, a `measure` stage reads each measure (a `manual` one from the user), writes `outcome.md` with met, missed or inconclusive, and stops at an Outcome gate before any ticket comment or follow-up (#18).
- `run_worktree.py list` and `remove`: list each run's worktree, and remove a finished run's clean worktree after its PR merges or closes (never forced; its branch stays). Batch members run at the same time in subagent mode, and `/brainrc-gatework-status --worktrees` lists the worktrees (#22).
- A run's last records reach main on the next open PR (`run_records.py carry`); merging main into a stacked PR settles run-record conflicts by itself (`run_records.py resolve`) and any other conflict stops; stacked PR bodies state the merge order (#21).

## 0.9.5 (2026-12-22)

- The validator names a `[[extensions.gatework.domains]]` row whose `skills` isn't a list of skill names (`skills = 5`, `true` or `"acme-deploy"`) instead of crashing or reading a string letter by letter, skips such rows when it warns, and renders them with an empty skills cell (#28).
- `brainrc-correct` proves a new check in a scratch worktree outside the repo and force-removes it whether the proof passes or fails, so nothing is left in the user's tree before approval; step 4's "never write" names that one exception (#27).
- Tests: the fixture domain skill has the four headings brainrc's validate now looks for, so the suite passes against brainrc's current main.

## 0.9.4 (2026-12-15)

- New `brainrc-correct` skill: turns a correction into the smallest lasting fix, a check first, then
  a rule line or a skill edit, proven on the past case and proposed as a draft for approval.
  Adapted, with credit, from Cursor's pstack (MIT). The Deliver retro proposes one for a correction
  the user made (brainrc#432).

## 0.9.3 (2026-12-15)

- `pack.toml` pins the pack API with `requires_api = "^1"`, so core 0.9 and later still load Gatework;
  `requires_core` stays only for cores 0.8.39 and older, which don't read `requires_api`.

## 0.9.2 (2026-12-14)

- The Deliver stage first records an approved gate's shell steps (push, `gh pr create`,
  `gh issue comment`, `gh issue edit`) with `brainrc gate approve` when brainrc has it, so the guard
  asks once for them instead of once per step. MCP steps still ask, and an `auto` run asks per step
  as before. `state.json` lists `approvals` as written only by that command (brainrc #412).

## 0.9.1 (2026-11-28)

- The roles check accepts git's stand-in for `roles/` (a plain file holding `../../agents`, what a
  checkout without symlinks leaves) when brainrc copies what it points to: copy mode, from the brainrc
  release with `brainrc/gitlinks.py` (#120). Link mode, or an older brainrc, still fails and names the
  stand-in.

## 0.9.0 (2026-11-26)

- Removes the stack skills that moved to brainrc's official packs (brainrc/brainrc#318):
  `brainrc-go-service` and `brainrc-db-migrations` (now `brainrc/go`), `brainrc-terraform` and
  `brainrc-aws` (`brainrc/terraform-aws`), and `brainrc-kubernetes`, `brainrc-gitops` and
  `brainrc-containers` (`brainrc/kubernetes`), all folders of brainrc/packs under the same names.
  Enable those packs to keep the skills; their `[[extensions.gatework.domains]]` rows put them back
  in the Domains table.
- The README, AGENTS.md, `pack.toml`, the engine's Domains table and the eval cases say where stack
  skills live now.
- The validator's built-in domain skills shrink to the Domains table's three, so a reviewer on a
  moved skill warns unless its pack is enabled and adds the skill as a domain.

## 0.8.1 (2026-11-26)

- A pack can add reviewers: `[[extensions.gatework.reviewers]]` names one of its agents, the
  domain skills that bring it in (none: every run) and whether it has `veto`. It runs beside
  Gatework's reviewers, never in place of one, so naming one of Gatework's roles fails validate.
  With veto, its CRITICAL/HIGH findings get fix tasks like Gatework's; without, they are listed at
  the Deliver gate. Subagent mode launches it by name; inline, fallback and a harness without the
  agent read its file from brainrc core's Pack roles (core 0.8.30 and later). A veto reviewer that
  can't run is a stop (brainrc/brainrc#143).
- A pack, or this machine through brainrc core's `brainrc.local.toml` (core 0.8.30 and later),
  can set `mode` (`auto`, `inline` or `subagent`) and `forbid_writing_subagents` under
  `[extensions.gatework]`, without a rule that overrides Gatework. This machine's mode wins; packs
  that disagree mean `auto`. With `forbid_writing_subagents`, roles that edit or write files run in
  the main context and there are no parallel waves (brainrc/brainrc#144).
- A pack's `unavailable_gates = ["iac-scan"]` names planned checks that don't run yet. Each is
  listed in `verify.md` and at the Deliver gate as `not run, unavailable`, never as passed, and the
  new `scripts/unavailable_gates.py check` trips on any line of `verify.md`, `pr-body.md` or
  `ticket-comment.md` that names one and claims a pass (brainrc/brainrc#145).

## 0.8.0 (2026-11-18)

- Removes the deprecated unprefixed aliases, due in 0.8.0: the skills `spec-agent`,
  `spec-status`, `spec-approve`, `spec-resume`, `unslop`, `kubernetes`, the `ticket-*` connectors
  and the other domain skills, and the agents `analyst`, `verifier` and the rest. Only the
  `brainrc-*` names install. brainrc's next `apply` or `update` prunes the old links from each tool.
- A pack whose `[extensions.gatework]` still names an old skill or reviewer keeps working: it is
  read as the new name, with a warning that names it, until Gatework 0.9.0. So are the old
  `[extensions]` keys and `[extensions.spec-agent]` table, which were also due to go in 0.8.0.
- Skill and agent text says Gatework, or the `brainrc-gatework` skill, where it said spec-agent.
- `validator.py` no longer imports the alias tables from `brainrc.naming`, so core can drop them.

## 0.7.3 (2026-11-18)

- The README links brainrc's docs site: Gatework's page for how it works, and Extensions on the
  packs page for `[extensions.gatework]`, in place of the old `docs/spec-agent.md` and
  `docs/packs.md` files on GitHub.
- The plugin description names the `brainrc-gatework` engine, not spec-agent.

## 0.7.2 (2026-11-14)

- `requires_core` allows brainrc core 0.8 (`>=0.7, <0.9`). Core 0.8.0 moved the lock to version 2
  for pack permissions and changes nothing Gatework depends on; with the old `<0.8`, `apply` on
  core 0.8.0 refused the default pack.

## 0.7.1 (2026-11-12)

- The roles link check accepts `..\..\agents`, the form git on Windows stores, so a Windows clone with symlinks enabled validates.

## 0.7.0 (2026-11-12)

- Gatework moves to its own repository, brainrc/gatework, from brainrc 0.7.0's `packs/gatework`,
  with its history. Its content is unchanged. brainrc installs it from here as its default pack
  (`[gatework]` in brainrc's `packs.toml`, pinned to a tag).
- Gatework is its own plugin for Claude Code, Codex, Cursor and Antigravity CLI. Claude Code names
  its roles `gatework:<role>`; spec-agent still tries `brainrc:<role>` and `ai-config:<role>`.
- The proof guard reads core's secret patterns from the hooks `brainrc apply` installs, or from the
  brainrc checkout `$BRAINRC_CORE` names.
