import httpx

from scout.domain.release import Release

LATEST_URL = "https://api.github.com/repos/dot-all/scout/releases/latest"
TIMEOUT_SECONDS = 5.0


class GithubReleaseFeed:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS)

    def latest(self) -> Release | None:
        try:
            response = self._client.get(
                LATEST_URL, headers={"Accept": "application/vnd.github+json"}
            )
            response.raise_for_status()
            body = response.json()
            tag, url = body["tag_name"], body["html_url"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None
        if not isinstance(tag, str) or not isinstance(url, str):
            return None
        return Release(tag.removeprefix("v"), url)
