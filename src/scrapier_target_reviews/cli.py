"""Command-line front end: ``scrapier-target-reviews ...``.

Prints JSON on stdout and nothing else, so it composes with ``jq`` and
with shell pipelines.

The API key comes from ``$SCRAPIER_API_KEY`` or ``--api-key``.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, Iterable, Optional, Sequence

from ._endpoints import SORT_BY_VALUES
from ._version import __version__
from .client import TargetReviews
from .errors import APIError, ConfigurationError, ScrapierError

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_API = 3

#: Global options, and what they are when nobody passes them. Each is
#: declared with SUPPRESS so an unset flag writes nothing.
_GLOBAL_DEFAULTS = {
    "api_key": None,
    "base_url": None,
    "timeout": 150.0,
    "jsonl": False,
    "indent": 2,
}


def _add_global_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--api-key", default=argparse.SUPPRESS,
        help="Scrapier API key (default: $SCRAPIER_API_KEY)",
    )
    parser.add_argument("--base-url", default=argparse.SUPPRESS,
                        help="Override the API root")
    parser.add_argument(
        "--timeout", type=float, default=argparse.SUPPRESS,
        help="Read timeout, seconds",
    )
    parser.add_argument(
        "--jsonl", action="store_true", default=argparse.SUPPRESS,
        help="One JSON object per line",
    )
    parser.add_argument(
        "--indent", type=int, default=argparse.SUPPRESS,
        help="JSON indent (0 for compact)",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scrapier-target-reviews",
        description=(
            "Scrape Target product reviews, with incentivized and "
            "syndicated flags."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"scrapier-target-reviews {__version__}",
    )
    _add_global_options(parser)
    parser.add_argument(
        "url",
        help="A Target product URL, or a bare TCIN.",
    )
    parser.add_argument(
        "--sort-by", choices=SORT_BY_VALUES, metavar="VALUE",
        help="How to order the reviews.",
    )
    parser.add_argument(
        "--rating-filter", type=int,
        help="Keep only reviews at this star rating, 1 to 5.",
    )
    parser.add_argument(
        "--verified-only", dest="verified_only",
        action="store_const", const=True,
        help="Only verified purchases. Off by default.",
    )
    parser.add_argument(
        "--no-verified-only", dest="verified_only",
        action="store_const", const=False,
        help="Turn verified only off",
    )
    parser.add_argument(
        "--photos-only", dest="photos_only",
        action="store_const", const=True,
        help="Only reviews with photos. Off by default.",
    )
    parser.add_argument(
        "--no-photos-only", dest="photos_only",
        action="store_const", const=False,
        help="Turn photos only off",
    )
    parser.add_argument(
        "--judgments", dest="judgments",
        action="store_const", const=True,
        help=(
            "Run the content judgments that populate labels. On by "
            "default."
        ),
    )
    parser.add_argument(
        "--no-judgments", dest="judgments",
        action="store_const", const=False,
        help="Turn judgments off",
    )
    parser.add_argument(
        "--label",
        help=(
            "A label echoed back on the rows, for tagging a batch of "
            "requests as yours."
        ),
    )
    parser.add_argument(
        "--reports",
        help="Ask for an aggregate report alongside the reviews.",
    )
    parser.add_argument("--max-items", type=int,
                        help="Stop after this many rows")
    parser.add_argument("--max-pages", type=int,
                        help="Stop after this many requests")
    return parser


def _utf8_stdout() -> Any:
    """stdout, forced to UTF-8.

    Scraped text arrives in every script there is. On Windows a
    redirected stdout defaults to the ANSI codepage: the JSON would come
    out mojibake, or the write would fail outright. Reconfiguring is
    best-effort - a stream that does not support it is used as is.
    """
    stream = sys.stdout
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None:
        try:
            reconfigure(encoding="utf-8")
        except (ValueError, OSError):  # pragma: no cover - platform dependent
            pass
    return stream


def _dump(rows: Any, *, jsonl: bool, indent: int) -> None:
    out = _utf8_stdout()
    if jsonl and isinstance(rows, list):
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
        return
    out.write(json.dumps(rows, ensure_ascii=False, indent=indent or None) + "\n")


def _opts(args: argparse.Namespace, names: Iterable[str]) -> Dict[str, Any]:
    """Collect the options that were actually set.

    ``False`` is meaningful on this endpoint's switches, so it is kept
    while ``None`` is dropped.
    """
    out: Dict[str, Any] = {}
    for name in names:
        value = getattr(args, name, None)
        if value is not None:
            out[name] = value
    return out


_OPTIONS = (
    "sort_by",
    "rating_filter",
    "verified_only",
    "photos_only",
    "judgments",
    "label",
    "reports",
    "max_items",
    "max_pages",
)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point for the ``scrapier-target-reviews`` console script."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    for name, fallback in _GLOBAL_DEFAULTS.items():
        if not hasattr(args, name):
            setattr(args, name, fallback)

    try:
        with TargetReviews(
            args.api_key, base_url=args.base_url, timeout=args.timeout
        ) as client:
            rows = client.reviews(
                getattr(args, "url"),
                **_opts(args, _OPTIONS),
            )
    except ConfigurationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except APIError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_API
    except ScrapierError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_API
    except KeyboardInterrupt:  # pragma: no cover - interactive
        return 130

    _dump(rows, jsonl=args.jsonl, indent=args.indent)
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
