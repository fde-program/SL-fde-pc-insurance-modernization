"""Embed every claim's records ahead of time, slowly enough for the gateway's rate limit.

Usage:
    uv run python -m scripts.embed_claims

Run it before a demo, so the first question on a claim is searched by meaning straight
away. Records already in the cache are skipped, and a stopped run carries on where it left
off. Needs the FDE gateway key in .env. Prints claim numbers, counts and cost only.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable

from app.config import Settings
from app.env_file import load_env_file
from app.modernization.bedrock import BedrockUnavailable, TitanEmbedder
from app.modernization.claim_search import ClaimSearch, Embedder
from app.repositories import Repositories
from app.seed import seed_database

PAUSE_SECONDS = 4.0


def embed_claims(
    settings: Settings,
    embedder: Embedder,
    *,
    wait: Callable[[float], None] = time.sleep,
    pause_seconds: float = PAUSE_SECONDS,
) -> bool:
    """Prepare every claim in the local database. False if the gateway stopped it."""
    if settings.seed_on_start:  # As the app does; a database that is already seeded is kept.
        seed_database(settings.database_path)
    repositories = Repositories(settings.database_path)
    search = ClaimSearch(
        repositories,
        cache_path=settings.database_path.with_name("embeddings.db"),
        embedder=embedder,
    )
    embedded, cost = 0, 0.0
    for number in sorted(row["claim_number"] for row in repositories.list_claims("", "")):
        try:
            done = search.prepare(number, wait=wait, pause_seconds=pause_seconds)
        except BedrockUnavailable as exc:
            print(f"{number}: stopped, reason={exc.reason}. Run again to carry on.", flush=True)
            return False
        embedded += done.embedded
        cost += done.cost_usd
        print(
            f"{number}: {done.embedded} embedded, {done.already_cached} already cached",
            flush=True,
        )
    print(f"Done: {embedded} embedded, cost_usd={cost:.6f}")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.parse_args()
    load_env_file()
    settings = Settings.from_env()
    if not settings.bedrock_enabled:
        sys.exit("No FDE gateway key is set in .env, so there is nothing to embed with.")
    if not embed_claims(settings, TitanEmbedder()):
        sys.exit(1)


if __name__ == "__main__":
    main()
