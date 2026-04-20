# New York Child Care Deserts Optimization

Mixed-integer optimization project for evaluating how New York State could reduce child care deserts through targeted facility expansion and new child care site openings.

## Quick Links
- Final report: `docs/IEORE4004_Project_1_childcare_deserts_group41_V2.pdf`
- Main workflow: `src/run_all.py`
- Main visual: `outputs/figures/manhattan_capacity.html`

## Why It Matters

Child care access is both a capacity-planning problem and a policy problem. A ZIP code may have enough providers on paper but still lack seats for young children or accessible facility locations. This project turns that question into an optimization workflow:

- estimate ZIP-level unmet demand,
- decide where to expand existing facilities,
- decide where to open new facilities,
- compare a simple budgeting model with a more realistic location model,
- explore whether statewide fairness constraints are feasible.

## Models Implemented

| Model | File | Purpose |
| --- | --- | --- |
| Q1 budgeting model | `src/model_budgeting.py` | Statewide cost minimization with expansion and new facility decisions. |
| Q2 realistic model | `src/model_realistic.py` | ZIP-level MIP with candidate locations, distance conflicts, expansion tiers, and under-five capacity. |
| Q3 fairness model | `src/model_fairness.py` | Optional statewide fairness formulation with budget and coverage-spread constraints. |

The main run script is `src/run_all.py`.

## Main Outputs

After a run, the repository writes a compact set of tables and figures:

- `outputs/tables/zip_summary.csv`: ZIP-level needs, added seats, and gap-closure checks.
- `outputs/tables/zip_reporting_summary.csv`: derived pre/post capacity and remaining-gap fields.
- `outputs/tables/new_sites_detail.csv`: selected new facilities by ZIP and candidate location.
- `outputs/tables/expansion_detail.csv`: selected expansions of existing facilities.
- `outputs/tables/manhattan_summary.csv`: Manhattan-focused reporting table.
- `outputs/tables/run_summary.json`: high-level run metadata, costs, and model statuses.
- `outputs/figures/manhattan_capacity.html`: stacked capacity story for Manhattan ZIP codes.
- `outputs/figures/manhattan_investment_vs_income.html`: investment vs. income by Manhattan ZIP.
- `outputs/figures/model_cost_comparison.html`: simple Q1 vs. Q2 cost comparison when both models are run.

Plotly HTML is the reliable default. PNG export is attempted when the optional static-image stack is installed, but HTML output is sufficient for review.

## What To Look At First

1. `README.md` for the project framing.
2. `src/run_all.py` for the full workflow.
3. `src/model_realistic.py` for the main facility-location model.
4. `outputs/figures/manhattan_capacity.html` for the clearest visual summary.
5. `docs/IEORE4004_Project_1_childcare_deserts_group41_V2.pdf` for the original report.

## Repository Structure

```text
.
├── README.md
├── requirements.txt
├── data/
├── docs/
│   ├── IEORE4004_Project_1_childcare_deserts_group41_V2.pdf
│   └── original_notebooks/
├── notebooks/
│   └── demo_analysis.ipynb
├── outputs/
│   ├── figures/
│   └── tables/
└── src/
    ├── data_cleaning.py
    ├── parameters.py
    ├── zipcode_builder.py
    ├── model_budgeting.py
    ├── model_realistic.py
    ├── model_fairness.py
    ├── visualization.py
    └── run_all.py
```

## Quick Start

Create an environment and install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Gurobi is required for the optimization models. You need a valid local Gurobi license.

Run the main workflow:

```bash
python src/run_all.py
```

Run only the realistic Q2 model:

```bash
python src/run_all.py --skip-budgeting
```

Run the optional fairness model:

```bash
python src/run_all.py --run-fairness
```

## Data Note

The code expects these files in `data/`:

- `avg_individual_income.csv`
- `employment_rate.csv`
- `population.csv`
- `child_care_regulated_cleaned.csv`
- `potential_locations.csv`
- `zipcode_set.csv`


## Limitations And Open Issues

- This is an academic optimization analysis, not a production planning system.
- The refactor preserves original assumptions, including demand thresholds, expansion-cost formulas, candidate filtering, solver limits, and MIP gap settings.
- Current refactor outputs should be validated against the original notebooks/report before citing final numbers. Differences can arise from ZIP scope, preprocessing filters, candidate-location data, solver tolerances, or hidden notebook state.
- The optional fairness model may return infeasible or infeasible/unbounded for the current statewide run. Treat that as a formulation and feasibility diagnostic, not as a policy conclusion, until the budget, fairness spread, and coverage constraints are reviewed.
