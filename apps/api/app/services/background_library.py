"""Built-in background library (v0 Module F).

Entries are procedural gradient/sun images generated with the stdlib PNG
encoder (no binary assets to license or ship). Two kinds:

- ``backdrop`` — ordinary images used as visual backdrops behind the model.
- ``hdri``     — equirectangular environment maps for illumination/
  reflections ONLY (never treated as a backdrop photo).

Library images are materialized into storage (as AIBackground rows) when
applied, so renders reference stored bytes like every other asset.
"""

from app.services.ai_backgrounds import _encode_gradient_png

# top, bottom, sun-disc color (or None for a plain gradient)
_LIBRARY: list[dict] = [
    {
        "id": "minimal-studio",
        "name": "Minimal Studio",
        "category": "Minimal",
        "kind": "backdrop",
        "description": "Soft white-grey seamless backdrop.",
        "width": 512,
        "height": 512,
        "top": (255, 255, 255),
        "bottom": (228, 228, 231),
        "sun": (255, 255, 255),
    },
    {
        "id": "white-studio",
        "name": "White Studio",
        "category": "White Studio",
        "kind": "backdrop",
        "description": "Bright pure-white studio sweep.",
        "width": 512,
        "height": 512,
        "top": (255, 255, 255),
        "bottom": (244, 244, 245),
        "sun": (255, 255, 255),
    },
    {
        "id": "dark-studio",
        "name": "Dark Studio",
        "category": "Dark Studio",
        "kind": "backdrop",
        "description": "Near-black studio for dramatic products.",
        "width": 512,
        "height": 512,
        "top": (39, 39, 42),
        "bottom": (9, 9, 11),
        "sun": (82, 82, 91),
    },
    {
        "id": "gradient-sunset",
        "name": "Sunset Gradient",
        "category": "Gradient",
        "kind": "backdrop",
        "description": "Warm sunset gradient with a low sun.",
        "width": 512,
        "height": 512,
        "top": (253, 186, 116),
        "bottom": (124, 45, 18),
        "sun": (254, 243, 199),
    },
    {
        "id": "nature-lagoon",
        "name": "Nature Lagoon",
        "category": "Nature",
        "kind": "backdrop",
        "description": "Calm lagoon blues.",
        "width": 512,
        "height": 512,
        "top": (186, 230, 253),
        "bottom": (14, 116, 144),
        "sun": (236, 254, 255),
    },
    {
        "id": "luxury-dark",
        "name": "Luxury Dark",
        "category": "Luxury",
        "kind": "backdrop",
        "description": "Charcoal and gold premium backdrop.",
        "width": 512,
        "height": 512,
        "top": (41, 37, 36),
        "bottom": (12, 10, 9),
        "sun": (214, 180, 110),
    },
    {
        "id": "architectural",
        "name": "Architectural Concrete",
        "category": "Architectural",
        "kind": "backdrop",
        "description": "Neutral concrete greys.",
        "width": 512,
        "height": 512,
        "top": (214, 211, 209),
        "bottom": (120, 113, 108),
        "sun": (250, 250, 249),
    },
    {
        "id": "abstract-flow",
        "name": "Abstract Flow",
        "category": "Abstract",
        "kind": "backdrop",
        "description": "Violet abstract gradient.",
        "width": 512,
        "height": 512,
        "top": (196, 181, 253),
        "bottom": (30, 27, 75),
        "sun": (240, 171, 252),
    },
    {
        "id": "studio-hdri",
        "name": "Studio HDRI",
        "category": "HDRI",
        "kind": "hdri",
        "description": "Neutral studio softbox environment (not a backdrop).",
        "width": 1024,
        "height": 512,
        "top": (255, 255, 255),
        "bottom": (161, 161, 170),
        "sun": (255, 255, 255),
    },
    {
        "id": "window-hdri",
        "name": "Window Light HDRI",
        "category": "HDRI",
        "kind": "hdri",
        "description": "Bright window-daylight environment (not a backdrop).",
        "width": 1024,
        "height": 512,
        "top": (254, 249, 195),
        "bottom": (147, 197, 253),
        "sun": (255, 255, 255),
    },
]

_BY_ID = {e["id"]: e for e in _LIBRARY}
_png_cache: dict[str, bytes] = {}


def list_library_entries() -> list[dict]:
    return [
        {
            "id": e["id"],
            "name": e["name"],
            "category": e["category"],
            "kind": e["kind"],
            "description": e["description"],
            "width": e["width"],
            "height": e["height"],
        }
        for e in _LIBRARY
    ]


def get_library_entry(entry_id: str) -> dict | None:
    entry = _BY_ID.get(entry_id)
    return dict(entry) if entry else None


def render_library_png(entry_id: str) -> bytes | None:
    entry = _BY_ID.get(entry_id)
    if entry is None:
        return None
    if entry_id not in _png_cache:
        _png_cache[entry_id] = _encode_gradient_png(
            entry["width"], entry["height"], entry["top"], entry["bottom"], entry["sun"]
        )
    return _png_cache[entry_id]
