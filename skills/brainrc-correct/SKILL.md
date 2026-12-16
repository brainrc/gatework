---
name: brainrc-correct
description: Turn a correction into a lasting fix (a check, a rule line or a skill edit) proposed as a draft change for approval. Use when the user corrects the agent ("no, don't…", "you keep…", "stop doing…") or a retro names a mistake that recurred.
---

# Correct

A correction said once dies with the session. Make the smallest change that stops it recurring,
and let a person approve it. Adapted, with credit, from the correct workflow in Cursor's pstack
(MIT, github.com/cursor/plugins).

## 1. Name the mistake

- One line: what the agent did, and what it should do instead, in the user's words.
- Look for earlier cases: `git log --grep`, reverts, review comments, `retro.md` files and the
  repo's agent instructions (AGENTS.md, CLAUDE.md, rules/). Two or more make it a class.
- A one-off judgment call with no pattern gets no change: say so and stop.

## 2. Pick the highest fix that works

In this order; take the first that would have caught the case:
1. **A check:** a test, lint, validate rule or CI step that fails on the mistake. Prefer it.
2. **A type or structure** that makes the mistake impossible to write.
3. **A rule line:** one short imperative line in the repo's rules or AGENTS.md, for judgment
   calls only.
4. **A skill edit:** a line in the skill that should have guided the step.

If the repo keeps a rule table (brainrc's `docs/enforcement.md`), add or update its row.

## 3. Prove it

- For a check: show it fails on the past mistake (the reverted commit, or a fixture of it) and
  passes on the fix. Run the same command CI runs. Do it in a scratch worktree outside the repo
  (`git worktree add "$(mktemp -d)/prove" HEAD`). Whether the proof passes or fails, remove it
  with `git worktree remove --force <path>` (the new check is untracked, so plain `remove`
  refuses), so the user's tree is left as it was.
- For a rule or skill line: quote the case it would have changed.
- An exception the check allows needs a reason on the same line.

## 4. Propose, don't write

Show the draft as a diff with the case, the fix level and why higher levels don't fit, then
⛔ stop for approval. Never write, commit or push the change without it; the scratch worktree
in step 3 is the only exception, and it's gone before you ask. Inside a Gatework run,
record it in `retro.md` under improvements instead, for the person to take up.

## Never

- Write a rule when a check would catch the mistake.
- Turn one person's preference into a repo-wide rule without saying it's a preference.
- Change another pack's or another repo's files; name the change for its owner instead.
