"""Whole-costume patch orders.

A restaging order lists every piece of a costume, each with its own reference
sample and cut size.  Swatch cards that belong to the same roll draw from one
common remaining length, so planning must fit the pieces jointly rather than
one card at a time.  Matching an order never touches stock; only confirmation
turns the plan into an atomic deduction.
"""

from collections import Counter

from .materials import acceptable, dimensions, distances, sample, score, weights

PIECE_FIELDS = {"piece_id", "id", "source_id", "lab", "fiber", "texture", "gsm",
                "length_cm", "width_cm", "swatch_id"}
MAX_PIECES = 80
MAX_SEARCH_NODES = 2_000_000


class _SearchLimit(Exception):
    """Raised when an exact plan exceeds its node budget."""


def _signature(piece):
    reference = piece["reference"]
    # ``preferred`` is part of the identity: two pieces with different original
    # cards are not interchangeable when originals must be preserved.
    return (tuple(reference["lab"]), tuple(sorted(reference["fiber"].items())),
            reference["texture"], reference["gsm"], piece["length_cm"], piece["width_cm"],
            piece["preferred"])


def _greedy(parsed, candidates, order, capacities, preserve):
    """Deterministic fallback: cheapest-first fill when the exact search is capped."""
    remaining = dict(capacities)
    chosen = [None] * len(order)
    total, kept = 0.0, 0
    for position in range(len(order)):
        piece = parsed[order[position]]
        wanted = piece["preferred"] if preserve else None
        for candidate in candidates[order[position]]:
            length = piece["length_cm"]
            if remaining[candidate["roll"]] < length:
                continue
            remaining[candidate["roll"]] -= length
            chosen[position] = candidate
            total += candidate["score"]
            kept += int(candidate["row"]["id"] == wanted)
            break
        else:
            return None
    return chosen, total, kept


def _identifier(value, label):
    if not isinstance(value, str) or not value.strip() or len(value) > 80:
        raise ValueError(f"{label} 须为 1 至 80 字符的编号")
    value = value.strip()
    if any(ord(letter) < 32 for letter in value):
        raise ValueError(f"{label} 含有控制字符")
    return value


def parse_pieces(raw, records):
    """Validate the pieces of one order against the live swatch records."""
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_PIECES:
        raise ValueError(f"pieces 须为 1 至 {MAX_PIECES} 个裁片")
    parsed, seen = [], set()
    for index, item in enumerate(raw):
        if type(item) is not dict:
            raise ValueError("每个裁片须为对象")
        unknown = set(item) - PIECE_FIELDS
        if unknown:
            raise ValueError("裁片字段不受支持: " + ", ".join(sorted(unknown)))
        piece_id = item.get("piece_id", item.get("id"))
        piece_id = f"piece-{index + 1}" if piece_id is None else _identifier(piece_id, "piece_id")
        if piece_id in seen:
            raise ValueError("裁片编号重复")
        seen.add(piece_id)
        if "source_id" in item:
            if set(item) & {"lab", "fiber", "texture", "gsm"}:
                raise ValueError("裁片须提供 source_id 或原样实测，不能同时提供")
            source_id = item["source_id"]
            if not isinstance(source_id, str) or source_id not in records:
                raise ValueError("裁片须指定有效的 source_id")
            reference, source_roll = records[source_id], records[source_id]["roll"]
        else:
            reference, source_roll = sample(item), None
        length, width = dimensions(item)
        preferred = item.get("swatch_id")
        if preferred is not None:
            preferred = _identifier(preferred, "swatch_id")
        parsed.append({"piece_id": piece_id, "reference": reference,
                       "length_cm": length, "width_cm": width,
                       "source_roll": source_roll, "preferred": preferred})
    return parsed


def apply_assignments(parsed, raw, records):
    """Read the originally allocated swatch cards to preserve.

    Duplicate swatch cards for different pieces are legitimate; both pieces
    draw from the one roll.
    """
    if raw is None:
        return
    known = {piece["piece_id"] for piece in parsed}
    if isinstance(raw, dict):
        entries = list(raw.items())
    elif isinstance(raw, list):
        entries = []
        for item in raw:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                entries.append((item[0], item[1]))
            elif type(item) is dict and (set(item) == {"piece_id", "swatch_id"}):
                entries.append((item["piece_id"], item["swatch_id"]))
            else:
                raise ValueError("分配项须为 {piece_id: swatch_id} 或二元组")
    else:
        raise ValueError("assignments 须为映射或数组")
    seen = {}
    for piece_id, swatch_id in entries:
        piece_id = _identifier(piece_id, "piece_id")
        if piece_id not in known:
            raise ValueError("分配项引用了不存在的裁片")
        if piece_id in seen:
            raise ValueError("分配项重复引用了同一裁片")
        swatch_id = _identifier(swatch_id, "swatch_id")
        if swatch_id not in records:
            raise ValueError("分配项引用了不存在的样卡")
        seen[piece_id] = swatch_id
    for piece in parsed:
        if piece["piece_id"] in seen:
            piece["preferred"] = seen[piece["piece_id"]]


