"""Stage 3 unit tests: automatic framing + orientation (pure computation)."""

import math
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.scene import SceneConfig
from app.services.scene_preparation import prepare_scene

MID = uuid4()


def _config(**overrides) -> SceneConfig:
    return SceneConfig(**overrides)


def test_small_object_framing():
    prepared = prepare_scene(MID, [-0.5, -0.5, -0.5], [0.5, 0.5, 0.5], _config())
    assert prepared.center == [0.0, 0.0, 0.0]
    assert prepared.dimensions == [1.0, 1.0, 1.0]
    assert prepared.ground_y == -0.5
    # distance sanity: radius/tan(20°)*margin, radius = sqrt(3)/2
    expected = (math.sqrt(3) / 2) / math.tan(math.radians(20)) * 1.2
    assert prepared.camera.distance == pytest.approx(expected, rel=1e-3)
    # camera position is exactly `distance` from the target
    dist = math.dist(prepared.camera.position, prepared.camera.target)
    assert dist == pytest.approx(prepared.camera.distance, rel=1e-3)


def test_large_object_distance_scales():
    small = prepare_scene(MID, [0, 0, 0], [1, 1, 1], _config())
    large = prepare_scene(MID, [0, 0, 0], [100, 100, 100], _config())
    assert large.camera.distance == pytest.approx(small.camera.distance * 100, rel=1e-3)


def test_thin_object_center_and_ground():
    prepared = prepare_scene(MID, [0, 0, 0], [10, 0.1, 0.1], _config())
    assert prepared.center == [5.0, 0.05, 0.05]
    assert prepared.dimensions == [10.0, 0.1, 0.1]
    assert prepared.ground_y == 0.0


def test_unusual_origin_irregular_object():
    prepared = prepare_scene(MID, [100, 200, 300], [102, 201, 303], _config())
    assert prepared.center == [101.0, 200.5, 301.5]
    assert prepared.ground_y == 200.0


def test_yaw_90_swaps_x_and_z_dimensions():
    config = _config(orientation={"euler_deg": [0, 90, 0]})
    prepared = prepare_scene(MID, [0, 0, 0], [2, 1, 4], config)
    assert prepared.dimensions == [4.0, 1.0, 2.0]
    assert prepared.center == [1.0, 0.5, 2.0]  # rotation about center


def test_pitch_minus_90_z_up_correction():
    # Models authored Z-up: pitch -90° maps Z extent onto Y (up).
    config = _config(orientation={"euler_deg": [-90, 0, 0]})
    prepared = prepare_scene(MID, [0, 0, 0], [2, 1, 4], config)
    assert prepared.dimensions == [2.0, 4.0, 1.0]
    assert prepared.ground_y == -1.5  # center_y (0.5) - 4/2


def test_orthographic_camera_height():
    config = _config(camera={"type": "orthographic", "margin": 1.5})
    prepared = prepare_scene(MID, [0, 0, 0], [2, 2, 2], config)
    radius = math.hypot(2, 2, 2) / 2
    assert prepared.camera.type == "orthographic"
    assert prepared.camera.fov_deg is None
    assert prepared.camera.ortho_height == pytest.approx(2 * radius * 1.5, rel=1e-3)


def test_margin_increases_distance():
    near = prepare_scene(MID, [0, 0, 0], [1, 1, 1], _config(camera={"margin": 1.0}))
    far = prepare_scene(MID, [0, 0, 0], [1, 1, 1], _config(camera={"margin": 2.0}))
    assert far.camera.distance == pytest.approx(2 * near.camera.distance, rel=1e-3)


def test_angle_positions_and_top_view():
    prepared = prepare_scene(MID, [0, 0, 0], [1, 1, 1], _config())
    by_name = {a.name: a for a in prepared.angles}
    assert set(by_name) == {"three-quarter", "front", "back", "left", "right", "top"}
    # top view: camera mostly above the target
    assert by_name["top"].position[1] > by_name["top"].target[1] + 1.0
    # front view: camera in +Z from target
    assert by_name["front"].position[2] > by_name["front"].target[2]


def test_missing_bbox_raises():
    with pytest.raises(ValueError):
        prepare_scene(MID, None, None, _config())


def test_schema_defaults_are_versioned_eevee():
    config = SceneConfig()
    assert config.version == 1
    assert config.quality.engine == "eevee"
    assert config.camera.type == "perspective"


def test_schema_rejects_bad_color_and_version():
    with pytest.raises(ValidationError):
        SceneConfig(background={"color": "red"})
    with pytest.raises(ValidationError):
        SceneConfig(version=2)


def test_schema_rejects_duplicate_angle_names():
    with pytest.raises(ValidationError):
        SceneConfig(
            angles=[
                {"name": "front", "azimuth_deg": 0, "elevation_deg": 0},
                {"name": "front", "azimuth_deg": 10, "elevation_deg": 0},
            ]
        )
