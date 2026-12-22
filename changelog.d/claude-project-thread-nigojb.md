---
bump: patch
---
- The validator names a `[[extensions.gatework.domains]]` row whose `skills` isn't a list of skill names (`skills = 5`, `true` or `"acme-deploy"`) instead of crashing or reading a string letter by letter, skips such rows when it warns, and renders them with an empty skills cell (#28).
- `brainrc-correct` proves a new check in a scratch worktree outside the repo and force-removes it whether the proof passes or fails, so nothing is left in the user's tree before approval; step 4's "never write" names that one exception (#27).
- Tests: the fixture domain skill has the four headings brainrc's validate now looks for, so the suite passes against brainrc's current main.
