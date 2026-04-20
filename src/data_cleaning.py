"""Data loading and cleaning utilities used by the optimization models."""

from pathlib import Path

import pandas as pd


DATA_FILES = {
    "avg_individual_income": "avg_individual_income.csv",
    "population": "population.csv",
    "employment_rate": "employment_rate.csv",
    "child_care_regulated": "child_care_regulated_cleaned.csv",
    "potential_locations": "potential_locations.csv",
}


def _standardize_zipcode_column(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in df.columns:
        if "zip" in col.lower():
            return df.rename(columns={col: "zipcode"})
    raise KeyError(f"No ZIP column found. Columns: {list(df.columns)}")


def _clean_zipcodes(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["zipcode"] = pd.to_numeric(df["zipcode"], errors="coerce").astype("Int64")
    df = df.dropna(subset=["zipcode"])
    df = df[(df["zipcode"] >= 501) & (df["zipcode"] <= 14999)]
    return df.copy()


def load_raw_data(data_dir: Path | str = "data") -> dict[str, pd.DataFrame]:
    """Load the CSV inputs expected by the notebooks."""
    data_dir = Path(data_dir)
    frames = {}
    for name, filename in DATA_FILES.items():
        frames[name] = pd.read_csv(data_dir / filename)
    return frames


def clean_project_data(data_dir: Path | str = "data") -> dict[str, pd.DataFrame]:
    """Return cleaned facilities, ZIP-level data, and candidate locations."""
    dataframes = {
        name: _clean_zipcodes(_standardize_zipcode_column(df))
        for name, df in load_raw_data(data_dir).items()
    }

    childcare = dataframes["child_care_regulated"].copy()
    childcare = childcare.dropna(subset=["latitude", "longitude", "total_capacity"])
    childcare = childcare[childcare["total_capacity"] > 0]
    childcare = childcare[childcare["total_capacity"] <= 10000]
    childcare["(0-5)_capacity"] = (
        childcare[["infant_capacity", "toddler_capacity", "preschool_capacity"]]
        .fillna(0)
        .sum(axis=1)
    )
    existing_facilities_data = childcare[
        ["zipcode", "facility_id", "total_capacity", "(0-5)_capacity", "latitude", "longitude"]
    ].reset_index(drop=True)

    employment = dataframes["employment_rate"].dropna(subset=["employment rate"])
    income = (
        dataframes["avg_individual_income"]
        .rename(columns={"average income": "avg_income"})
        .dropna(subset=["avg_income"])
    )
    population = dataframes["population"].copy()
    population = population.rename(columns={"-5": "population_(0-5)"})
    population = population.dropna(subset=["population_(0-5)", "5-9", "10-14"])
    population["population_(0-12)"] = (
        population["population_(0-5)"] + population["5-9"] + 0.6 * population["10-14"]
    ).round(0).astype(int)
    population = population[["zipcode", "population_(0-12)", "population_(0-5)"]]

    zipcode_general_data = (
        income[["zipcode", "avg_income"]]
        .merge(employment[["zipcode", "employment rate"]], on="zipcode", how="inner")
        .merge(population, on="zipcode", how="inner")
        .dropna()
        .reset_index(drop=True)
    )

    potential_locations_cleaned = (
        dataframes["potential_locations"]
        .dropna(subset=["latitude", "longitude"])
        .reset_index(drop=True)
    )

    return {
        "existing_facilities_data": existing_facilities_data,
        "zipcode_general_data": zipcode_general_data,
        "potential_locations_cleaned": potential_locations_cleaned,
    }


def load_zipcodes(data_dir: Path | str = "data", filename: str = "zipcode_set.csv") -> pd.DataFrame:
    """Load the ZIP set used by the optimization loops."""
    path = Path(data_dir) / filename
    zipcode_files = _standardize_zipcode_column(pd.read_csv(path))
    zipcode_files["zipcode"] = pd.to_numeric(zipcode_files["zipcode"], errors="coerce").astype("Int64")
    zipcode_files = zipcode_files.dropna(subset=["zipcode"]).copy()
    zipcode_files["zipcode"] = zipcode_files["zipcode"].astype(int)
    return zipcode_files
