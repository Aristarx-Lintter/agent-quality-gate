.PHONY: check test fmt install-local

check:
	./scripts/check.sh

test:
	cargo test --locked

fmt:
	cargo fmt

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
