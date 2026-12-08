# Problem Statement & Brutally Honest Nobility/Viability Scorecard

## Core Problem Statement

Power system engineering software is trapped in the 1990s: monolithic Windows desktop apps (ETAP, PowerFactory, SKM, PSS/E) priced at \$5,000–\$50,000+ per seat, locked behind USB dongles, fragmented across disconnected modules, and completely devoid of modern collaborative workflows (Git, browser access, AI copilots). Meanwhile, open-source solvers (`pandapower`, `PyPSA`, `OpenDSS`) have world-class math engines but zero unified CAD/SLD interface, forcing engineers in Bangladesh and India to choose between **pirated legacy bloatware** or **headless Python scripts**.

---

## Honest Evaluation Scorecard (1–10 Scale)

| Dimension | Score | Brutally Honest Assessment |
| :---- | :---: | :---- |
| **1\. Novelty** | **7.5 / 10** | Combining open solvers (`pandapower` \+ `OpenDSS`) in a browser SLD already exists in early startups (e.g., **Electrisim**, **ekx**). However, an **AI-native, local-first IDE with Git versioning, automated BOM/costing, and South Asian regulatory compliance (PGCB/DPDC/BNBC/CEA)** is genuinely novel. |
| **2\. Impact for Bangladesh** | **9.5 / 10** | Massive real-world impact. Directly addresses Bangladesh's 3,000–4,000 MW solar push, industrial electrical safety (RMG fire/arc-flash prevention), rural BREB feeder optimization, and democratizes industry-grade tools for thousands of EEE students priced out of ETAP. |
| **3\. Commercial Viability** | **6.5 / 10** | **Hard truth:** Bangladeshi students and small firms rarely pay for software unless forced by compliance or time-savings. B2C/student monetization will be near zero. Revenue MUST come from B2B SaaS for C\&I solar EPCs, MEP consultancies, factory compliance audits, and Indian/global SMB engineering firms (Open-Core model). |
| **4\. Technical Feasibility (Student Team)** | **6.0 / 10** | **High risk of over-scoping.** Building a full ETAP competitor (Load Flow \+ Short Circuit \+ Protection \+ Arc Flash \+ Harmonics \+ EMT Stability \+ CAD \+ AI) will take 3–5 years for a full-time engineering team. A focused MVP (SLD \+ Load Flow \+ Short Circuit \+ AI Assistant \+ BOM) is **8.5/10 feasible in 6 months** by wrapping `pandapower` and `OpenDSS`. |
| **5\. Research / Paper Potential** | **9.0 / 10** | Extremely rich for IEEE PES / IEEE Access / Elsevier papers: LLM-driven topology generation, neuro-symbolic power flow debugging, automated relay coordination via RL/LLM agents, and Bangladesh grid hosting capacity studies. |

---

## Where VoltEngine Will Fail If Done Wrong (Failure Modes)

1. **The "Build Everything From Scratch" Trap:** Writing your own Newton-Raphson solver, short-circuit engine, or harmonic solver from scratch instead of wrapping validated engines (`pandapower`, `OpenDSS`, `ANDES`). Engineers will never trust unvalidated math.  
2. **Feature Bloat Before Core Reliability:** Trying to build EMT transient stability or custom Rust CAD engines in Year 1 while basic SLD drawing feels clunky. If drawing a 20-bus diagram is slower than ETAP or AutoCAD, users will churn immediately.  
3. **LLM Hallucinations in Safety-Critical Calculations:** Letting an LLM directly calculate fault currents or relay trip times instead of having the LLM generate structured JSON/Python inputs for deterministic solvers (`pandapower`/`OpenDSS`). In power engineering, a hallucinated breaker rating kills people.  
4. **Targeting Students for Revenue:** Students are your best evangelists and future employees, not paying customers. If you don't sell compliance/BOM/time-saving workflows to Solar EPCs and MEP consultants by Month 9, you will run out of money.  
5. **Ignoring Legacy File Interoperability:** Utilities (PGCB) and consultants already have thousands of PSS/E `.raw` and Excel files. If VoltEngine cannot import `.raw` and `.csv` cleanly on Day 1, enterprise adoption stalls.