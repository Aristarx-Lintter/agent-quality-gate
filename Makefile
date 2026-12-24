.PHONY: check test fmt openspec-validate install-local

check:
	./scripts/check.sh

test:
	cargo test --locked

fmt:
	cargo fmt

openspec-validate:
	@command -v openspec >/dev/null 2>&1 || { echo "openspec CLI not found (install @fission-ai/openspec@2.4.2)" >&2; exit 1; }
	OPENSPEC_TELEMETRY=0 openspec validate --all --strict --no-interactive
	OPENSPEC_TELEMETRY=0 openspec validate --archived --no-interactive
	OPENSPEC_TELEMETRY=0 openspec lifecycle actions

install-local: check
	@test -n "$(HOME)" || { echo "HOME is not set" >&2; exit 1; }
	cargo build --release --locked --target-dir target
	mkdir -p "$(HOME)/.local/bin"
	@set -eu; \
	tmp="$$(mktemp "$(HOME)/.local/bin/.quality-guard.XXXXXX")" || exit 1; \
	trap 'rm -f "$$tmp"' EXIT; \
	cp target/release/quality-guard "$$tmp"; \
	chmod 0555 "$$tmp"; \
	mv -f "$$tmp" "$(HOME)/.local/bin/quality-guard"; \
	echo "Installed $(HOME)/.local/bin/quality-guard (mode 0555)"
