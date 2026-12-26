"""Rendering preset library (Stage 5) — data-driven, versioned.

Each preset is a complete `SceneConfig` (camera defaults, lighting,
background, shadows via lighting, ground, output defaults) so applying a
preset is just loading its config into the one shared scene system.
Configs are validated against the SceneConfig schema at import time.
Changing a preset's values requires bumping its `version`.
"""

import copy

from app.schemas.scene import SceneConfig, default_scene_config

STANDARD_ANGLES = [
    {"name": "three-quarter", "azimuth_deg": 35.0, "elevation_deg": 20.0},
    {"name": "front", "azimuth_deg": 0.0, "elevation_deg": 10.0},
    {"name": "back", "azimuth_deg": 180.0, "elevation_deg": 10.0},
    {"name": "left", "azimuth_deg": -90.0, "elevation_deg": 10.0},
    {"name": "right", "azimuth_deg": 90.0, "elevation_deg": 10.0},
    {"name": "top", "azimuth_deg": 0.0, "elevation_deg": 80.0},
]

STANDARD_ANGLE_NAMES = [a["name"] for a in STANDARD_ANGLES]


def _config(**sections) -> dict:
    """Default SceneConfig dict with per-section overrides merged in."""
    config = default_scene_config().model_dump(mode="json")
    config["angles"] = copy.deepcopy(STANDARD_ANGLES)
    for section, values in sections.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    return config


def _preset(preset_id, name, description, category, icon, thumbnail_bg, config, *, gradient=None):
    config = {**config, "preset_id": preset_id, "preset_version": "1.0.0"}
    return {
        "id": preset_id,
        "name": name,
        "description": description,
        "category": category,
        "version": "1.0.0",
        "thumbnail": {
            "icon": icon,
            "background_color": thumbnail_bg,
            "gradient_from": (gradient or {}).get("from", thumbnail_bg),
            "gradient_to": (gradient or {}).get("to", thumbnail_bg),
        },
        "config": config,
    }


PRESETS: list[dict] = [
    _preset(
        "studio",
        "Studio",
        "Clean, bright product-studio look with soft shadows.",
        "Product",
        "lightbulb",
        "#f5f5f4",
        _config(
            camera={"fov_deg": 40, "margin": 1.25},
            lighting={"key_intensity": 3.0, "fill_intensity": 1.2, "rim_intensity": 1.0,
                      "environment_intensity": 0.8, "shadows_enabled": True},
            background={"type": "solid", "color": "#f5f5f4"},
            ground={"enabled": True, "color": "#e7e5e4"},
            output={"width": 1024, "height": 1024},
            quality={"engine": "eevee", "samples": 64},
        ),
    ),
    _preset(
        "luxury",
        "Luxury",
        "Dark, premium mood with a strong rim light.",
        "Premium",
        "gem",
        "#292524",
        _config(
            camera={"fov_deg": 35, "margin": 1.35},
            lighting={"key_intensity": 3.5, "fill_intensity": 0.5, "rim_intensity": 3.0,
                      "environment_intensity": 0.35, "shadows_enabled": True},
            background={"type": "gradient", "gradient_from": "#292524", "gradient_to": "#0c0a09"},
            ground={"enabled": True, "color": "#1c1917"},
            output={"width": 2048, "height": 2048},
            quality={"engine": "eevee", "samples": 128},
        ),
        gradient={"from": "#292524", "to": "#0c0a09"},
    ),
    _preset(
        "minimal",
        "Minimal",
        "Almost-white backdrop, gentle light, lots of air.",
        "Product",
        "circle",
        "#ffffff",
        _config(
            camera={"fov_deg": 42, "margin": 1.15},
            lighting={"key_intensity": 2.0, "fill_intensity": 1.5, "rim_intensity": 0.5,
                      "environment_intensity": 1.0, "shadows_enabled": True},
            background={"type": "solid", "color": "#ffffff"},
            ground={"enabled": True, "color": "#f4f4f5"},
            output={"width": 1024, "height": 1024},
            quality={"engine": "eevee", "samples": 32},
        ),
    ),
    _preset(
        "cinematic",
        "Cinematic",
        "Moody contrast with dramatic back/rim lighting.",
        "Premium",
        "clapperboard",
        "#312e81",
        _config(
            camera={"fov_deg": 32, "margin": 1.45},
            lighting={"key_intensity": 2.2, "fill_intensity": 0.4, "rim_intensity": 4.0,
                      "environment_intensity": 0.25, "shadows_enabled": True},
            background={"type": "gradient", "gradient_from": "#312e81", "gradient_to": "#020617"},
            ground={"enabled": True, "color": "#111827"},
            output={"width": 2048, "height": 2048},
            quality={"engine": "eevee", "samples": 128},
        ),
        gradient={"from": "#312e81", "to": "#020617"},
    ),
    _preset(
        "ecommerce",
        "Ecommerce",
        "Marketplace-ready white background, fast renders.",
        "Commerce",
        "shopping-bag",
        "#ffffff",
        _config(
            camera={"fov_deg": 40, "margin": 1.2},
            lighting={"key_intensity": 2.5, "fill_intensity": 2.0, "rim_intensity": 0.8,
                      "environment_intensity": 1.2, "shadows_enabled": True},
            background={"type": "solid", "color": "#ffffff"},
            ground={"enabled": True, "color": "#fafafa"},
            output={"width": 1024, "height": 1024},
            quality={"engine": "eevee", "samples": 32},
        ),
    ),
    _preset(
        "lifestyle",
        "Lifestyle",
        "Warm, friendly light for in-context product shots.",
        "Advertising",
        "sun",
        "#fde68a",
        _config(
            camera={"fov_deg": 38, "margin": 1.3},
            lighting={"key_intensity": 2.4, "fill_intensity": 1.0, "rim_intensity": 1.8,
                      "environment_intensity": 0.9, "shadows_enabled": True},
            background={"type": "gradient", "gradient_from": "#fde68a", "gradient_to": "#f0f9ff"},
            ground={"enabled": True, "color": "#e7e5e4"},
            output={"width": 1024, "height": 1024},
            quality={"engine": "eevee", "samples": 64},
        ),
        gradient={"from": "#fde68a", "to": "#f0f9ff"},
    ),
]

# Validate every preset at import (fail fast on bad data).
for _p in PRESETS:
    SceneConfig(**_p["config"])

_PRESETS_BY_ID = {p["id"]: p for p in PRESETS}


def list_presets() -> list[dict]:
    return copy.deepcopy(PRESETS)


def get_preset(preset_id: str) -> dict | None:
    preset = _PRESETS_BY_ID.get(preset_id)
    return copy.deepcopy(preset) if preset else None
