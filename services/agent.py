"""Groqâ€‘powered AI agent for the JobPilot Flask application.

The agent is a thin orchestration layer that allows the LLM to call a small
whitelist of safe Python functions via Groq's functionâ€‘calling feature.

Available functions (exposed as Groq tools):

* ``analyze_resume(resume_text)`` â€“ returns a resume profile dict.
* ``search_jobs(country, city, domain, level, work_type)`` â€“ returns a list of raw
  job dicts from the Himalayas/SkillzDunya APIs.
* ``match_jobs(profile, jobs)`` â€“ enriches the job list with scores and skill
  comparison details.
* ``generate_cover_letter(profile, job)`` â€“ produces a coverâ€‘letter string.

The agent validates arguments, executes the permitted functions, and returns a
humanâ€‘readable response.  No arbitrary code execution is performed.
"""

import os
import json
import logging
from typing import Any, Dict, List

# Import the safe functions.
from services.analysis import analyze_resume
from services.job_search import search_jobs
from services.matching import match_jobs, generate_cover_letter

# Reâ€‘use the model name defined in ``services.analysis``.
try:
    from services.analysis import MODEL_NAME  # type: ignore
except Exception:  # pragma: no cover
    MODEL_NAME = "openai/gpt-oss-20b"

# Lazy import of the Groq SDK.
try:
    from groq import Groq
except Exception as e:  # pragma: no cover
    Groq = None
    logging.warning("Groq SDK not available: %s", e)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helper: build Groq function specifications matching the Python signatures.
# ---------------------------------------------------------------------------

def _function_specs() -> List[Dict[str, Any]]:
    """Return the list of function specifications for Groq tool calling.

    The schemas follow the OpenAIâ€‘compatible functionâ€‘calling format used by
    Groq.  Types are expressed as JSON schema objects.
    """
    return [
        {
            "name": "analyze_resume",
            "description": "Extract a structured resume profile from plainâ€‘text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "resume_text": {
                        "type": "string",
                        "description": "The raw text of the candidate's CV.",
                    }
                },
                "required": ["resume_text"],
            },
        },
        {
            "name": "search_jobs",
            "description": "Search for jobs using the Himalayas (and SkillzDunya) APIs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "country": {"type": "string", "description": "Country filter (optional)."},
                    "city": {"type": "string", "description": "City filter (optional)."},
                    "domain": {"type": "string", "description": "Domain/keyword filter (optional)."},
                    "level": {"type": "string", "description": "Career level filter (optional)."},
                    "work_type": {"type": "string", "description": "Work type filter (optional)."},
                },
                "required": [],
            },
        },
        {
            "name": "match_jobs",
            "description": "Score and enrich a list of jobs against a resume profile.",
            "parameters": {
                "type": "object",
                "properties": {
                    "profile": {
                        "type": "object",
                        "description": "Resume profile dict returned by analyze_resume.",
                    },
                    "jobs": {
                        "type": "array",
                        "items": {"type": "object"},
                        "description": "List of raw job dicts from search_jobs.",
                    },
                },
                "required": ["profile", "jobs"],
            },
        },
        {
            "name": "generate_cover_letter",
            "description": "Create a tailored cover letter for a specific job.",
            "parameters": {
                "type": "object",
                "properties": {
                    "profile": {"type": "object", "description": "Resume profile dict."},
                    "job": {"type": "object", "description": "A single enriched job dict (as returned by match_jobs)."},
                },
                "required": ["profile", "job"],
            },
        },
    ]

# ---------------------------------------------------------------------------
# Core agent runner.
# ---------------------------------------------------------------------------

def _validate_args(func_name: str, args: Dict[str, Any]) -> None:
    """Validate arguments for the whitelisted functions.

    Raises ``ValueError`` with a clear message if validation fails.
    """
    if func_name == "analyze_resume":
        if not isinstance(args.get("resume_text"), str):
            raise ValueError("'resume_text' must be a string.")
    elif func_name == "search_jobs":
        for key in ("country", "city", "domain", "level", "work_type"):
            val = args.get(key)
            if val is not None and not isinstance(val, str):
                raise ValueError(f"'{key}' must be a string if provided.")
    elif func_name == "match_jobs":
        if not isinstance(args.get("profile"), dict):
            raise ValueError("'profile' must be a dict.")
        if not isinstance(args.get("jobs"), list):
            raise ValueError("'jobs' must be a list of job dicts.")
    elif func_name == "generate_cover_letter":
        if not isinstance(args.get("profile"), dict):
            raise ValueError("'profile' must be a dict.")
        if not isinstance(args.get("job"), dict):
            raise ValueError("'job' must be a dict representing a single job.")
    else:
        raise ValueError(f"Unsupported function '{func_name}'.")


