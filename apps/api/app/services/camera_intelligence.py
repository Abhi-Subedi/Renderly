"""Camera intelligence engine (v0 Module D).

Deterministic analysis of a model's bounding-box proportions that ranks
the six standard camera angles and explains each recommendation. Pure
math on Stage-2 metadata — no ML, no external service. Users can always
override (the workspace camera controls are fully manual).
"""

# name -> (azimuth, elevation, base score)
_BASE_ANGLES: list[tuple[str, float, float, float]] = [
    ("three-quarter", 35.0, 20.0, 0.80),
    ("front", 0.0, 10.0, 0.70),
    ("back", 180.0, 10.0, 0.45),
    ("left", -90.0, 10.0, 0.55),
    ("right", 90.0, 10.0, 0.55),
    ("top", 0.0, 80.0, 0.40),
]


def _classify(width: float, height: float, depth: float) -> str:
    max_xz = max(width, depth)
    if max_xz <= 0:
        return "compact"
    if height / max_xz > 1.8:
        return "tall"
    if max_xz / max(min(width, depth), 0.001) > 2.2:
        return "long"
    if height / max_xz < 0.35:
        return "flat"
    return "balanced"


def recommend_cameras(bbox_min: list[float], bbox_max: list[float]) -> dict:
    size = [bbox_max[i] - bbox_min[i] for i in range(3)]
    width, height, depth = (max(v, 0.001) for v in size)
    kind = _classify(width, height, depth)
    center = [(bbox_min[i] + bbox_max[i]) / 2 for i in range(3)]

    scores = {name: base for name, _, _, base in _BASE_ANGLES}
    elevations = {name: el for name, _, el, _ in _BASE_ANGLES}
    reasons: dict[str, list[str]] = {name: [] for name, *_ in _BASE_ANGLES}

    if kind == "tall":
        scores["front"] += 0.18
        reasons["front"].append("Tall proportions read best straight-on")
        scores["three-quarter"] += 0.08
        reasons["three-quarter"].append("Shows height with depth")
        elevations["three-quarter"] = 10.0
        elevations["front"] = 5.0
        scores["top"] -= 0.25
        reasons["top"].append("Top view hides the height")
    elif kind == "flat":
        scores["top"] += 0.55
        reasons["top"].append("Flat/wide object — top view shows the full surface")
        elevations["three-quarter"] = 45.0
        reasons["three-quarter"].append("High angle reveals the top surface")
        scores["front"] -= 0.15
    elif kind == "long":
        long_side = "right" if depth >= width else "left"
        # The profile view that faces the long axis:
        profile = "right" if depth >= width else "left"
        scores[profile] += 0.28
        reasons[profile].append("Profile view along the long axis")
        scores["front"] -= 0.10
        scores["three-quarter"] += 0.08
        reasons["three-quarter"].append("Three-quarter shows length and depth")
        _ = long_side
    else:  # balanced / compact
        reasons["three-quarter"].append("Balanced proportions suit a three-quarter hero view")
        scores["front"] += 0.05
        reasons["front"].append("Clean straight-on alternative")

    if not reasons.get("three-quarter"):
        reasons["three-quarter"].append("Versatile hero angle")

    recommendations = []
    for name, azimuth, _el, _base in _BASE_ANGLES:
        score = round(max(0.0, min(1.0, scores[name])), 3)
        reason = "; ".join(reasons[name]) or "Standard product view"
        recommendations.append(
            {
                "name": name,
                "azimuth_deg": azimuth,
                "elevation_deg": elevations[name],
                "score": score,
                "reason": reason,
            }
        )
    recommendations.sort(key=lambda r: r["score"], reverse=True)

    return {
        "center": [round(v, 6) for v in center],
        "size": [round(v, 6) for v in size],
        "shape_class": kind,
        "hero_angle": recommendations[0]["name"],
        "recommendations": recommendations,
    }
