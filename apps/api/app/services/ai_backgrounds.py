"""AI background generation (Stage 6, Part B).

Backgrounds are *backdrop images* composited behind the real rendered
model (see workers/blender/render.py: an unlit plane facing the camera).
The uploaded model remains the only product source of truth — generated
pixels never replace rendered geometry, materials, or shadows.

Providers mirror services/ai.py: `openai` (real, key on backend),
`fake` (deterministic local generator for dev/tests), `disabled`.
"""

import base64
import hashlib
import struct
import zlib
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.services.ai import AIProviderError, AIUnavailable


class ImageProvider(Protocol):
    def generate(self, prompt: str) -> bytes: ...


class OpenAIImageProvider:
    def generate(self, prompt: str) -> bytes:
        settings = get_settings()
        try:
            with httpx.Client(timeout=settings.ai_timeout_seconds * 2) as client:
                response = client.post(
                    f"{settings.openai_base_url.rstrip('/')}/images/generations",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                    json={
                        "model": settings.openai_image_model,
                        "prompt": prompt,
                        "n": 1,
                        "size": "1024x1024",
                    },
                )
        except httpx.TimeoutException as exc:
            raise AIProviderError(
                "Image provider timed out.", kind="timeout", retryable=True
            ) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"Image provider unreachable: {exc}", kind="provider", retryable=True
            ) from exc
        if response.status_code == 429:
            raise AIProviderError(
                "Image provider rate limit reached.", kind="rate_limit", retryable=True
            )
        if response.status_code >= 400:
            raise AIProviderError(
                f"Image provider returned HTTP {response.status_code}.", kind="provider"
            )
        try:
            b64 = response.json()["data"][0]["b64_json"]
            return base64.b64decode(b64)
        except Exception as exc:
            raise AIProviderError(
                "Image provider returned invalid output.", kind="invalid_output"
            ) from exc


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def _encode_gradient_png(
    width: int, height: int, top: tuple, bottom: tuple, sun_color: tuple
) -> bytes:
    """Tiny stdlib PNG encoder: vertical gradient + soft sun disc."""
    raw = bytearray()
    cx, cy = width * 0.72, height * 0.3
    sr = min(width, height) * 0.16
    for y in range(height):
        raw.append(0)  # filter: none
        t = y / max(height - 1, 1)
        for x in range(width):
            r = int(top[0] * (1 - t) + bottom[0] * t)
            g = int(top[1] * (1 - t) + bottom[1] * t)
            b = int(top[2] * (1 - t) + bottom[2] * t)
            d2 = (x - cx) ** 2 + (y - cy) ** 2
            if d2 < sr * sr:
                blend = 0.85
                r = int(r * (1 - blend) + sun_color[0] * blend)
                g = int(g * (1 - blend) + sun_color[1] * blend)
                b = int(b * (1 - blend) + sun_color[2] * blend)
            raw.extend((r, g, b))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + _png_chunk(b"IEND", b"")
    )


_PALETTES = [
    ((253, 230, 138), (240, 249, 255), (250, 204, 21)),  # warm/sunny default
    ((41, 37, 36), (12, 10, 9), (214, 180, 110)),  # luxury dark
    ((186, 230, 253), (14, 116, 144), (224, 242, 254)),  # ocean
    ((220, 252, 231), (22, 101, 52), (190, 242, 100)),  # nature
    ((49, 46, 129), (2, 6, 23), (165, 180, 252)),  # cinematic night
]


def _palette_for_prompt(prompt: str) -> tuple:
    text = prompt.lower()
    if any(w in text for w in ("luxury", "premium", "dark", "elegant")):
        return _PALETTES[1]
    if "ocean" in text or "sea" in text or "beach" in text or "water" in text:
        return _PALETTES[2]
    if any(w in text for w in ("nature", "forest", "garden", "green")):
        return _PALETTES[3]
    if any(w in text for w in ("cinematic", "night", "moody", "space")):
        return _PALETTES[4]
    # deterministic variation by prompt hash for generic prompts
    idx = int(hashlib.sha256(text.encode()).hexdigest(), 16) % len(_PALETTES)
    return _PALETTES[idx]


class FakeImageProvider:
    """Deterministic local gradient backdrop (dev/tests only, NOT AI)."""

    def generate(self, prompt: str) -> bytes:
        top, bottom, sun = _palette_for_prompt(prompt)
        return _encode_gradient_png(512, 512, top, bottom, sun)


class DisabledImageProvider:
    def generate(self, prompt: str) -> bytes:
        raise AIUnavailable(
            "AI background generation is not configured. Set AI_PROVIDER=openai and "
            "OPENAI_API_KEY on the backend (or AI_PROVIDER=fake for local development)."
        )


def get_image_provider() -> ImageProvider:
    settings = get_settings()
    kind = settings.ai_provider.lower()
    if kind == "fake":
        return FakeImageProvider()
    if kind == "openai" and settings.openai_api_key:
        return OpenAIImageProvider()
    return DisabledImageProvider()
