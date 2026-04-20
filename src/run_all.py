"""Run the child care desert optimization workflow."""

import argparse
import json
from pathlib import Path

from data_cleaning import clean_project_data, load_zipcodes
from model_budgeting import solve_budgeting_model, summarize_budgeting_solution
from model_fairness import solve_problem_3_statewide
from model_realistic import run_realistic_model
from visualization import (
    build_manhattan_summary,
    build_zip_summary_dataframe,
    save_manhattan_capacity_chart,
    save_manhattan_investment_scatter,
    save_model_cost_comparison,
)
from zipcode_builder import build_zip_dicts


def parse_args():
    parser = argparse.ArgumentParser(description="Run the child care deserts optimization project.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--outputs-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--zipcode-file", default="zipcode_set.csv")
    parser.add_argument("--skip-budgeting", action="store_true", help="Skip the original Q1 budgeting model.")
    parser.add_argument("--skip-realistic", action="store_true", help="Skip the Q2 realistic model.")
    parser.add_argument("--run-fairness", action="store_true", help="Run the optional Q3 fairness model.")
    parser.add_argument("--fairness-budget", type=float, default=100_000_000)
    parser.add_argument("--fairness-delta", type=float, default=0.10)
    return parser.parse_args()


def make_output_dirs(outputs_dir: Path) -> tuple[Path, Path]:
    """Create and return output table/figure directories."""
    tables_dir = outputs_dir / "tables"
    figures_dir = outputs_dir / "figures"
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    return tables_dir, figures_dir


def write_realistic_outputs(
    realistic: dict,
    tables_dir: Path,
    figures_dir: Path,
    zipcode_files,
    existing_facilities_data,
    zipcode_general_data,
) -> dict:
    """Save Q2 tables and curated figures."""
    zip_summary = realistic["zip_summary"]
    new_sites = realistic["new_sites_detail"]
    expansions = realistic["expansion_detail"]

    zip_summary.to_csv(tables_dir / "zip_summary.csv", index=False)
    new_sites.to_csv(tables_dir / "new_sites_detail.csv", index=False)
    expansions.to_csv(tables_dir / "expansion_detail.csv", index=False)

    reporting_df = build_zip_summary_dataframe(
        zipcode_files["zipcode"].astype(int).tolist(),
        zip_summary.to_dict("records"),
        new_sites.to_dict("records"),
        expansions.to_dict("records"),
        existing_facilities_data,
        zipcode_general_data,
    )
    reporting_df.to_csv(tables_dir / "zip_reporting_summary.csv", index=False)

    manhattan_df = build_manhattan_summary(
        zip_summary.to_dict("records"),
        new_sites.to_dict("records"),
        expansions.to_dict("records"),
        existing_facilities_data,
        zipcode_general_data,
    )
    manhattan_df.to_csv(tables_dir / "manhattan_summary.csv", index=False)

    figures = {}
    if save_manhattan_capacity_chart(manhattan_df, figures_dir / "manhattan_capacity.html") is not None:
        figures["manhattan_capacity"] = "outputs/figures/manhattan_capacity.html"
    if save_manhattan_investment_scatter(
        manhattan_df, figures_dir / "manhattan_investment_vs_income.html"
    ) is not None:
        figures["manhattan_investment_vs_income"] = "outputs/figures/manhattan_investment_vs_income.html"
    return {
        "zip_reporting_rows": int(len(reporting_df)),
        "manhattan_rows": int(len(manhattan_df)),
        "figures": figures,
    }


def add_fairness_note(run_summary: dict) -> None:
    """Add a readable note for unresolved optional fairness runs."""
    fairness = run_summary.get("fairness_model")
    if not fairness:
        return
    if fairness.get("status") not in (2, 9):
        fairness["review_note"] = (
            "Optional Q3 fairness model did not return an optimal or time-limit solution. "
            "Validate formulation, budget, and feasibility diagnostics before interpreting."
        )


def main():
    args = parse_args()
    tables_dir, figures_dir = make_output_dirs(args.outputs_dir)

    cleaned = clean_project_data(args.data_dir)
    existing_facilities_data = cleaned["existing_facilities_data"]
    zipcode_general_data = cleaned["zipcode_general_data"]
    potential_locations_cleaned = cleaned["potential_locations_cleaned"]
    zipcode_files = load_zipcodes(args.data_dir, args.zipcode_file)

    run_summary = {
        "project": "New York State child care deserts optimization",
        "data_dir": str(args.data_dir),
        "outputs_dir": str(args.outputs_dir),
        "num_existing_facilities": int(len(existing_facilities_data)),
        "num_zipcodes_with_general_data": int(len(zipcode_general_data)),
        "num_potential_locations": int(len(potential_locations_cleaned)),
        "num_zipcodes_modeled": int(len(zipcode_files)),
        "notes": [
            "Models preserve the original coursework logic after notebook refactor.",
            "Generated outputs should be checked against the original report when changing data scope or filters.",
        ],
    }

    if not args.skip_budgeting:
        budgeting = solve_budgeting_model(
            zipcode_files,
            existing_facilities_data,
            zipcode_general_data,
            potential_locations_cleaned,
        )
        run_summary["budgeting_model"] = summarize_budgeting_solution(budgeting)

    if not args.skip_realistic:
        realistic = run_realistic_model(
            zipcode_files,
            existing_facilities_data,
            zipcode_general_data,
            potential_locations_cleaned,
        )
        run_summary["realistic_model"] = realistic["summary"]
        run_summary["reporting_outputs"] = write_realistic_outputs(
            realistic,
            tables_dir,
            figures_dir,
            zipcode_files,
            existing_facilities_data,
            zipcode_general_data,
        )

    if args.run_fairness:
        zip_dicts = build_zip_dicts(
            zipcode_general_data["zipcode"].astype(int).tolist(),
            existing_facilities_data,
            zipcode_general_data,
            potential_locations_cleaned,
        )
        run_summary["fairness_model"] = solve_problem_3_statewide(
            zip_dicts,
            zipcode_general_data,
            budget=args.fairness_budget,
            delta=args.fairness_delta,
            log=1,
        )

    add_fairness_note(run_summary)
    if save_model_cost_comparison(run_summary, figures_dir / "model_cost_comparison.html") is not None:
        run_summary.setdefault("reporting_outputs", {}).setdefault("figures", {})[
            "model_cost_comparison"
        ] = "outputs/figures/model_cost_comparison.html"

    (tables_dir / "run_summary.json").write_text(json.dumps(run_summary, indent=2))
    print(json.dumps(run_summary, indent=2))


if __name__ == "__main__":
    main()
