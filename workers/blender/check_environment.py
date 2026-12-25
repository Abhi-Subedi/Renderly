"""Print the Blender version when run inside Blender.

Usage (Stage 4+):
    blender --background --python workers/blender/check_environment.py

This is an environment probe only — it renders nothing.
Run with a regular host Python it will fail at `import bpy`, by design.
"""

import json

import bpy  # noqa: F401  (only available inside Blender's Python)

version_info = {
    "blender_version": bpy.app.version_string,
    "python_version": (
        bpy.app.python_version_string
        if hasattr(bpy.app, "python_version_string")
        else "unknown"
    ),
}
print(json.dumps(version_info))
