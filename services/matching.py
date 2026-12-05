"""Job matching and cover‑letter generation services.

Provides two public functions:
* ``match_jobs(profile, jobs)`` – returns enriched job entries with ``score`` (0‑100), ``matched_skills``, ``missing_skills`` and an ``explanation``.
* ``generate_cover_letter(profile, job)`` – uses the Groq LLM (same model as ``services.analysis``) to produce a cover letter.

Both functions are defensive and handle empty inputs, missing fields, and API errors gracefully.
"""

import os
import logging
from typing import List, Dict, Any

# Re‑use the model name from the analysis module.
try:
    from services.analysis import MODEL_NAME  # type: ignore
except Exception:  # pragma: no cover
    MODEL_NAME = "openai/gpt-oss-20b"

# Lazy import of Groq SDK.
try:
    from groq import Groq
except Exception as e:  # pragma: no cover
    Groq = None
    logging.warning("Groq SDK not available: %s", e)

logger = logging.getLogger(__name__)


def _extract_skills(profile: Dict[str, Any]) -> List[str]:
    """Return a list of lower‑cased skill strings from the resume profile.
    Looks at ``technical_skills`` and ``skills`` – each may be a list, a string
    (comma‑separated), or a dict containing a ``name``/``title`` field.
    """
    def _to_list(value: Any) -> List[str]:
        if not value:
            return []
        if isinstance(value, str):
            # Split on commas and semicolons.
            return [p.strip() for p in value.replace(";", ",").split(",") if p.strip()]
        if isinstance(value, list):
            out = []
            for item in value:
                if isinstance(item, str):
                    out.append(item.strip())
                elif isinstance(item, dict):
                    for key in ("name", "title", "value"):
                        if key in item and isinstance(item[key], str):
                            out.append(item[key].strip())
                            break
            return [p for p in out if p]
        if isinstance(value, dict):
            for key in ("name", "title", "value"):
                if key in value and isinstance(value[key], str):
                    return [value[key].strip()]
        return []

    skill_set = set()
    for field in ("technical_skills", "skills"):
        for s in _to_list(profile.get(field)):
            skill_set.add(s.lower())
    return list(skill_set)

def match_jobs(profile: Dict[str, Any], jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Match jobs against the candidate profile and prioritize suitable roles."""
    if not profile or not jobs:
        return []

    profile_skills = _extract_skills(profile)
    profile_set = {s.lower() for s in profile_skills}

    allowed_skills = [
        "Python", "Flask", "Django", "JavaScript", "Java",
        "React", "HTML", "CSS", "MySQL", "SQL", "PHP",
        "C++", "C#", "Node.js", "AWS", "Linux", "Git"
    ]

    senior_terms = (
        "senior", "sr.", "principal", "lead", "manager",
        "director", "staff engineer", "architect"
    )
    junior_terms = (
        "intern", "internship", "junior", "entry level",
        "entry-level", "graduate", "trainee", "associate"
    )
    it_terms = (
        "software", "developer", "development", "programming",
        "web", "frontend", "front-end", "backend", "back-end",
        "full stack", "full-stack", "it ", "technology",
        "technical", "data", "cloud", "cyber", "network",
        "qa engineer", "quality assurance", "devops"
    )

    enriched = []

    for job in jobs:
        title = str(job.get("title") or "")
        description = str(job.get("description") or "")
        domain = str(job.get("domain") or "")
        text = f"{title} {description} {domain}".lower()

        # Exclude senior roles when searching for entry-level opportunities.
        if any(term in title.lower() for term in senior_terms):
            continue

        # Exclude jobs unrelated to IT.
        if not any(term in text for term in it_terms):
            continue

        # Extract technical skills using word boundaries.
        import re
        required = [
            skill for skill in allowed_skills
            if re.search(
                r"(?<![a-z0-9+#])" + re.escape(skill.lower()) + r"(?![a-z0-9+#])",
                text
            )
        ]

        required_set = {s.lower() for s in required}
        matched = profile_set.intersection(required_set)
        missing = required_set - profile_set

        score = (
            round(len(matched) / len(required_set) * 100, 2)
            if required_set else 0.0
        )

        is_junior = any(term in title.lower() for term in junior_terms)

        job_copy = dict(job)
        job_copy.update({
            "score": score,
            "matched_skills": [
                skill for skill in profile_skills
                if skill.lower() in matched
            ],
            "missing_skills": [
                skill for skill in required
                if skill.lower() in missing
            ],
            "is_entry_level": is_junior,
            "explanation": (
                f"Matched {len(matched)} of {len(required_set)} detected technical skills. "
                + (
                    "Title suggests an entry-level opportunity."
                    if is_junior else
                    "Entry-level status is not confirmed by the title."
                )
            )
        })
        enriched.append(job_copy)

    enriched.sort(
        key=lambda j: (
            j["is_entry_level"],
            j["score"]
        ),
        reverse=True
    )

    return enriched


def _build_cover_letter_prompt(profile: Dict[str, Any], job: Dict[str, Any]) -> str:
    """Construct a prompt for Groq to write a cover letter.
    Uses only fields that actually exist – never fabricates information.
    """
    name = profile.get("name", "Candidate")
    summary = profile.get("professional_summary", "")
    skills = ", ".join(_extract_skills(profile))
    experience = "\n".join(profile.get("work_experience", []))
    education = "\n".join(profile.get("education", []))

    title = job.get("title", "the role")
    company = job.get("company", job.get("source", "the company"))
    location = job.get("location", "")
    description = job.get("description", "")

    prompt = (
        "You are an AI assistant tasked with writing a concise, professional cover letter. "
        "Use ONLY the information below – do NOT invent any experience, qualifications, or achievements.\n\n"
        "Candidate profile:\n"
        f"Name: {name}\n"
        f"Professional summary: {summary}\n"
        f"Technical skills: {skills}\n"
        f"Work experience:\n{experience}\n"
        f"Education:\n{education}\n\n"
        "Job details:\n"
        f"Title: {title}\n"
        f"Company: {company}\n"
        f"Location: {location}\n"
        f"Description: {description}\n\n"
        "Write a tailored cover letter addressed to the hiring manager, highlighting the candidate's relevant strengths and fit for the role."
    )
    return prompt


def generate_cover_letter(profile: Dict[str, Any], job: Dict[str, Any]) -> str:
    """Generate a cover letter using Groq.
    Returns the generated text or a clear error message.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return "Error: GROQ_API_KEY not set."
    if Groq is None:
        return "Error: Groq SDK not available."
    try:
        client = Groq(api_key=api_key)
    except Exception as exc:  # pragma: no cover
        logger.error("Groq client initialisation failed: %s", exc)
        return f"Error: Groq client initialisation failed: {exc}"

    prompt = _build_cover_letter_prompt(profile, job)
    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=1500,
        )
    except Exception as exc:  # pragma: no cover
        logger.error("Groq request failed: %s", exc)
        return f"Error: Groq request failed: {exc}"

    try:
        text = response.choices[0].message.content
    except Exception as exc:  # pragma: no cover
        logger.error("Unexpected Groq response format: %s", exc)
        return f"Error: Unexpected Groq response format: {exc}"
    return text.strip()

