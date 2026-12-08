# **VoltEngine Standards Pack Repository (`voltengine-standards`) — Schema & Architecture Specification (v1.0)**

# **1\. Design Goals & Inheritance Model**

The VoltEngine platform delegates domain rules, engineering physics parameters, equipment libraries, and compliance validation criteria away from the core simulation engines to specialized Standards Packs. The system architecture enforces three operational design goals:

* **Zero Hardcoded Country Logic:** VoltEngine Core maintains no jurisdiction-specific voltage tolerances, thermal limits, protection philosophies, cable library definitions, or utility reporting schemas. Core execution binaries depend solely on numerical methods (Newton-Raphson, primal-dual interior point, sequence network decomposition). Regional parameters are ingested at runtime from the `voltengine-standards` registry or authenticated enterprise endpoints.  
* **Composable Inheritance (`extends`):** Regional and utility implementations do not clone foundational IEC or ANSI structures. Child packs specify a parent reference via an `extends` directive (e.g., `"extends": "pack-iec-global@1.0.0"`). The runtime merges parent JSON/YAML trees using atomic property replacement, catalog item ID concatenation, and localized rule overrides.  
* **Deterministic Provenance:** Projects serialized under the `.volt` format capture exact environmental dependencies inside a `standards-pack.lock.json` lockfile. Simulations, load flows, breaker duties, and printed regulatory exhibits lock directly to the Pack ID, Semantic Version, and cryptographic SHA-256 digest, preventing retrospective calculation drift when underlying regional libraries update.

```
+-------------------------------------------------------------------------+

|                           pack-iec-global@1.0.0                         |
|---|
+------------------------------------+------------------------------------+
                                     |
                                     | extends
                                     v
+------------------------------------+------------------------------------+
|                             pack-eu-entsoe                              |
|           - rules.yaml: EN 50160 bus voltage profile [0.90 - 1.10 pu]   |
|           - catalog/cables.json: CENELEC HD 603 S1 specifications       |
|           - rates/eur.json: ENTSO-E market regional installation rates  |
|           - templates/compliance_report.html.j2: CE & ENTSO-E layout   |
+-------------------------------------------------------------------------+
```

# **2\. Repository Directory Structure (`voltengine-standards/`)**

The repository directory layout segregates machine-readable schemas, production standards packs, and administrative toolchains:

```
voltengine-standards/
├── registry.json                  # Master index of verified packs, versions & SHA-256 hashes
├── schemas/
│   ├── pack.volt.schema.json      # JSON Schema for pack.volt.json manifest
│   ├── rules.yaml.schema.json     # JSON Schema for rules.yaml validation
│   ├── catalog.schema.json        # JSON Schema for Layer 4 equipment records
│   └── rates.schema.json          # JSON Schema for multi-currency BOM rate cards
├── packs/
│   ├── pack-iec-global/           # Default 50 Hz Global IEC baseline
│   │   ├── pack.volt.json
│   │   ├── rules.yaml
│   │   ├── catalog/               # cables.json, transformers.json, breakers.json, relays_tcc.json
│   │   ├── rates/                 # usd.json, eur.json
│   │   ├── templates/             # compliance_report.html.j2, arc_flash_label.html.j2
│   │   ├── rag_corpus/            # iec_60909_summary.md, iec_60364_vdrop.md
│   │   └── locales/               # en.json
│   ├── pack-ansi-us/              # Default 60 Hz North America (ANSI/IEEE/NEC/NFPA 70E)
│   ├── pack-eu-entsoe/            # Extends pack-iec-global (EN 50160, CGMES, EUR)
│   ├── pack-in-cea/               # Extends pack-iec-global (CEA, IS 732/1554, INR)
│   ├── pack-bd-bnbc/              # Extends pack-iec-global (BNBC 2020, SREDA 2025, BDT, bn.json)
│   └── pack-me-gcc/               # Extends pack-iec-global (DEWA/SEC/Kahramaa, AED/SAR)
└── cli/
    └── volt_pack_validator.py     # CI validator & test runner (`volt-pack validate`)
```

# **3\. Manifest Specification: `pack.volt.json`**

## **3.1 Base Pack Example (`packs/pack-iec-global/pack.volt.json`)**

