"""
Snedle Downloader API - Pure Python Service
Extracts video/audio from any social media link using yt-dlp
Returns direct download URLs via a media proxy
"""

import os
import sys
import logging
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


def get_config():
    """Get port and base URL from user input or env vars"""
    global BASE_URL, SERVER_PORT

    # Port input
    port_input = input("Enter port number (default 8000): ").strip()
    if port_input:
        SERVER_PORT = int(port_input)
    else:
        env_port = os.environ.get("SERVER_PORT")
        SERVER_PORT = int(env_port) if env_port else 8000

    # Base URL input
    default_url = f"http://localhost:{SERVER_PORT}"
    base_url = input(f"Enter base URL (default {default_url}): ").strip()
    if base_url:
        BASE_URL = base_url
    else:
        env_base = os.environ.get("BASE_URL")
        BASE_URL = env_base if env_base else default_url


class ExtractRequest(BaseModel):
    url: str


class ExtractResponse(BaseModel):
    platform: str
    title: str
    thumbnail: Optional[str] = None
    duration: Optional[str] = None
    formats: list
    direct_url: Optional[str] = None
    download_url: str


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
    </div>
</body>
</html>
    """
    return HTMLResponse(content=html)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "snedle-downloader"}


@app.post("/extract")
async def extract(req: ExtractRequest):
    """
    Extract video/audio info from any public social media link.
    """
    url = req.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="url is required")

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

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

        # Best video format (has video codec, not storyboard)
        if vcodec != "none" and vcodec != "":
            if best_video_url is None or (height > 0 and tbr > 0):
                best_video_url = f.get("url")

        # Best audio format (has audio codec, no video)
        if acodec != "none" and acodec != "" and vcodec == "none":
            if best_audio_url is None or ext in ("m4a", "mp4"):
                best_audio_url = f.get("url")

    direct_url = best_video_url or best_audio_url

    if not direct_url:
        # Fallback: any format with a URL that isn't a storyboard
        for f in info.get("formats", []):
            fid = f.get("format_id", "")
            if f.get("url") and not fid.startswith("sb"):
                direct_url = f.get("url")
                break

    # Build proxy URL for media streaming through our server
    if direct_url:
        encoded_url = quote(direct_url, safe="")
        encoded_ref = quote(BASE_URL, safe="")
        proxy_url = f"/api/media?url={encoded_url}&ref={encoded_ref}"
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
async def media_proxy(url: str, ref: Optional[str] = None):
    """
    Proxy media stream from upstream URL.
    Bypasses hotlink protection by sending proper headers.
    """
    if not url:
        raise HTTPException(status_code=400, detail="missing url parameter")

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "*/*",
    }
    if ref:
        headers["Referer"] = ref

    try:
        resp = requests.get(url, headers=headers, stream=True, timeout=60)
        return StreamingResponse(
            resp.iter_content(chunk_size=8192),
            media_type=resp.headers.get("Content-Type", "application/octet-stream"),
            headers={
                "Content-Disposition": resp.headers.get("Content-Disposition", "inline"),
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "Range",
            },
        )
    except Exception as e:
        logger.error(f"media proxy error: {e}")
        raise HTTPException(status_code=502, detail="upstream fetch failed")


if __name__ == "__main__":
    import uvicorn

    # Interactive input for port and base URL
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
    print("=" * 60)
    print("Endpoints:")
    print(f"  GET  {BASE_URL}/health")
    print(f"  POST {BASE_URL}/extract")
    print(f"  GET  {BASE_URL}/api/media?url=<encoded_url>")
    print("=" * 60)
    print(f"Open {BASE_URL} in your browser to see the UI")
    print("=" * 60 + "\n")

    uvicorn.run(app, host="0.0.0.0", port=SERVER_PORT)
