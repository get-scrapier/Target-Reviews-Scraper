# Changelog

All notable changes to `scrapier-target-reviews` are recorded here. This
project follows [Semantic
Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-10-28

First release. Wraps the `target-reviews` endpoint.

### Added

- `TargetReviews` and `AsyncTargetReviews`, with identical surfaces.
- `reviews`, `iter_reviews` and `reviews_page`, bounded by `max_items` and `max_pages`, with a repeated-cursor guard so a server that re-serves a cursor cannot bill an endless loop.
- `bulk()` and `job()` for the v1 background job form, with `Job`/`AsyncJob` handles that poll, wait and reattach by id.
- Accepted values exported as `SORT_BY_VALUES`, so a caller can validate before spending a request.
- A typed error hierarchy under `ScrapierError`, including `InsufficientCreditsError` carrying `.balance` and `.required`, and `RateLimitError` carrying `.retry_after`. 429/503/5xx and transport failures retry with jittered backoff; 400/401/404 and a 402 about the balance do not.
- `scrapier-target-reviews` command-line tool, JSON-only on stdout.
- `fetch()` as an escape hatch for parameters not yet wrapped.
- `py.typed`, so type checkers see the annotations.

### Renamed parameters

The wire name is kept in `_params.py` and nowhere else:

- `url` for the wire's `urls`.

### Notes on the API

Measured against the live endpoint and documented in the README rather
than smoothed over:

- **``incentivized`` is the flag that matters most here.** Target
discloses reviews written in exchange for a free or discounted product,
and :meth:`summary` gives you ``incentivized_count`` for the whole
product. A star average that includes them is measuring something
different from one that does not.

- **``syndicated`` is a separate question.** A syndicated review came
from the manufacturer's own site rather than a Target customer. Filter
both it and ``incentivized`` for a read on actual Target buyers.

- **Read :meth:`summary` before walking.** The rating distribution,
totals and percentages are all there in one request, so most "what do
customers think" questions need no walk at all.

- ``secondary_ratings`` holds per-aspect scores (fit, value and so on)
where the product has them, which is a sharper signal than the overall
star count.

- **Target sits behind PerimeterX and occasionally blocks a request.**
Measured live: one category URL came back ``500`` with ``Blocked: HTTP
435`` and a captcha script, while a different category answered ``200``
in the same minute. It is bot detection reacting to the moment, not a
broken endpoint, so keep the client's ``max_retries`` above zero.

[0.1.0]: https://github.com/devscraper-007/scrapier-target-reviews/releases/tag/v0.1.0
