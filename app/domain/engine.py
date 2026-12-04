from collections import Counter

from .materials import acceptable, dimensions, distances, sample, score, weights


def live(records):
    return {row["id"]: row for row in records if not row.get("withdrawn")}


def _need(query, records):
    common = {"length_cm", "width_cm", "limit"}
    source_id = query.get("source_id")
    if "source_id" in query:
        if set(query) - common - {"source_id"} or not isinstance(source_id, str) or source_id not in records:
            raise ValueError("须指定一个有效的 source_id")
        reference = records[source_id]
    else:
        if set(query) - common - {"lab", "fiber", "texture", "gsm"}:
            raise ValueError("查询字段不受支持")
        reference = sample(query)
    length, width = dimensions(query)
    limit = query.get("limit", 8)
    if type(limit) is not int or not 1 <= limit <= 40:
        raise ValueError("limit 须为 1 至 40 整数")
    return reference, length, width, limit


def _rank(reference, rows, length, width, policy):
    ranked, rejected = [], Counter()
    ratio = weights(policy)
    for row in rows:
        if reference.get("roll") == row["roll"]:
            rejected["source_roll"] += 1
            continue
        if (row["length_cm"] < length or row["width_cm"] < width):
            rejected["insufficient_dimensions"] += 1
            continue
        gaps = distances(reference, row)
        if not acceptable(gaps, policy):
            rejected["incompatible"] += 1
            continue
        ranked.append((score(gaps, ratio), row, gaps))
    return sorted(ranked, key=lambda item: (item[0], -item[1]["length_cm"], item[1]["id"])), rejected


def evaluate(query, records, policy, context):
    if "pieces" in query:
        return plan_order(query, records, policy, context)
    available = live(records)
    reference, length, width, limit = _need(query, available)
    ranked, exclusions = _rank(reference, available.values(), length, width, policy)
    seen, items = Counter(), []
    cap = policy["per_roll"]
    if type(cap) is not int or not 1 <= cap <= 5:
        raise ValueError("每卷展示上限须为 1 至 5")
    for value, row, gaps in ranked:
        roll = row["roll"]
        if seen[roll] >= cap:
            exclusions["duplicate_roll"] += 1
            continue
        seen[roll] += 1
        items.append({"id": row["id"], "roll": roll, "title": row["title"],
                      "distance": round(value, 6), "differences": {key: round(gap, 5) for key, gap in gaps.items()},
                      "length_cm": row["length_cm"], "width_cm": row["width_cm"]})
    return {"items": items[:limit], "metadata": {"excluded": dict(sorted(exclusions.items())),
                                                "matching_swatches": len(items)}}


def plan_order(query, records, policy, context):
    """Match a whole-costume order.

    Pieces are cut jointly: one roll's swatch cards share the same remainder, so
    the plan is the feasible set of placements with the highest total
    similarity.  This only reads stock; no length is held or deducted.
    """
    from .orders import apply_assignments, describe, infeasible, parse_pieces, plan_pieces

    if set(query) - {"pieces", "assignments"}:
        raise ValueError("整套查询字段不受支持")
    available = live(records)
    parsed = parse_pieces(query.get("pieces"), available)
    apply_assignments(parsed, query.get("assignments"), available)
    solution, exclusions, unplannable = plan_pieces(parsed, list(available.values()), policy)
    if solution is None:
        return infeasible(parsed, exclusions, unplannable)
    return describe(parsed, solution)
