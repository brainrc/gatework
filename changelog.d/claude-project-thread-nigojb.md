---
bump: minor
---
- Connectors can implement an optional read-only `next`: the highest-ranked unassigned ready ticket (sprint or milestone first, then the ready backlog). GitHub, Jira and local implement it, and `/brainrc-work --next [github|jira|local:<dir>]` runs the ticket it returns; a connector without it says so and stops (#19).
- Run budgets: `--budget tokens=N,usd=X,minutes=N` on `/brainrc-work` (a campaign's with `--campaign`), or `budget` in a pack's or this machine's `[extensions.gatework]`; the default is 240 minutes. `run_budget.py` checks it before every stage and dispatch, and a reached budget stops the run (`--oneshot`: a draft `[blocked]` PR) (#20).
- Specs gain an optional `## Success measures` table, drafted by the analyst and shown at the Spec gate. After release, a `measure` stage reads each measure (a `manual` one from the user), writes `outcome.md` with met, missed or inconclusive, and stops at an Outcome gate before any ticket comment or follow-up (#18).
- `run_worktree.py list` and `remove`: list each run's worktree, and remove a finished run's clean worktree after its PR merges or closes (never forced; its branch stays). Batch members run at the same time in subagent mode, and `/brainrc-gatework-status --worktrees` lists the worktrees (#22).
- A run's last records reach main on the next open PR (`run_records.py carry`); merging main into a stacked PR settles run-record conflicts by itself (`run_records.py resolve`) and any other conflict stops; stacked PR bodies state the merge order (#21).
