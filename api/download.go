package main

import (
	"encoding/json"
	"net/http"
	"net/url"
	"regexp"
	"strings"
)

type downloadRequest struct {
	URL string `json:"url"`
}

type downloadResponse struct {
	Platform  string   `json:"platform"`
	Title     string   `json:"title,omitempty"`
	Thumbnail string   `json:"thumbnail,omitempty"`
	MediaURL  string   `json:"mediaUrl"`
	ProxyURL  string   `json:"proxyUrl"`
	Formats   []string `json:"formats,omitempty"`
	Duration  string   `json:"duration,omitempty"`
}

var (
	youtubeRe = regexp.MustCompile(`^(?:https?:\/\/)?(?:www\.)?(?:youtube\.com\/watch\?v=|youtu\.be\/)([A-Za-z0-9_-]{6,15})`)
	tiktokRe  = regexp.MustCompile(`^(?:https?:\/\/)?(?:www\.)?(?:tiktok\.com\/(?:@[\w.]+\/video\/|v\/|t\/)|\bvm\.tiktok\.com\/)([\w.-]+)`)
	instagramRe = regexp.MustCompile(`^(?:https?:\/\/)?(?:www\.)?(?:instagram\.com\/(?:p|reel|tv)\/)([\w.-]+)`)
	facebookRe = regexp.MustCompile(`^(?:https?:\/\/)?(?:www\.)?(?:facebook\.com\/(?:[\\w.]+\\/)?(?:videos?\\/)?|fb\.watch\\/)([\w.-]+)`)
)

func detectPlatform(u string) string {
	l := strings.ToLower(u)
	switch {
	case youtubeRe.MatchString(l):
		return "youtube"
	case tiktokRe.MatchString(l):
		return "tiktok"
	case instagramRe.MatchString(l):
		return "instagram"
	case facebookRe.MatchString(l):
		return "facebook"
	default:
		return "generic"
	}
}

func proxyPath(mediaURL string) string {
	encoded := url.QueryEscape(mediaURL)
	return "/api/media?url=" + encoded
}

func Handler(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}

	var req downloadRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, "invalid json", http.StatusBadRequest)
		return
	}

	inputURL := strings.TrimSpace(req.URL)
	if inputURL == "" {
		http.Error(w, "url is required", http.StatusBadRequest)
		return
	}

	// Validate it's http/https
	u, err := url.Parse(inputURL)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") {
		http.Error(w, "invalid url", http.StatusBadRequest)
		return
	}

	platform := detectPlatform(inputURL)
	resp := downloadResponse{
		Platform: platform,
		MediaURL: inputURL,
		ProxyURL: proxyPath(inputURL),
		Formats:  []string{"video", "audio"},
	}

	// Platform-specific titles (lightweight, no heavy fetching)
	switch platform {
	case "youtube":
		resp.Title = "YouTube Video"
		resp.Thumbnail = ""
	case "tiktok":
		resp.Title = "TikTok Video"
	case "instagram":
		resp.Title = "Instagram Post"
	case "facebook":
		resp.Title = "Facebook Video"
	default:
		resp.Title = "Media Link"
	}

	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusOK)
	json.NewEncoder(w).Encode(resp)
}
