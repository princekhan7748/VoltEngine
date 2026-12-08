# Target User Personas (Bangladesh & India)

## Persona 1: EEE Undergraduate / Thesis Student (BUET, KUET, RUET, CUET, NSU, BRACU, IITs/NITs)

* **Context:** Working on final-year capstone design, power system labs, or IEEE PES papers.  
* **Current Workflow:** Uses cracked ETAP 19/21 on Windows (causing antivirus/dongle crashes), struggles with MATPOWER CLI scripts, or writes raw Python without visualization.  
* **Pain Points:** Zero collaboration features; steep learning curve; cannot run ETAP on macOS/Linux; hard to debug non-converging Newton-Raphson load flows.  
* **VoltEngine Value:** Free browser/desktop IDE, instant SLD drawing, AI tutor that explains why a bus voltage collapsed in English/Bangla, Git-style project sharing.

## Persona 2: Industrial / Factory Electrical Engineer & Local MEP Consultant (Dhaka, Gazipur, Chattogram, Narayanganj)

* **Context:** Designing or auditing 11kV/0.4kV substations, DG sets, Busbar Trunking (BBT), and PFI panels for RMG factories, steel mills, and commercial high-rises.  
* **Current Workflow:** Draws SLDs in AutoCAD, sizes cables/breakers manually in Excel, and either skips arc flash/relay coordination or pays third-party consultants with pirated ETAP.  
* **Pain Points:** RAJUK, DPDC, and Accord/Nirapon auditors reject incomplete documentation; exporting BOMs from AutoCAD to Excel takes days.  
* **VoltEngine Value:** One-click SLD \-\> Load Flow \+ Short Circuit \+ Relay TCC curves \-\> Auto-generated BOM (with BDT/INR pricing) \+ RAJUK/BNBC-ready PDF report.

## Persona 3: Utility Planning & Protection Engineer (PGCB, DPDC, DESCO, BREB, State DISCOMs in India)

* **Context:** Evaluating feeder hosting capacity, transformer loading, \$N-1\$ contingency, and relay settings for 33/11kV and 132/33kV substations.  
* **Current Workflow:** Uses legacy PSS/E (`.raw` files) at PGCB or DigSILENT PowerFactory / CYME / MiPower; limited license seats mean junior engineers wait in line for dongle access.  
* **Pain Points:** Importing/exporting between PSS/E, Excel, and GIS tools is painful; writing custom Python automation scripts (`psspy`) takes specialized skill.  
* **VoltEngine Value:** Native `.raw` import/export, natural language query ("Show all 33kV feeders exceeding 85% thermal limit under summer peak"), zero seat-lock bottlenecks.

## Persona 4: Solar EPC & Microgrid Startup Engineer (BD & India C\&I Rooftop Sector)

* **Context:** Designing 500 kWp – 5 MWp rooftop solar \+ BESS systems for factories under Net Metering.  
* **Current Workflow:** Uses PVsyst for yield, AutoCAD for SLD, and struggles to prove grid-code compliance (harmonics, voltage rise, anti-islanding protection) to DPDC/DESCO/REB.  
* **Pain Points:** Existing tools are either PV-only (no AC protection/short-circuit) or massive utility suites (too slow and expensive).  
* **VoltEngine Value:** Unified AC/DC modeling, inverter harmonic injection check (IEEE 519), auto-generated utility net-metering technical dossier.