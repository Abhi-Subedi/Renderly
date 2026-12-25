"""glTF/GLB parsing and metadata extraction (Stage 2).

Pure-stdlib implementation (no Blender): validates actual file content
(not just the extension), rejects GLTFs that reference external resource
files, and extracts counts plus a world-space bounding box from POSITION
accessor min/max values transformed through the node hierarchy.

This runs in the Celery worker (regular Python) — never in Blender and
never in the request cycle for large files.
"""

import json
import struct
from dataclasses import dataclass

GLB_MAGIC = b"glTF"
GLB_JSON_CHUNK = b"JSON"


class ModelValidationError(ValueError):
    """Raised when uploaded bytes are not a valid, self-contained model."""


@dataclass(frozen=True)
class ModelMetadata:
    format: str  # "glb" | "gltf"
    mesh_count: int
    primitive_count: int
    material_count: int
    texture_count: int
    image_count: int
    node_count: int
    bounding_box_min: list[float] | None
    bounding_box_max: list[float] | None
    dimensions: list[float] | None  # [x, y, z] size


def parse_gltf_json(data: bytes, declared_format: str) -> tuple[dict, str]:
    """Return (gltf_json, actual_format). Raises ModelValidationError."""
    if declared_format == "glb":
        if len(data) < 12 or data[:4] != GLB_MAGIC:
            raise ModelValidationError("Invalid GLB: missing 'glTF' magic header.")
        version, declared_length = struct.unpack_from("<II", data, 4)
        if version != 2:
            raise ModelValidationError(f"Invalid GLB: unsupported version {version} (expected 2).")
        if declared_length != len(data):
            raise ModelValidationError("Invalid GLB: header length does not match file size.")
        if len(data) < 20:
            raise ModelValidationError("Invalid GLB: truncated JSON chunk header.")
        chunk_length, chunk_type = struct.unpack_from("<I4s", data, 12)
        if chunk_type != GLB_JSON_CHUNK:
            raise ModelValidationError("Invalid GLB: first chunk is not JSON.")
        json_bytes = data[20 : 20 + chunk_length]
        if len(json_bytes) < chunk_length:
            raise ModelValidationError("Invalid GLB: truncated JSON chunk.")
        return _decode_json(json_bytes), "glb"

    # .gltf — plain UTF-8 JSON document.
    return _decode_json(data), "gltf"


def _decode_json(raw: bytes) -> dict:
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ModelValidationError(f"Model JSON is not parseable: {exc}") from exc
    if not isinstance(doc, dict):
        raise ModelValidationError("Model JSON must be an object.")
    asset = doc.get("asset") or {}
    if not str(asset.get("version", "")).startswith("2"):
        raise ModelValidationError("Unsupported glTF version (expected 2.x).")
    return doc


def find_external_resources(doc: dict) -> list[str]:
    """External buffer/image URIs (not data:, not empty) — unsupported in MVP."""
    missing: list[str] = []
    for section in ("buffers", "images"):
        for entry in doc.get(section, []) or []:
            uri = entry.get("uri")
            if uri and not uri.startswith("data:"):
                missing.append(uri)
    return missing


def extract_metadata(data: bytes, declared_format: str) -> ModelMetadata:
    doc, fmt = parse_gltf_json(data, declared_format)

    external = find_external_resources(doc)
    if external:
        names = ", ".join(external[:3])
        raise ModelValidationError(
            f"External resources are missing ({names}). Upload a self-contained "
            ".glb, or a .gltf with embedded (data:) resources."
        )

    meshes = doc.get("meshes") or []
    if not meshes:
        raise ModelValidationError("Invalid model: contains no meshes.")

    bbox_min, bbox_max = _world_bounding_box(doc)
    dimensions = None
    if bbox_min is not None and bbox_max is not None:
        dimensions = [round(bbox_max[i] - bbox_min[i], 6) for i in range(3)]

    return ModelMetadata(
        format=fmt,
        mesh_count=len(meshes),
        primitive_count=sum(len(m.get("primitives") or []) for m in meshes),
        material_count=len(doc.get("materials") or []),
        texture_count=len(doc.get("textures") or []),
        image_count=len(doc.get("images") or []),
        node_count=len(doc.get("nodes") or []),
        bounding_box_min=bbox_min,
        bounding_box_max=bbox_max,
        dimensions=dimensions,
    )


# --- minimal 4x4 matrix helpers (row-major, column-vector convention) ---


def _mat_mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _mat_from_trs(node: dict) -> list[list[float]]:
    if "matrix" in node:
        m = node["matrix"]
        return [[m[col * 4 + row] for col in range(4)] for row in range(4)]
    tx, ty, tz = node.get("translation", [0.0, 0.0, 0.0])
    sx, sy, sz = node.get("scale", [1.0, 1.0, 1.0])
    x, y, z, w = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    norm = (x * x + y * y + z * z + w * w) ** 0.5 or 1.0
    x, y, z, w = x / norm, y / norm, z / norm, w / norm
    rot = [
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]
    return [
        [rot[0][0] * sx, rot[0][1] * sy, rot[0][2] * sz, tx],
        [rot[1][0] * sx, rot[1][1] * sy, rot[1][2] * sz, ty],
        [rot[2][0] * sx, rot[2][1] * sy, rot[2][2] * sz, tz],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _transform_point(
    m: list[list[float]], p: tuple[float, float, float]
) -> tuple[float, float, float]:
    x, y, z = p
    return (
        m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
        m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
        m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3],
    )


def _world_bounding_box(doc: dict) -> tuple[list[float] | None, list[float] | None]:
    nodes = doc.get("nodes") or []
    meshes = doc.get("meshes") or []
    accessors = doc.get("accessors") or []
    if not nodes or not meshes:
        return None, None

    child_ids = {c for n in nodes for c in (n.get("children") or [])}
    roots = [i for i in range(len(nodes)) if i not in child_ids]
    scenes = doc.get("scenes") or []
    if scenes and isinstance(doc.get("scene"), int) and 0 <= doc["scene"] < len(scenes):
        roots = scenes[doc["scene"]].get("nodes") or roots

    lo: list[float] | None = None
    hi: list[float] | None = None

    def visit(index: int, parent: list[list[float]], depth: int) -> None:
        nonlocal lo, hi
        if depth > 64 or not (0 <= index < len(nodes)):
            return
        node = nodes[index]
        world = _mat_mul(parent, _mat_from_trs(node))
        mesh_idx = node.get("mesh")
        if isinstance(mesh_idx, int) and 0 <= mesh_idx < len(meshes):
            for prim in meshes[mesh_idx].get("primitives") or []:
                acc_idx = (prim.get("attributes") or {}).get("POSITION")
                if not isinstance(acc_idx, int) or not (0 <= acc_idx < len(accessors)):
                    continue
                acc = accessors[acc_idx]
                amin, amax = acc.get("min"), acc.get("max")
                if not (amin and amax and len(amin) == 3 and len(amax) == 3):
                    continue
                for cx in (amin[0], amax[0]):
                    for cy in (amin[1], amax[1]):
                        for cz in (amin[2], amax[2]):
                            p = _transform_point(world, (cx, cy, cz))
                            if lo is None:
                                lo = list(p)
                                hi = list(p)
                            else:
                                for i in range(3):
                                    lo[i] = min(lo[i], p[i])
                                    hi[i] = max(hi[i], p[i])
        for child in node.get("children") or []:
            visit(child, world, depth + 1)

    identity = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    for root in roots:
        visit(root, identity, 0)

    if lo is None or hi is None:
        return None, None
    return [round(v, 6) for v in lo], [round(v, 6) for v in hi]