```
{
  "$schema": "../../schemas/pack.volt.schema.json",
  "id": "pack-iec-global",
  "name": "IEC Global Baseline (50 Hz)",
  "version": "1.0.0",
  "extends": null,
  "maintainers": [
    "VoltEngine Core Team"
  ],
  "license": "Apache-2.0",
  "engine_compat": ">=1.0.0 <2.0.0",
  "grid_defaults": {
    "frequency_hz": 50,
    "symbol_standard": "IEC_60617",
    "short_circuit_standard": "IEC_60909",
    "protection_curve_standard": "IEC_60255",
    "arc_flash_standard": "IEEE_1584_2018",
    "unit_system": "metric",
    "default_currency": "USD",
    "supported_currencies": [
      "USD",
      "EUR",
      "GBP"
    ],
    "nominal_voltages_kv": [
      0.4,
      0.69,
      6.6,
      11.0,
      20.0,
      33.0,
      66.0,
      110.0,
      132.0,
      220.0,
      400.0
    ]
  },
  "entry_points": {
    "rules": "rules.yaml",
    "catalog": [
      "catalog/cables.json",
      "catalog/transformers.json",
      "catalog/breakers.json",
      "catalog/relays_tcc.json"
    ],
    "rates": {
      "USD": "rates/usd.json",
      "EUR": "rates/eur.json"
    },
    "templates": {
      "compliance_pdf": "templates/compliance_report.html.j2",
      "arc_flash_label": "templates/arc_flash_label.html.j2"
    },
    "rag_corpus": "rag_corpus/",
    "locales": {
      "en": "locales/en.json"
    }
  }
}
```

## **3.2 Regional Override Example**

### **ANSI/US Baseline (`packs/pack-ansi-us/pack.volt.json`)**

```
{
  "$schema": "../../schemas/pack.volt.schema.json",
  "id": "pack-ansi-us",
  "name": "North American ANSI/IEEE Baseline (60 Hz)",
  "version": "1.0.0",
  "extends": null,
  "maintainers": [
    "VoltEngine Core Team"
  ],
  "license": "Apache-2.0",
  "engine_compat": ">=1.0.0 <2.0.0",
  "grid_defaults": {
    "frequency_hz": 60,
    "symbol_standard": "IEEE_315",
    "short_circuit_standard": "ANSI_C37",
    "protection_curve_standard": "IEEE_C37_112",
    "arc_flash_standard": "IEEE_1584_2018",
    "unit_system": "imperial",
    "default_currency": "USD",
    "supported_currencies": [
      "USD",
      "CAD"
    ],
    "nominal_voltages_kv": [
      0.208,
      0.48,
      4.16,
      12.47,
      13.8,
      34.5,
      69.0,
      138.0,
      230.0,
      345.0,
      500.0
    ]
  },
  "entry_points": {
    "rules": "rules.yaml",
    "catalog": [
      "catalog/cables.json",
      "catalog/transformers.json",
      "catalog/breakers.json",
      "catalog/relays_tcc.json"
    ],
    "rates": {
      "USD": "rates/usd.json"
    },
    "templates": {
      "compliance_pdf": "templates/compliance_report.html.j2",
      "arc_flash_label": "templates/arc_flash_label.html.j2"
    },
    "rag_corpus": "rag_corpus/",
    "locales": {
      "en": "locales/en.json"
    }
  }
}
```

### **Regional Child Inheritance (`packs/pack-eu-entsoe/pack.volt.json`)**

```
{
  "$schema": "../../schemas/pack.volt.schema.json",
  "id": "pack-eu-entsoe",
  "name": "European Continental Interconnection (ENTSO-E)",
  "version": "1.0.0",
  "extends": "pack-iec-global@1.0.0",
  "maintainers": [
    "VoltEngine EU Working Group"
  ],
  "license": "Apache-2.0",
  "engine_compat": ">=1.0.0 <2.0.0",
  "grid_defaults": {
    "default_currency": "EUR",
    "supported_currencies": [
      "EUR"
    ]
  },
  "entry_points": {
    "rules": "rules.yaml",
    "catalog": [
      "catalog/cables_cenelec.json"
    ],
    "rates": {
      "EUR": "rates/eur.json"
    },
    "templates": {
      "compliance_pdf": "templates/compliance_report.html.j2"
    },
    "locales": {
      "de": "locales/de.json",
      "fr": "locales/fr.json"
    }
  }
}
```

# **4\. Declarative Compliance Rules Specification: `rules.yaml`**

VoltEngine executes a multi-layer evaluation pipeline across the system architecture. To eliminate duplicated parsing and divergence between services, Layer 2 (Solver Verifier), Layer 3 (Compliance Checklist UI), and Layer 5 (MCP/LangGraph Agentic Verifier) ingest the identical `rules.yaml` file:

