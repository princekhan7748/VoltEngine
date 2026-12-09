# VoltEngine Standards Packs

Standards Packs keep regional grid defaults, declarative rules, equipment data, indicative rates, report templates, translations, and short engineering notes outside the country-agnostic core. Each pack has a `pack.volt.json` manifest and may extend another versioned pack.

Inheritance merges grid defaults and rules recursively, replaces catalog entries with matching IDs, and overlays currencies, locales, and template names. Use `volt-pack validate standards/packs/<id>` to check schemas and references, `volt-pack list` to enumerate packs, and `volt-pack lock` to write deterministic hashes to `registry.json`.

To add a pack, create `standards/packs/<pack-id>/`, add a manifest and its referenced assets, select an `extends` parent if appropriate, keep catalog IDs stable, include rates for every catalog item you introduce, and run validation followed by `volt-pack lock`. Values marked typical are engineering estimates and should be checked against current manufacturer data and the governing local adoption.
