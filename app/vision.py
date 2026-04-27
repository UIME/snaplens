"""Thin wrapper around the Google Gemini SDK for vision analysis."""

from __future__ import annotations

from pathlib import Path


DEFAULT_MODEL = "gemini-2.5-flash"

AVAILABLE_MODELS: list[tuple[str, str]] = [
    ("gemini-2.5-flash", "Gemini 2.5 Flash — default, free, multimodal"),
    ("gemini-2.5-flash-lite", "Gemini 2.5 Flash-Lite — higher RPM, slightly weaker"),
    ("gemini-2.5-pro", "Gemini 2.5 Pro — best quality, lower RPM"),
]


PROMPT_TEMPLATES: list[tuple[str, str]] = [
    (
        "Describe",
        "Describe this screenshot in detail. What is shown, what is the layout, "
        "what is the main subject, and what stands out?",
    ),
    (
        "Extract text",
        "Extract all visible text from this image. Preserve structure (headings, "
        "lists, tables). If the text is in a non-Latin script, also provide an "
        "English translation below.",
    ),
    (
        "Summarize",
        "Summarize the content of this screenshot in 3-5 concise bullet points.",
    ),
    (
        "Find issues",
        "Look at this UI screenshot and list anything that looks wrong, broken, "
        "misaligned, or visually inconsistent. Be specific about location.",
    ),
    (
        "Translate",
        "Translate any non-English text in this image to English. Keep the "
        "translation aligned with the original layout where possible.",
    ),
    (
        "Code",
        "If this image contains code, transcribe it exactly. If it contains an "
        "error message or stack trace, explain what it likely means.",
    ),
]


class VisionError(RuntimeError):
    pass


def analyze_image(
    image_path: str | Path,
    prompt: str,
    api_key: str,
    model_name: str = DEFAULT_MODEL,
) -> str:
    if not api_key:
        raise VisionError(
            "No Gemini API key configured. Get a free one at "
            "https://aistudio.google.com/apikey"
        )
    image_path = Path(image_path)
    if not image_path.is_file():
        raise VisionError(f"Image not found: {image_path}")
    if not prompt.strip():
        raise VisionError("Prompt is empty.")

    try:
        from google import genai
        from google.genai import types
    except ImportError as e:
        raise VisionError(
            "google-genai package is not installed. Run the bootstrap "
            "(run.bat / run.sh) to install dependencies."
        ) from e

    with open(image_path, "rb") as f:
        image_bytes = f.read()

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model_name,
            contents=[
                prompt,
                types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
            ],
        )
    except Exception as e:
        raise VisionError(f"{type(e).__name__}: {e}") from e

    return getattr(response, "text", None) or ""
