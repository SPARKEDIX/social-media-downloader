"""
Snedle Downloader API - Pure Python Service
Extracts video/audio from any social media link using yt-dlp
Returns direct download URLs via a media proxy
Uses rotating proxies to avoid IP blocking on YouTube/TikTok/Instagram
"""

import os
import sys
import time
import random
import secrets
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturesTimeoutError
from typing import Optional
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel
import yt_dlp
import requests

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Snedle Downloader API", version="1.0.0")

# Will be set at runtime via input() or env vars
BASE_URL = None
SERVER_PORT = None


class ExtractRequest(BaseModel):
    url: str


class ExtractResponse(BaseModel):
    platform: str
    title: str
    thumbnail: Optional[str] = None
    duration: Optional[str] = None
    formats: list = []
    direct_url: Optional[str] = None
    download_url: Optional[str] = None


# Maps short token -> proxy URL used during extraction.
# YouTube/TikTok direct media URLs are tied to the IP that extracted them,
# so /api/media must reuse the exact same proxy for those.
PROXY_STORE = {}
MAX_STORED_PROXIES = 500


def store_proxy(proxy: Optional[str]) -> str:
    token = secrets.token_urlsafe(8)
    if len(PROXY_STORE) >= MAX_STORED_PROXIES:
        PROXY_STORE.pop(next(iter(PROXY_STORE)))
    PROXY_STORE[token] = proxy or ""
    return token

# -------------------------------------------------------------------------
# Proxy rotation list - fetched from ProxyScrape (free public proxies)
# These are rotated on every request to avoid IP blocking by YouTube/TikTok/etc.
# -------------------------------------------------------------------------
PROXY_LIST = [
    "http://38.103.250.204:8080",
    "http://45.195.105.20:8080",
    "http://167.99.3.26:6422",
    "http://203.19.38.114:1080",
    "http://80.87.193.111:12345",
    "http://42.114.227.241:3128",
    "http://161.22.33.195:999",
    "http://49.48.105.117:8080",
    "http://103.139.212.87:7890",
    "http://167.99.3.26:6205",
    "http://103.155.199.101:8080",
    "http://125.25.167.202:80",
    "http://85.117.62.70:8080",
    "http://203.190.113.88:8079",
    "http://119.159.233.2:8080",
    "http://49.48.88.132:8080",
    "http://161.246.52.57:3128",
    "http://196.251.210.99:8081",
    "http://113.53.29.144:80",
    "http://103.213.131.185:8080",
    "http://113.53.29.159:80",
    "http://113.192.30.27:7777",
    "http://182.52.113.71:80",
    "http://159.65.230.46:8888",
    "http://103.161.130.167:8080",
    "http://45.198.8.222:8080",
    "http://45.174.168.52:3128",
    "http://165.101.25.186:8080",
    "http://38.19.238.36:999",
    "http://102.244.78.61:8082",
    "http://1.20.178.251:443",
    "http://167.99.3.26:5997",
    "http://180.190.25.55:8082",
    "http://103.124.226.80:3128",
    "http://219.93.101.62:80",
    "http://179.253.66.78:3128",
    "http://118.172.43.253:80",
    "http://121.101.130.107:8081",
    "http://209.61.77.50:999",
    "http://103.170.172.137:8080",
    "http://27.49.232.48:8095",
    "http://92.39.129.50:1256",
    "http://23.95.91.167:80",
    "http://3.15.232.72:3128",
    "http://102.0.25.184:8080",
    "http://151.243.153.157:8118",
    "http://201.77.108.25:999",
    "http://103.172.70.177:8090",
    "http://210.8.69.106:808",
    "http://160.19.19.127:8080",
    "http://77.42.95.221:8888",
    "http://185.82.98.18:8080",
    "http://121.241.64.115:8080",
    "http://124.83.126.61:8085",
    "http://192.147.114.177:8080",
    "http://38.94.73.14:999",
    "http://45.198.10.169:9191",
    "http://160.19.145.101:3127",
    "http://107.6.73.194:3128",
    "http://88.247.171.120:8080",
    "http://157.10.97.119:8080",
    "http://181.119.84.221:8080",
    "http://182.52.149.42:443",
    "http://154.208.58.97:8081",
    "http://38.80.12.142:999",
    "http://167.99.3.26:5822",
    "http://160.19.206.28:8080",
    "http://206.135.80.94:999",
    "http://36.92.199.158:8080",
    "http://103.176.99.46:8080",
    "http://175.106.15.189:8989",
    "http://94.183.6.226:9090",
    "http://149.129.255.179:10443",
    "http://103.213.131.167:8080",
    "http://45.198.10.169:9191",
    "http://160.19.145.101:3127",
    "http://107.6.73.194:3128",
    "http://88.247.171.120:8080",
    "http://157.10.97.119:8080",
    "http://181.119.84.221:8080",
    "http://182.52.149.42:443",
    "http://154.208.58.97:8081",
    "http://38.80.12.142:999",
    "http://167.99.3.26:5822",
    "http://160.19.206.28:8080",
    "http://206.135.80.94:999",
    "http://36.92.199.158:8080",
    "http://103.176.99.46:8080",
    "http://175.106.15.189:8989",
    "http://94.183.6.226:9090",
    "http://149.129.255.179:10443",
    "http://103.213.131.167:8080",
    "http://45.198.10.169:9191",
    "http://160.19.145.101:3127",
    "http://107.6.73.194:3128",
    "http://88.247.171.120:8080",
    "http://157.10.97.119:8080",
    "http://181.119.84.221:8080",
    "http://182.52.149.42:443",
    "http://154.208.58.97:8081",
    "http://38.80.12.142:999",
    "http://167.99.3.26:5822",
    "http://160.19.206.28:8080",
    "http://206.135.80.94:999",
    "http://36.92.199.158:8080",
    "http://103.176.99.46:8080",
    "http://175.106.15.189:8989",
    "http://94.183.6.226:9090",
    "http://149.129.255.179:10443",
    "http://103.213.131.167:8080",
    "http://45.198.10.169:9191",
    "http://160.19.145.101:3127",
    "http://107.6.73.194:3128",
    "http://88.247.171.120:8080",
    "http://157.10.97.119:8080",
    "http://181.119.84.221:8080",
    "http://182.52.149.42:443",
    "http://154.208.58.97:8081",
    "http://38.80.12.142:999",
    "http://167.99.3.26:5822",
    "http://160.19.206.28:8080",
    "http://206.135.80.94:999",
    "http://36.92.199.158:8080",
    "http://103.176.99.46:8080",
]


