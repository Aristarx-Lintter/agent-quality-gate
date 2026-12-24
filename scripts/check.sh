#!/usr/bin/env bash
set -euo pipefail

cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/.."

echo "==> cargo fmt --check"
cargo fmt --check

echo "==> cargo clippy --locked --all-targets -- -D warnings"
cargo clippy --locked --all-targets -- -D warnings

echo "==> cargo test --locked"
cargo test --locked

echo "check.sh: PASS (fmt, clippy, test)"
