"""Shared scene/render configuration (Stage 3).

ONE versioned schema drives both the live preview and (from Stage 4) the
final Blender render — there is intentionally no separate preview config.
The frontend mirror lives in `apps/web/src/features/scene/scene-config.ts`;
field names are identical snake_case on the wire.

Rotation convention (matching the frontend): `orientation.euler_deg` is
[x, y, z] degrees applied as R = Rz·Ry·Rx (X first) about the model's
bounding-box center.
"""

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def _validate_hex_color(value: str) -> str:
    if not _HEX_COLOR.match(value):
        raise ValueError("Color must be a #RRGGBB hex value")
    return value.lower()


class CameraAngle(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    azimuth_deg: float = Field(ge=-360, le=360)
    elevation_deg: float = Field(ge=-90, le=90)


class CameraConfig(BaseModel):
    type: Literal["perspective", "orthographic"] = "perspective"
    fov_deg: float = Field(default=40.0, ge=10, le=120)
    margin: float = Field(default=1.2, ge=1.0, le=3.0, description="Fit margin multiplier")


class OrientationConfig(BaseModel):
    # [pitch_x, yaw_y, roll_z] in degrees. Default 0 = model as authored
    # (glTF is Y-up; use presets like Z-up→Y-up = [-90, 0, 0] when needed).
    euler_deg: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])

    @field_validator("euler_deg")
    @classmethod
    def _three_finite(cls, value: list[float]) -> list[float]:
        if len(value) != 3:
            raise ValueError("euler_deg must have exactly 3 components [x, y, z]")
        return [max(-360.0, min(360.0, float(v))) for v in value]


class LightingConfig(BaseModel):
    key_intensity: float = Field(default=2.5, ge=0, le=10)
    fill_intensity: float = Field(default=0.8, ge=0, le=10)
    rim_intensity: float = Field(default=1.5, ge=0, le=10)
    environment_intensity: float = Field(default=0.6, ge=0, le=5)
    shadows_enabled: bool = True
    key_color: str = "#ffffff"
    fill_color: str = "#dbeafe"
    rim_color: str = "#ffffff"
    key_azimuth_deg: float = Field(default=35.0, ge=-180, le=180)
    key_elevation_deg: float = Field(default=50.0, ge=0, le=90)
    shadow_softness: float = Field(default=0.5, ge=0, le=1)
    exposure: float = Field(default=0.0, ge=-3, le=3)

    @field_validator("key_color", "fill_color", "rim_color")
    @classmethod
    def _check_light_colors(cls, value: str) -> str:
        return _validate_hex_color(value)


class BackgroundConfig(BaseModel):
    type: Literal["solid", "gradient", "transparent", "image"] = "solid"
    color: str = "#18181b"
    gradient_from: str = "#27272a"
    gradient_to: str = "#09090b"
    # AI-generated background (Stage 6): referenced by id; the render
    # worker resolves the stored bytes — the model itself is never altered.
    image_id: str | None = None
    image_url: str | None = None

    @field_validator("color", "gradient_from", "gradient_to")
    @classmethod
    def _check_colors(cls, value: str) -> str:
        return _validate_hex_color(value)


class GroundConfig(BaseModel):
    enabled: bool = True
    color: str = "#232326"

    @field_validator("color")
    @classmethod
    def _check_color(cls, value: str) -> str:
        return _validate_hex_color(value)


class EnvironmentConfig(BaseModel):
    """HDRI environment for illumination/reflections (not a backdrop)."""

    hdri_id: str | None = None
    hdri_url: str | None = None


class OutputConfig(BaseModel):
    width: int = Field(default=1024, ge=16, le=8192)
    height: int = Field(default=1024, ge=16, le=8192)
    format: Literal["png", "jpeg"] = "png"


class RenderQualityConfig(BaseModel):
    engine: Literal["eevee", "cycles"] = "eevee"
    samples: int = Field(default=64, ge=1, le=4096)
    denoising: bool = True


DEFAULT_ANGLES = [
    {"name": "three-quarter", "azimuth_deg": 35.0, "elevation_deg": 20.0},
    {"name": "front", "azimuth_deg": 0.0, "elevation_deg": 10.0},
    {"name": "back", "azimuth_deg": 180.0, "elevation_deg": 10.0},
    {"name": "left", "azimuth_deg": -90.0, "elevation_deg": 10.0},
    {"name": "right", "azimuth_deg": 90.0, "elevation_deg": 10.0},
    {"name": "top", "azimuth_deg": 0.0, "elevation_deg": 80.0},
]


class SceneConfig(BaseModel):
    version: Literal[1] = 1
    preset_id: str | None = None
    preset_version: str | None = None
    environment: EnvironmentConfig = Field(default_factory=EnvironmentConfig)
    camera: CameraConfig = Field(default_factory=CameraConfig)
    orientation: OrientationConfig = Field(default_factory=OrientationConfig)
    lighting: LightingConfig = Field(default_factory=LightingConfig)
    background: BackgroundConfig = Field(default_factory=BackgroundConfig)
    ground: GroundConfig = Field(default_factory=GroundConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    quality: RenderQualityConfig = Field(default_factory=RenderQualityConfig)
    angles: list[CameraAngle] = Field(
        default_factory=lambda: [CameraAngle(**a) for a in DEFAULT_ANGLES],
        min_length=1,
        max_length=12,
    )

    @field_validator("angles")
    @classmethod
    def _unique_angle_names(cls, value: list[CameraAngle]) -> list[CameraAngle]:
        names = [a.name for a in value]
        if len(names) != len(set(names)):
            raise ValueError("Camera angle names must be unique")
        return value


def default_scene_config() -> SceneConfig:
    return SceneConfig()


class PreparedCamera(BaseModel):
    type: str
    fov_deg: float | None = None
    ortho_height: float | None = None
    distance: float
    target: list[float]
    position: list[float]


class PreparedAngle(CameraAngle):
    position: list[float]
    target: list[float]
    distance: float


class PreparedScene(BaseModel):
    """Result of automatic preparation for one model + config."""

    model_id: UUID
    config: SceneConfig
    center: list[float]
    size: list[float]
    dimensions: list[float]
    bounding_box_min: list[float]
    bounding_box_max: list[float]
    ground_y: float
    camera: PreparedCamera
    angles: list[PreparedAngle]
