# Commercial Competitor Teardown: ETAP vs. PowerFactory vs. PSS/E vs. MiPower vs. SKM vs. EasyPower vs. CYME

## 1\. Detailed Competitor Profiles

### A. ETAP (Operation Technology, Inc. / Schneider Electric)

* **What it does best:** Industry gold standard for industrial plants, nuclear facilities, and commercial microgrids. Unmatched equipment library (breakers, relays, cables, fuses), intuitive SLD-centric workflow, strong Arc Flash (IEEE 1584\) and Relay Coordination (Star TCC).  
* **What it does worst:** Bloated legacy Windows-only UI ("feels like Windows XP/2003"), exorbitant modular pricing, aggressive dongle/license enforcement, slow on massive 50,000+ bus transmission grids compared to PSS/E.  
* **Pricing & License Model:** Modular perpetual or subscription licenses; commercial packages typically range from **\$7,000 to \$50,000+ USD** depending on bus count (50 to Unlimited) and add-on modules (Arc Flash, Harmonics, Transient Stability). Academic licenses exist at discounted institutional rates.  
* **Learning Curve:** Moderate for basic load flow; steep for protection coordination and dynamic stability.  
* **File Formats:** Proprietary `.oti` / `.etap` database projects; imports/exports `.raw` (PSS/E), `.dgs`, Excel/CSV, AutoCAD `.dxf`.  
* **BD / India Usage:** Dominant in Bangladeshi RMG/industrial consulting, power plants, and top universities (BUET, KUET, RUET); widely used in Indian EPCs (L\&T, Tata Projects).

### B. DIgSILENT PowerFactory

* **What it does best:** Superior mathematical rigor for transmission, distribution, and renewable grid integration (wind/solar EMT & RMS dynamics). Best-in-class Python API, DPL scripting, and Quasi-Dynamic Simulation.  
* **What it does worst:** Very steep learning curve; unintuitive data-manager-heavy interface; expensive modular add-ons (EMT, Protection, Harmonics sold separately).  
* **Pricing & License Model:** Commercial (`PF4C`) perpetual or 6/12-month subscription scaled by bus limit (100 / 250 / 500 / Unlimited) and modules—typically **\$10,000 to \$40,000+ USD**. Offers `PF4S` (Student) and `PF4T` (Thesis) 12-month non-commercial licenses (50 nodes).  
* **File Formats:** Proprietary `.pfd` (PowerFactory Project), `.dz`; supports `.dgs` (DIgSILENT exchange), CIM (IEC 61970), PSS/E `.raw`.  
* **BD / India Usage:** Used by PGCB consultants, grid integration researchers, and Indian transmission/renewable developers.

### C. Siemens PSS/E (Power System Simulator for Engineering)

* **What it does best:** Unrivaled global standard for bulk transmission planning (10,000–100,000+ buses), \$N-1\$ contingency screening, optimal power flow, and electromechanical transient stability. Rich `psspy` Python automation.  
* **What it does worst:** Terrible SLD/GUI experience (engineers mostly edit text `.raw` files and run Python scripts); weak low-voltage industrial/arc-flash/relay TCC features.  
* **Pricing & License Model:** Subscription-based: Base v35 package starts at **€4,270 / \$4,785 USD per month**; Base \+ Short Circuit \+ Dynamics \+ OPF reaches **€8,835 / \$9,900 USD per month** (\~\$57,000–\$118,000/year).  
* **File Formats:** Industry-standard `.raw` (Power Flow), `.dyr` (Dynamics), `.seq` (Sequence), `.sav` (Saved Case), `.sld`.  
* **BD / India Usage:** Official transmission planning standard at **PGCB (Bangladesh)** and **POSOCO / Grid-India & CEA (India)**.

### D. MiPower (PRDC \- Power Research & Development Consultants, India)

* **What it does best:** Tailored specifically to Indian/South Asian grid standards (CEA regulations, Indian standard conductors/transformers); strong academic and state utility adoption in India at lower cost than Western tools.  
* **What it does worst:** Dated GUI, weak global ecosystem/community, limited modern API/cloud capabilities, smaller international equipment library.  
* **Pricing & License Model:** Perpetual/annual licenses priced significantly lower than ETAP/PSS/E for Indian utilities and engineering colleges (typically **\$1,500–\$8,000 USD** equivalent depending on modules).  
* **File Formats:** Proprietary `.mpw` / database formats; imports `.raw` and CSV.  
* **BD / India Usage:** Very popular across Indian State Electricity Boards (SEBs), CPRI, and Indian engineering colleges; occasional use in Bangladesh utilities.

### E. SKM PowerTools (PTW) & EasyPower (Bentley Systems)

* **SKM PowerTools:** Dominant in North American industrial/commercial MEP; strong Arc Flash & Coordination (`CAPTOR`), but notorious on Reddit for a 1990s UI and crash-prone project databases (`.dts`). Pricing: \~\$2,800–\$8,000+/year per module.  
* **EasyPower (Bentley):** Best UX among legacy Windows desktop tools ("oneline-centric" instant calculation); acquired by Bentley Systems. Base Virtuoso subscription starts around **\$1,165/year** for basic sizing, scaling to **\$15,000+** with Arc Flash and Protection modules.  
* **CYME (Eaton):** Premier distribution utility modeling software (used for unbalanced 3-phase feeders, hosting capacity, GIS integration); `.sxst` format; enterprise utility pricing (\$15,000–\$50,000+).

---

## 2\. Comprehensive Comparison Matrix

| Feature / Dimension | ETAP | PowerFactory | Siemens PSS/E | MiPower (PRDC) | SKM / EasyPower | VoltEngine (Target) |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| **Load Flow (AC/DC)** | Excellent | Excellent | Excellent (Bulk) | Good | Good | **Excellent (`pandapower`/`OpenDSS`)** |
| **Short Circuit** | ANSI & IEC 60909 | IEC 60909 & ANSI | Basic / Add-on | IEC / IS | ANSI & IEC | **IEC 60909 (`pandapower`/`OpenDSS`)** |
| **Protection (TCC)** | Best-in-class | Strong | Weak | Good | Strong | **Good (IEC/IEEE curves \+ Relay DB)** |
| **Arc Flash** | IEEE 1584-2018 | IEEE 1584 | None | Basic | Strong | **IEEE 1584-2018 (Open engine)** |
| **Harmonics** | Strong | Strong | None | Good | Good | **Strong (`OpenDSS` frequency scan)** |
| **Renewables / DER** | Strong | Best-in-class | Strong (Bulk) | Moderate | Moderate | **Strong (`PyPSA` \+ `OpenDSS`)** |
| **AI Assistant** | None (legacy) | None | None | None | None | **Native (Design, Debug, Bangla/EN)** |
| **Pricing** | \$7k–\$50k+ | \$10k–\$40k+ | \$4.8k–\$9.9k/mo | \$1.5k–\$8k | \$1.2k–\$15k+ | **Free (Open-Core) / \$15–\$49/mo Pro** |
| **OS & Collaboration** | Windows only, Dongle | Windows only, Dongle | Windows/Linux | Windows only | Windows only | **Cross-platform \+ Web \+ Git Collab** |
| **BD / South Asia Fit** | High (pirated) | Medium | PGCB only | India-focused | Low | **Native (PGCB/DPDC/BNBC/BDT)** |

*Sources: ETAP Licensing & Pricing (etap.com), DIgSILENT Licensing (digsilent.de), Siemens PSS/E v35 Store (siemens.com), Bentley EasyPower Pricing (bentley.com), Electrisim & ekx Market Benchmarks.*