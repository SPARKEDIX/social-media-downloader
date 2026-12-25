"""
Snedle Downloader API - Pure Python Service
Extracts video/audio from any social media link using yt-dlp
Returns direct download URLs via a media proxy
"""

import os
import sys
import secrets
import logging
from typing import Optional
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import yt_dlp
import requests

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Snedle Downloader API", version="1.0.0")

# API Key - generated on startup if not provided via env var
API_KEY = os.environ.get("API_KEY") or secrets.token_urlsafe(32)

# Base URL - from env var, or auto-construct from SERVER_PORT
server_port = int(os.environ.get("SERVER_PORT", 8000))
BASE_URL = os.environ.get("BASE_URL") or f"http://localhost:{server_port}"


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


def verify_api_key(x_api_key: Optional[str] = Header(None)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Main UI page with API key and documentation."""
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
        .api-key-box {{
            background: #f8f9fa;
            border: 2px solid #667eea;
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 30px;
        }}
        .api-key-box label {{
            font-weight: 600;
            color: #333;
            margin-bottom: 8px;
            display: block;
            font-size: 14px;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        .api-key-value {{
            font-family: monospace;
            font-size: 16px;
            color: #667eea;
            background: #fff;
            border: 1px solid #ddd;
            border-radius: 6px;
            padding: 12px;
            width: 100%;
            word-break: break-all;
        }}
        .copy-btn {{
            background: #667eea;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 6px;
            font-size: 14px;
            cursor: pointer;
            margin-top: 10px;
            transition: background 0.2s;
        }}
        .copy-btn:hover {{
            background: #5568d3;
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
            color: #333;
            margin-bottom: 15px;
            color: #667eea;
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
        .highlight {{ color: #667eea; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🎬 Snedle Downloader API</h1>
        <p class="subtitle">Extract and download videos from any social media platform</p>

        <div class="api-key-box">
            <label>🔑 Your API Key</label>
            <div class="api-key-value" id="apiKey">{API_KEY}</div>
            <button class="copy-btn" onclick="copyApiKey()">Copy API Key</button>
        </div>

        <div class="section">
            <h2>📍 Base URL</h2>
            <div class="api-key-value">{BASE_URL}</div>
        </div>

        <div class="section">
            <h2>🔗 Endpoints</h2>

            <div class="endpoint">
                <span class="method post">POST</span>
                <span class="url">{BASE_URL}/extract</span>
                <p style="margin-top: 8px; font-size: 13px; color: #666;">Extract video info from any public link</p>
                <div class="example-box">curl -X POST {{BASE_URL}}/extract \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: {{API_KEY}}" \\
  -d '{{"url": "https://youtu.be/xxxxxx"}}'</div>
            </div>

            <div class="endpoint">
                <span class="method get">GET</span>
                <span class="url">{BASE_URL}/api/media?url={{encoded_url}}</span>
                <p style="margin-top: 8px; font-size: 13px; color: #666;">Stream/download media through proxy (bypasses 403)</p>
                <div class="example-box">curl -o video.mp4 "{{BASE_URL}}/api/media?url={{encoded_url}}" \\
  -H "X-API-Key: {{API_KEY}}"</div>
            </div>

            <div class="endpoint">
                <span class="method get">GET</span>
                <span class="url">{BASE_URL}/health</span>
                <p style="margin-top: 8px; font-size: 13px; color: #666;">Check if API is running</p>
            </div>
        </div>

        <div class="section">
            <h2>📋 How to Use</h2>
            <ol style="color: #555; line-height: 1.8; margin-left: 20px;">
                <li>Copy your API Key above</li>
                <li>Send a POST request to <code>/extract</code> with your video URL and API key</li>
                <li>Get the <code>download_url</code> from the response</li>
                <li>Call <code>/api/media</code> with that URL and your API key to download the file</li>
            </ol>
        </div>

        <div class="section">
            <h2>🎯 Supported Platforms</h2>
            <p style="color: #555; font-size: 14px;">YouTube, TikTok, Instagram, Facebook, Twitter/X, Vimeo, Dailymotion, Pinterest, Reddit, Twitch, LinkedIn, Snapchat, Threads, Telegram</p>
        </div>
    </div>

    <script>
        function copyApiKey() {{
            const apiKey = document.getElementById('apiKey').textContent;
            navigator.clipboard.writeText(apiKey).then(() => {{
                alert('API Key copied to clipboard!');
            }});
        }}
    </script>
</body>
</html>
    """
    return HTMLResponse(content=html)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "snedle-downloader"}


@app.post("/extract")
async def extract(req: ExtractRequest, x_api_key: Optional[str] = Header(None)):
    """
    Extract video/audio info from any public social media link.
    Requires API key in X-API-Key header.
    """
    verify_api_key(x_api_key)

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
async def media_proxy(url: str, ref: Optional[str] = None, x_api_key: Optional[str] = Header(None)):
    """
    Proxy media stream from upstream URL.
    Bypasses hotlink protection by sending proper headers.
    Requires API key in X-API-Key header.
    """
    verify_api_key(x_api_key)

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
    port = int(os.environ.get("SERVER_PORT", 8000))
    # Rebuild BASE_URL with actual port if not set via env
    if not os.environ.get("BASE_URL"):
        BASE_URL = f"http://localhost:{port}"
    print("\n" + "=" * 60)
    print("SNEDLE DOWNLOADER API - READY")
    print("=" * 60)
    print(f"Base URL: {BASE_URL}")
    print(f"API Key:  {API_KEY}")
    print("=" * 60)
    print("Endpoints:")
    print(f"  GET  {BASE_URL}/health")
    print(f"  POST {BASE_URL}/extract  (Header: X-API-Key: {API_KEY})")
    print(f"  GET  {BASE_URL}/api/media?url=<encoded_url>  (Header: X-API-Key: {API_KEY})")
    print("=" * 60)
    print(f"Open {BASE_URL} in your browser to see the UI")
    print("=" * 60 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=port)