def roll_capacities(rows):
    """Each roll has one physical remainder shared by all of its swatch cards."""
    capacities, widths = {}, {}
    for row in rows:
        roll = row["roll"]
        capacities[roll] = min(capacities.get(roll, float("inf")), row["length_cm"])
        widths[roll] = min(widths.get(roll, float("inf")), row["width_cm"])
    return capacities, widths


def _candidates(piece, rows, policy, ratio, capacities, widths):
    ranked, excluded = [], Counter()
    for row in rows:
        roll = row["roll"]
        if piece["source_roll"] == roll:
            excluded["source_roll"] += 1
            continue
        if piece["length_cm"] > capacities[roll] or piece["width_cm"] > widths[roll]:
            excluded["insufficient_dimensions"] += 1
            continue
        gaps = distances(piece["reference"], row)
        if not acceptable(gaps, policy):
            excluded["incompatible"] += 1
            continue
        ranked.append({"row": row, "roll": roll, "score": score(gaps, ratio), "differences": gaps})
    return ranked, excluded


def _collapse(ranked, preferred, preserve):
    """One candidate per roll per piece.

    Length is shared by the whole roll, so a second card of the same roll never
    adds capacity — only a different cut quality.  Keeping the single best
    placement per roll preserves the objective while shrinking the search.  For
    confirmation, an original card that is still viable on its roll is kept in
    preference to a marginally better sibling card.
    """
    chosen = {}
    for item in ranked:
        roll = item["roll"]
        keep = chosen.get(roll)
        if preserve and item["row"]["id"] == preferred:
            chosen[roll] = item
        elif keep is None or (not (preserve and keep["row"]["id"] == preferred)
                              and item["score"] < keep["score"]):
            chosen[roll] = item
    return sorted(chosen.values(), key=lambda item: (0 if item["row"]["id"] == preferred else 1,
                                                     item["score"], item["row"]["id"]))


