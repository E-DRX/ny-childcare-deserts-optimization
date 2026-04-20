"""Question 2 realistic capacity expansion and facility-location model."""

import math

import pandas as pd
from gurobipy import GRB, Model, quicksum

from parameters import A_LIST, BASELINE, DIST_MIN, NEW_CAP, NEW_COST, NEW_U5, SIZES, U5_COST
from zipcode_builder import build_candidates_with_conflicts, get_zipcode_data


def solve_problem_2_from_dict(zip_dict, dist_min=DIST_MIN, baseline=BASELINE, a_list=A_LIST):
    """Solve the single-ZIP realistic model from the notebook."""
    z = zip_dict["zipcode"]
    ex_cap = zip_dict["existing_total_capacities"]
    cand_coords, conflicts, _ = build_candidates_with_conflicts(zip_dict, dist_min)
    need_total = zip_dict["slots_needed_total"]
    need_u5 = zip_dict["slots_needed_0_5"]

    model = Model(f"ZIP_{z}_TypeABC")
    model.Params.OutputFlag = 0

    x, e05 = {}, {}
    y1, y2, y3 = {}, {}, {}
    x1, x2, x3 = {}, {}, {}
    exp_cost_terms = []

    for f, nf0 in enumerate(ex_cap):
        nf = float(nf0)
        u1 = int(math.floor(0.10 * nf))
        u2 = int(math.floor(0.15 * nf)) - u1
        u3 = int(math.floor(0.20 * nf)) - (u1 + u2)
        u1, u2, u3 = max(u1, 0), max(u2, 0), max(u3, 0)
        ub = u1 + u2 + u3

        x[f] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=ub, name=f"x[{f}]")
        e05[f] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=ub, name=f"e05[{f}]")
        model.addConstr(e05[f] <= x[f], name=f"e05_le_x[{f}]")

        y1[f] = model.addVar(vtype=GRB.BINARY, name=f"y1[{f}]")
        y2[f] = model.addVar(vtype=GRB.BINARY, name=f"y2[{f}]")
        y3[f] = model.addVar(vtype=GRB.BINARY, name=f"y3[{f}]")
        model.addConstr(y1[f] + y2[f] + y3[f] <= 1, name=f"one_seg[{f}]")

        x1[f] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=u1, name=f"x1[{f}]")
        x2[f] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=u2, name=f"x2[{f}]")
        x3[f] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=u3, name=f"x3[{f}]")
        model.addConstr(x1[f] <= u1 * y1[f], name=f"x1_cap[{f}]")
        model.addConstr(x2[f] <= u2 * y2[f], name=f"x2_cap[{f}]")
        model.addConstr(x3[f] <= u3 * y3[f], name=f"x3_cap[{f}]")
        model.addConstr(x[f] == x1[f] + x2[f] + x3[f], name=f"x_sum[{f}]")

        s1 = (baseline + a_list[0] * nf) / nf
        s2 = (baseline + a_list[1] * nf) / nf
        s3 = (baseline + a_list[2] * nf) / nf
        exp_cost_terms += [s1 * x1[f], s2 * x2[f], s3 * x3[f]]

    y, q05 = {}, {}
    for i, _coord in enumerate(cand_coords):
        for s in SIZES:
            y[i, s] = model.addVar(vtype=GRB.BINARY, name=f"y[{i},{s}]")
            q05[i, s] = model.addVar(vtype=GRB.INTEGER, lb=0, ub=NEW_U5[s], name=f"q05[{i},{s}]")
            model.addConstr(q05[i, s] <= NEW_U5[s] * y[i, s], name=f"q05_open[{i},{s}]")
        model.addConstr(quicksum(y[i, s] for s in SIZES) <= 1, name=f"one_size[{i}]")

    for i, j in conflicts:
        model.addConstr(
            quicksum(y[i, s] for s in SIZES) + quicksum(y[j, s] for s in SIZES) <= 1,
            name=f"dist_conflict[{i},{j}]",
        )

    total_new = quicksum(x.values()) + quicksum(
        NEW_CAP[s] * y[i, s] for i in range(len(cand_coords)) for s in SIZES
    )
    model.addConstr(total_new >= need_total, name="need_total")
    new_u5 = quicksum(e05.values()) + quicksum(q05[i, s] for i in range(len(cand_coords)) for s in SIZES)
    model.addConstr(new_u5 >= need_u5, name="need_0_5")

    exp_cost = quicksum(exp_cost_terms)
    build_cost = quicksum(NEW_COST[s] * y[i, s] for i in range(len(cand_coords)) for s in SIZES)
    u5_cost = U5_COST * new_u5
    model.setObjective(exp_cost + build_cost + u5_cost, GRB.MINIMIZE)

    model.Params.TimeLimit = 60
    model.Params.MIPGap = 0.03
    model.Params.MIPFocus = 1
    model.Params.Heuristics = 0.6
    model.Params.Presolve = 2
    model.Params.Cuts = 2
    model.optimize()

    sol = {
        "zipcode": z,
        "status": int(model.Status),
        "obj": None,
        "exp_cost": None,
        "build_cost": None,
        "u5_cost": None,
        "open_sites": [],
        "expansions": [],
        "info": {
            "need_total": int(need_total),
            "need_0_5": int(need_u5),
            "candidates_after_filter": len(cand_coords),
            "conflict_pairs": len(conflicts),
        },
    }

    if model.Status in (GRB.OPTIMAL, GRB.SUBOPTIMAL):
        sol["obj"] = float(model.ObjVal)
        sol["build_cost"] = float(sum(NEW_COST[s] * y[i, s].X for i in range(len(cand_coords)) for s in SIZES))
        sol["u5_cost"] = float(U5_COST * (sum(e05[f].X for f in e05) + sum(q05[i, s].X for i in range(len(cand_coords)) for s in SIZES)))
        exp_cost_val = 0.0
        for f, nf0 in enumerate(ex_cap):
            nf = float(nf0)
            exp_cost_val += (
                ((baseline + a_list[0] * nf) / nf) * x1[f].X
                + ((baseline + a_list[1] * nf) / nf) * x2[f].X
                + ((baseline + a_list[2] * nf) / nf) * x3[f].X
            )
        sol["exp_cost"] = float(exp_cost_val)

        for i in range(len(cand_coords)):
            for s in SIZES:
                if y[i, s].X > 0.5:
                    sol["open_sites"].append(
                        {
                            "candidate_index": i,
                            "size": s,
                            "coord": cand_coords[i],
                            "capacity": NEW_CAP[s],
                            "u5": int(q05[i, s].X),
                        }
                    )
        for f in x:
            if x[f].X > 0:
                sol["expansions"].append(
                    {
                        "facility_index": f,
                        "expand_total": int(x[f].X),
                        "expand_0_5": int(e05[f].X),
                        "t1": int(x1[f].X),
                        "t2": int(x2[f].X),
                        "t3": int(x3[f].X),
                    }
                )
    return sol