* **Layer 2 (Solver Hub):** Loads numerical threshold limits to validate convergence envelopes, calculate thermal overload percentages, compute short-circuit limits (\$I\_k''\$, \$i\_p\$), and verify protective curve margins (\$\\Delta t \\ge \\text{CTI}\$).  
* **Layer 3 (UI Presentation):** Ingests threshold boundaries directly to project pass/warning/fail state badges, tabular deviation views, and client checklist matrices.  
* **Layer 5 (Agent Execution):** Evaluates `conditional_triggers` and rule blocks as evaluation constraints within LangGraph diagnostic tools, preventing LLM hallucinations by asserting physical boundaries.

```
schema_version: "1.0"
pack_id: "pack-iec-global"

load_flow:
  bus_voltage_pu:
    normal_min: 0.95
    normal_max: 1.05
    warning_min: 0.93
    warning_max: 1.07
    contingency_n1_min: 0.90
    contingency_n1_max: 1.10
  voltage_drop_percent:
    lv_lighting_max: 3.0        # IEC 60364-5-52 Table G.52.1
    lv_power_feeder_max: 5.0    # IEC 60364-5-52 Table G.52.1
    total_from_transformer_max: 5.0
  thermal_loading_percent:
    cable_warning: 80.0
    cable_critical: 100.0
    transformer_warning: 80.0
    transformer_critical: 100.0
  power_factor:
    min_lagging: 0.90
    target_corrected: 0.95

short_circuit:
  standard: "IEC_60909"
  c_factor_max_lv: 1.05
  c_factor_max_hv: 1.10
  breaker_duty_safety_margin_percent: 10.0   # Flag if Ik'' > 90% of Icu
  require_peak_making_check: true            # Verify ip <= Icm

protection_coordination:
  min_cti_seconds: 0.30                      # Minimum Coordination Time Interval (Electromechanical/Solid-State margin)
  curve_family_default: "IEC_STANDARD_INVERSE"
  transformer_damage_margin_percent: 15.0

arc_flash:
  standard: "IEEE_1584_2018"
  max_incident_energy_cal_cm2_warning: 8.0   # PPE Category 2 threshold
  max_incident_energy_cal_cm2_critical: 40.0 # Boundary limit for working on energized gear

harmonics:
  standard: "IEEE_519_2022"
  thd_v_max_percent_lv: 8.0                  # Bus nominal <= 1 kV
  thd_v_max_percent_mv: 5.0                  # 1 kV < Bus nominal <= 69 kV

der_interconnection:
  max_export_ratio_of_sanctioned_load: 1.00
  max_voltage_rise_percent: 3.0
  anti_islanding_required: true

conditional_triggers:
  - id: "substation_sizing_reserve"
    description: "Verify minimum transformer loading margin for new industrial substations"
    condition: "total_load_kw > 50"
    check: "transformer_loading_percent <= 80.0"
    severity: "warning"
    reference: "IEC_GLOBAL_BEST_PRACTICE"
```

# **5\. Equipment Catalog (`catalog/*.json`) & Multi-Currency Rate Cards (`rates/*.json`)**

## **5.1 Cable Record (`catalog/cables.json`)**

```
[
  {
    "id": "cbl-iec-cu-xlpe-4c-240",
    "name": "0.6/1kV 4x240 mm² Cu/XLPE/SWA/PVC",
    "standard": "IEC_60502-1",
    "conductor": "Cu",
    "insulation": "XLPE",
    "size_mm2": 240.0,
    "cores": 4,
    "r_ohm_per_km": 0.098,
    "x_ohm_per_km": 0.072,
    "c_nf_per_km": 420.0,
    "max_i_ka": 0.535,
    "rated_kv": 1.0
  }
]
```

## **5.2 Transformer Record (`catalog/transformers.json`)**

```
[
  {
    "id": "tx-iec-11-04-2000kva",
    "name": "2000 kVA 11/0.433 kV Cast Resin Transformer",
    "sn_mva": 2.0,
    "vn_hv_kv": 11.0,
    "vn_lv_kv": 0.433,
    "vk_percent": 6.0,
    "vkr_percent": 1.15,
    "pfe_kw": 3.8,
    "i0_percent": 0.6,
    "vector_group": "Dyn11",
    "tap_range": {
      "min_percent": -5.0,
      "max_percent": 5.0,
      "step_percent": 2.5
    }
  }
]
```

## **5.3 Multi-Currency Rate Card (`rates/usd.json`)**

