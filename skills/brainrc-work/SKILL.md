---
name: brainrc-work
description: Take a work item from ticket to reviewed PR with Gatework (gh:<n>, jira:<KEY-n>, issue URL, local:<path>, free text, or --campaign <epic>)
argument-hint: <gh:42 | jira:PROJ-7 | issue URL | local:path.md | free text | --campaign <epic|query> | --next [github|jira|local:<dir>]> [--local] [--batch-size N] [--dry-run] [--shape playbook|ordered] [--auto] [--budget tokens=N,usd=X,minutes=N]
disable-model-invocation: true
---

Use the `brainrc-gatework` skill to work on this item end to end:

$ARGUMENTS

If a spec for this item already exists under `specs/`, resume it instead of starting over.
A spec at `stage: watch` runs `watch.md` § Resume pass (`brainrc-gatework` `references/watch.md`);
one at `stage: measure` runs `measure.md` § Run.
If `--local` is given, use `delivery: local-only`: no push, PR, or ticket updates; drafts only.
If `--campaign` is given, run campaign mode (`brainrc-gatework` `references/campaign.md`) over the
epic, query, or list of refs; `--dry-run` stops at the Campaign gate. `--shape playbook|ordered`
overrides the detected shape. `--campaign <ref>` on an existing ordered campaign resumes it
(`campaign.md` § Ordered shape).
If `--next` is given, call the ticket connector's `next` (the one named after the flag, else the
configured ticket connector, else ask which) and work on the ref it returns as if I had typed it.
First list the refs that already have a run under way (a `specs/*/state.json`, in the main
checkout or a run worktree from `run_worktree.py list`, whose `stage` isn't `done`) and have `next`
skip them, so a second `--next` starts the next ticket instead of resuming this one.
`none` means nothing is ready: say so and stop. A connector without `next`: say it can't pick the
next ticket and stop. Never claim or start a ticket `next` didn't return.
`--budget` sets the run's budget (a campaign's, with `--campaign`): `brainrc-gatework`
`references/guardrails.md` § Budgets.
Stop at every gate for my approval. Never push, open PRs, or update the ticket before the
Deliver gate is approved.
If `--auto` is given, run without gate stops instead (`brainrc-gatework` SKILL.md § Auto mode): hard stops
still stop, and delivery is a draft PR only. Without the flag, no wording of mine means `--auto`.

If `$ARGUMENTS` appears literally above, this tool didn't fill it in: use what the user typed
with this skill instead.
