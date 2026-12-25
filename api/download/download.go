package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strings"
)

type extractRequest struct {
	URL string `json:"url"`
}

type formatInfo struct {
	FormatID string `json:"format_id"`
	Ext      string `json:"ext"`
	Quality  string `json:"quality"`
	Filesize int64  `json:"filesize"`
	VCodec   string `json:"vcodec"`
	ACodec   string `json:"acodec"`
	URL      string `json:"url"`
}

type extractResponse struct {
	Platform  string       `json:"platform"`
	Title     string       `json:"title"`
	Thumbnail string       `json:"thumbnail,omitempty"`
	Duration  string       `json:"duration,omitempty"`
	Formats   []formatInfo `json:"formats"`
	DirectURL string       `json:"direct_url,omitempty"`
	ProxyURL  string       `json:"proxy_url"`
}

func getExtractorURL() string {
	if u := os.Getenv("EXTRACTOR_URL"); u != "" {
		return u
	}
	return ""
}

func Handler(w http.ResponseWriter, r *http.Request) {
	// CORS for frontend
	w.Header().Set("Access-Control-Allow-Origin", "*")
	w.Header().Set("Access-Control-Allow-Methods", "POST, OPTIONS")
	w.Header().Set("Access-Control-Allow-Headers", "Content-Type")

	if r.Method == http.MethodOptions {
		w.WriteHeader(http.StatusOK)
		return
	}

	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}

	var req extractRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, "invalid json", http.StatusBadRequest)
		return
	}

	inputURL := strings.TrimSpace(req.URL)
	if inputURL == "" {
		http.Error(w, "url is required", http.StatusBadRequest)
		return
	}

	u, err := url.Parse(inputURL)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") {
		http.Error(w, "invalid url", http.StatusBadRequest)
		return
	}

	extractorURL := getExtractorURL()
	if extractorURL == "" {
		// No extractor configured - return platform detection only
		resp := extractResponse{
			Platform: detectPlatform(inputURL),
			Title:    "Video",
			ProxyURL: "/api/media?url=" + url.QueryEscape(inputURL),
			Formats:  []formatInfo{},
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		json.NewEncoder(w).Encode(resp)
		return
	}

	// Call the Python yt-dlp extraction service
	body, _ := json.Marshal(map[string]string{"url": inputURL})
	extractorEndpoint := extractorURL + "/extract"

	resp, err := http.Post(extractorEndpoint, "application/json", bytes.NewReader(body))
	if err != nil {
		http.Error(w, fmt.Sprintf("extractor service unreachable: %v", err), http.StatusBadGateway)
		return
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		respBody, _ := io.ReadAll(resp.Body)
		http.Error(w, fmt.Sprintf("extractor error: %s", string(respBody)), resp.StatusCode)
		return
	}

	var result extractResponse
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		http.Error(w, fmt.Sprintf("invalid extractor response: %v", err), http.StatusBadGateway)
		return
	}

	result.ProxyURL = "/api/media?url=" + url.QueryEscape(inputURL)

	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusOK)
	json.NewEncoder(w).Encode(result)
}

func detectPlatform(u string) string {
	l := strings.ToLower(u)
	switch {
	case strings.Contains(l, "youtube.com") || strings.Contains(l, "youtu.be"):
		return "youtube"
	case strings.Contains(l, "tiktok.com") || strings.Contains(l, "vm.tiktok.com"):
		return "tiktok"
	case strings.Contains(l, "instagram.com"):
		return "instagram"
	case strings.Contains(l, "facebook.com") || strings.Contains(l, "fb.watch"):
		return "facebook"
	case strings.Contains(l, "twitter.com") || strings.Contains(l, "x.com"):
		return "twitter"
	case strings.Contains(l, "vimeo.com"):
		return "vimeo"
	case strings.Contains(l, "dailymotion.com"):
		return "dailymotion"
	case strings.Contains(l, "pinterest.com"):
		return "pinterest"
	case strings.Contains(l, "reddit.com"):
		return "reddit"
	case strings.Contains(l, "twitch.tv"):
		return "twitch"
	case strings.Contains(l, "linkedin.com"):
		return "linkedin"
	case strings.Contains(l, "snapchat.com"):
		return "snapchat"
	case strings.Contains(l, "threads.net"):
		return "threads"
	case strings.Contains(l, "telegram") || strings.Contains(l, "t.me"):
		return "telegram"
	default:
		return "generic"
	}
}

func main() {
	http.HandleFunc("/api/download", Handler)
	http.ListenAndServe(":8080", nil)
}
