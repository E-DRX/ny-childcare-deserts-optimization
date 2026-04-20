"""ZIP-level parameter extraction and location-distance helpers."""

import math

import pandas as pd


def is_high_demand_area(avg_income: float, employment_rate: float, rule: str = "or") -> bool:
    """Return whether a ZIP is high demand under the notebook threshold rule."""
    if rule == "and":
        return (employment_rate >= 0.60) and (avg_income < 60000)
    return (employment_rate >= 0.60) or (avg_income <= 60000)


def get_zipcode_data(
    zipcode: int,
    existing_facilities_data: pd.DataFrame,
    zipcode_general_data: pd.DataFrame,
    potential_locations_cleaned: pd.DataFrame,
    high_demand_rule: str = "or",
) -> dict:
    """Extract the per-ZIP data dictionary consumed by the models."""
    zip_info = zipcode_general_data.loc[zipcode_general_data["zipcode"] == zipcode]
    if zip_info.empty:
        raise ValueError(f"ZIP code {zipcode} not found in zipcode_general_data.")

    pop_0_12 = int(zip_info["population_(0-12)"].iloc[0])
    pop_0_5 = int(zip_info["population_(0-5)"].iloc[0])
    avg_income = float(zip_info["avg_income"].iloc[0])
    employment_rate = float(zip_info["employment rate"].iloc[0])

    facilities = existing_facilities_data.loc[existing_facilities_data["zipcode"] == zipcode]
    facilities_in_zip = facilities["facility_id"].tolist()
    existing_facility_coords = list(zip(facilities["latitude"], facilities["longitude"]))
    existing_total_capacities = facilities["total_capacity"].astype(int).tolist()
    existing_0_5_capacities = facilities["(0-5)_capacity"].astype(int).tolist()

    supply_total = sum(existing_total_capacities)
    supply_0_5 = sum(existing_0_5_capacities)

    potential_sites = potential_locations_cleaned.loc[potential_locations_cleaned["zipcode"] == zipcode]
    potential_site_coords = list(zip(potential_sites["latitude"], potential_sites["longitude"]))

    if is_high_demand_area(avg_income, employment_rate, high_demand_rule):
        demand_total = 0.5 * pop_0_12
    else:
        demand_total = (1 / 3) * pop_0_12
    demand_0_5 = (2 / 3) * pop_0_5

    return {
        "zipcode": zipcode,
        "avg_income": avg_income,
        "employment_rate": employment_rate,
        "population_0_12": pop_0_12,
        "population_0_5": pop_0_5,
        "existing_facilities_in_zip": facilities_in_zip,
        "existing_facility_coords": existing_facility_coords,
        "potential_site_coords": potential_site_coords,
        "existing_total_capacities": existing_total_capacities,
        "existing_0_5_capacities": existing_0_5_capacities,
        "slots_needed_total": max(int(round(demand_total - supply_total)), 0),
        "slots_needed_0_5": max(int(round(demand_0_5 - supply_0_5)), 0),
    }


def build_zip_dicts(
    zipcodes,
    existing_facilities_data: pd.DataFrame,
    zipcode_general_data: pd.DataFrame,
    potential_locations_cleaned: pd.DataFrame,
    high_demand_rule: str = "or",
) -> list[dict]:
    """Build model-ready dictionaries for a collection of ZIP codes."""
    return [
        get_zipcode_data(
            int(z),
            existing_facilities_data,
            zipcode_general_data,
            potential_locations_cleaned,
            high_demand_rule=high_demand_rule,
        )
        for z in zipcodes
    ]


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in miles."""
    radius = 3958.7613
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def build_candidates_with_conflicts(zip_dict: dict, dist_min: float = 0.06) -> tuple[list, list, list]:
    """Filter candidates near existing facilities and return candidate conflicts."""
    ex_coords = zip_dict["existing_facility_coords"]
    cand_raw = zip_dict["potential_site_coords"]

    kept = []
    for i, (clat, clon) in enumerate(cand_raw):
        if all(haversine_miles(clat, clon, elat, elon) >= dist_min for (elat, elon) in ex_coords):
            kept.append(i)
    cand_coords = [cand_raw[i] for i in kept]

    conflicts = []
    for i in range(len(cand_coords)):
        for j in range(i + 1, len(cand_coords)):
            if haversine_miles(
                cand_coords[i][0], cand_coords[i][1], cand_coords[j][0], cand_coords[j][1]
            ) < dist_min:
                conflicts.append((i, j))
    return cand_coords, conflicts, kept

