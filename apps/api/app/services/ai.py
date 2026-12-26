"""AI scene assistant (Stage 6, Part A).

The LLM returns *structured JSON only* — a partial SceneConfig. It never
generates code, never touches geometry, and its output is normalized and
validated against the shared SceneConfig schema before the frontend may
apply it (and the user must approve before anything changes).

Providers:
- `openai`   — any OpenAI-compatible chat API (OPENAI_API_KEY on backend).
- `fake`     — deterministic keyword provider for local dev/tests. NOT a
               real model; clearly gated behind AI_PROVIDER=fake.
- `disabled` — default; endpoints return 503 with setup instructions.
"""

import json
import logging
import re
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.schemas.scene import SceneConfig

logger = logging.getLogger(__name__)


class AIUnavailable(Exception):
    """Provider not configured (no key / disabled)."""


class AIProviderError(Exception):
    def __init__(self, message: str, *, kind: str = "provider", retryable: bool = False):
        super().__init__(message)
        self.kind = kind
        self.retryable = retryable


class LLMProvider(Protocol):
    def complete_scene(self, prompt: str, current_config: dict, messages: list[dict]) -> dict: ...


_SYSTEM_PROMPT = """You are Renderly's scene-design assistant. Translate the user's
rendering request into a SMALL JSON object proposing changes to part of
this scene configuration schema (only include fields you want to change):

{
  "summary": "one sentence explaining the look",
  "config": {
    "camera": {"type": "perspective"|"orthographic", "fov_deg": 10-120, "margin": 1.0-3.0},
    "lighting": {"key_intensity": 0-10, "fill_intensity": 0-10, "rim_intensity": 0-10,
                 "environment_intensity": 0-5, "shadows_enabled": true|false},
    "background": {"type": "solid"|"gradient"|"transparent", "color": "#RRGGBB",
                   "gradient_from": "#RRGGBB", "gradient_to": "#RRGGBB"},
    "ground": {"enabled": true|false, "color": "#RRGGBB"},
    "orientation": {"euler_deg": [x,y,z] degrees, each -180..180},
    "output": {"width": 16-4096, "height": 16-4096},
    "quality": {"engine": "eevee"|"cycles", "samples": 1-512, "denoising": true|false}
  }
}

Rules: output ONLY JSON. Never output code. Never change model geometry.
Colors must be #RRGGBB hex. Keep product renders clean and well-lit."""


