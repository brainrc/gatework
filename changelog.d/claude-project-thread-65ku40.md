---
bump: patch
---
- Gates follow risk as well as size (brainrc/brainrc#420): the engine grades the planned paths with
  `brainrc risk --json` at sizing and the branch's diff before Deliver (saving a higher grade over
  `.runs/risk.json`), and
  `scripts/risk_gates.py mask` gives a high-risk run at least Spec, Plan and Deliver however small
  it is. A trivial docs run still asks only at Deliver. With no `brainrc risk`, risk is `unknown`
  and the size alone decides, as before.
- On a low-risk run, an in-scope fix to the run's own draft PR pushes during `watch` without the
  Push gate, logged in `log.md` (brainrc/brainrc#421). `risk_gates.py push` decides: a fix that
  raises the diff's risk, touches a path outside the run's diff, changes only tests, or comes with a
  review reply asks.
