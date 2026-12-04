from .engine import live
from .materials import bounded, dimensions
from .orders import (apply_assignments, confirm_plan, describe, infeasible,
                     parse_pieces)


def _confirm_order(payload, available, policy):
    """Re-plan a whole-costume order against current stock, then deduct it.

    Confirmation never trusts a stale search result: pieces and any original
    swatch allocations are re-matched against the lengths that still physically
    remain.  A complete plan that keeps more of the originally allocated swatch
    cards sorts first, then the highest total similarity.  If a recount or
    another group's claim left an original card short, the remaining originals
    are kept as far as possible.  When the whole order cannot be cut, nothing is
    deducted — every piece is reported as unplannable and there is no partial
    claim.
    """
    if not isinstance(payload, dict) or "pieces" not in payload or set(payload) - {"pieces", "assignments"}:
        raise ValueError("整套确认须提供 pieces 与可选的 assignments")
    parsed = parse_pieces(payload["pieces"], available)
    apply_assignments(parsed, payload.get("assignments"), available)
    solution, unplannable = confirm_plan(parsed, list(available.values()), policy)
    if solution is None:
        rejected = infeasible(parsed, {}, unplannable)
        rejected["metadata"]["refused"] = True
        rejected["metadata"]["replaced_pieces"] = []
        return {"changes": [], "response": rejected}
    used = solution["used"]
    before = {}
    touched = []
    for piece in parsed:
        row = solution["assignments"][piece["piece_id"]]["row"]
        before.setdefault(row["roll"], row["length_cm"])
    for roll in sorted(before):
        cards = [row for row in available.values() if row["roll"] == roll]
        if len({row["length_cm"] for row in cards}) > 1:
            raise ValueError("同卷样卡余量不一致，须先盘点")
        after = round(before[roll] - used.get(roll, 0), 3)
        if after < 0:
            raise ValueError("可用余量不足")
        for row in cards:
            touched.append(dict(row, length_cm=after))
    response = {"pieces": describe(parsed, solution)["items"],
                "rolls": solution["rolls"],
                "updated_ids": [row["id"] for row in touched],
                "kept_preferred": solution["kept"],
                "replaced_pieces": sorted(solution["lost"]),
                "total_distance": round(solution["total_distance"], 6)}
    return {"changes": touched, "response": response}


def apply(command, payload, records, policy, context):
    if command not in ("set-roll-length", "claim-cut", "confirm-order"):
        raise ValueError("未知衣间工作动作")
    available = live(records)
    if command == "confirm-order":
        return _confirm_order(payload, available, policy)
    if command == "set-roll-length":
        if set(payload) != {"roll", "length_cm"}:
            raise ValueError("更正长度须提供布卷和可用长度")
        roll = payload["roll"]
        remaining = bounded(payload["length_cm"], 0, 5000, "length_cm")
    else:
        if set(payload) != {"id", "length_cm", "width_cm"} or not isinstance(payload["id"], str) or payload["id"] not in available:
            raise ValueError("领料须提供有效样卡和裁片长宽")
        row = available[payload["id"]]
        roll = row["roll"]
        length, width = dimensions(payload)
        if width > row["width_cm"]:
            raise ValueError("裁片宽度超过布卷可用宽度")
    same_roll = sorted((row for row in available.values() if row["roll"] == roll), key=lambda row: row["id"])
    if not same_roll:
        raise ValueError("布卷不存在")
    if command == "claim-cut":
        lengths = {row["length_cm"] for row in same_roll}
        if len(lengths) > 1:
            raise ValueError("同卷样卡余量不一致，须先盘点")
        remaining = lengths.pop() - length
        if remaining < 0:
            raise ValueError("可用余量不足")
    changed = [dict(row, length_cm=round(remaining, 3)) for row in same_roll]
    response = {"roll": roll, "length_cm": round(remaining, 3), "updated_ids": [row["id"] for row in changed]}
    return {"changes": changed, "response": response}
