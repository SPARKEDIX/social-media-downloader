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
# Sources ordered by observed reliability; low-quality/dead sources removed.
PROXY_SOURCES = [
    ("https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&proxy_format=protocolipport&format=text&protocol=http", "text"),
    ("https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&proxy_format=protocolipport&format=text&protocol=https", "text"),
    ("https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&timeout=10000&country=all&ssl=all&anonymity=all", "text"),
    ("https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.txt", "text"),
    ("https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt", "text"),
    ("https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt", "text"),
    ("https://proxylist.geonode.com/api/proxy-list?limit=500&page=1&sort_by=lastChecked&sort_type=desc&protocols=http%2Chttps", "json"),
    ("https://raw.githubusercontent.com/zloi-user/hideip.me/main/http.txt", "text"),
]

# Lightweight URL used to verify that a proxy actually reaches YouTube.
VALIDATION_URL = "https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=jNQXAC9IVRw&format=json"
VALIDATION_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
VALIDATION_BATCH_SIZE = 40
VALIDATION_TIMEOUT = (5, 5)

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
        self._working = []
        self._stored = {}
        self._lock = threading.Lock()
        self._working_lock = threading.Lock()
        self._generation = 0
        self._last_refresh = 0.0
        self._thread = None
        self._start_lock = threading.Lock()

    @property
    def proxies(self):
        return self._proxies

    @property
    def count(self) -> int:
        return len(self._proxies)

    @property
    def working_count(self) -> int:
        with self._working_lock:
            return len(self._working)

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
                self._generation += 1
                with self._working_lock:
                    self._working = []         # old validated proxies dropped too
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

    def _check_proxy(self, proxy: str) -> bool:
        try:
            r = requests.get(
                VALIDATION_URL,
                headers=VALIDATION_HEADERS,
                proxies={"http": proxy, "https": proxy},
                timeout=VALIDATION_TIMEOUT,
            )
            ok = r.status_code == 200
            r.close()
            return ok
        except Exception:
            return False

    def _validate_until(self, deadline: float, generation: int):
        """Test candidate proxies against YouTube until deadline; keep working ones."""
        candidates = list(self._proxies)
        random.shuffle(candidates)
        i = 0
        while i < len(candidates) and time.time() < deadline and generation == self._generation:
            batch = candidates[i : i + VALIDATION_BATCH_SIZE]
            i += VALIDATION_BATCH_SIZE
            with ThreadPoolExecutor(max_workers=len(batch)) as ex:
                futs = {ex.submit(self._check_proxy, p): p for p in batch}
                for fut in as_completed(futs):
                    try:
                        ok = fut.result()
                    except Exception:
                        ok = False
                    if ok and generation == self._generation:
                        with self._working_lock:
                            if generation == self._generation and futs[fut] not in self._working:
                                self._working.append(futs[fut])
            if self.working_count:
                logger.info(
                    "Proxy validation: %d tested, %d working so far",
                    min(i, len(candidates)), self.working_count,
                )

    def _loop(self):
        while True:
            started = time.time()
            try:
                self.refresh(force=True)
                gen = self._generation
                # Spend remaining cycle time validating proxies against YouTube
                self._validate_until(started + self.refresh_interval - 1, gen)
            except Exception as e:
                logger.warning("proxy refresh loop error: %s", e)
            elapsed = time.time() - started
            if elapsed < self.refresh_interval:
                time.sleep(self.refresh_interval - elapsed)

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
        sample = self.sample(1)
        return sample[0] if sample else None

    def sample(self, n: int) -> list:
        """Prefer validated working proxies; fill remainder from fresh candidates."""
        with self._working_lock:
            working = list(self._working)
        if len(working) >= n:
            return random.sample(working, n)
        chosen = list(working)
        chosen_set = set(chosen)
        pool = [p for p in self._proxies if p not in chosen_set]
        need = n - len(chosen)
        if pool and need > 0:
            chosen.extend(random.sample(pool, min(need, len(pool))))
        return chosen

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
