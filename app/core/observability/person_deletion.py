import httpx

from app.configs.config import settings
from app.configs.logger_config import logger

TIMEOUT = 5.0


def _client() -> httpx.Client:
    return httpx.Client(
        base_url=f"{settings.posthog_api_host}/api/projects/{settings.POSTHOG_PROJECT_ID}",
        headers={"Authorization": f"Bearer {settings.POSTHOG_PERSONAL_API_KEY.get_secret_value()}"},
        timeout=TIMEOUT,
    )


def delete_person(distinct_id: str) -> bool:
    if not settings.posthog_person_deletion_enabled:
        logger.info("PostHog person deletion skipped: not configured")
        return False
    try:
        with _client() as client:
            found = client.get("/persons/", params={"distinct_id": distinct_id})
            found.raise_for_status()
            people = found.json().get("results", [])
            for person in people:
                deleted = client.delete(
                    f"/persons/{person.get('uuid') or person['id']}/",
                    params={"delete_events": "true"},
                )
                deleted.raise_for_status()
    except Exception as exc:
        logger.warning("PostHog person deletion failed: %s", type(exc).__name__)
        return False
    logger.info("PostHog person deletion requested for %d person(s)", len(people))
    return True
