"""Builders for tiny but structurally valid GLB/GLTF documents.

The triangle geometry is real (9 floats in the BIN chunk); accessor
min/max declare [0,0,0]..[1,2,3] so bounding-box expectations are exact.
"""

import base64
import json
import struct

TRIANGLE_BIN = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 2, 0)


def _gltf_doc(buffer: dict, scale=None, translation=(10, 0, 0)) -> dict:
    node = {"mesh": 0, "translation": list(translation)}
    if scale is not None:
        node["scale"] = scale
    return {
        "asset": {"version": "2.0", "generator": "renderly-tests"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [node],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "material": 0}]}],
        "materials": [{"name": "test-material"}],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": 3,
                "type": "VEC3",
                "min": [0, 0, 0],
                "max": [1, 2, 3],
            }
        ],
        "bufferViews": [{"buffer": 0, "byteLength": 36}],
        "buffers": [buffer],
    }


def make_glb(scale=None, translation=(10, 0, 0)) -> bytes:
    doc = _gltf_doc({"byteLength": 36}, scale=scale, translation=translation)
    json_bytes = json.dumps(doc).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    bin_bytes = TRIANGLE_BIN + b"\x00" * ((4 - len(TRIANGLE_BIN) % 4) % 4)
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    header = struct.pack("<4sII", b"glTF", 2, total)
    json_chunk = struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
    bin_chunk = struct.pack("<I4s", len(bin_bytes), b"BIN\x00") + bin_bytes
    return header + json_chunk + bin_chunk


def make_gltf_embedded() -> bytes:
    uri = "data:application/octet-stream;base64," + base64.b64encode(TRIANGLE_BIN).decode()
    return json.dumps(_gltf_doc({"byteLength": 36, "uri": uri})).encode("utf-8")


def make_gltf_missing_resource() -> bytes:
    return json.dumps(_gltf_doc({"byteLength": 36, "uri": "missing.bin"})).encode("utf-8")
