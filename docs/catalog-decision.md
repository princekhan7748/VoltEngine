# ADR: equipment catalog storage — JSON standards packs, not SQLite (F1)

**Date:** 2026-12-12 · **Status:** accepted (database deferred)

## Decision

Keep the equipment catalog as **JSON files inside standards packs**
(`standards/packs/<pack-id>/catalog/*.json`), versioned with the repo,
integrity-locked by SHA-256 in `standards/registry.json`, and validated
against `standards/schemas/catalog.schema.json` (pack manifests are
Pydantic models in `core/src/voltengine/packs/models.py`). This formally
amends the PRD's SQLite-catalog proposal.

## Why

- Packs are **signed-off data releases**, not runtime state: they are
  authored/reviewed offline, shipped read-only in the installer
  (`resources: standards/packs/`), and must be diffable in git. A SQLite
  file would hide data changes from review.
- The catalog is small (hundreds of records per pack, five files:
  cables, breakers, transformers, inverters, relays_tcc). In-memory
  dict lookup (`ResolvedPack.catalog`) is instant; there is no query
  workload that needs SQL.
- Pack install/rollback (`packs/installer.py`) already treats a pack as
  an atomic, backed-up folder — SQLite would complicate that lifecycle
  for no gain.
- Search is covered without a database: `volt-pack search <query>`
  (`packs/cli.main`) scans catalog records case-insensitively with
  optional kind filtering.

## Revisit triggers

Reconsider SQLite (or another embedded store) when any of these holds:

1. Catalog grows past ~10k records per pack or search latency is noticed.
2. The app needs **runtime writes** to the catalog (user libraries F4
   with concurrent editing, per-project overrides with merge semantics).
3. Multi-user/team catalogs need transactional updates.

Until then, F4 (private library import/export) should also be JSON/CSV
files in the project `.volt` directory, following the same pattern.

## Consequences

- F2/F6 (manufacturer presets, catalog breadth) author JSON records in
  packs — no schema migration needed beyond `catalog.schema.json`.
- Web browse/search UI (F1 remainder) reads the resolved pack catalog
  through the API; no new storage layer.
