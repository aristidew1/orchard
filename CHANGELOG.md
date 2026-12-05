# Changelog

All notable changes. Versions follow semantic versioning; dates are UTC.

## [Unreleased]

## [0.1.0] - 2026-12-05

### Added
- Audit of existing projects and their licences (`docs/audit/`); isim chosen as the simulator backend.
- Parity benchmark: `ios bench run | compare | dashboard`, with isim (Linux) and xcode (macOS reference) backends.
  The six headline scores stay `null` / untested without a reference run.
- Corpus v1: ProbeKit (408 API-behaviour probes; XCTest, Swift Testing and XCUITest targets with designed outcomes),
  Screens (18 deterministic screens, 6 also in dark mode); compile probes.
- `ios` CLI: `doctor`, `setup`, `sdk list`, `device list`, `simulator create|boot|shutdown|erase|delete|snapshot|list`,
  `install`, `uninstall`, `build`, `run`, `dev`, `test`, `screenshot`, `record`, `logs`, `ui`, `tap`, `swipe`, `type`,
  `send`, `openurl`. `debug`, `archive` and `export` exit with status 2 and the reason.
- MCP server `orchard-mcp`: 38 tools, with mobile-mcp and XcodeBuildMCP tool names.
- `scripts/install.sh` (idempotent, `--dry-run`, `--from-source`), `scripts/build-isim.sh`, CI workflows (unit
  tests; Xcode reference on macOS runners).
- isim patches on `orchard/fixes`: ListFormatter `string(from:)`; NSArray / NSOrderedSet / NSDictionary Swift
  literals; `@preconcurrency` on UIViewRepresentable and UIViewControllerRepresentable; no Pango auto-hyphens at
  intra-word breaks.
