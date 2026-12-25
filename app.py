"""
Snedle Downloader - All-in-One Python Server for Botkeep.cloud
Serves: Frontend + Video Extraction (yt-dlp) + Media Proxy
"""

import os
import sys
import subprocess
import logging
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import requests


def ensure_ytdlp():
    """Install yt-dlp at runtime if not available on the server's PyPI mirror."""
    try:
        import yt_dlp
        return yt_dlp
    except ImportError:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "yt-dlp", "--quiet"]
        )
        import yt_dlp
        return yt_dlp


yt_dlp = ensure_ytdlp()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Snedle Downloader", version="1.0.0")

# Serve frontend static files from /public folder
app.mount("/static", StaticFiles(directory="public"), name="static")


class DownloadRequest(BaseModel):
    url: str


class DownloadResponse(BaseModel):
    platform: str
    title: str
    thumbnail: Optional[str] = None
    duration: Optional[str] = None
    formats: list
    direct_url: Optional[str] = None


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


@app.get("/")
async def root():
    """Serve the frontend HTML."""
    return FileResponse("public/index.html")


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok", "service": "snedle-downloader"}


@app.post("/api/download", response_model=DownloadResponse)
async def extract(req: DownloadRequest):
    """
    Extract video/audio info from any social media link using yt-dlp.
    Returns direct download URL + metadata.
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

        # Fallback: any format with a URL
        if not direct_url:
            for f in info.get("formats", []):
                fid = f.get("format_id", "")
                if f.get("url") and not fid.startswith("sb"):
                    direct_url = f.get("url")
                    break

        return DownloadResponse(
            platform=platform,
            title=info.get("title", "Unknown"),
            thumbnail=info.get("thumbnail"),
            duration=str(info.get("duration", "")) if info.get("duration") else None,
            formats=formats[:10],
            direct_url=direct_url,
        )

    except yt_dlp.utils.DownloadError as e:
        logger.error(f"yt-dlp error: {e}")
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/media")
async def media_proxy(url: str, ref: Optional[str] = None):
    """
    Proxy media stream from upstream URL.
    Supports Range requests for video seeking.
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
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("SERVER_PORT", 8000)))
