# Repository Instructions (`agent-quality-gate`)

See [design.md](design.md) for architecture, invariants, and roadmap.

- **Single verification command:** run `./scripts/check.sh` before claiming work is done. Do not skip steps or substitute partial checks.
- **Do not weaken quality gates:** never relax `[lints]` in `Cargo.toml`, weaken `scripts/check.sh`, delete/skip tests, or dilute `REVIEW.md`.
- **Fail-closed Rust invariants:** no `unsafe`, `unwrap()`, `expect()`, `panic!()`, `todo!()`, `unimplemented!()`, or `dbg!()`. Errors, panics, malformed inputs, and unsupported client capabilities must never degrade to `Allow`.
- **Zero-network hooks:** hooks and shims must remain strictly deterministic and offline.
- **Workflow for v0.1+:** plan and track changes through OpenSpec (`openspec/`) and `llm-loop-epic` rather than ad-hoc edits or a root `tasks.md`; validate spec changes with `make openspec-validate` (`openspec validate --all --strict`).
