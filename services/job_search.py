"""Job search service with Himalayas remote jobs API integration.

Implements the `search_jobs` function expected by the Flask app. It queries the
Himalayas public API (https://himalayas.app/jobs/api/search) and normalises the
response into a list of job dictionaries with a consistent schema used throughout
the project.

Only the remote‑jobs API is implemented here; the SkillzDunya local‑jobs API will
be added later.
"""

"""Job search service with Himalayas remote jobs API integration."""


"""Job search service integrating Himalayas and SkillzDunya APIs."""

import logging
import requests
import re
from typing import List, Dict

logger = logging.getLogger(__name__)

HIMALAYAS_URL = "https://himalayas.app/jobs/api/search"
SKILLZDUNYA_URL = "https://skillzdunya.com/api/v1/jobs"


def _himalayas_search(
    domain: str,
    work_type: str,
    country: str,
    level: str,
) -> List[Dict]:

    params = {}

    if domain:
        params["q"] = domain

    if country and country.lower() not in ("pakistan", "any"):
        params["country"] = country

    valid_levels = {
        "entry-level", "mid-level", "senior",
        "manager", "director", "executive"
    }

    if level and level.lower() in valid_levels:
        params["seniority"] = level.lower()

    try:
        response = requests.get(
            HIMALAYAS_URL,
            params=params,
            timeout=15
        )
        response.raise_for_status()
        data = response.json()

    except (requests.RequestException, ValueError) as e:
        logger.error("Himalayas API failed: %s", e)
        return []

    results = data.get("jobs", [])
    if not isinstance(results, list):
        return []

    jobs = []

    for item in results:
        if not isinstance(item, dict):
            continue

        categories = item.get("categories") or []
        domain_value = (
            ", ".join(str(x) for x in categories)
            if isinstance(categories, list)
            else str(categories)
        )

        job = {
            "id": item.get("guid") or item.get("id"),
            "title": item.get("title"),
            "company": item.get("companyName") or item.get("company"),
            "location": item.get("location") or "Remote",
            "url": item.get("applicationLink") or item.get("url"),
            "posted": item.get("pubDate"),
            "domain": domain_value,
            "level": level,
            "description": (
                item.get("description")
                or item.get("excerpt")
                or item.get("summary")
                or ""
            ),
            "source": "Himalayas",
            "work_type": "Remote",
        }

        if job["title"] and job["company"] and job["url"]:
            jobs.append(job)

    return jobs


def _get_titles(values):
    """Safely extract titles from API list fields."""
    if not isinstance(values, list):
        return []

    result = []

    for value in values:
        if isinstance(value, dict):
            title = value.get("title")
            if title:
                result.append(str(title))
        elif value:
            result.append(str(value))

    return result


def _skillzdunya_search(
    country: str,
    city: str,
    domain: str,
    level: str,
) -> List[Dict]:

    # SkillzDunya contains Pakistan jobs only.
    if country and country.lower() not in ("pakistan", "any"):
        return []

    params = {"per_page": 50, "page": 1}
    jobs = []
    max_pages = 3

    for _ in range(max_pages):
        try:
            response = requests.get(
                SKILLZDUNYA_URL,
                params=params,
                timeout=15
            )
            response.raise_for_status()
            data = response.json()

        except (requests.RequestException, ValueError) as e:
            logger.error("SkillzDunya API failed: %s", e)
            break

        if not isinstance(data, dict):
            break

        page_jobs = data.get("data", [])

        if not isinstance(page_jobs, list) or not page_jobs:
            break

        for item in page_jobs:
            if not isinstance(item, dict):
                continue

            if item.get("is_expired") is True:
                continue

            organization = item.get("organization") or {}
            company = (
                organization.get("title", "")
                if isinstance(organization, dict)
                else str(organization)
            )

            cities = _get_titles(item.get("cities"))
            categories = _get_titles(item.get("categories"))

            location = ", ".join(cities) if cities else "Pakistan"
            domain_value = ", ".join(categories)

            if city and city.lower() not in location.lower():
                continue

            if domain and domain.lower() not in (
                (item.get("title") or "") + " " + domain_value
            ).lower():
                continue

            description_parts = [
                item.get("qualifications") or "",
                "Salary: " + str(item.get("salary_range") or "Not specified"),
                "Deadline: " + str(item.get("deadline") or "Not specified"),
                "Education: " + str(item.get("education_required") or "Not specified"),
                "Experience: " + str(item.get("experience_required") or "Not specified"),
            ]

            job = {
                "id": str(item.get("id") or item.get("slug") or ""),
                "title": item.get("title") or "",
                "company": company or "Not specified",
                "location": location,
                "url": item.get("apply_url") or item.get("url") or "",
                "posted": item.get("published_at") or "",
                "domain": domain_value,
                "level": level or "",
                "description": " | ".join(str(x) for x in description_parts if x),
                "source": "SkillzDunya",
                "work_type": "On-site / Not specified",
                "deadline": item.get("deadline"),
                "salary_range": item.get("salary_range"),
            }

            if job["title"] and job["url"]:
                jobs.append(job)

        links = data.get("links") or {}
        next_url = links.get("next")

        if not next_url:
            break

        # Follow the API-provided next page.
        params = {"per_page": 50, "page": params["page"] + 1}

    return jobs


def search_jobs(
    country: str,
    city: str,
    domain: str,
    level: str,
    work_type: str,
) -> List[Dict]:

    work_type = (work_type or "any").strip().lower()
    allowed_types = (
        "remote", "on-site", "onsite", "hybrid",
        "full-time", "part-time", "internship", "any"
    )

    if work_type not in allowed_types:
        return []

    jobs = []

    if work_type in ("remote", "any"):
        jobs.extend(_himalayas_search(domain or "", work_type, country, level or ""))

    if not country or country.lower() in ("pakistan", "any"):
        if work_type != "remote":
            # First try the user's selected filters.
            jobs.extend(_skillzdunya_search(country, city, domain, level))

            # If no results, retry without strict filters.
            if not jobs and level:
                jobs.extend(_skillzdunya_search(country, city, domain, ""))

            # Final fallback: fetch available Pakistan jobs.
            if not jobs:
                jobs.extend(_skillzdunya_search("Pakistan", "", "", ""))

    unique_jobs = []
    seen = set()

    for job in jobs:
        key = job.get("url") or job.get("id")
        if key and key not in seen:
            seen.add(key)
            unique_jobs.append(job)

    return unique_jobs
