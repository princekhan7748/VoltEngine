# AI-Native Use Cases ("Talk to Your Grid")

## Use Case 1: Prompt-to-Substation / Microgrid Topology Design

* **User Prompt:** *"Design an 11/0.415 kV, 2x1600 kVA substation for a garments factory in Gazipur with a 500 kVA diesel generator interlock, 400 kVAR PFI plant, and 600 kWp rooftop solar inverter connected at the LT bus."*  
* **AI Execution Flow:**  
  1. Queries Layer 4 Equipment Library for standard 1600 kVA Dyn11 transformer impedances (\$Z% \= 6%\$), XLPE cables, and 600 kWp string inverters.  
  2. Generates valid `VoltGrid JSON` nodes/edges with auto-layout coordinates (`ELK.js`).  
  3. Runs baseline Load Flow (`pandapower`) to verify bus voltages remain within \$0.95–1.05\\text{ p.u.}\$  
  4. Renders the complete SLD on Layer 1 canvas in \<5 seconds.

## Use Case 2: Neuro-Symbolic Convergence & Fault Explainer (Bangla \+ English)

* **Scenario:** A student or junior engineer builds a 14-bus network and Newton-Raphson fails to converge, or Bus 7 drops to \$0.82\\text{ p.u.}\$  
* **AI Execution Flow:**  
  1. Inspects Jacobian conditioning, reactive power limits (\$Q\_{max}\$), and voltage profile from Layer 2\.  
  2. Explains in clear English or Bangla:  
       
     > *"Bus 7 (33/11kV) voltage dropped to 0.82 p.u. because the 12 km ACSR Dog conductor is carrying 14.5 MVA at 0.78 lagging power factor. Adding a 3 MVAR capacitor bank at Bus 7 restores voltage to 0.98 p.u. and cuts line losses by 34%."*  
       
  3. Offers a one-click **"Apply Fix"** button that creates a new Git branch (`fix/bus7-pfi`) and applies the change.

## Use Case 3: Automated Protection Coordination & Arc Flash Reduction

* **User Prompt:** *"Coordinate the overcurrent relays (50/51) between the 11kV incomer and the 800A outgoing feeder breaker, then flag any panel exceeding Arc Flash PPE Category 2."*  
* **AI Execution Flow:**  
  1. Runs IEC 60909 min/max short-circuit faults at each bus.  
  2. Optimizes relay Time Multiplier Setting (TMS) and pickup current using `scipy` to maintain a 0.3s Coordination Time Interval (CTI) on the TCC curve.  
  3. Re-runs IEEE 1584-2018 Arc Flash; if incident energy exceeds \$8\\text{ cal/cm}^2\$, recommends enabling instantaneous trip or zone-selective interlocking (ZSI).

## Use Case 4: One-Click Regulatory & Client Compliance Dossier

* **User Prompt:** *"Generate a DPDC Net-Metering & BNBC 2020 electrical safety audit report in English with an executive summary in Bangla."*  
* **AI Execution Flow:** Pulls verified solver tables, SLD snapshots, cable derating calculations, and BOM totals into Jinja2/WeasyPrint templates—zero hallucinated numbers.