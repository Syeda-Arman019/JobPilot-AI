"""Groq AI resume analysis service.

This module provides a single function ``analyze_resume`` that sends the plain‑text
resume to the Groq API and asks the model to return a structured JSON object
containing the fields required by the MVP.

The function reads the Groq API key from the ``GROQ_API_KEY`` environment
variable via ``python-dotenv``.  It handles missing keys, network/API errors,
rate‑limit responses, and malformed JSON gracefully, returning a dictionary
with either the extracted information or an ``error`` key describing the problem.
"""

import os
import json
import logging
from typing import Dict, Any

from dotenv import load_dotenv

# Load environment variables from .env (if present). This is safe to call
# repeatedly; ``load_dotenv`` is a no‑op after the first call.
load_dotenv()

# Attempt to import the Groq SDK lazily – the SDK is optional at import time.
try:
    from groq import Groq
except Exception as e:  # pragma: no cover
    Groq = None
    logging.warning("Groq SDK not available: %s", e)

# Choose a model that is available on the free tier. ``mixtral-8x7b-32768``
# is a common choice, but the exact name may vary per account. Users can
# adjust the ``MODEL_NAME`` constant if needed.
MODEL_NAME = "openai/gpt-oss-20b"


def _build_prompt(resume_text: str) -> str:
    """Create a prompt asking the model to extract structured data.

    The prompt explicitly instructs the model to return **valid JSON** with the
    required fields and to use ``null`` or empty lists for any information that
    cannot be found in the resume.
    """
    return (
        "You are an expert resume reviewer. Extract the following fields from the "
        "provided resume text and return a **single JSON object** with these keys:\n"
        "- name (string)\n"
        "- email (string or null)\n"
        "- phone (string or null)\n"
        "- technical_skills (list of strings, may be empty)\n"
        "- education (list of strings, may be empty)\n"
        "- work_experience (list of strings, may be empty)\n"
        "- projects (list of strings, may be empty)\n"
        "- certifications (list of strings, may be empty)\n"
        "- professional_summary (string or null)\n"
        "- missing_or_weak_areas (list of strings, may be empty)\n"
        "- improvement_suggestions (list of strings, may be empty)\n"
        "If a piece of information is not present, use null (for scalars) or an empty list.\n"
        "Return ONLY the JSON object, no extra text.\n\n"
        "Resume text:\n" + resume_text
    )


def analyze_resume(resume_text: str) -> Dict[str, Any]:
    """Send ``resume_text`` to Groq and return the parsed JSON.

    Parameters
    ----------
    resume_text: str
        Plain‑text extracted from the uploaded CV.

    Returns
    -------
    dict
        The structured resume data, or ``{"error": "..."}`` on failure.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return {"error": "Groq API key not configured (GROQ_API_KEY missing)."}

    if Groq is None:
        return {"error": "Groq SDK not installed or failed to import."}

    client = Groq(api_key=api_key)
    prompt = _build_prompt(resume_text)

    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=2000,
        )
    except Exception as exc:  # pragma: no cover – network / API errors
        # Common errors include authentication, rate limiting, etc.
        return {"error": f"Groq API request failed: {exc}"}

    # The SDK returns a ``choices`` list; extract the first message content.
    try:
        raw = response.choices[0].message.content
    except Exception as exc:  # pragma: no cover
        return {"error": f"Unexpected Groq response format: {exc}"}

    # Attempt to parse JSON; if it fails, return the raw text for debugging.
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {"error": "Groq returned invalid JSON.", "raw_response": raw}

    return data
