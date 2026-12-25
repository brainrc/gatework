---
name: brainrc-ticket-local
description: Ticket connector for work items stored as markdown files in the repo, for offline work, personal projects, and testing Gatework. Use when Gatework works on a local:<path> ref or a free-text request, or when asked to create or update a local ticket file.
---

# brainrc-ticket-local

Implements the ticket connector interface: `fetch`, `list`, `next`, `dependencies`, `comment`, `transition`, `link_pr`, `create`.

## File format

```markdown
---
id: 7
title: Add --shout flag
status: open            # open | in-progress | done
pr:                     # filled by link_pr
---
Free-form description of the request.
```

Optional: `depends_on: [local:tickets/005-greet-name.md]` (flow list, refs relative to the
project root; absent = none). An epic is a ticket with `children: [local:..., ...]`; the list
order is the epic order. `ready: true` and `assignee: <name>` feed `next`.

Only `title` is required. Missing `id` → use the file name's leading number, or the next
unused number under `specs/`.

## Refs

- `local:path/to/ticket.md`: an existing file.
- Free text (`/brainrc-work add a --shout flag`): create `specs/tickets/<NNN>-<slug>.md` with the text
  as the body and `status: open`, then treat it as `local:` that file.

## fetch

Read the file and write `ticket.md` per the `brainrc-gatework` state reference (body inside the
untrusted-content fence, same as any other source).

## list (campaign mode)

The ticket files in a directory (`local:tickets/`) or matching a glob, with `status: open`.
Read only the frontmatter until a member is chosen.

## next (read-only, optional)

Among the ticket files in `specs/tickets/` (or the directory given, `--next local:tickets/`),
pick the one with `status: open`, `ready: true`, no `assignee:` value and no run under way (the skip list), lowest `id` first.
Read only the frontmatter. Return its `local:` ref, or `none`.

## dependencies (read-only, optional)

Per child, read `depends_on:` from the frontmatter and return
`{ "source": "frontmatter", "depends_on": [<refs>] }`, or `{ "source": "none", "depends_on": [] }`
when absent. `list` on an epic returns its `children:` in listed order. A predecessor's
state is its `status:` and `pr:` (branch name only when there is no remote). With no remote,
only the user saying "merged" releases the next child.

## create (outward: after an approved Ticket gate)

Write `specs/tickets/<NNN>-<slug>.md`: `<NNN>` is one more than the highest leading number
in that directory, `<slug>` is the title lowercased to `[a-z0-9-]` only. Frontmatter: `id: <NNN>`,
`title` as one double-quoted line (control characters removed, `\` and `"` escaped), `status: open`,
`pr:`, and `epic: <ref>` for an epic member, where the epic must be a `local:specs/tickets/` file.
An empty slug becomes `ticket`. Copy the
body from the draft file, never through a shell string. Add the new ref to the epic's `children:`
when given. Return `local:specs/tickets/<NNN>-<slug>.md` (refs are relative to the project root).

## comment / transition / link_pr (Deliver stage, after the gate)

These edit a file in the repo, not an external system, but still wait for the Deliver gate
so every connector behaves the same.
- **comment:** append `## Update <ISO date>` plus the text of `ticket-comment.md`, replacing
  `<PR_URL>` with the PR URL, or with `none (branch <branch>)` when no PR was opened.
- **transition:** set `status:` (`in-progress` at intake is allowed without a gate; `done` at deliver).
- **link_pr:** push and open the PR as with brainrc-ticket-github when a GitHub remote exists (outward,
  gated). Otherwise skip the PR, and record the branch name in `pr:`.