def plan_pieces(parsed, rows, policy, preserve=False):
    """Return the cheapest feasible assignment, or ``None`` when none can cut.

    The objective is the total weighted distance over all pieces.  When
    ``preserve`` is set, retaining each piece's original swatch card counts
    first, then the total distance.  Cards from the same roll draw from one
    shared capacity, so a piece consumes the roll rather than the card alone.
    The same swatch card may serve several pieces as long as the roll lasts.
    """
    ratio = weights(policy)
    capacities, widths = roll_capacities(rows)
    candidates, excluded, unplannable = [], Counter(), []
    for piece in parsed:
        ranked, rejected = _candidates(piece, rows, policy, ratio, capacities, widths)
        excluded.update(rejected)
        if not ranked:
            unplannable.append(piece["piece_id"])
        candidates.append(_collapse(ranked, piece["preferred"], preserve))
    if unplannable:
        return None, excluded, unplannable

    # Search the tightest pieces first; this keeps the branching factor small.
    order = sorted(range(len(parsed)), key=lambda index: (
        len(candidates[index]), -parsed[index]["length_cm"], index))
    size = len(order)
    # Identical pieces are interchangeable: rows with the same cut size and
    # reference are symmetric, so a canonical order removes equivalent branches.
    signatures = [(_signature(parsed[index]), len(candidates[index])) for index in order]
    suffix_score = [0.0] * (size + 1)
    suffix_keep = [0] * (size + 1)
    for position in range(size - 1, -1, -1):
        ranked = candidates[order[position]]
        suffix_score[position] = suffix_score[position + 1] + min(item["score"] for item in ranked)
        wanted = parsed[order[position]]["preferred"]
        suffix_keep[position] = suffix_keep[position + 1] + int(
            preserve and wanted is not None and any(item["row"]["id"] == wanted for item in ranked))

    remaining = dict(capacities)
    chosen = [None] * size
    anchor = [None] * size
    best = {"objective": None, "choice": None, "total": 0.0, "kept": 0}
    nodes = 0

    def walk(position, kept, total):
        nonlocal nodes
        nodes += 1
        if nodes > MAX_SEARCH_NODES:
            raise _SearchLimit()
        if best["objective"] is not None:
            bound = (-(kept + suffix_keep[position]), total + suffix_score[position])
            if bound >= best["objective"]:
                return
        if position == size:
            objective = (-kept, total)
            if best["objective"] is None or objective < best["objective"]:
                best.update(objective=objective, choice=list(chosen), total=total, kept=kept)
            return
        piece = parsed[order[position]]
        wanted = piece["preferred"] if preserve else None
        same = position and signatures[position] == signatures[position - 1]
        floor = anchor[position - 1] if same else None
        for index, candidate in enumerate(candidates[order[position]]):
            if floor is not None and index < floor:
                # Identical pieces are interchangeable: take their candidate
                # slots in non-decreasing order so each assignment is visited once.
                continue
            roll = candidate["roll"]
            length = piece["length_cm"]
            if remaining[roll] < length:
                continue
            remaining[roll] -= length
            chosen[position] = candidate
            anchor[position] = index
            walk(position + 1, kept + int(candidate["row"]["id"] == wanted), total + candidate["score"])
            remaining[roll] += length
            chosen[position] = None
            anchor[position] = None

    try:
        walk(0, 0, 0.0)
    except _SearchLimit:
        # Keep any feasible plan found before the budget ran out; only fall back
        # to greedy when none exists yet.
        pass
    if best["choice"] is None:
        greedy = _greedy(parsed, candidates, order, capacities, preserve)
        if greedy is None:
            return None, excluded, []
        chosen, total, kept = greedy
        best.update(choice=chosen, total=total, kept=kept)
    assignments = {parsed[order[position]]["piece_id"]: best["choice"][position]
                   for position in range(size)}
    used = Counter()
    for piece in parsed:
        used[assignments[piece["piece_id"]]["roll"]] += piece["length_cm"]
    rolls = [{"roll": roll, "before_cm": round(capacities[roll], 3),
              "used_cm": round(used[roll], 3),
              "after_cm": round(capacities[roll] - used[roll], 3)}
             for roll in sorted(used)]
    kept = sum(int(assignments[piece["piece_id"]]["row"]["id"] == piece["preferred"])
               for piece in parsed if piece["preferred"] is not None)
    original = {piece["piece_id"]: piece["preferred"] for piece in parsed}
    lost = [piece_id for piece_id, swatch in original.items()
            if swatch is not None and assignments[piece_id]["row"]["id"] != swatch]
    return {"assignments": assignments, "total_distance": best["total"], "kept": kept,
            "rolls": rolls, "capacities": capacities, "used": dict(used),
            "excluded": excluded, "lost": lost}, excluded, []


def confirm_plan(parsed, rows, policy):
    """Re-plan for confirmation, preserving original swatches as far as possible.

    A complete plan that keeps every still-usable original swatch card is the
    goal.  When a recount or another group's claim left an original card short,
    the remaining originals are kept preferentially, then similarity decides.
    Returns ``(solution, unplannable)``; a ``None`` solution means the whole
    order cannot be cut.
    """
    solution, _, unplannable = plan_pieces(parsed, rows, policy, preserve=True)
    return solution, unplannable


def describe(parsed, solution):
    """Shape a plan for search results and operation responses."""
    items = []
    for piece in parsed:
        candidate = solution["assignments"][piece["piece_id"]]
        row = candidate["row"]
        items.append({
            "id": row["id"], "piece_id": piece["piece_id"], "roll": row["roll"],
            "title": row["title"], "distance": round(candidate["score"], 6),
            "differences": {key: round(value, 5) for key, value in candidate["differences"].items()},
            "length_cm": row["length_cm"], "width_cm": row["width_cm"],
            "cut_length_cm": round(piece["length_cm"], 3),
            "cut_width_cm": round(piece["width_cm"], 3),
            "preferred": row["id"] == piece["preferred"],
        })
    return {"items": items, "metadata": {
        "excluded": dict(sorted(solution["excluded"].items())),
        "matching_swatches": len(items), "piece_count": len(parsed),
        "total_distance": round(solution["total_distance"], 6),
        "kept_preferred": solution["kept"], "rolls": solution["rolls"], "feasible": True,
    }}


def infeasible(parsed, excluded, unplannable):
    metadata = {"excluded": dict(sorted(excluded.items())),
                "matching_swatches": 0, "piece_count": len(parsed),
                "total_distance": None, "kept_preferred": 0, "rolls": [], "feasible": False,
                "reason": "insufficient_material"}
    if unplannable:
        metadata["unplannable_pieces"] = list(unplannable)
    return {"items": [], "metadata": metadata}
