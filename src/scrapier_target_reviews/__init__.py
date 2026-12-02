"""Official Python client for the Scrapier ``target-reviews`` endpoint.

Scrape Target product reviews, with incentivized and syndicated flags.

Walks a product's reviews, fifty a page, with the rating, the text, the
photos, the per-aspect ratings and the seller's replies.

It flags **incentivized** and **syndicated** reviews separately, and
:meth:`summary` gives you the whole rating distribution in one read.

::

    from scrapier_target_reviews import TargetReviews

    client = TargetReviews(api_key="sk_live_...")   # or $SCRAPIER_API_KEY

    url = "https://www.target.com/p/-/A-92148487"
    print(client.summary(url))      # distribution, totals, counts

    for review in client.iter_reviews(url, verified_only=True,
                                       max_items=200):
        if review["incentivized"] or review["syndicated"]:
            continue
        print(review["rating"], review["text"][:70])

For many inputs at once there is ``client.bulk(...)``, which submits a
background job instead of paging.

:class:`AsyncTargetReviews` is the same surface, awaited.

One package per endpoint: this one wraps ``target-reviews`` and nothing
else. See the README for the other Scrapier endpoint packages.

Create a key at https://app.scrapier.io/dashboard/api-keys.
"""
from ._endpoints import ENDPOINT, ITEMS_KEY, SLUG, BULK_INPUT_KEY, SORT_BY_VALUES
from ._http import DEFAULT_BASE_URL, ENV_API_KEY, ENV_BASE_URL
from ._version import __version__
from .async_client import AsyncTargetReviews
from .client import TargetReviews
from .errors import (
    APIError,
    AuthenticationError,
    BadRequestError,
    ConfigurationError,
    InsufficientCreditsError,
    JobFailedError,
    NotFoundError,
    RateLimitError,
    ScrapeTimeoutError,
    ScrapierError,
    ServerError,
    ServiceUnavailableError,
    TransportError,
)
from .jobs import AsyncJob, Job
from .models import Page

__all__ = [
    "__version__",
    "TargetReviews",
    "AsyncTargetReviews",
    "Page",
    "Job",
    "AsyncJob",
    "ScrapierError",
    "ConfigurationError",
    "TransportError",
    "APIError",
    "BadRequestError",
    "AuthenticationError",
    "InsufficientCreditsError",
    "NotFoundError",
    "RateLimitError",
    "ServiceUnavailableError",
    "ScrapeTimeoutError",
    "ServerError",
    "JobFailedError",
    "DEFAULT_BASE_URL",
    "ENV_API_KEY",
    "ENV_BASE_URL",
    "ENDPOINT",
    "SLUG",
    "ITEMS_KEY",
    "BULK_INPUT_KEY",
    "SORT_BY_VALUES",
]
