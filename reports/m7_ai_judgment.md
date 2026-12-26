# AI Judgment & Verification Log

* **Where AI helped:** Scaffolding Streamlit UI layout, Plotly chart styling, and deployment debugging.
* **How I verified:** Cross-checked unfiltered dashboard KPIs against M2–M4 outputs, verified `orders_primary.csv` contents via `git show`, and confirmed Streamlit Cloud logs after each push.
* **Error caught:** Caught missing/ignored processed files (`experiment_assignment_cleaned.csv`, `m4_experiment_readout.csv`, and `m4_*.csv`) blocking Streamlit Cloud startup despite a clean local `git status`.