```
{
  "currency": "USD",
  "effective_date": "2025-01-01",
  "items": {
    "cbl-iec-cu-xlpe-4c-240": {
      "unit": "meter",
      "material_cost": 118.50,
      "installation_cost": 32.00,
      "source_note": "Global Procurement Index Q1-2025"
    },
    "tx-iec-11-04-2000kva": {
      "unit": "each",
      "material_cost": 42500.00,
      "installation_cost": 6500.00,
      "source_note": "Tier 1 OEM Master Commercial Rate Sheet"
    }
  }
}
```

# **6\. Layer 3 (Templates) & Layer 5 (RAG Corpus) Auto-Binding**

When an engineer modifies the target Standards Pack selector in the IDE top bar, VoltEngine triggers dynamic reconfiguration across the runtime layers:

| Layer | Runtime Subsystem | Target Assets Loaded | Execution Impact |
| :---- | :---- | :---- | :---- |
| **Layer 1** | SLD Canvas Engine | `symbol_standardnominal_voltages_kv` | Hot-swaps vector components between IEC 60617 and IEEE 315 notations. Re-populates nominal voltage drop-downs and single-line bus terminal snapping rules. |
| **Layer 2** | Numerical Solver Hub | `rules.yamlfrequency_hzshort_circuit_standard` | Injects system frequency (50/60 Hz), short-circuit factors (\$c\_{\\min}, c\_{\\max}\$), and thermal thresholds directly into pandapower, OpenDSS, and OpenArcs kernels. |
| **Layer 3** | BOM & Regulatory Export | `rates/*.jsontemplates/*.html.j2` | Links regional equipment IDs to local currency values. Re-renders WeasyPrint HTML/CSS contexts to generate PDF reports containing active Pack SemVer and SHA-256 fingerprint footers. |
| **Layer 5** | AI Copilot & MCP Tools | `rag_corpus/*.mdlocales/*.json` | Re-indexes the pgvector namespace to search the active standard's regulatory markdown corpus. Formats model diagnostics, tool execution results, and citations using localized language files. |

# **7\. Pack Validation CLI & Contribution Workflow (`volt-pack`)**

Standards Packs must satisfy automated validation tests prior to distribution, inclusion in `registry.json`, or enterprise private deployment.

```
+--------------------+      +--------------------+      +--------------------+      +----------------------+
| 1. volt-pack       | ---> | 2. volt-pack       | ---> | 3. volt-pack       | ---> | 4. Enterprise Git    |
|    validate        |      |    test            |      |    lock            |      |    Registry Push     |
| (Schema Integrity) |      | (Benchmark Grids)  |      | (SHA-256 Compute)  |      | (Private / Release)  |
+--------------------+      +--------------------+      +--------------------+      +----------------------+
```

## **Step 1: Structural Schema Validation**

```
volt-pack validate ./packs/pack-eu-entsoe
```

Executes static JSON Schema evaluation against `pack.volt.schema.json`, `rules.yaml.schema.json`, `catalog.schema.json`, and `rates.schema.json`. Recursively traces the `extends` ancestry to ensure target dependencies exist and resolve without circular references.

## **Step 2: Numerical & Template Integration Testing**

h  
volt-pack test ./packs/pack-eu-entsoe

````

Executes synthetic benchmark networks through Layer 2 solvers to verify that all electrical criteria define valid operational boundaries. Validates that the headless document compiler processes `templates/compliance_report.html.j2` via WeasyPrint without missing variable contexts or stylesheet parsing faults.

### Step 3: Integrity Locking & Hashing

```bash
volt-pack lock
````

Scans verified directories, calculates deterministic SHA-256 digests over all tracked files, and updates the root repository registry:

```
{
  "registry_version": "1.0",
  "updated_at": "2025-01-15T00:00:00Z",
  "packs": {
    "pack-iec-global": {
      "version": "1.0.0",
      "path": "packs/pack-iec-global",
      "sha256": "4a7d1ed414474e4033ac29ccb8653d9b048a72d39f88675c93d25244b4657062"
    },
    "pack-eu-entsoe": {
      "version": "1.0.0",
      "path": "packs/pack-eu-entsoe",
      "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    }
  }
}
```

## **Step 4: Private Enterprise Registry Ingestion**

Corporate users and consulting teams can link proprietary Git repositories directly within VoltEngine:

* Configure Git remotes using authenticated protocols: `git@github.com:enterprise-org/voltengine-standards-internal.git` or `https://dev.azure.com/enterprise-org/standards`.  
* Maintain customized catalog IDs containing proprietary unit pricing, corporate design safety margins, internal CAD title blocks, and specialized Jinja2 regulatory compliance templates.  
* Enforce organizational security policies by hosting private standards in internal version-controlled repositories without publishing intellectual property to public distribution channels.

