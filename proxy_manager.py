"""
Snedle Proxy Manager
====================
Standalone library for free-proxy aggregation and rotation.

- Fetches fresh proxy lists from multiple public sources in parallel.
- Refreshes every minute in a background daemon thread.
- On each successful refresh the old proxy list is replaced (dropped from
  memory) and previously stored extraction-proxy tokens are cleared.
- Provides sampling helpers and a small token map so the media proxy can
  reuse the exact proxy that extracted a link.

Usage:
    from proxy_manager import proxy_manager
    proxy_manager.start()
    proxy_manager.refresh()
    candidates = proxy_manager.sample(5)
    token = proxy_manager.store_proxy(used_proxy)
    stored = proxy_manager.get_stored_proxy(token)
"""

import re
import time
import random
import secrets
import logging
import threading
from typing import Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

logger = logging.getLogger(__name__)

DEFAULT_REFRESH_INTERVAL = 60
DEFAULT_MAX_PROXIES = 12000
DEFAULT_MAX_STORED = 500
MIN_EXPECTED_PROXIES = 50
FETCH_TIMEOUT = 10

# (url, kind) - kind is "text" or "json" (geonode-style API)
PROXY_SOURCES = [
    ("https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&proxy_format=protocolipport&format=text&protocol=http", "text"),
    ("https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&proxy_format=protocolipport&format=text&protocol=https", "text"),
    ("https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&timeout=10000&country=all&ssl=all&anonymity=all", "text"),
    ("https://api.proxyscrape.com/v2/?request=getproxies&protocol=https&timeout=10000&country=all&ssl=all&anonymity=all", "text"),
    ("https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.txt", "text"),
    ("https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt", "text"),
    ("https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt", "text"),
    ("https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt", "text"),
    ("https://www.proxy-list.download/api/v1/get?type=http", "text"),
    ("https://www.proxy-list.download/api/v1/get?type=https", "text"),
    ("https://proxylist.geonode.com/api/proxy-list?limit=500&page=1&sort_by=lastChecked&sort_type=desc&protocols=http%2Chttps", "json"),
    ("https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/http.txt", "text"),
    ("https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt", "text"),
    ("https://raw.githubusercontent.com/zloi-user/hideip.me/main/http.txt", "text"),
    ("https://raw.githubusercontent.com/zloi-user/hideip.me/main/https.txt", "text"),
]

IPPORT_RE = re.compile(r"((?:\d{1,3}\.){3}\d{1,3}):(\d{2,5})")


class ProxyManager:
    def __init__(
        self,
        sources=None,
        refresh_interval: int = DEFAULT_REFRESH_INTERVAL,
        max_proxies: int = DEFAULT_MAX_PROXIES,
        max_stored: int = DEFAULT_MAX_STORED,
    ):
        self.sources = list(sources or PROXY_SOURCES)
        self.refresh_interval = refresh_interval
        self.max_proxies = max_proxies
        self.max_stored = max_stored

        self._proxies = []
        self._stored = {}
        self._lock = threading.Lock()
        self._last_refresh = 0.0
        self._thread = None
        self._start_lock = threading.Lock()

    @property
    def proxies(self):
        return self._proxies

    @property
    def count(self) -> int:
        return len(self._proxies)

    def _parse_text_proxies(self, text: str) -> set:
        found = set()
        for line in text.splitlines():
            line = line.strip()
            if not line or "socks" in line.lower():
                continue
            m = IPPORT_RE.search(line)
            if m:
                found.add(f"http://{m.group(1)}:{m.group(2)}")
        return found

    def _fetch_source(self, url: str, kind: str) -> set:
        r = requests.get(url, timeout=FETCH_TIMEOUT, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        if kind == "json":
            found = set()
            for item in r.json().get("data", []):
                ip, port = item.get("ip"), item.get("port")
                if ip and port:
                    found.add(f"http://{ip}:{port}")
            return found
        return self._parse_text_proxies(r.text)

    def refresh(self, force: bool = False) -> bool:
        """Fetch fresh proxies; replace old list and clear old stored proxies."""
        if not force and self._proxies and time.time() - self._last_refresh < self.refresh_interval:
            return False
        if self._proxies:
            if not self._lock.acquire(blocking=False):
                return False
        else:
            if not self._lock.acquire(timeout=15):
                return False
        try:
            if not force and self._proxies and time.time() - self._last_refresh < self.refresh_interval:
                return False
            self._last_refresh = time.time()
            found = set()
            with ThreadPoolExecutor(max_workers=8) as ex:
                futs = {ex.submit(self._fetch_source, url, kind): url for url, kind in self.sources}
                for fut in as_completed(futs):
                    try:
                        found.update(fut.result())
                    except Exception as e:
                        logger.debug("proxy source failed %s: %s", futs[fut], e)
            if len(found) >= MIN_EXPECTED_PROXIES:
                fresh = list(found)
                random.shuffle(fresh)
                if len(fresh) > self.max_proxies:
                    fresh = fresh[: self.max_proxies]
                old_count = len(self._proxies)
                self._proxies = fresh          # old list dropped from memory
                self._stored.clear()           # old stored proxies removed
                logger.info(
                    "Proxy refresh: %d fresh proxies loaded (replaced %d); old proxies cleared",
                    len(fresh), old_count,
                )
                return True
            logger.warning(
                "Proxy refresh: only %d proxies collected; keeping previous list (%d)",
                len(found), len(self._proxies),
            )
            return False
        finally:
            self._lock.release()

    def _loop(self):
        while True:
            try:
                self.refresh(force=True)
            except Exception as e:
                logger.warning("proxy refresh loop error: %s", e)
            time.sleep(self.refresh_interval)

    def start(self):
        """Start the background refresh thread (idempotent)."""
        with self._start_lock:
            if self._thread and self._thread.is_alive():
                return
            self._thread = threading.Thread(
                target=self._loop, name="proxy-refresh", daemon=True
            )
            self._thread.start()

    def get_random(self) -> Optional[str]:
        return random.choice(self._proxies) if self._proxies else None

    def sample(self, n: int) -> list:
        if not self._proxies:
            return []
        return random.sample(self._proxies, min(n, len(self._proxies)))

    def store_proxy(self, proxy: Optional[str]) -> str:
        """Store extraction proxy under a short token; returns the token."""
        token = secrets.token_urlsafe(8)
        if len(self._stored) >= self.max_stored:
            self._stored.pop(next(iter(self._stored)))
        self._stored[token] = proxy or ""
        return token

    def get_stored_proxy(self, token: Optional[str]) -> Optional[str]:
        if not token:
            return None
        return self._stored.get(token) or None


# Shared singleton used by app.py
proxy_manager = ProxyManager()
