from .engine import live
from .materials import bounded, dimensions


def apply(command, payload, records, policy, context):
    if command not in ("set-roll-length", "claim-cut"):
        raise ValueError("未知衣间工作动作")
    available = live(records)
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
