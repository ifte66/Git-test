# Git-test

## Offline Waver Agent (POC)

This repo now contains a local Streamlit app (`app.py`) that automates the manual wave-matching flow using exported files:

- **Pool file (Step 2)**
- **Step3 Logireport/B2B file**
- **Donna file (optional priority list)**

### What it does

- Lets you map columns interactively (no hardcoded header names).
- Filters pool rows by Step3 waves.
- Optionally filters by pending status and ship-by urgency window.
- Optionally includes Donna matches by order or wave reference.
- Produces:
  - a matched wave table,
  - copy/paste wave IDs for SCE,
  - optional replen alerts,
  - downloadable Excel output.

### Run locally

```bash
pip install pandas openpyxl streamlit
streamlit run app.py
```

Then open the local URL shown by Streamlit (usually `http://localhost:8501`).
