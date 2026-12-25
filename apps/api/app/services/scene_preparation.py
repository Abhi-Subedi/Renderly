"""Automatic scene preparation (Stage 3).

Pure computation over a model's Stage-2 bounding box + a `SceneConfig`:
rotated bounds (orientation correction about the bbox center), bounding
sphere, fit distance for perspective (FOV + output aspect + margin) or
orthographic view height, ground height, and camera positions for every
configured angle. The frontend mirror lives in `viewer-math.ts` /
`scene-config.ts` and must agree numerically (covered by tests on both
sides with the same fixtures).

Consumed by: the preview indirectly (same formulas in TS) and, from
Stage 4, the Blender worker (this exact prepared output).
"""

import math
from uuid import UUID

from app.schemas.scene import PreparedAngle, PreparedCamera, PreparedScene, SceneConfig

Vec3 = tuple[float, float, float]


def _mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def mat_from_euler_deg(euler_deg: list[float]) -> list[list[float]]:
    """Rotation matrix R = Rz·Ry·Rx for [x, y, z] degrees (X applied first)."""
    x, y, z = (math.radians(v) for v in euler_deg)
    cx, sx = math.cos(x), math.sin(x)
    cy, sy = math.cos(y), math.sin(y)
    cz, sz = math.cos(z), math.sin(z)
    rx = [[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]]
    ry = [[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]]
    rz = [[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]]
    return _mat_mul(rz, _mat_mul(ry, rx))


def _rotate(m, v: Vec3) -> Vec3:
    return (
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    )


def rotated_bounds(
    bbox_min: list[float], bbox_max: list[float], euler_deg: list[float]
) -> tuple[list[float], list[float], list[float], list[float]]:
    """(min, max, size, center) after rotating about the bbox center."""
    center = tuple((bbox_min[i] + bbox_max[i]) / 2 for i in range(3))
    matrix = mat_from_euler_deg(euler_deg)
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    for cx in (bbox_min[0], bbox_max[0]):
        for cy in (bbox_min[1], bbox_max[1]):
            for cz in (bbox_min[2], bbox_max[2]):
                rel = (cx - center[0], cy - center[1], cz - center[2])
                rotated = _rotate(matrix, rel)
                for i in range(3):
                    world = center[i] + rotated[i]
                    lo[i] = min(lo[i], world)
                    hi[i] = max(hi[i], world)
    size = [hi[i] - lo[i] for i in range(3)]
    return (
        [round(v, 6) for v in lo],
        [round(v, 6) for v in hi],
        [round(v, 6) for v in size],
        [round(v, 6) for v in center],
    )


def direction_from_angles(azimuth_deg: float, elevation_deg: float) -> Vec3:
    """Unit direction from target toward camera. az 0 = +Z, el 0 = horizon."""
    az = math.radians(azimuth_deg)
    el = math.radians(elevation_deg)
    return (
        math.sin(az) * math.cos(el),
        math.sin(el),
        math.cos(az) * math.cos(el),
    )


def _fit_distance(radius: float, fov_deg: float, aspect: float, margin: float) -> float:
    v_fov = math.radians(fov_deg)
    h_fov = 2 * math.atan(math.tan(v_fov / 2) * max(aspect, 0.01))
    return (radius / math.tan(min(v_fov, h_fov) / 2)) * margin


def prepare_scene(
    model_id: UUID,
    bbox_min: list[float] | None,
    bbox_max: list[float] | None,
    config: SceneConfig,
) -> PreparedScene:
    if bbox_min is None or bbox_max is None or len(bbox_min) != 3 or len(bbox_max) != 3:
        raise ValueError("Model has no bounding box yet (processing not finished).")

    lo, hi, size, center = rotated_bounds(bbox_min, bbox_max, config.orientation.euler_deg)
    radius = max(0.001, math.hypot(*size) / 2)
    aspect = config.output.width / max(config.output.height, 1)

    if config.camera.type == "orthographic":
        distance = radius * 3  # arbitrary standoff; framing is by ortho_height
        ortho_height: float | None = round(2 * radius * config.camera.margin, 6)
        fov_deg: float | None = None
    else:
        distance = _fit_distance(radius, config.camera.fov_deg, aspect, config.camera.margin)
        ortho_height = None
        fov_deg = config.camera.fov_deg

    center_t = (center[0], center[1], center[2])

    def position_for(azimuth: float, elevation: float) -> list[float]:
        d = direction_from_angles(azimuth, elevation)
        return [round(center_t[i] + d[i] * distance, 6) for i in range(3)]

    prepared_angles = [
        PreparedAngle(
            name=angle.name,
            azimuth_deg=angle.azimuth_deg,
            elevation_deg=angle.elevation_deg,
            position=position_for(angle.azimuth_deg, angle.elevation_deg),
            target=list(center),
            distance=round(distance, 6),
        )
        for angle in config.angles
    ]
    first = prepared_angles[0]

    return PreparedScene(
        model_id=model_id,
        config=config,
        center=center,
        size=size,
        dimensions=size,
        bounding_box_min=lo,
        bounding_box_max=hi,
        ground_y=lo[1],
        camera=PreparedCamera(
            type=config.camera.type,
            fov_deg=fov_deg,
            ortho_height=ortho_height,
            distance=round(distance, 6),
            target=list(center),
            position=first.position,
        ),
        angles=prepared_angles,
    )