def run_realistic_model(
    zipcode_files,
    existing_facilities_data,
    zipcode_general_data,
    potential_locations_cleaned,
    high_demand_rule: str = "or",
):
    """Solve Q2 for all ZIP codes and return summary/detail data frames."""
    total_exp_cost = 0.0
    total_build_cost = 0.0
    total_u5_cost = 0.0
    zip_rows, new_rows, exp_rows = [], [], []

    for z in zipcode_files["zipcode"]:
        z = int(z)
        zdict = get_zipcode_data(
            z,
            existing_facilities_data,
            zipcode_general_data,
            potential_locations_cleaned,
            high_demand_rule=high_demand_rule,
        )
        sol = solve_problem_2_from_dict(zdict)
        if sol["status"] in (GRB.OPTIMAL, GRB.SUBOPTIMAL):
            total_exp_cost += sol["exp_cost"]
            total_build_cost += sol["build_cost"]
            total_u5_cost += sol["u5_cost"]

            for e in sol["expansions"]:
                exp_rows.append(
                    {
                        "zipcode": z,
                        "facility_index": e["facility_index"],
                        "expand_total": e["expand_total"],
                        "expand_0_5": e["expand_0_5"],
                        "t1(0-10%)": e["t1"],
                        "t2(10-15%)": e["t2"],
                        "t3(15-20%)": e["t3"],
                    }
                )
            for ns in sol["open_sites"]:
                new_rows.append(
                    {
                        "zipcode": z,
                        "candidate_index": ns["candidate_index"],
                        "size": ns["size"],
                        "capacity": ns["capacity"],
                        "under5_assigned": ns["u5"],
                        "lat": ns["coord"][0],
                        "lon": ns["coord"][1],
                    }
                )

            added_total = sum(r["expand_total"] for r in sol["expansions"]) + sum(
                r["capacity"] for r in sol["open_sites"]
            )
            added_u5 = sum(r["expand_0_5"] for r in sol["expansions"]) + sum(
                r["u5"] for r in sol["open_sites"]
            )
            zip_rows.append(
                {
                    "zipcode": z,
                    "need_total": sol["info"]["need_total"],
                    "added_total": added_total,
                    "gap_total_closed": added_total >= sol["info"]["need_total"],
                    "need_0_5": sol["info"]["need_0_5"],
                    "added_0_5": added_u5,
                    "gap_0_5_closed": added_u5 >= sol["info"]["need_0_5"],
                    "candidates_after_filter": sol["info"]["candidates_after_filter"],
                    "conflict_pairs": sol["info"]["conflict_pairs"],
                    "obj_zip": sol["obj"],
                }
            )

    return {
        "summary": {
            "total_cost": total_exp_cost + total_build_cost + total_u5_cost,
            "total_exp_cost": total_exp_cost,
            "total_build_cost": total_build_cost,
            "total_u5_cost": total_u5_cost,
        },
        "zip_summary": pd.DataFrame(zip_rows),
        "new_sites_detail": pd.DataFrame(new_rows),
        "expansion_detail": pd.DataFrame(exp_rows),
    }

