import os
import json
import logging
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import yt_dlp

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Snedle Downloader Service", version="1.0.0")


class DownloadRequest(BaseModel):
    url: str


class DownloadResponse(BaseModel):
    platform: str
    title: str
    thumbnail: Optional[str] = None
    duration: Optional[str] = None
    formats: list
    direct_url: Optional[str] = None
    proxy_url: str


def extract_platform(url: str) -> str:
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
    if "vimeo.com" in url_lower:
        return "vimeo"
    if "linkedin.com" in url_lower:
        return "linkedin"
    if "snapchat.com" in url_lower:
        return "snapchat"
    if "threads.net" in url_lower:
        return "threads"
    if "telegram" in url_lower or "t.me" in url_lower:
        return "telegram"
    return "generic"


@app.get("/health")
async def health():
    return {"status": "ok", "service": "snedle-downloader-service"}


@app.post("/extract", response_model=DownloadResponse)
async def extract(req: DownloadRequest):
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

            # Skip storyboard/image-only formats
            if format_id.startswith("sb"):
                continue

            ext = f.get("ext") or ""
            vcodec = f.get("vcodec") or ""
            acodec = f.get("acodec") or ""
            height = f.get("height") or 0
            tbr = f.get("tbr") or 0  # total bitrate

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

            # Best video: has video codec, not storyboard, prefer higher height/bitrate
            if vcodec != "none" and vcodec != "":
                if (
                    best_video_url is None
                    or (height > 0 and tbr > 0)
                ):
                    best_video_url = f.get("url")

            # Best audio: has audio codec, no video, prefer m4a/opus
            if acodec != "none" and acodec != "" and vcodec == "none":
                if best_audio_url is None or ext in ("m4a", "mp4"):
                    best_audio_url = f.get("url")

        # Direct URL: prefer video, fall back to audio
        direct_url = best_video_url or best_audio_url

        if not direct_url:
            # Last resort: any format with a URL that isn't a storyboard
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
            formats=formats[:10],  # limit to 10 for response size
            direct_url=direct_url,
            proxy_url=f"/api/media?url={url}",
        )

    except yt_dlp.utils.DownloadError as e:
        logger.error(f"yt-dlp error: {e}")
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
