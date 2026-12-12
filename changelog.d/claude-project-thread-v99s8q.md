---
bump: patch
---
- The Deliver stage records the approved push and PR with `brainrc gate approve` when brainrc has
  it, so the guard asks once for the gate's steps instead of once per step; `state.json` documents
  the signed `approvals` record that command writes (brainrc #412).
