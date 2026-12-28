# Fallback: role-switch execution

Used when the harness cannot launch named subagents (Codex, Antigravity CLI, Cursor, Grok Bot, or
Claude Code without these agents installed). Same roles, same artifacts, same gates,
just sequential in one context.

For each dispatch:

1. Announce: `▶ Role: <agent> · <task>`.
2. Read `roles/<agent>.md` (next to this skill's SKILL.md; if `roles/` is missing,
   `../../agents/<agent>.md` from there). A pack's agent, such as a pack reviewer, isn't there:
   read the file `extensions.md` § Pack roles names for it. In subagent mode too, a pack reviewer
   your harness doesn't have as an agent runs this way, in the main context. With no file listed
   (brainrc core before 0.8.30), it can't run: a reviewer with veto is a stop ([guardrails.md](guardrails.md));
   one without is listed at the Deliver gate as not run. Its **Must not** and **Tools**
   lines bind you for the duration of the role, e.g. as `brainrc-code-reviewer` you do not edit files.
3. Read only the artifacts the dispatch prompt names ([handoff.md](handoff.md)).
   Don't rely on details you remember from other roles; if it isn't in an artifact, it
   isn't part of the handoff.
4. Do the work, write the handoff block, and append it to `log.md`.
5. Announce: `■ End role: <agent>`, then return to engine duties.

Cost control: in a long run, drop working detail after each role. The artifacts
hold what matters. If the harness supports compaction, compact after each completed
task.

## Review isolation

In one session the reviewer has already seen the implementer's reasoning, so limit what it reads:

- `brainrc-code-reviewer`, `brainrc-security-reviewer`, `brainrc-infra-reviewer`, every pack reviewer, and `brainrc-verifier` read only `spec.md`, the
  diff (`git diff <base>...HEAD`, or the task diff), and what their role file's **Reads** names
  (for a task, its `plan.md` entry: files and criteria, not the approach).
  Never `log.md`, handoff blocks, or your notes from earlier roles.
- Judge the code as written. If you remember why a line was written, ignore it; the reason
  isn't in the diff, so a reviewer can't rely on it.
- The verifier re-runs every command it cites; it never copies an implementer's evidence.
- An `auto` run doesn't stop here: it records `review_context: shared` and continues.
- Size standard or large, or a high-risk run at any size: before batched review, checkpoint-commit, stop, and tell the user
  that `/brainrc-gatework-resume` in a **new session** gives an independent review. If the user says to
  continue here, record `review_context: shared` in `state.json` and in `retro.md`.
