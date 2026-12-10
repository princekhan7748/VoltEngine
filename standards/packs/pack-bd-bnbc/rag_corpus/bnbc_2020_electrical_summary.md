# BNBC 2020 electrical summary (verified 2026-12-10)

Bangladesh National Building Code 2020 (S.R.O. No. 55-Law/2020, Gazette
11 Feb 2021), Part 8 Chapter 1 covers building electrical installations.
Key values used by this pack, in paraphrase with sources:

| Topic | BNBC 2020 provision | Pack treatment |
|---|---|---|
| Voltage drop | Drop from a distribution point to the farthest load point shall not exceed **2.5%** (Sec 1.3.9.2(a), Sec 1.3.7.2); lighting circuits limited to 30 m unless drop is under **1%** (Sec 1.3.4.3(m)) | `total_from_transformer_max: 2.5` (measured from transformer LV bus); `lv_lighting_max: 1.0` reference-only |
| Nominal voltage | **230 V AC single-phase, 400 V AC three-phase** (Sec 1.1.4); installations up to 415 V AC | 0.4 kV buses; tolerance bands inherited from IEC 60038 (BNBC states no ±% bands) |
| Substation threshold | 11 kV/0.4 kV substation required when building load **exceeds 50 kW**, applying at least 80% load factor (Sec 1.3.18.1) | `substation_review_above_50kw` trigger. Secondary reports cite a later notification raising this to 80 kW — verify current DISCO notification |
| Earthing | Earthing-system resistance after installation shall be **around 1 ohm** (Sec 1.3.32.7); substation mesh < 0.25 ohm is BPDB pre-commissioning practice | Documented in `rules.yaml` `earthing:` (not yet solver-evaluated) |
| Protection | Devices must interrupt any short-circuit current without danger and be coordinated for discrimination (Sec 1.3.30). BNBC does not mandate IEC 60909 or a specific duty margin | IEC pack values kept as engineering practice |

Sources: BNBC 2020 Part 8 Ch.1 gazette text mirrored at
https://rmgcode.com/safety/bnbc-2020/part-8/chapter-1/ (official gazette
PDF linked there); Power Division specification PDF (same 2.5% wording).
Clause behaviour can depend on authority interpretation — confirm with the
distribution company (DISCO) and current notifications before compliance use.
