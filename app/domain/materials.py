from math import dist, isfinite

TEXTURES = {"twill", "plain", "sateen", "denim"}


def bounded(value, low, high, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high or not isfinite(value):
        raise ValueError(f"{field} 须为 {low} 至 {high} 的有限数字")
    return float(value)


def dimensions(payload):
    return (
        bounded(payload.get("length_cm"), 1, 5000, "length_cm"),
        bounded(payload.get("width_cm"), 1, 300, "width_cm"),
    )


def sample(payload):
    lab = payload.get("lab")
    fiber = payload.get("fiber")
    texture = payload.get("texture")
    if not isinstance(lab, list) or len(lab) != 3:
        raise ValueError("lab 须为 L*、a*、b* 三值")
    color = [bounded(value, *limits, "lab") for value, limits in zip(lab, [(0, 100), (-128, 127), (-128, 127)])]
    if not isinstance(fiber, dict) or not fiber or len(fiber) > 10 or any(
        not isinstance(key, str) or not 1 <= len(key.strip()) <= 25 for key in fiber
    ):
        raise ValueError("fiber 须为组成与百分比的映射")
    fractions = {key: bounded(value, 0, 100, "fiber") for key, value in fiber.items()}
    if abs(sum(fractions.values()) - 100) > .01:
        raise ValueError("纤维百分比需合计 100")
    if not isinstance(texture, str) or texture not in TEXTURES:
        raise ValueError("texture 超出样卡支持的工艺类型")
    return {"lab": color, "fiber": fractions, "texture": texture,
            "gsm": bounded(payload.get("gsm"), 25, 1400, "gsm")}


def distances(source, target):
    fiber_names = set(source["fiber"]) | set(target["fiber"])
    return {
        "color": dist(source["lab"], target["lab"]),
        "fiber": sum(abs(source["fiber"].get(key, 0) - target["fiber"].get(key, 0))
                     for key in sorted(fiber_names)) / 200,
        "gsm": abs(source["gsm"] - target["gsm"]),
        "texture": int(source["texture"] != target["texture"]),
    }


def weights(policy):
    values = {key: bounded(policy["weights"].get(key), 0, 20, key)
              for key in ("color", "fiber", "gsm", "texture")}
    if not any(values.values()):
        raise ValueError("至少需要一个非零相似度权重")
    return values


def acceptable(gaps, policy):
    return gaps["color"] <= policy["max_color_delta"] and gaps["fiber"] <= policy["max_fiber_gap"]


def score(gaps, weight):
    return (weight["color"] * gaps["color"] / 10 + weight["fiber"] * gaps["fiber"]
            + weight["gsm"] * gaps["gsm"] / 100 + weight["texture"] * gaps["texture"])