_proxy_refresh_lock = threading.Lock()
_last_proxy_refresh = 0.0


def refresh_proxies(force: bool = False):
    """Refresh PROXY_LIST from ProxyScrape; keeps hardcoded list as fallback."""
    global PROXY_LIST, _last_proxy_refresh
    now = time.time()
    if not force and now - _last_proxy_refresh < 600:
        return
    if not _proxy_refresh_lock.acquire(blocking=False):
        return
    try:
        if not force and time.time() - _last_proxy_refresh < 600:
            return
        _last_proxy_refresh = time.time()
        r = requests.get(
            "https://api.proxyscrape.com/v4/free-proxy-list/get"
            "?request=display_proxies&proxy_format=protocolipport&format=text&protocol=http",
            timeout=10,
        )
        if r.status_code == 200:
            fresh = []
            for line in r.text.splitlines():
                line = line.strip()
                if line.startswith("http://") and ":" in line and line not in fresh:
                    fresh.append(line)
            if len(fresh) >= 10:
                PROXY_LIST = fresh[:500]
                logger.info(f"Loaded {len(PROXY_LIST)} fresh proxies")
    except Exception as e:
        logger.warning(f"proxy list refresh failed: {e}")
    finally:
        _proxy_refresh_lock.release()


def get_random_proxy():
    """Return a random proxy URL from the rotation list."""
    if PROXY_LIST:
        return random.choice(PROXY_LIST)
    return None


def extract_platform(url: str) -> str:
    """Detect which platform the link belongs to."""
    url_lower = url.lower()
    if "youtube.com" in url_lower or "youtu.be" in url_lower:
        return "youtube"
    if "tiktok.com" in url_lower or "vm.tiktok.com" in url_lower:
        return "tiktok"
    if "instagram.com" in url_lower:
        return "instagram"
    if "facebook.com" in url_lower or "fb.watch" in url_lower:
        return "facebook"
    if "twitter.com" in url_lower or "x.com" in url_lower:
        return "twitter"
    if "vimeo.com" in url_lower:
        return "vimeo"
    if "dailymotion.com" in url_lower:
        return "dailymotion"
    if "pinterest.com" in url_lower:
        return "pinterest"
    if "reddit.com" in url_lower:
        return "reddit"
    if "twitch.tv" in url_lower:
        return "twitch"
    if "linkedin.com" in url_lower:
        return "linkedin"
    if "snapchat.com" in url_lower:
        return "snapchat"
    if "threads.net" in url_lower:
        return "threads"
    if "telegram" in url_lower or "t.me" in url_lower:
        return "telegram"
    return "generic"


