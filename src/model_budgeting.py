"""Question 1 budgeting optimization model from the original notebook."""

from gurobipy import GRB, Model, quicksum

from parameters import (
    NEW_CAP,
    NEW_COST,
    NEW_U5,
    Q1_EXPANSION_BASELINE_COST,
    Q1_EXPANSION_UNIT_COST,
    Q1_NEW_UNDER5_UNIT_COST,
)
from zipcode_builder import get_zipcode_data


def solve_budgeting_model(
    zipcode_files,
    existing_facilities_data,
    zipcode_general_data,
    potential_locations_cleaned,
    high_demand_rule: str = "or",
):
    """Solve the original statewide cost-minimization model."""
    model = Model("ChildCareOptimization")

    expand = {}
    y_expand = {}
    new_small = {}
    new_med = {}
    new_large = {}
    u_small = {}
    u_med = {}
    u_large = {}

    zipcodes = list(zipcode_files["zipcode"])
    zip_data_by_zip = {
        int(z): get_zipcode_data(
            int(z),
            existing_facilities_data,
            zipcode_general_data,
            potential_locations_cleaned,
            high_demand_rule=high_demand_rule,
        )
        for z in zipcodes
    }

    for z in zipcodes:
        z = int(z)
        zip_data = zip_data_by_zip[z]
        new_small[z] = model.addVar(vtype=GRB.INTEGER, name=f"new_small_{z}", lb=0)
        new_med[z] = model.addVar(vtype=GRB.INTEGER, name=f"new_med_{z}", lb=0)
        new_large[z] = model.addVar(vtype=GRB.INTEGER, name=f"new_large_{z}", lb=0)
        u_small[z] = model.addVar(vtype=GRB.INTEGER, name=f"u_small_{z}", lb=0)
        u_med[z] = model.addVar(vtype=GRB.INTEGER, name=f"u_med_{z}", lb=0)
        u_large[z] = model.addVar(vtype=GRB.INTEGER, name=f"u_large_{z}", lb=0)

        for f in zip_data["existing_facilities_in_zip"]:
            curr_cap = existing_facilities_data[
                (existing_facilities_data["zipcode"] == z)
                & (existing_facilities_data["facility_id"] == f)
            ]["total_capacity"].iloc[0]
            expansion_limit = min(1.2 * curr_cap, 500)
            expand[z, f] = model.addVar(vtype=GRB.INTEGER, name=f"expand_{z}_{f}", lb=0, ub=expansion_limit)
            y_expand[z, f] = model.addVar(vtype=GRB.BINARY, name=f"y_expand_{z}_{f}")
            model.addConstr(expand[z, f] >= curr_cap * y_expand[z, f])
            model.addConstr(
                expand[z, f]
                <= (curr_cap - 1) * (1 - y_expand[z, f]) + expansion_limit * y_expand[z, f]
            )

    model.update()

    new_facility_cost = quicksum(
        NEW_COST["small"] * new_small[int(z)]
        + NEW_COST["med"] * new_med[int(z)]
        + NEW_COST["large"] * new_large[int(z)]
        for z in zipcodes
    )
    new_under5_equipment_cost = quicksum(
        Q1_NEW_UNDER5_UNIT_COST
        * (
            u_small[int(z)]
            + u_med[int(z)]
            + u_large[int(z)]
            + 0.5 * quicksum(expand[int(z), f] for f in zip_data_by_zip[int(z)]["existing_facilities_in_zip"])
        )
        for z in zipcodes
    )
    expansion_costs = quicksum(
        Q1_EXPANSION_UNIT_COST * expand[int(z), f]
        for z in zipcodes
        for f in zip_data_by_zip[int(z)]["existing_facilities_in_zip"]
    )
    expansion_baseline_costs = quicksum(
        Q1_EXPANSION_BASELINE_COST * y_expand[int(z), f]
        for z in zipcodes
        for f in zip_data_by_zip[int(z)]["existing_facilities_in_zip"]
    )

    model.setObjective(
        new_facility_cost + new_under5_equipment_cost + expansion_costs + expansion_baseline_costs,
        GRB.MINIMIZE,
    )

    for z in zipcodes:
        z = int(z)
        zip_data = zip_data_by_zip[z]
        model.addConstr(
            quicksum(expand[z, f] for f in zip_data["existing_facilities_in_zip"])
            + NEW_CAP["small"] * new_small[z]
            + NEW_CAP["med"] * new_med[z]
            + NEW_CAP["large"] * new_large[z]
            >= zip_data["slots_needed_total"],
            name=f"total_capacity_{z}",
        )
        model.addConstr(
            0.5 * quicksum(expand[z, f] for f in zip_data["existing_facilities_in_zip"])
            + u_small[z]
            + u_med[z]
            + u_large[z]
            >= zip_data["slots_needed_0_5"],
            name=f"under5_capacity_{z}",
        )
        model.addConstr(u_small[z] <= NEW_U5["small"] * new_small[z], name=f"u_small_bound_{z}")
        model.addConstr(u_med[z] <= NEW_U5["med"] * new_med[z], name=f"u_med_bound_{z}")
        model.addConstr(u_large[z] <= NEW_U5["large"] * new_large[z], name=f"u_large_bound_{z}")
        model.addConstr(
            new_small[z] + new_med[z] + new_large[z] <= len(zip_data["potential_site_coords"]),
            name=f"available_locations_{z}",
        )

    model.optimize()
    return {
        "model": model,
        "zip_data_by_zip": zip_data_by_zip,
        "variables": {
            "expand": expand,
            "y_expand": y_expand,
            "new_small": new_small,
            "new_med": new_med,
            "new_large": new_large,
            "u_small": u_small,
            "u_med": u_med,
            "u_large": u_large,
        },
        "cost_terms": {
            "new_facility_cost": new_facility_cost,
            "new_under5_equipment_cost": new_under5_equipment_cost,
            "expansion_costs": expansion_costs,
            "expansion_baseline_costs": expansion_baseline_costs,
        },
    }


def summarize_budgeting_solution(solution: dict) -> dict:
    """Collect high-level Q1 results after solving."""
    model = solution["model"]
    terms = solution["cost_terms"]
    if model.status not in (GRB.OPTIMAL, GRB.TIME_LIMIT, GRB.SUBOPTIMAL):
        return {"status": int(model.status), "objective": None}
    return {
        "status": int(model.status),
        "objective": float(model.objVal),
        "new_facility_cost": float(terms["new_facility_cost"].getValue()),
        "new_under5_equipment_cost": float(terms["new_under5_equipment_cost"].getValue()),
        "expansion_costs": float(terms["expansion_costs"].getValue()),
        "expansion_baseline_costs": float(terms["expansion_baseline_costs"].getValue()),
    }

