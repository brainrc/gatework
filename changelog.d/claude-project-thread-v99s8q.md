---
bump: patch
---
- The Deliver stage first records an approved gate's shell steps (push, `gh pr create`,
  `gh issue comment`, `gh issue edit`) with `brainrc gate approve` when brainrc has it, so the guard
  asks once for them instead of once per step. MCP steps still ask, and an `auto` run asks per step
  as before. `state.json` lists `approvals` as written only by that command (brainrc #412).
