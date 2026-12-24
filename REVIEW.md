# Review Checklist (`agent-quality-gate`)

Focus strictly on catastrophic bugs and invariants. Cap minor feedback at **Nit <= 5**.

Every finding MUST cite exact `file:line` evidence from the diff or repository. Do not skip generated or lock files (`Cargo.lock`, generated templates, policies) when reviewing changes.

## Hard-Reject Conditions

1. **Any fail-open path:** crash, panic, empty/invalid stdin, malformed JSON, unknown flag, missing binary, version mismatch, or unsupported client capability must never return or degrade to `Allow`.
2. **Forbidden Rust constructs:** `unwrap()`, `expect()`, `panic!()`, `todo!()`, `unimplemented!()`, `dbg!()`, or `unsafe` in production code (avoid in tests as well).
3. **Path resolution mismatch:** divergence between raw relative path, canonical `realpath`, symlink target, or hardlink identity (`st_dev`/`st_ino`) when guarding protected files.
4. **PR-controlled policy in CI:** reading `.quality-gate.json` or `REVIEW.md` from the PR branch/workspace instead of `origin/$BASE` (`$BASE_SHA`).
5. **Network calls inside hooks:** any `curl`, `wget`, HTTP request, or download path reachable from `PreToolUse`, `PostToolUse`, `Stop`, or `run-hook.sh`.
6. **Weakened gates:** relaxing `[lints]` in `Cargo.toml`, weakening `scripts/check.sh`, deleting/skipping tests, or diluting this `REVIEW.md`.
7. **Skipped lock/generated files:** omitting `Cargo.lock` or embedded policy/template diffs from review.
