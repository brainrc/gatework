---
bump: patch
---
- `pack.toml` pins the pack API with `requires_api = "^1"`, so core 0.9 and later still load Gatework;
  `requires_core` stays only for cores 0.8.39 and older, which don't read `requires_api`.