def _execute_function(func_name: str, args: Dict[str, Any]) -> Any:
    """Map a function name to the actual Python implementation and run it.
    """
    if func_name == "analyze_resume":
        return analyze_resume(args["resume_text"])
    if func_name == "search_jobs":
        return search_jobs(
            args.get("country", ""),
            args.get("city", ""),
            args.get("domain", ""),
            args.get("level", ""),
            args.get("work_type", ""),
        )
    if func_name == "match_jobs":
        return match_jobs(args["profile"], args["jobs"])
    if func_name == "generate_cover_letter":
        return generate_cover_letter(args["profile"], args["job"])
    raise ValueError(f"Function '{func_name}' is not allowed.")


# Helper to compact large result sets for Groq to avoid TPM limits.
def _compact_result(func_name: str, result: Any) -> Any:
    """Return a compact version of *result* for the given tool.

    - For ``search_jobs`` and ``match_jobs`` the result is a list of job dicts.
    - Only the first 5 jobs are kept.
    - Each job includes a whitelist of fields.
    - ``description`` is truncated to 300 characters.
    - Skill lists are limited to 10 entries.
    The original *result* is left unchanged; this function returns a new
    structure used only for the payload sent back to Groq.
    """
    if func_name not in {"search_jobs", "match_jobs"}:
        return result
    if not isinstance(result, list):
        return result
    compact_jobs: List[Dict[str, Any]] = []
    for job in result[:5]:
        if not isinstance(job, dict):
            continue
        compact_job: Dict[str, Any] = {}
        # Whitelisted topâ€‘level fields
        for key in ["title", "company", "location", "source", "url", "apply_url", "score", "explanation"]:
            if key in job:
                compact_job[key] = job[key]
        # Description truncation
        if "description" in job and isinstance(job["description"], str):
            desc = job["description"]
            compact_job["description"] = (desc[:300] + "â€¦") if len(desc) > 300 else desc
        # Skill lists truncation
        for skill_key in ["matched_skills", "missing_skills", "required_skills"]:
            if skill_key in job and isinstance(job[skill_key], (list, tuple)):
                compact_job[skill_key] = list(job[skill_key])[:10]
        compact_jobs.append(compact_job)
    return compact_jobs

def run_agent(user_prompt: str, profile: Dict[str, Any] = None, history: List[Dict[str, str]] = None) -> str:
    """Run the Groq agent with safe Python tool calling.

    Parameters:
        user_prompt: The latest user message.
        profile: The analysed resume profile.
        history: Optional list of prior messages (each dict with 'role' and 'content')
            to provide context for followâ€‘up questions.
    """
    if Groq is None:
        return "Groq SDK is not installed. Please install the groq package."

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return "Groq API key is missing. Check your .env file."

    if not isinstance(user_prompt, str) or not user_prompt.strip():
        return "Please enter a request."

    if not profile:
        return "Please upload and analyze your CV first."

    client = Groq(api_key=api_key)

    tools = [{"type": "function", "function": spec} for spec in _function_specs()]

    # Base system prompt with CV profile
    system_message = {
        "role": "system",
        "content": (
            "You are JobPilot AI, an agentic career assistant. "
            "Use the available tools to complete job searches. "
            "Use the supplied analyzed CV profile when matching jobs. "
            "For job searches, call search_jobs first and then match_jobs. "
            "Never invent jobs, companies, URLs, or job details. "
            "Explain limitations honestly. "
            "Do not save or apply to jobs automatically. "
            "Uploaded CV profile: "
            + json.dumps(profile, ensure_ascii=False, default=str)
        ),
    }

    # Build message list: system, prior history (if any), then user prompt.
    messages: List[Dict[str, Any]] = [system_message]
    if history:
        # Ensure history items have proper role naming (user/assistant)
        for item in history:
            # Copy only role and content
            if item.get("role") and item.get("content"):
                messages.append({"role": item["role"], "content": item["content"]})
    # Append current user message
    messages.append({"role": "user", "content": user_prompt})

    try:
        for _ in range(5):
            completion = client.chat.completions.create(
                model=MODEL_NAME,
                messages=messages,
                tools=tools,
                tool_choice="auto",
                temperature=0.2,
                max_tokens=1500,
            )

            message = completion.choices[0].message
            messages.append(message.model_dump(exclude_none=True))

            if not getattr(message, "tool_calls", None):
                return message.content or "I couldn't generate a response."

            for tool_call in message.tool_calls:
                function_name = tool_call.function.name
                arguments = json.loads(tool_call.function.arguments or "{}")

                if function_name == "match_jobs":
                    arguments["profile"] = profile

                _validate_args(function_name, arguments)
                result = _execute_function(function_name, arguments)
                result = _compact_result(function_name, result)

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                })
        return "The agent reached its tool-call limit. Please try a simpler request."
    except Exception as exc:
        logger.exception("Agent execution failed")
        return f"Agent error: {exc}"
