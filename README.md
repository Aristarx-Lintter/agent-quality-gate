# `agent-quality-gate` (`quality-guard`)

Полиглотный и кросс-агентный **fail-closed** контур контроля качества кода и защиты проверок от ослабления AI-агентами (`Antigravity`, `Claude Code`, `OpenCode`, `llm-loop`, CI на `GitHub` / `Forgejo` / `GitVerse`).

## Навигация

- [Архитектура и 5 контуров защиты](design.md#5-пять-контуров-защиты-от-обходов-defense-in-depth)
- [Двухуровневая модель политик](design.md#4-двухуровневая-модель-политик-hard-invariants--strict-by-default)
- [Language Packs и профили качества](design.md#8-эталонные-полиглотные-language-packs-конец-2026-фокус-на-анти-ai-деградацию) · [Профили `canon-strict` и `ui-design`](design.md#81-опциональные-профили-качества-canon-strict-и-ui-design)
- [Roadmap (`v0.1` → `v0.3`)](design.md#11-этапы-реализации-roadmap)
- Правила репозитория: [AGENTS.md](AGENTS.md) · Чеклист ревью: [REVIEW.md](REVIEW.md)

## Версии

| Версия | Статус | Что внутри |
|---|---|---|
| **`v0.1`** (`main`, Step 0) | Реализовано | Fail-closed ядро и CI: модель вердиктов ([`decision-model`](openspec/specs/decision-model/spec.md), `src/decision.rs`), CLI-вход `hook` с лимитом 16 MiB и протоколами `agy`/`claude`/`opencode` ([`hook-cli-protocol`](openspec/specs/hook-cli-protocol/spec.md), `src/main.rs`, `src/lib.rs`), 11 интеграционных тестов (`tests/fail_closed.rs`), CI из 5 джобов + `ci-gate` (`.github/workflows/ci.yml`). |
| **`v0.1.1`** (эта ветка) | OpenSpec + дизайн | 1) [Закрытие пробелов защиты](openspec/changes/harden-protected-targets/proposal.md): `justfile`, `scripts/check*.py`, `tests/test_architecture*.py`, `openspec/`, `[tool.vulture]`, `.gitignore` ([`design.md` §5](design.md#5-пять-контуров-защиты-от-обходов-defense-in-depth)).<br>2) [OpenCode + канон-профили](openspec/changes/add-canon-and-ui-packs/proposal.md): контракт адаптера/плагина OpenCode, Python-профиль `canon-strict` и UI-пакет `ui-design` ([`design.md` §8.1](design.md#81-опциональные-профили-качества-canon-strict-и-ui-design)). |

## Команды репозитория

Сам репозиторий собирается через [`Makefile`](Makefile) (под защитой `CODEOWNERS`); защита `justfile` / `Justfile` добавлена в правила `quality-guard` для подключаемых проектов.

| Команда | Что делает |
|---|---|
| `./scripts/check.sh` *(или `make check`)* | Полный гейт: `cargo fmt --check`, `clippy -D warnings`, `cargo test --locked` |
| `make openspec-validate` | Строгая проверка `openspec/specs`, `openspec/changes`, `archive` и `lifecycle` |
| `make test` / `make fmt` | Только тесты (`cargo test --locked`) / форматирование |
| `make install-local` | Сборка release-бинаря и установка в `~/.local/bin/quality-guard` (`0555`) |
