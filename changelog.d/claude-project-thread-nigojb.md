---
bump: minor
---
- Runs grade their risk with `brainrc risk` and take their gates from size and risk (`run_gates.py mask`): a high-risk change goes through Spec, Plan and Deliver at any size, a low-risk standard run skips the Plan gate, and the Deliver gate says when the diff's risk rose (brainrc #420).
- On a low-risk run, a fix for a red check or a review thread pushes without a Push gate while the diff stays low and only touches files the PR changes, using extra pushes approved at the Deliver gate; it's logged in log.md, and thread replies still wait for the gate (brainrc #421).
- A reviewer's dispatch carries proof only (the diff, the verification output, the spec and its plan entry), never the implementer's account, and every finding comes back in one handoff; a high-risk run gets a second, independent code review (brainrc #434).
- New skill `brainrc-blast-radius`: before a high-risk run's Deliver gate, it lists what depends on the changed code (callers, configs, harnesses, docs) and how each was checked, and the gate shows the summary and every unchecked row. Adapted from Cursor's pstack (MIT) (brainrc #435).
