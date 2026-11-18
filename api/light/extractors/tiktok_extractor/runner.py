"""Fallback chain: try each engine in order, return first success."""
from __future__ import annotations
import logging
from typing import Optional

from .schema import TikTokMetadata
from .normalizer import resolve

logger = logging.getLogger(__name__)


def run(url: str,
        cookies_file: Optional[str] = None,
        sleep_requests: float = 0.0,
        engines: list[str] | None = None,
        proxy: Optional[str] = None) -> TikTokMetadata:
    """
    Run extraction with fallback chain.
    engines: list of engine names to try in order.
             Defaults to ['yt-dlp'].
    proxy: optional HTTP(S) proxy URL passed to every engine (datacenter IPs are
           blocked by TikTok — a residential proxy is required in production).
    """
    if engines is None:
        engines = ['embed', 'yt-dlp', 'oembed']

    canonical = resolve(url, proxy=proxy)
    logger.info(f"canonical URL: {canonical}")

    last_exc: Exception | None = None
    partial_result: TikTokMetadata | None = None

    for engine in engines:
        try:
            if engine == 'yt-dlp':
                from .engine_ytdlp import extract
                result = extract(canonical,
                                 cookies_file=cookies_file,
                                 sleep_requests=sleep_requests,
                                 proxy=proxy)
            elif engine == 'oembed':
                from .engine_oembed import extract
                result = extract(canonical, proxy=proxy)
            elif engine == 'embed':
                from .engine_embed import extract
                result = extract(canonical, proxy=proxy)
            else:
                raise NotImplementedError(f"Engine '{engine}' not implemented yet")

            has_metrics = any(
                getattr(result, k, None) is not None
                for k in ('view', 'like', 'comment', 'share')
            )
            if has_metrics:
                logger.info(f"[{engine}] success: id={result.id}")
                return result

            partial_result = partial_result or result
            logger.warning(f"[{engine}] returned metadata without engagement metrics; continuing fallback")
        except Exception as exc:
            logger.warning(f"[{engine}] failed: {exc}")
            last_exc = exc

    if partial_result is not None:
        return partial_result

    raise RuntimeError(
        f"All engines failed for {canonical}. Last error: {last_exc}"
    )
