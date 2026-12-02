"""Synchronous client for ``target-reviews``."""
from __future__ import annotations

import time
from typing import Any, Dict, Iterator, List, Optional, Sequence, Union

import httpx

from . import _endpoints as ep
from . import _http
from . import _params as p
from .jobs import Job
from .models import Page

__all__ = ["TargetReviews"]

# Options the cursor does NOT record, so they must be resent on every page
# of a walk. The input and every filter are captured on the first call.
_UNLOCKED = ("use_proxy", "raw_data")


class TargetReviews:
    """Target Reviews from the Scrapier API.

    Scrape Target product reviews, with incentivized and syndicated flags.

    Walks a product's reviews, fifty a page, with the rating, the text,
    the photos, the per-aspect ratings and the seller's replies.

    It flags **incentivized** and **syndicated** reviews separately, and
    :meth:`summary` gives you the whole rating distribution in one read.

    Every call is authenticated with your Scrapier API key, sent in the
    ``X-API-Key`` header. The key is read from the ``api_key`` argument
    or, failing that, the ``SCRAPIER_API_KEY`` environment variable.

    ::

        with TargetReviews(api_key="sk_live_...") as client:
            url = "https://www.target.com/p/-/A-92148487"
            print(client.summary(url))      # distribution, totals, counts

            for review in client.iter_reviews(url, verified_only=True,
                                               max_items=200):
                if review["incentivized"] or review["syndicated"]:
                    continue
                print(review["rating"], review["text"][:70])

    Worth knowing before you parse the output:

    * **``incentivized`` is the flag that matters most here.** Target discloses
      reviews written in exchange for a free or discounted product, and
      :meth:`summary` gives you ``incentivized_count`` for the whole product. A
      star average that includes them is measuring something different from one
      that does not.

    * **``syndicated`` is a separate question.** A syndicated review came from
      the manufacturer's own site rather than a Target customer. Filter both it
      and ``incentivized`` for a read on actual Target buyers.

    * **Read :meth:`summary` before walking.** The rating distribution, totals
      and percentages are all there in one request, so most "what do customers
      think" questions need no walk at all.

    * ``secondary_ratings`` holds per-aspect scores (fit, value and so on)
      where the product has them, which is a sharper signal than the overall
      star count.

    * **Target sits behind PerimeterX and occasionally blocks a request.**
      Measured live: one category URL came back ``500`` with ``Blocked: HTTP
      435`` and a captcha script, while a different category answered ``200``
      in the same minute. It is bot detection reacting to the moment, not a
      broken endpoint, so keep the client's ``max_retries`` above zero.

    Args:
        api_key: Your Scrapier key. Defaults to ``$SCRAPIER_API_KEY``.
        base_url: API root. Defaults to ``$SCRAPIER_BASE_URL`` or
            ``https://proxy.scrapier.io``.
        timeout: Per-request read timeout in seconds. The server allows
            itself 90s for this endpoint.
        max_retries: Retries for 429/503/5xx and transport failures, with
            jittered backoff that honours ``Retry-After``.
        http_client: An ``httpx.Client`` to reuse.
            When given, the caller owns closing it; otherwise this client
            manages its own.

    Raises:
        ConfigurationError: No API key was found.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 150.0,
        max_retries: int = 3,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self._config = _http.Config.build(api_key, base_url, timeout, max_retries)
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            timeout=self._config.http_timeout()
        )

    # ── lifecycle ─────────────────────────────────────────────────────────
    @property
    def base_url(self) -> str:
        return self._config.base_url

    def close(self) -> None:
        """Close the underlying connection pool, if this client owns it."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "TargetReviews":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return f"<TargetReviews base_url={self._config.base_url!r}>"

    # ── transport ─────────────────────────────────────────────────────────
    def _send(self, endpoint: str, request: Dict[str, Any]) -> Dict[str, Any]:
        """Send one request, retrying what is worth retrying."""
        headers = dict(self._config.headers())
        headers.update(request.pop("headers", None) or {})
        attempt = 0
        while True:
            response: Optional[httpx.Response] = None
            try:
                response = self._client.request(
                    headers=headers, timeout=self._config.http_timeout(), **request
                )
            except httpx.HTTPError as exc:
                if not _http.should_retry(None, attempt, self._config.max_retries):
                    raise _http.wrap_transport_error(exc, endpoint) from exc
            else:
                if not _http.should_retry(response, attempt, self._config.max_retries):
                    return _http.raise_for_response(response, endpoint)
            time.sleep(_http.backoff_delay(attempt, response))
            attempt += 1

    # ── account ───────────────────────────────────────────────────────────
    def account(self) -> Dict[str, Any]:
        """Who your Scrapier key belongs to, and what it has left. Free."""
        return self._send("me", _http.account_request(self._config))

    def credits(self) -> Optional[int]:
        """Credit balance on this key, or ``None`` if the API did not report one.

        One request to ``/me``, free.
        """
        return (self.account().get("credits") or {}).get("balance")

    # ── generic access ────────────────────────────────────────────────────
    def fetch(
        self,
        params: Optional[Dict[str, Any]] = None,
        *,
        method: str = "POST",
    ) -> Page:
        """Call the endpoint with a raw payload and return one :class:`Page`.

        An escape hatch for parameters this version does not wrap yet.
        """
        body = self._send(
            ep.SLUG, _http.v2_request(self._config, ep.SLUG, params or {}, method)
        )
        return _http.to_page(body, ep.SLUG, ep.ITEMS_KEY)

    def _page(
        self, params: Dict[str, Any], method: str, items_key: Optional[str] = None
    ) -> Page:
        body = self._send(
            ep.SLUG, _http.v2_request(self._config, ep.SLUG, params, method)
        )
        return _http.to_page(body, ep.SLUG, items_key or ep.ITEMS_KEY)

    def _walk(
        self,
        params: Dict[str, Any],
        *,
        max_items: Optional[int],
        max_pages: Optional[int],
        method: str,
        items_key: Optional[str] = None,
        carry: Sequence[str] = (),
    ) -> Iterator[Dict[str, Any]]:
        """Yield rows across pages until the cursor runs out.

        Each extra page is a billable request, so ``max_items`` / ``max_pages``
        are the way to bound the spend of a broad walk.
        """
        if max_items is not None and max_items <= 0:
            return
        keep = tuple(_UNLOCKED) + tuple(carry)
        carried = {k: params[k] for k in keep if params.get(k) is not None}
        taken, pages, seen_cursors = 0, 0, set()
        while True:
            page = self._page(params, method, items_key)
            pages += 1
            rows, hit_limit = _http.truncate(page.items, max_items, taken)
            for row in rows:
                yield row
            taken += len(rows)
            if hit_limit or not page.has_more:
                return
            if max_pages is not None and pages >= max_pages:
                return
            cursor = page.next_cursor
            if cursor in seen_cursors:
                # A repeated cursor would loop forever; stop rather than pay
                # for the same page over and over.
                return
            seen_cursors.add(cursor)
            params = dict(carried, cursor=cursor)

    # ── bulk jobs ─────────────────────────────────────────────────────────
    def _poll(self, job_id: str) -> Dict[str, Any]:
        return self._send(f"jobs/{job_id}", _http.job_request(self._config, job_id))

    def job(self, job_id: str) -> Job:
        """Re-attach to a job submitted earlier, by id, and poll it once.

        Jobs expire, and one submitted under a different API key is not
        visible, so a stale id raises :class:`NotFoundError`.
        """
        return Job({"job": {"job_id": job_id}}, self._poll).refresh()

    def reviews_page(
        self,
        url: Optional[str] = None,
        *,
        sort_by: Optional[str] = None,
        rating_filter: Optional[int] = None,
        verified_only: Optional[bool] = None,
        photos_only: Optional[bool] = None,
        judgments: Optional[bool] = None,
        label: Optional[str] = None,
        reports: Optional[str] = None,
        cursor: Optional[str] = None,
        use_proxy: Optional[bool] = None,
        raw_data: Optional[bool] = None,
        method: str = "POST",
    ) -> Page:
        """One page from ``target-reviews`` - 50 rows, envelope included.

        The envelope is on :class:`Page`, so you can hold the cursor
        yourself and resume later.

        Args:
            url: A Target product URL, or a bare TCIN. Required unless ``cursor`` is given.
            sort_by: How to order the reviews.
                One of :data:`SORT_BY_VALUES` -- most_recent, helpfulness_desc, highest_rating, lowest_rating.
            rating_filter: Keep only reviews at this star rating, 1 to 5.
            verified_only: Only verified purchases. Off by default.
            photos_only: Only reviews with photos. Off by default.
            judgments: Run the content judgments that populate ``labels``.
                    On by default.
            label: A label echoed back on the rows, for tagging a batch of
                    requests as yours.
            reports: Ask for an aggregate report alongside the reviews.
            cursor: ``next_cursor`` from the previous page.
        """
        p.require(url, cursor, "reviews_page")
        return self._page(
            p.build(
                url,
                sort_by,
                rating_filter,
                verified_only,
                photos_only,
                judgments,
                label,
                reports,
                cursor,
                use_proxy,
                raw_data,
            ),
            method,
        )

    def iter_reviews(
        self,
        url: Any,
        *,
        sort_by: Optional[str] = None,
        rating_filter: Optional[int] = None,
        verified_only: Optional[bool] = None,
        photos_only: Optional[bool] = None,
        judgments: Optional[bool] = None,
        label: Optional[str] = None,
        reports: Optional[str] = None,
        max_items: Optional[int] = None,
        max_pages: Optional[int] = None,
        use_proxy: Optional[bool] = None,
        method: str = "POST",
    ) -> Iterator[Dict[str, Any]]:
        """Walk ``target-reviews``, yielding one row at a time.

        Streaming, so you can stop early and stop paying. Bound it with
        ``max_items`` or ``max_pages``: every page is a billable
        request.

        Args:
            url: A Target product URL, or a bare TCIN.
            sort_by: How to order the reviews.
                One of :data:`SORT_BY_VALUES` -- most_recent, helpfulness_desc, highest_rating, lowest_rating.
            rating_filter: Keep only reviews at this star rating, 1 to 5.
            verified_only: Only verified purchases. Off by default.
            photos_only: Only reviews with photos. Off by default.
            judgments: Run the content judgments that populate ``labels``.
                    On by default.
            label: A label echoed back on the rows, for tagging a batch of
                    requests as yours.
            reports: Ask for an aggregate report alongside the reviews.
            max_items: Stop after this many rows. Each page is a billable
                request, so this is the main control on what a walk costs.
            max_pages: Stop after this many requests.
        """
        return self._walk(
            p.build(
                url,
                sort_by,
                rating_filter,
                verified_only,
                photos_only,
                judgments,
                label,
                reports,
                None,
                use_proxy,
            ),
            max_items=max_items,
            max_pages=max_pages,
            method=method,
        )

    def reviews(
        self,
        url: Any,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]:
        """:meth:`iter_reviews` collected into a list."""
        return list(self.iter_reviews(url, **kwargs))

    def summary(
        self,
        url: Any,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Read ``summary`` out of the response envelope.

        The product's whole review picture in one read:
        ``average_rating``, ``rating_distribution``, ``total_reviews``,
        ``total_ratings``, ``positive_percentage``,
        ``recommended_percentage``, ``incentivized_count`` and the image
        and video counts. Usually cheaper than walking reviews to compute
        any of it.

        One request. This payload sits in the envelope beside the rows and
        never paginates, so there is nothing to walk.
        """
        page = self.reviews_page(url, **kwargs)
        return page.data.get("summary") or {}

    def bulk(
        self,
        urls: Union[Any, Sequence[Any]],
        *,
        sort_by: Optional[str] = None,
        rating_filter: Optional[int] = None,
        verified_only: Optional[bool] = None,
        photos_only: Optional[bool] = None,
        judgments: Optional[bool] = None,
        label: Optional[str] = None,
        reports: Optional[str] = None,
        max_items: Optional[int] = None,
        use_proxy: Optional[bool] = None,
        idempotency_key: Optional[str] = None,
    ) -> Job:
        """Submit many inputs as one background job.

        Where :meth:`reviews` runs one scrape inside the HTTP request,
        this queues the work and hands back a
        :class:`~scrapier_target_reviews.jobs.Job` to poll - the right
        shape for hundreds of inputs.

        ::

            job = client.bulk([...], max_items=1000)
            rows = job.wait(timeout=1800)

        Args:
            urls: One input or a sequence of them.
            max_items: Rows per input, up to 10,000.
            idempotency_key: Sent as an ``Idempotency-Key`` header for
                first-party callers that honour it. Measured against
                ``proxy.scrapier.io`` it makes no difference, because
                dedupe there is already keyed on the parameters.

        Submits are deduplicated server-side on the request's own
        parameters, so an identical request returns the job the first
        one created - **including when that job failed**. Vary a
        parameter to force a fresh attempt.
        """
        body = self._send(
            ep.SLUG,
            _http.v1_request(
                self._config,
                ep.SLUG,
                p.bulk_build(
                    urls,
                    sort_by,
                    rating_filter,
                    verified_only,
                    photos_only,
                    judgments,
                    label,
                    reports,
                    max_items,
                    use_proxy,
                ),
                idempotency_key,
            ),
        )
        return Job(body, self._poll)
