# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

## Project overview

This project will examine the profitability of late-night orders for Zippto. It
starts with a clean, reproducible project structure for data preparation,
business analysis, statistical experiments, and a Streamlit dashboard.

No dataset has been supplied in this project folder, so no findings or business
conclusions are reported.

## Business problem

Late-night order volume alone does not show whether those orders are profitable.
The project will investigate revenue, costs, and relevant unit economics once
the competition dataset and its definitions are available.

## Objectives

- Prepare and inspect the supplied data without assuming its schema.
- Analyze business performance and unit economics using documented definitions.
- Evaluate experiments with statistical significance tests and confidence
  intervals where appropriate.
- Present verified findings in a simple dashboard.
- Respect the competition's rules for storing and sharing its dataset.

## Technology stack

- Python
- pandas and NumPy
- Matplotlib, Seaborn, and Plotly
- SciPy and statsmodels
- SQLAlchemy
- Streamlit

## Project folder structure

```text
Zippto-Night-Owl/
├── data/                 # Local datasets; ignored by Git by default
├── src/                  # Space for reusable project modules
├── dashboard/
│   └── app.py             # Streamlit application
├── reports/               # Generated reports and outputs
├── analysis.py            # Business analysis and unit economics
├── data_cleaning.py       # Dataset loading, inspection, and cleaning
├── experiment.py          # A/B testing and statistical analysis
├── requirements.txt
├── .gitignore
└── README.md
```

## Project progress

- [x] Initial folders and starter files created.
- [x] Dataset files are excluded from Git by default.
- [ ] Add the competition dataset after reviewing its sharing rules.
- [ ] Confirm dataset definitions and implement data preparation.
- [ ] Perform and document business and experiment analyses.
- [ ] Build the dashboard from verified results.

## Setup instructions

From the project directory, create and activate a virtual environment on
Windows:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

Install the listed dependencies:

```powershell
python -m pip install -r requirements.txt
```

When the dashboard is ready to preview, run:

```powershell
streamlit run dashboard/app.py
```

Before adding any data to version control, review the competition's dataset
sharing rules. The `data/` directory is ignored by default as a precaution.

## Future improvements

- Add documented data validation and cleaning rules based on the actual schema.
- Define late-night order windows, revenue, and cost measures with the business.
- Add reproducible unit economics and statistical analyses.
- Add focused tests for data preparation and analytical calculations.
- Develop the dashboard using verified results and clear metric definitions.
