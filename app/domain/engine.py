from collections import Counter

from .materials import bounded, dimensions, distances, sample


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
    weights = {key: bounded(policy["weights"].get(key), 0, 20, key)
               for key in ("color", "fiber", "gsm", "texture")}
    if not any(weights.values()):
        raise ValueError("至少需要一个非零相似度权重")
    for row in rows:
        if reference.get("roll") == row["roll"]:
            rejected["source_roll"] += 1
            continue
        if (row["length_cm"] < length or row["width_cm"] < width):
            rejected["insufficient_dimensions"] += 1
            continue
        gaps = distances(reference, row)
        if gaps["color"] > policy["max_color_delta"] or gaps["fiber"] > policy["max_fiber_gap"]:
            rejected["incompatible"] += 1
            continue
        score = (weights["color"] * gaps["color"] / 10 + weights["fiber"] * gaps["fiber"]
                 + weights["gsm"] * gaps["gsm"] / 100 + weights["texture"] * gaps["texture"])
        ranked.append((score, row, gaps))
    return sorted(ranked, key=lambda item: (item[0], -item[1]["length_cm"], item[1]["id"])), rejected


def evaluate(query, records, policy, context):
    available = live(records)
    reference, length, width, limit = _need(query, available)
    ranked, exclusions = _rank(reference, available.values(), length, width, policy)
    seen, items = Counter(), []
    cap = policy["per_roll"]
    if type(cap) is not int or not 1 <= cap <= 5:
        raise ValueError("每卷展示上限须为 1 至 5")
    for score, row, gaps in ranked:
        roll = row["roll"]
        if seen[roll] >= cap:
            exclusions["duplicate_roll"] += 1
            continue
        seen[roll] += 1
        items.append({"id": row["id"], "roll": roll, "title": row["title"],
                      "distance": round(score, 6), "differences": {key: round(gap, 5) for key, gap in gaps.items()},
                      "length_cm": row["length_cm"], "width_cm": row["width_cm"]})
    return {"items": items[:limit], "metadata": {"excluded": dict(sorted(exclusions.items())),
                                                "matching_swatches": len(items)}}
