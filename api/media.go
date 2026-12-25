package main

import (
	"io"
	"log"
	"net/http"
	"net/url"
	"strings"
	"time"
)

var client = &http.Client{
	Timeout: 30 * time.Second,
}

const browserUA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

func Handler(w http.ResponseWriter, r *http.Request) {
	mediaURL := r.URL.Query().Get("url")
	ref := r.URL.Query().Get("ref")

	if mediaURL == "" {
		http.Error(w, "missing url parameter", http.StatusBadRequest)
		return
	}

	u, err := url.Parse(mediaURL)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") {
		http.Error(w, "invalid url", http.StatusBadRequest)
		return
	}

	// Build upstream request
	req, err := http.NewRequest(http.MethodGet, mediaURL, nil)
	if err != nil {
		http.Error(w, "request build failed", http.StatusBadRequest)
		return
	}

	req.Header.Set("User-Agent", browserUA)
	req.Header.Set("Accept", "*/*")

	// Referer: many CDNs block hotlinking without it
	if ref != "" {
		req.Header.Set("Referer", ref)
	} else {
		req.Header.Set("Referer", u.Scheme+"://"+u.Hostname()+"/")
	}

	// Pass through Range header for video seeking
	if rangeHeader := r.Header.Get("Range"); rangeHeader != "" {
		req.Header.Set("Range", rangeHeader)
	}

	resp, err := client.Do(req)
	if err != nil {
		log.Printf("upstream fetch error: %v", err)
		http.Error(w, "upstream fetch failed", http.StatusBadGateway)
		return
	}
	defer resp.Body.Close()

	// Copy status code (supports 206 Partial Content)
	w.WriteHeader(resp.StatusCode)

	// Copy important response headers
	for k, vv := range resp.Header {
		switch k {
		case "Content-Type", "Content-Length", "Content-Disposition",
			"Accept-Ranges", "Content-Range", "Cache-Control":
			for _, v := range vv {
				w.Header().Add(k, v)
			}
		}
	}

	// Stream body to client
	_, err = io.Copy(w, resp.Body)
	if err != nil && !strings.Contains(err.Error(), "connection reset") {
		log.Printf("stream error: %v", err)
	}
}
