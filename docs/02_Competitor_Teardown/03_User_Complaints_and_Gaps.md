# Real-World User Complaints & Market Gaps (Reddit, Forums, YouTube, Industry)

## 1\. Top User Complaints About Legacy Tools (ETAP, SKM, PowerFactory, PSS/E)

### Complaint 1: "1990s/2000s UI & Clunky Workflows"

* **Evidence:** On `r/PowerSystemsEE`, engineers repeatedly state *"ETAP user interface is shit"* and *"SKM's interface hasn't changed much since the 2000s."* Setting up basic studies requires clicking through dozens of nested modal dialogs just to run a load flow and short circuit on the same diagram.  
* **Source:** Reddit `r/PowerSystemsEE` ("Starting in Power System Studies – Is ETAP a Good First Step?", 2026); `joinekx.com` user interviews.

### Complaint 2: "Predatory Modular Pricing & Dongle Jail"

* **Evidence:** Buying a base license of ETAP, EasyPower, or PowerFactory only gives basic load flow. Short circuit, Arc Flash, Harmonics, and Transient Stability are locked behind separate \$3,000–\$15,000 add-on modules. Furthermore, USB hardware dongles and strict Windows-only locks prevent remote work, macOS/Linux usage, and university lab access.  
* **Source:** Siemens PSS/E v35 Store (\$4,785–\$9,900/month), Bentley EasyPower Store, `r/PowerSystemsEE` discussions.

### Complaint 3: "Zero Version Control or Team Collaboration"

* **Evidence:** Legacy tools store entire projects in opaque binary files (`.oti`, `.dts`, `.pfd`). Engineers email files named `Factory_SLD_Final_v3_FIXED.oti` back and forth. Two engineers cannot edit the same substation concurrently or run a `git diff` to see who changed a transformer tap setting or relay pickup current.  
* **Source:** `joinekx.com` & `r/PowerSystemsEE` workflow threads.

### Complaint 4: "Data Silos & Export/Import Hell"

* **Evidence:** Drawing the SLD in AutoCAD, running load flow in ETAP/PSS/E, sizing cables in Excel, and typing reports in Word means every design revision forces manual re-entry across 4 tools—creating dangerous discrepancies between the approved SLD and the installed switchgear.

### Complaint 5: "Opaque Convergence Failures & Cryptic Error Codes"

* **Evidence:** Students and junior engineers spend days stuck on *"Newton-Raphson did not converge"* or cryptic PSS/E/ETAP error codes without knowing whether the cause is a missing slack bus, inverted transformer impedance, or reactive power starvation.

---

## 2\. Emerging Competitors Validating the Shift (2025–2026)

* **Electrisim (`electrisim.com`):** Browser-based SLD editor running `pandapower`, `OpenDSS`, and `ANDES` in the cloud (\$10–\$40/month). Proves that open-source solvers wrapped in a web UI can pass commercial validation benchmarks.  
* **ekx (`joinekx.com`):** Modern browser-based alternative to SKM PowerTools (\$27–\$149/month) with real-time load flow updates as you draw and NEC equipment sizing.  
* **VoltEngine's Differentiation:** Neither Electrisim nor ekx is **AI-native**, neither offers **Git-based local-first IDE project management**, and neither targets **South Asian / Bangladeshi utility & industrial compliance (PGCB/DPDC/BNBC/CEA)** or localized BOM costing.