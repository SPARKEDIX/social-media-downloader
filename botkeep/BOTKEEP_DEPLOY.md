# Botkeep.cloud Deployment Guide — Snedle Downloader

## Files in this folder

| File | Purpose |
|------|---------|
| `app.py` | Main Python server (FastAPI + yt-dlp + media proxy) |
| `requirements.txt` | Python packages to install |
| `public/index.html` | Frontend UI |
| `public/style.css` | Styling |
| `public/app.js` | Frontend logic |

---

## Botkeep.cloud Settings

When you create the server on Botkeep.cloud, use these settings:

### 1. Runtime
Choose: **Python**

### 2. Build Command
**Leave empty** (Botkeep doesn't need a separate build step)

### 3. Start Command
```
python app.py
```

### 4. Port
```
8000
```

### 5. Resources (Recommended)

| Resource | Value | Why |
|----------|-------|-----|
| **RAM** | 512 MB – 1 GB | yt-dlp needs memory to extract video info |
| **CPU** | 1 vCPU | Enough for yt-dlp extraction + streaming |
| **Storage** | 5 GB – 10 GB | For temp files + Python packages |

---

## How Botkeep Gives You a Permanent Link

When you deploy on Botkeep.cloud:

1. After deployment, Botkeep gives you a **server URL** like:
   ```
   https://your-app-name.botkeep.cloud
   ```

2. **This link stays the same** even if you:
   - Stop the server
   - Restart the server
   - Redeploy

3. Use this URL as your **API endpoint** in the frontend:
   - Open `public/app.js`
   - Change `fetch('/api/download')` to `fetch('https://your-app-name.botkeep.cloud/api/download')`
   - Change `fetch('/api/media')` to `fetch('https://your-app-name.botkeep.cloud/api/media')`

4. Once set, the link never changes — just like an API key.

---

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Frontend UI |
| `/health` | GET | Health check |
| `/api/download` | POST | Extract video info from link |
| `/api/media` | GET | Stream/download media file |

---

## Test Locally (Optional)

Before deploying to Botkeep, test on your laptop:

```bash
cd botkeep
pip install -r requirements.txt
python app.py
```

Then open: `http://localhost:8000`

---

## Supported Platforms

YouTube, TikTok, Instagram, Facebook, Twitter/X, Vimeo, Dailymotion, Pinterest, Reddit, Twitch, LinkedIn, Snapchat, Threads, Telegram + any generic link.

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| Server won't start | Check `PORT` env var is set to `8000` |
| Video not extracting | Make sure `yt-dlp` is installed (in requirements.txt) |
| Frontend not loading | Check `public/index.html` exists in same folder as `app.py` |
| CORS errors | The server already sets `Access-Control-Allow-Origin: *` |
