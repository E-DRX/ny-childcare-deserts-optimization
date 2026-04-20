"""Optional Question 3 fairness models."""

from gurobipy import GRB, Model, quicksum

from parameters import A_LIST, BASELINE, DIST_MIN, NEW_CAP, NEW_COST, NEW_U5, SIZES, U5_COST
from zipcode_builder import build_candidates_with_conflicts, is_high_demand_area


def pick_col(df, aliases, name_for_error):
    """Return the first present column from a list of aliases."""
    for col in aliases:
        if col in df.columns:
            return col
    raise KeyError(f"Missing column for {name_for_error}. Tried {aliases}. Available: {list(df.columns)}")


def _get_first(mapping, aliases, default=None):
    for key in aliases:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return default


def build_fairness_lookup(zipcode_general_data):
    """Build population and socioeconomic lookup maps used by Q3."""
    zip_col = pick_col(zipcode_general_data, ["zipcode", "zip", "ZIP", "Zipcode"], "zipcode")
    u5_col = pick_col(zipcode_general_data, ["population_(0-5)", "population_0_5", "pop_0_5"], "population_0_5")
    all_col = pick_col(zipcode_general_data, ["population_(0-12)", "population_0_12", "pop_0_12"], "population_0_12")
    inc_col = pick_col(zipcode_general_data, ["avg_income", "average_income", "average income"], "avg_income")
    emp_col = pick_col(zipcode_general_data, ["employment rate", "employment_rate", "employment"], "employment_rate")

    lookup = {}
    for _, row in zipcode_general_data.iterrows():
        z = int(row[zip_col])
        lookup[z] = {
            "population_0_5": int(row[u5_col]),
            "population_0_12": int(row[all_col]),
            "avg_income": float(row[inc_col]),
            "employment_rate": float(row[emp_col]),
        }
    return lookup


