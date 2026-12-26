"""Headless Blender render worker (Stage 4).

Run inside Blender's Python:
    blender --background --factory-startup --python render.py -- --input job.json

job.json contract (written by the Celery worker):
    {
      "config": SceneConfig (shared schema, app/schemas/scene.py),
      "prepared": prepared scene from the backend preparation service,
      "angle_name": "three-quarter",
      "model_path": "/abs/path/model.glb",
      "output_path": "/abs/path/output.png"
    }
Writes output.png + manifest.json next to the output file.

Blender-only stdlib (bpy/mathutils/json/sys). No application imports,
no network, no environment secrets. glTF is Y-up; Blender converts to
Z-up on import — all framing here is computed from the *actual* imported
bounds in Blender world space, so orientation handling stays correct.
"""

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


def _srgb_to_linear(hex_color: str) -> tuple[float, float, float]:
    hex_color = hex_color.lstrip("#")
    channels = [int(hex_color[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return tuple(linear)  # type: ignore[return-value]


def _mat_from_euler_deg(euler_deg):
    x, y, z = (math.radians(v) for v in euler_deg)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]

    def mul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

    return mul(rz, mul(ry, rx))


def _look_at(obj, target: Vector) -> None:
    direction = target - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _world_bounds(objects):
    """Min/max in Blender world space over evaluated mesh vertices bounds."""
    dg = bpy.context.evaluated_depsgraph_get()
    lo = Vector((math.inf, math.inf, math.inf))
    hi = Vector((-math.inf, -math.inf, -math.inf))
    for obj in objects:
        if obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(dg)
        for corner in evaluated.bound_box:
            world = evaluated.matrix_world @ Vector(corner)
            for i in range(3):
                lo[i] = min(lo[i], world[i])
                hi[i] = max(hi[i], world[i])
    return lo, hi


def _add_sun(name, location, target, energy, shadows, color_hex="#ffffff", softness=0.5):
    data = bpy.data.lights.new(name=name, type="SUN")
    data.energy = energy
    try:
        data.color = _srgb_to_linear(color_hex)
    except Exception:
        pass
    try:
        data.angle = 0.01 + float(softness) * 0.3
    except Exception:
        pass
    try:
        data.use_shadow = shadows  # Eevee
    except Exception:
        pass
    try:
        data.cycles.cast_shadow = shadows  # Cycles
    except Exception:
        pass
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    _look_at(obj, target)
    return obj


def _configure_world(scene, bg, env_image_path=None, env_strength=1.0):
    world = bpy.data.worlds.new("RenderlyWorld") if not scene.world else scene.world
    scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputWorld")
    background = nodes.new("ShaderNodeBackground")

    if bg["type"] == "gradient":
        tex = nodes.new("ShaderNodeTexCoord")
        sep = nodes.new("ShaderNodeSeparateXYZ")
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*_srgb_to_linear(bg["gradient_to"]), 1.0)
        ramp.color_ramp.elements[1].color = (*_srgb_to_linear(bg["gradient_from"]), 1.0)
        links.new(tex.outputs["Generated"], sep.inputs["Vector"])
        links.new(sep.outputs["Z"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], background.inputs["Color"])
    else:
        color = bg.get("color", "#18181b") if bg["type"] == "solid" else "#000000"
        background.inputs["Color"].default_value = (*_srgb_to_linear(color), 1.0)
    background.inputs["Strength"].default_value = 1.0

    if env_image_path and Path(env_image_path).exists():
        # HDRI lights the scene for non-camera rays; camera rays keep the
        # chosen backdrop. Backdrop images are never used as HDRI here.
        env_tex = nodes.new("ShaderNodeTexImage")
        env_tex.image = bpy.data.images.load(str(env_image_path))
        try:
            env_tex.projection = "SPHERE"
        except Exception:
            pass
        env_bg = nodes.new("ShaderNodeBackground")
        env_bg.inputs["Strength"].default_value = float(env_strength)
        links.new(env_tex.outputs["Color"], env_bg.inputs["Color"])
        light_path = nodes.new("ShaderNodeLightPath")
        mix = nodes.new("ShaderNodeMixShader")
        links.new(light_path.outputs["Is Camera Ray"], mix.inputs["Fac"])
        links.new(env_bg.outputs["Background"], mix.inputs[1])
        links.new(background.outputs["Background"], mix.inputs[2])
        links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        links.new(background.outputs["Background"], out.inputs["Surface"])


def _set_engine(scene, quality):
    engine = quality.get("engine", "eevee")
    preference = (
        ["BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"]
        if engine == "eevee"
        else ["CYCLES"]
    )
    valid = {item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items}
    chosen = next((e for e in preference if e in valid), None)
    if chosen is None:
        raise RuntimeError(f"No suitable render engine available (wanted {preference}, have {valid})")
    scene.render.engine = chosen
    if chosen.startswith("BLENDER_EEVEE"):
        try:
            scene.eevee.taa_render_samples = min(int(quality.get("samples", 64)), 512)
        except Exception:
            pass
    else:
        scene.cycles.samples = int(quality.get("samples", 64))
        scene.cycles.use_denoising = bool(quality.get("denoising", True))
        scene.cycles.device = "CPU"
    return chosen


def render(job: dict) -> dict:
    config = job["config"]
    camera_cfg = config["camera"]
    lighting = config["lighting"]
    output_cfg = config["output"]
    quality = config["quality"]
    prepared = job.get("prepared") or {}
    angle_name = job.get("angle_name") or "three-quarter"
    angle = next(
        (a for a in prepared.get("angles", []) if a.get("name") == angle_name),
        (prepared.get("angles") or [{}])[0],
    )

    scene = bpy.context.scene
    # Clean slate (factory startup scene has a cube/camera/light).
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    try:
        bpy.ops.outliner.orphans_purge(do_recursive=True)
    except Exception:
        pass  # orphan datablocks are harmless; the process exits after one render

    model_path = str(job["model_path"])
    bpy.ops.import_scene.gltf(filepath=model_path)
    roots = [o for o in scene.objects if o.parent is None]
    if not roots:
        raise RuntimeError("Imported model produced no objects")

    lo_pre, hi_pre = _world_bounds(roots)
    center_pre = (lo_pre + hi_pre) / 2

    # Parent roots under an empty at the bbox center, then rotate the
    # empty (orientation correction about the center, matching backend).
    empty = bpy.data.objects.new("ModelRoot", None)
    scene.collection.objects.link(empty)
    empty.location = center_pre
    bpy.context.view_layer.update()
    for root in roots:
        root.parent = empty
        root.matrix_parent_inverse = empty.matrix_world.inverted()
    m = _mat_from_euler_deg(config["orientation"]["euler_deg"])
    matrix = Matrix(
        (
            (m[0][0], m[0][1], m[0][2], 0.0),
            (m[1][0], m[1][1], m[1][2], 0.0),
            (m[2][0], m[2][1], m[2][2], 0.0),
            (0.0, 0.0, 0.0, 1.0),
        )
    )
    empty.rotation_mode = "QUATERNION"
    empty.rotation_quaternion = matrix.to_quaternion()
    bpy.context.view_layer.update()

    lo, hi = _world_bounds(roots)
    center = (lo + hi) / 2
    size = hi - lo
    radius = max(size.length / 2, 0.001)
    aspect = output_cfg["width"] / max(output_cfg["height"], 1)

    # Camera direction: from prepared scene (glTF coords) converted to
    # Blender coords (x, -z, y), falling back to a 3/4 view.
    if angle.get("position") and angle.get("target"):
        p = Vector(angle["position"])
        t = Vector(angle["target"])
        direction_gltf = (p - t).normalized()
        direction = Vector((direction_gltf.x, -direction_gltf.z, direction_gltf.y)).normalized()
    else:
        direction = Vector((0.6, -0.8, 0.45)).normalized()

    # Camera
    cam_data = bpy.data.cameras.new("RenderCamera")
    cam_obj = bpy.data.objects.new("RenderCamera", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    if camera_cfg["type"] == "orthographic":
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = 2 * radius * camera_cfg["margin"]
        distance = radius * 4
    else:
        cam_data.type = "PERSP"
        v_fov = math.radians(camera_cfg["fov_deg"])
        h_fov = 2 * math.atan(math.tan(v_fov / 2) * aspect)
        fit_fov = min(v_fov, h_fov)
        distance = (radius / math.tan(fit_fov / 2)) * camera_cfg["margin"]
        cam_data.lens = (cam_data.sensor_width / 2) / math.tan(h_fov / 2)
    cam_obj.location = center + direction * distance
    _look_at(cam_obj, center)

    # Lights (positions in Blender space relative to actual bounds).
    shadows = bool(lighting.get("shadows_enabled", True))
    softness = float(lighting.get("shadow_softness", 0.5))
    # Key direction from config (glTF az/el converted to Blender coords).
    kaz = math.radians(lighting.get("key_azimuth_deg", 35.0))
    kel = math.radians(lighting.get("key_elevation_deg", 50.0))
    key_dir_gltf = Vector((math.sin(kaz) * math.cos(kel), math.sin(kel), math.cos(kaz) * math.cos(kel)))
    key_dir = Vector((key_dir_gltf.x, -key_dir_gltf.z, key_dir_gltf.y)).normalized()
    _add_sun("Key", center + key_dir * radius * 4, center, lighting["key_intensity"], shadows,
             lighting.get("key_color", "#ffffff"), softness)
    _add_sun("Fill", center + Vector((-0.8, 0.4, 0.5)).normalized() * radius * 4, center, lighting["fill_intensity"], False,
             lighting.get("fill_color", "#dbeafe"), softness)
    _add_sun("Rim", center + Vector((-0.4, 0.9, 0.6)).normalized() * radius * 4, center, lighting["rim_intensity"], False,
             lighting.get("rim_color", "#ffffff"), softness)

    # Ground plane at the rotated bounds' lowest Z in Blender space.
    if config["ground"].get("enabled", True):
        bpy.ops.mesh.primitive_plane_add(size=radius * 8, location=(center.x, center.y, lo.z))
        ground = bpy.context.active_object
        ground.name = "Ground"
        mat = bpy.data.materials.new("GroundMaterial")
        mat.use_nodes = True
        principled = mat.node_tree.nodes["Principled BSDF"]
        principled.inputs["Base Color"].default_value = (*_srgb_to_linear(config["ground"]["color"]), 1.0)
        principled.inputs["Roughness"].default_value = 0.95
        ground.data.materials.append(mat)

    # AI backdrop (Stage 6): unlit image plane behind the model, facing
    # the camera and sized to cover the frame at its depth. The model is
    # still the real render; this only replaces the empty background.
    bg_image_path = job.get("background_image_path")
    if bg_image_path and Path(bg_image_path).exists():
        behind = radius * 3
        plane_center = center - direction * behind
        if camera_cfg["type"] == "orthographic":
            plane_height = cam_data.ortho_scale * 1.05
        else:
            cam_dist = (cam_obj.location - center).length
            plane_height = 2 * (cam_dist + behind) * math.tan(math.radians(camera_cfg["fov_deg"]) / 2) * 1.05
        plane_width = plane_height * aspect
        bpy.ops.mesh.primitive_plane_add(size=2, location=plane_center)
        backdrop = bpy.context.active_object
        backdrop.name = "AIBackdrop"
        backdrop.scale = (plane_width / 2, plane_height / 2, 1.0)
        to_camera = cam_obj.location - plane_center
        backdrop.rotation_mode = "QUATERNION"
        backdrop.rotation_quaternion = to_camera.to_track_quat("Z", "Y")
        try:
            backdrop.visible_shadow = False
        except Exception:
            pass
        mat = bpy.data.materials.new("AIBackdropMaterial")
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        nodes.remove(nodes["Principled BSDF"])
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(bg_image_path))
        emission = nodes.new("ShaderNodeEmission")
        emission.inputs["Strength"].default_value = 1.0
        mat.node_tree.links.new(tex.outputs["Color"], emission.inputs["Color"])
        mat.node_tree.links.new(emission.outputs["Emission"], nodes["Material Output"].inputs["Surface"])
        backdrop.data.materials.append(mat)

    _configure_world(
        scene,
        config["background"],
        env_image_path=job.get("environment_image_path"),
        env_strength=lighting.get("environment_intensity", 0.6),
    )
    try:
        scene.view_settings.exposure = float(lighting.get("exposure", 0.0))
    except Exception:
        pass

    engine_used = _set_engine(scene, quality)
    scene.render.resolution_x = int(output_cfg["width"])
    scene.render.resolution_y = int(output_cfg["height"])
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = config["background"]["type"] == "transparent"
    out_format = output_cfg.get("format", "png")
    if out_format == "jpeg":
        scene.render.image_settings.file_format = "JPEG"
        scene.render.image_settings.quality = 90
        scene.render.image_settings.color_mode = "RGB"
    else:
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA" if scene.render.film_transparent else "RGB"
        scene.render.image_settings.compression = 15
    scene.render.filepath = str(job["output_path"])

    bpy.ops.render.render(write_still=True)

    output_path = Path(job["output_path"])
    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError("Blender render produced no output file")
    return {
        "status": "ok",
        "blender_version": bpy.app.version_string,
        "engine": engine_used,
        "width": scene.render.resolution_x,
        "height": scene.render.resolution_y,
        "output_path": str(output_path),
    }


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if "--input" not in argv:
        raise SystemExit("usage: render.py -- --input job.json")
    job_path = Path(argv[argv.index("--input") + 1])
    job = json.loads(job_path.read_text(encoding="utf-8"))
    manifest_path = Path(job["output_path"]).parent / "manifest.json"
    try:
        manifest = render(job)
    except Exception as exc:  # noqa: BLE001 — manifest is the error contract
        manifest = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        print(f"RENDERLY_RENDER_FAILED: {exc}", flush=True)
        raise SystemExit(1) from exc
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    print("RENDERLY_RENDER_OK", manifest.get("blender_version"), flush=True)


if __name__ == "__main__":
    main()