@app.get("/", response_class=HTMLResponse)
async def home():
    """Main UI page with API documentation."""
    html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Snedle Downloader API</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }}
        .container {{
            max-width: 800px;
            margin: 0 auto;
            background: white;
            border-radius: 12px;
            padding: 40px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
        }}
        h1 {{
            color: #333;
            margin-bottom: 10px;
            font-size: 28px;
        }}
        .subtitle {{
            color: #666;
            margin-bottom: 30px;
            font-size: 16px;
        }}
        .section {{
            margin-bottom: 30px;
            border-bottom: 1px solid #eee;
            padding-bottom: 20px;
        }}
        .section:last-child {{
            border-bottom: none;
        }}
        .section h2 {{
            font-size: 18px;
            color: #667eea;
            margin-bottom: 15px;
        }}
        .endpoint {{
            background: #f8f9fa;
            border-radius: 6px;
            padding: 15px;
            margin-bottom: 10px;
            font-family: monospace;
            font-size: 13px;
        }}
        .method {{
            display: inline-block;
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 600;
            margin-right: 8px;
        }}
        .method.post {{ background: #28a745; color: white; }}
        .method.get {{ background: #17a2b8; color: white; }}
        .url {{ color: #d63384; }}
        .example-box {{
            background: #2d3748;
            color: #e2e8f0;
            border-radius: 6px;
            padding: 15px;
            margin-top: 10px;
            font-family: monospace;
            font-size: 13px;
            overflow-x: auto;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🎬 Snedle Downloader API</h1>
        <p class="subtitle">Extract and download videos from any social media platform</p>

        <div class="section">
            <h2>📍 Base URL</h2>
            <div style="font-family: monospace; font-size: 16px; color: #667eea; background: #f8f9fa; padding: 10px; border-radius: 6px;">{BASE_URL}</div>
        </div>

        <div class="section">
            <h2>🔗 Endpoints</h2>

            <div class="endpoint">
                <span class="method post">POST</span>
                <span class="url">{BASE_URL}/extract</span>
                <p style="margin-top: 8px; font-size: 13px; color: #666;">Extract video info from any public link</p>
                <div class="example-box">curl -X POST {{BASE_URL}}/extract \\
  -H "Content-Type: application/json" \\
  -d '{{"url": "https://youtu.be/xxxxxx"}}'</div>
            </div>

            <div class="endpoint">
                <span class="method get">GET</span>
                <span class="url">{BASE_URL}/api/media?url={{encoded_url}}</span>
                <p style="margin-top: 8px; font-size: 13px; color: #666;">Stream/download media through proxy</p>
                <div class="example-box">curl -o video.mp4 "{{BASE_URL}}/api/media?url={{encoded_url}}"</div>
            </div>

            <div class="endpoint">
                <span class="method get">GET</span>
                <span class="url">{BASE_URL}/health</span>
                <p style="margin-top: 8px; font-size: 13px; color: #666;">Check if API is running</p>
            </div>
        </div>

        <div class="section">
            <h2>🎯 Supported Platforms</h2>
            <p style="color: #555; font-size: 14px;">YouTube, TikTok, Instagram, Facebook, Twitter/X, Vimeo, Dailymotion, Pinterest, Reddit, Twitch, LinkedIn, Snapchat, Threads, Telegram</p>
        </div>

        <div class="section">
            <h2>🛡️ Proxy Rotation</h2>
            <p style="color: #555; font-size: 14px;">Every request is routed through a rotating proxy to avoid IP blocking on YouTube/TikTok/Instagram.</p>
        </div>
    </div>
</body>
</html>
    """
    return HTMLResponse(content=html)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "snedle-downloader"}


def _extract_with_proxy(url: str, proxy: Optional[str]):
    """Run yt-dlp extraction, optionally through a proxy."""
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 8,
        "extractor_retries": 0,
        "retries": 0,
        "fragment_retries": 0,
    }
    if proxy:
        ydl_opts["proxy"] = proxy
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        return ydl.extract_info(url, download=False)


@app.post("/extract")
async def extract(req: ExtractRequest):
    """
    Extract video/audio info from any public social media link.
    Uses rotating proxies to avoid IP blocking.
    """
    url = req.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="url is required")

    refresh_proxies()
    # Race 5 random proxies + direct in parallel; first successful extraction wins
    candidates = random.sample(PROXY_LIST, min(5, len(PROXY_LIST))) if PROXY_LIST else []
    candidates.append(None)

    info = None
    used_proxy = None
    last_error = None
    executor = ThreadPoolExecutor(max_workers=len(candidates))
    futures = {executor.submit(_extract_with_proxy, url, p): p for p in candidates}
    try:
        for fut in as_completed(futures, timeout=45):
            proxy = futures[fut]
            try:
                info = fut.result()
                used_proxy = proxy
                break
            except Exception as e:
                last_error = e
                logger.warning(f"Extract attempt failed via {proxy or 'direct'}: {e}")
    except FuturesTimeoutError:
        last_error = last_error or Exception("extraction timed out")
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    if info is None:
        raise HTTPException(status_code=422, detail=str(last_error))

    platform = extract_platform(url)
    formats = []
    best_video_url = None
    best_audio_url = None

    for f in info.get("formats", []):
        format_id = f.get("format_id", "")
        if format_id.startswith("sb"):
            continue  # skip storyboard images

        ext = f.get("ext") or ""
        vcodec = f.get("vcodec") or ""
        acodec = f.get("acodec") or ""
        height = f.get("height") or 0
        tbr = f.get("tbr") or 0

        fmt = {
            "format_id": format_id,
            "ext": ext,
            "quality": f.get("format_note"),
            "filesize": f.get("filesize"),
            "vcodec": vcodec,
            "acodec": acodec,
            "url": f.get("url"),
        }
        formats.append(fmt)

        if vcodec != "none" and vcodec != "":
            if best_video_url is None or (height > 0 and tbr > 0):
                best_video_url = f.get("url")

        if acodec != "none" and acodec != "" and vcodec == "none":
            if best_audio_url is None or ext in ("m4a", "mp4"):
                best_audio_url = f.get("url")

    direct_url = best_video_url or best_audio_url

    if not direct_url:
        for f in info.get("formats", []):
            fid = f.get("format_id", "")
            if f.get("url") and not fid.startswith("sb"):
                direct_url = f.get("url")
                break

    if direct_url:
        encoded_url = quote(direct_url, safe="")
        encoded_ref = quote(BASE_URL, safe="")
        token = store_proxy(used_proxy)
        proxy_url = f"/api/media?url={encoded_url}&ref={encoded_ref}&px={token}"
    else:
        proxy_url = None

    return ExtractResponse(
        platform=platform,
        title=info.get("title", "Unknown"),
        thumbnail=info.get("thumbnail"),
        duration=str(info.get("duration", "")) if info.get("duration") else None,
        formats=formats[:10],
        direct_url=direct_url,
        download_url=proxy_url,
    )


@app.get("/api/media")
async def media_proxy(url: str, ref: Optional[str] = None, px: Optional[str] = None):
    """
    Proxy media stream from upstream URL.
    Bypasses hotlink protection by sending proper headers.
    Reuses the proxy that extracted the link (or picks a random one).
    """
    if not url:
        raise HTTPException(status_code=400, detail="missing url parameter")

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "*/*",
    }
    if ref:
        headers["Referer"] = ref

    refresh_proxies()
    # Direct first (fastest); signed CDN links usually don't require the same IP.
    # Then the extraction proxy, then random proxies as a last resort.
    attempts = [None]
    if px and px in PROXY_STORE and PROXY_STORE[px]:
        attempts.append(PROXY_STORE[px])
    if PROXY_LIST:
        attempts.extend(random.sample(PROXY_LIST, min(3, len(PROXY_LIST))))

    resp = None
    last_error = None
    for proxy in attempts:
        proxies = {"http": proxy, "https": proxy} if proxy else None
        try:
            r = requests.get(url, headers=headers, stream=True, timeout=(6, 60), proxies=proxies)
            if r.status_code >= 400:
                last_error = f"upstream HTTP {r.status_code}"
                r.close()
                continue
            resp = r
            break
        except Exception as e:
            last_error = str(e)
            logger.warning(f"media fetch failed via {proxy or 'direct'}: {e}")

    if resp is None:
        logger.error(f"media proxy error: {last_error}")
        raise HTTPException(status_code=502, detail="upstream fetch failed")

    return StreamingResponse(
        resp.iter_content(chunk_size=8192),
        media_type=resp.headers.get("Content-Type", "application/octet-stream"),
        headers={
            "Content-Disposition": resp.headers.get("Content-Disposition", "inline"),
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Range",
        },
    )


if __name__ == "__main__":
    import uvicorn

    print("\n" + "=" * 50)
    print("SNEDLE DOWNLOADER SETUP")
    print("=" * 50)

    port_input = input("Enter port number (default 8000): ").strip()
    SERVER_PORT = int(port_input) if port_input else int(os.environ.get("SERVER_PORT", 8000))

    default_url = f"http://localhost:{SERVER_PORT}"
    base_url = input(f"Enter base URL (default {default_url}): ").strip()
    BASE_URL = base_url if base_url else default_url

    print("\n" + "=" * 60)
    print("SNEDLE DOWNLOADER API - READY")
    print("=" * 60)
    print(f"Base URL: {BASE_URL}")
    print("API Key: Not required (public API)")
    print("=" * 60)
    print("Endpoints:")
    print(f"  GET  {BASE_URL}/health")
    print(f"  POST {BASE_URL}/extract")
    print(f"  GET  {BASE_URL}/api/media?url=<encoded_url>")
    print("=" * 60)
    print(f"Open {BASE_URL} in your browser to see the UI")
    print("=" * 60 + "\n")

    threading.Thread(target=refresh_proxies, kwargs={"force": True}, daemon=True).start()

    uvicorn.run(app, host="0.0.0.0", port=SERVER_PORT)