def solve_problem_3_statewide(
    zip_dicts,
    zipcode_general_data,
    budget=100_000_000,
    delta=0.10,
    log=1,
):
    """Solve the hard statewide fairness model from the optional notebook."""
    lookup = build_fairness_lookup(zipcode_general_data)
    model = Model("Q3_Fairness_Statewide")
    model.Params.OutputFlag = log

    zips = [int(_get_first(zd, ["zipcode", "zip", "ZIP", "Zipcode"])) for zd in zip_dicts]
    p_u5 = {z: lookup[z]["population_0_5"] for z in zips}
    p_all = {z: lookup[z]["population_0_12"] for z in zips}
    p_o5 = {z: max(p_all[z] - p_u5[z], 0) for z in zips}

    c_all = {z: model.addVar(lb=0.0, name=f"c_all[{z}]") for z in zips}
    c_u5 = {z: model.addVar(lb=0.0, name=f"c_u5[{z}]") for z in zips}
    c_o5 = {z: model.addVar(lb=0.0, name=f"c_o5[{z}]") for z in zips}
    cmin = model.addVar(lb=0.0, name="cmin")
    cmax = model.addVar(lb=0.0, name="cmax")
    model.update()

    exp_cost_terms, build_cost_terms = [], []
    supply_all, supply_u5 = {}, {}
    base_u5_total = 0

    for zd in zip_dicts:
        z = int(_get_first(zd, ["zipcode", "zip", "ZIP", "Zipcode"]))
        ex_cap = [int(v) for v in _get_first(zd, ["existing_total_capacities", "existing_capacities"])]
        ex_cap_u5 = [int(v) for v in _get_first(zd, ["existing_0_5_capacities", "existing_u5_capacities"])]
        base_u5_total += sum(ex_cap_u5)
        cand_coords, conflicts, _ = build_candidates_with_conflicts(zd, DIST_MIN)

        x, e05, x1, x2, x3, y1, y2, y3 = {}, {}, {}, {}, {}, {}, {}, {}
        supply_all_terms, supply_u5_terms = [], []

        for f, nf0 in enumerate(ex_cap):
            nf = float(nf0)
            u1 = int(nf * 0.10)
            u2 = int(nf * 0.15) - u1
            u3 = int(nf * 0.20) - (u1 + u2)
            u1, u2, u3 = max(u1, 0), max(u2, 0), max(u3, 0)

            x[f] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=u1 + u2 + u3, name=f"x[{z},{f}]")
            e05[f] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=u1 + u2 + u3, name=f"e05[{z},{f}]")
            model.addConstr(e05[f] <= x[f])
            y1[f] = model.addVar(vtype=GRB.BINARY, name=f"y1[{z},{f}]")
            y2[f] = model.addVar(vtype=GRB.BINARY, name=f"y2[{z},{f}]")
            y3[f] = model.addVar(vtype=GRB.BINARY, name=f"y3[{z},{f}]")
            model.addConstr(y1[f] + y2[f] + y3[f] <= 1)
            x1[f] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=u1, name=f"x1[{z},{f}]")
            x2[f] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=u2, name=f"x2[{z},{f}]")
            x3[f] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=u3, name=f"x3[{z},{f}]")
            model.addConstr(x1[f] <= u1 * y1[f])
            model.addConstr(x2[f] <= u2 * y2[f])
            model.addConstr(x3[f] <= u3 * y3[f])
            model.addConstr(x[f] == x1[f] + x2[f] + x3[f])

            exp_cost_terms += [
                ((BASELINE + A_LIST[0] * nf) / nf) * x1[f],
                ((BASELINE + A_LIST[1] * nf) / nf) * x2[f],
                ((BASELINE + A_LIST[2] * nf) / nf) * x3[f],
            ]
            supply_all_terms.append(nf0 + x[f])
            supply_u5_terms.append(ex_cap_u5[f] + e05[f])

        y, q05 = {}, {}
        for i, _coord in enumerate(cand_coords):
            for s in SIZES:
                y[i, s] = model.addVar(vtype=GRB.BINARY, name=f"y[{z},{i},{s}]")
                q05[i, s] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=NEW_U5[s], name=f"q05[{z},{i},{s}]")
                model.addConstr(q05[i, s] <= NEW_U5[s] * y[i, s])
            model.addConstr(quicksum(y[i, s] for s in SIZES) <= 1, name=f"one_size[{z},{i}]")
        for i, j in conflicts:
            model.addConstr(quicksum(y[i, s] for s in SIZES) + quicksum(y[j, s] for s in SIZES) <= 1)

        supply_all_terms += [quicksum(NEW_CAP[s] * y[i, s] for s in SIZES) for i in range(len(cand_coords))]
        supply_u5_terms += [quicksum(q05[i, s] for s in SIZES) for i in range(len(cand_coords))]
        build_cost_terms += [quicksum(NEW_COST[s] * y[i, s] for s in SIZES) for i in range(len(cand_coords))]

        supply_all[z] = quicksum(supply_all_terms)
        supply_u5[z] = quicksum(supply_u5_terms)
        model.addConstr(supply_all[z] == p_all[z] * c_all[z])
        model.addConstr(supply_u5[z] == p_u5[z] * c_u5[z])
        model.addConstr(supply_all[z] - supply_u5[z] == p_o5[z] * c_o5[z])

        tau = 0.5 if is_high_demand_area(lookup[z]["avg_income"], lookup[z]["employment_rate"], "or") else 0.33
        model.addConstr(c_all[z] >= tau)
        model.addConstr(c_u5[z] >= 2 / 3)
        model.addConstr(cmin <= c_all[z])
        model.addConstr(c_all[z] <= cmax)

    model.addConstr(cmax - cmin <= delta, name="fair_spread")
    exp_cost = quicksum(exp_cost_terms)
    build_cost = quicksum(build_cost_terms)
    u5_cost = U5_COST * (quicksum(supply_u5[z] for z in zips) - base_u5_total)
    model.addConstr(exp_cost + build_cost + u5_cost <= budget, name="budget")

    obj = (2 / 3) * quicksum(c_u5[z] for z in zips) + (1 / 3) * quicksum(c_o5[z] for z in zips)
    model.setObjective(obj, GRB.MAXIMIZE)
    model.Params.MIPGap = 0.03
    model.Params.TimeLimit = 600
    model.optimize()

    solved = model.Status in (GRB.OPTIMAL, GRB.SUBOPTIMAL)
    return {
        "status": int(model.Status),
        "SCI": float(obj.getValue()) if solved else None,
        "budget_used": float((exp_cost + build_cost + u5_cost).getValue()) if solved else None,
        "fair_spread": float(cmax.X - cmin.X) if solved else None,
        "cmin": float(cmin.X) if solved else None,
        "cmax": float(cmax.X) if solved else None,
    }

