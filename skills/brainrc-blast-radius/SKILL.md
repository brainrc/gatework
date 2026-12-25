---
name: brainrc-blast-radius
description: List what depends on the code a change touches (callers, configs, harnesses, docs) and how each was checked, before a high-risk change is delivered. Use at Gatework's Deliver step when `brainrc risk` says high, or when asked what a change could break.
---

# Blast radius

A high-risk change can break things the diff doesn't show. Before it ships, name each thing that
depends on what changed and how it was checked, so the reviewer sees the gaps. Adapted, with
credit, from the blast-radius workflow in Cursor's pstack (MIT, github.com/cursor/plugins).

## 1. What changed

From `git diff --name-only <base>...HEAD` and the diff itself: each changed file, and each name
other code can use that the diff adds, renames, removes or changes the behaviour of (a function, a
CLI flag, a config key, a hook, an environment variable, a rule id).

## 2. What depends on it

For each file and name, look for:

- **Callers:** `git grep -n -w <name>`, imports of the file, scripts that run it.
- **Configs:** settings fragments, manifests, workflows and pack files that name the file or key.
- **Harnesses:** for a hook or a guard, every adapter that loads it (each `overrides/<tool>/`).
- **Docs:** pages that describe the behaviour, so they still agree with it.

Read what you find; a hit in a comment or a changelog isn't a dependent.

## 3. How each was checked

For each dependent, the test or command that exercised it after the change (its name, and the
result from `verify.md` or a fresh run), or `not checked` and why. Don't count a test that doesn't
reach the dependent.

## 4. Write it down

Write `specs/<slug>/blast-radius.md`: one table, `| Dependent | Kind | Checked by |`, the
`not checked` rows first, then a one-line summary (`7 dependents, 6 checked, 1 not checked`). The
Deliver gate shows the summary and every `not checked` row.

## Never

Edit code, add tests or take an outward step here: this skill only reports. A missing check is a
finding for the user to weigh at the gate, not a fix to make now.
