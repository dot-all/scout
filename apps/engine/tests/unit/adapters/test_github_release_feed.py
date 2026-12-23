import httpx

from scout.adapters.releases.github import GithubReleaseFeed
from scout.domain.release import Release


def feed_answering(handler: httpx.MockTransport) -> GithubReleaseFeed:
    return GithubReleaseFeed(httpx.Client(transport=handler))


def test_it_reads_the_tag_and_page_of_the_latest_release() -> None:
    body = {"tag_name": "v0.3.0", "html_url": "https://github.com/x/y/releases/tag/v0.3.0"}
    feed = feed_answering(httpx.MockTransport(lambda request: httpx.Response(200, json=body)))
    assert feed.latest() == Release("0.3.0", "https://github.com/x/y/releases/tag/v0.3.0")


def test_a_failure_or_a_strange_answer_is_none() -> None:
    for response in (
        httpx.Response(500),
        httpx.Response(200, json={"x": 1}),
        httpx.Response(200, text="no"),
    ):
        feed = feed_answering(httpx.MockTransport(lambda request, r=response: r))
        assert feed.latest() is None


def test_a_network_error_is_none() -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    assert feed_answering(httpx.MockTransport(broken)).latest() is None