class OpenAICompatibleProvider:
    def complete_scene(self, prompt: str, current_config: dict, messages: list[dict]) -> dict:
        settings = get_settings()
        transcript = "\n".join(
            f"{m.get('role', 'user')}: {m.get('content', '')}" for m in messages[-8:]
        )
        user_content = (
            f"Current scene configuration:\n{json.dumps(current_config)}\n\n"
            + (f"Conversation so far:\n{transcript}\n\n" if transcript else "")
            + f"Request: {prompt}"
        )
        try:
            with httpx.Client(timeout=settings.ai_timeout_seconds) as client:
                response = client.post(
                    f"{settings.openai_base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                    json={
                        "model": settings.ai_model,
                        "messages": [
                            {"role": "system", "content": _SYSTEM_PROMPT},
                            {"role": "user", "content": user_content},
                        ],
                        "response_format": {"type": "json_object"},
                        "temperature": 0.2,
                    },
                )
        except httpx.TimeoutException as exc:
            raise AIProviderError("AI provider timed out.", kind="timeout", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"AI provider unreachable: {exc}", kind="provider", retryable=True
            ) from exc

        if response.status_code == 429:
            raise AIProviderError(
                "AI provider rate limit reached. Try again shortly.",
                kind="rate_limit",
                retryable=True,
            )
        if response.status_code >= 400:
            raise AIProviderError(
                f"AI provider returned HTTP {response.status_code}.", kind="provider"
            )
        try:
            content = response.json()["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            if not isinstance(parsed, dict):
                raise ValueError("top-level JSON is not an object")
            return parsed
        except Exception as exc:
            raise AIProviderError(
                "AI provider returned invalid structured output.", kind="invalid_output"
            ) from exc


class FakeLLMProvider:
    """Deterministic keyword provider for local dev/tests (NOT a real LLM)."""

    def complete_scene(self, prompt: str, current_config: dict, messages: list[dict]) -> dict:
        text = prompt.lower()
        changes: dict = {}
        notes: list[str] = []

        if any(w in text for w in ("luxury", "premium", "elegant", "watch")):
            changes = {
                "background": {
                    "type": "gradient",
                    "gradient_from": "#292524",
                    "gradient_to": "#0c0a09",
                },
                "lighting": {
                    "key_intensity": 3.5,
                    "fill_intensity": 0.5,
                    "rim_intensity": 3.0,
                    "environment_intensity": 0.35,
                },
                "camera": {"fov_deg": 35, "margin": 1.35},
                "quality": {"engine": "eevee", "samples": 128},
                "ground": {"color": "#1c1917"},
            }
            notes.append("Dark premium backdrop with a strong rim light.")
        elif any(w in text for w in ("cinematic", "moody", "dramatic", "movie")):
            changes = {
                "background": {
                    "type": "gradient",
                    "gradient_from": "#312e81",
                    "gradient_to": "#020617",
                },
                "lighting": {
                    "key_intensity": 2.2,
                    "fill_intensity": 0.4,
                    "rim_intensity": 4.0,
                    "environment_intensity": 0.25,
                },
                "camera": {"fov_deg": 32, "margin": 1.45},
                "quality": {"engine": "eevee", "samples": 128},
            }
            notes.append("Moody cinematic contrast with dramatic rim lighting.")
        elif any(
            w in text
            for w in ("minimal", "clean", "white", "ecommerce", "e-commerce", "marketplace")
        ):
            changes = {
                "background": {"type": "solid", "color": "#ffffff"},
                "ground": {"color": "#f4f4f5"},
                "lighting": {
                    "key_intensity": 2.5,
                    "fill_intensity": 1.8,
                    "rim_intensity": 0.8,
                    "environment_intensity": 1.1,
                },
                "quality": {"engine": "eevee", "samples": 32},
            }
            notes.append("Bright clean white e-commerce look.")
        elif any(w in text for w in ("bright", "cheerful", "sunny")):
            changes = {
                "lighting": {
                    "key_intensity": 3.5,
                    "fill_intensity": 2.0,
                    "environment_intensity": 1.2,
                },
            }
            notes.append("Brighter, airier lighting.")
        elif any(w in text for w in ("warm", "lifestyle", "cozy", "sunset")):
            changes = {
                "background": {
                    "type": "gradient",
                    "gradient_from": "#fde68a",
                    "gradient_to": "#f0f9ff",
                },
                "lighting": {
                    "key_intensity": 2.4,
                    "fill_intensity": 1.0,
                    "rim_intensity": 1.8,
                    "environment_intensity": 0.9,
                },
            }
            notes.append("Warm lifestyle lighting over a soft gradient.")
        else:
            changes = {"lighting": {"key_intensity": 3.0}}
            notes.append("Slightly stronger key light for a cleaner product look.")

        if "shadow" in text and "no shadow" not in text and "without shadow" not in text:
            changes.setdefault("lighting", {})["shadows_enabled"] = True
        if "no shadow" in text or "without shadow" in text:
            changes.setdefault("lighting", {})["shadows_enabled"] = False

        return {"summary": " ".join(notes), "config": changes}


class DisabledLLMProvider:
    def complete_scene(self, prompt: str, current_config: dict, messages: list[dict]) -> dict:
        raise AIUnavailable(
            "AI assistant is not configured. Set AI_PROVIDER=openai and OPENAI_API_KEY "
            "on the backend (or AI_PROVIDER=fake for local development)."
        )


def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    kind = settings.ai_provider.lower()
    if kind == "fake":
        return FakeLLMProvider()
    if kind == "openai" and settings.openai_api_key:
        return OpenAICompatibleProvider()
    return DisabledLLMProvider()


# --- normalization / validation of model output -------------------------------

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_SECTION_FIELDS = {
    "camera": {"type", "fov_deg", "margin"},
    "lighting": {
        "key_intensity",
        "fill_intensity",
        "rim_intensity",
        "environment_intensity",
        "shadows_enabled",
    },
    "background": {"type", "color", "gradient_from", "gradient_to"},
    "ground": {"enabled", "color"},
    "orientation": {"euler_deg"},
    "output": {"width", "height", "format"},
    "quality": {"engine", "samples", "denoising"},
}
_NUMERIC_RANGES = {
    ("camera", "fov_deg"): (10, 120),
    ("camera", "margin"): (1.0, 3.0),
    ("lighting", "key_intensity"): (0, 10),
    ("lighting", "fill_intensity"): (0, 10),
    ("lighting", "rim_intensity"): (0, 10),
    ("lighting", "environment_intensity"): (0, 5),
    ("output", "width"): (16, 4096),
    ("output", "height"): (16, 4096),
    ("quality", "samples"): (1, 4096),
}
_ENUMS = {
    ("camera", "type"): {"perspective", "orthographic"},
    ("background", "type"): {"solid", "gradient", "transparent"},
    ("quality", "engine"): {"eevee", "cycles"},
    ("output", "format"): {"png"},
}
_COLOR_FIELDS = {
    ("background", "color"),
    ("background", "gradient_from"),
    ("background", "gradient_to"),
    ("ground", "color"),
}


def _clamp(value, lo, hi):
    return max(lo, min(hi, value))


def normalize_proposal(
    current: SceneConfig, partial: object
) -> tuple[SceneConfig, list[dict], list[str]]:
    if not isinstance(partial, dict):
        raise AIProviderError("AI output config is not an object.", kind="invalid_output")
    warnings: list[str] = []
    merged = current.model_dump(mode="json")
    settings = get_settings()

    for section, values in partial.items():
        if section not in _SECTION_FIELDS:
            warnings.append(f"Ignored unsupported setting '{section}'.")
            continue
        if not isinstance(values, dict):
            warnings.append(f"Ignored '{section}': expected an object.")
            continue
        for field, value in values.items():
            if field not in _SECTION_FIELDS[section]:
                warnings.append(f"Ignored unsupported setting '{section}.{field}'.")
                continue
            key = (section, field)
            if key in _ENUMS:
                if value not in _ENUMS[key]:
                    warnings.append(f"Ignored {section}.{field}='{value}' (unsupported value).")
                    continue
            elif key in _COLOR_FIELDS:
                if not (isinstance(value, str) and _HEX.match(value)):
                    warnings.append(f"Ignored {section}.{field}='{value}' (must be #RRGGBB).")
                    continue
                value = value.lower()
            elif key in _NUMERIC_RANGES:
                if not isinstance(value, int | float) or isinstance(value, bool):
                    warnings.append(f"Ignored {section}.{field} (not a number).")
                    continue
                lo, hi = _NUMERIC_RANGES[key]
                clamped = _clamp(value, lo, hi)
                if clamped != value:
                    warnings.append(f"Clamped {section}.{field} to {clamped}.")
                value = clamped
            elif key == ("orientation", "euler_deg"):
                if not (
                    isinstance(value, list)
                    and len(value) == 3
                    and all(isinstance(v, int | float) for v in value)
                ):
                    warnings.append("Ignored orientation.euler_deg (must be 3 numbers).")
                    continue
                value = [_clamp(float(v), -180, 180) for v in value]
            elif field in ("shadows_enabled", "enabled", "denoising"):
                if not isinstance(value, bool):
                    warnings.append(f"Ignored {section}.{field} (must be true/false).")
                    continue
            merged[section][field] = value

    # Render limits are user-safety caps, not suggestions.
    quality = merged.get("quality", {})
    cap = 512 if quality.get("engine") == "eevee" else 1024
    if isinstance(quality.get("samples"), int | float) and quality["samples"] > cap:
        warnings.append(f"Clamped quality.samples to {cap} (render limit).")
        quality["samples"] = cap
    output = merged.get("output", {})
    w, h = output.get("width", 1024), output.get("height", 1024)
    pixels = int(w) * int(h)
    if pixels > settings.render_max_pixels:
        scale = (settings.render_max_pixels / pixels) ** 0.5
        output["width"] = max(16, int(w * scale))
        output["height"] = max(16, int(h * scale))
        warnings.append("Scaled output resolution down to the maximum pixel limit.")

    try:
        validated = SceneConfig(**merged)
    except Exception as exc:
        raise AIProviderError(
            "AI proposal failed schema validation after normalization.", kind="invalid_output"
        ) from exc

    changes = _diff(current.model_dump(mode="json"), validated.model_dump(mode="json"))
    return validated, changes, warnings


def _flatten(d: dict, prefix: str = "") -> dict:
    flat: dict = {}
    for key, value in d.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flat.update(_flatten(value, path))
        else:
            flat[path] = value
    return flat


def _diff(before: dict, after: dict) -> list[dict]:
    b, a = _flatten(before), _flatten(after)
    return [
        {"path": path, "from": b.get(path), "to": a[path]} for path in a if b.get(path) != a[path]
    ]


def propose_scene(prompt: str, current: SceneConfig, messages: list[dict] | None = None) -> dict:
    provider = get_llm_provider()
    raw = provider.complete_scene(prompt, current.model_dump(mode="json"), messages or [])
    if not isinstance(raw, dict) or not isinstance(raw.get("config"), dict):
        raise AIProviderError(
            "AI provider did not return a structured config object.", kind="invalid_output"
        )
    config, changes, warnings = normalize_proposal(current, raw["config"])
    summary = raw.get("summary")
    return {
        "summary": summary if isinstance(summary, str) else "",
        "config": config,
        "changes": changes,
        "warnings": warnings,
    }
