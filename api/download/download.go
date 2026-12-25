package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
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
	return "http://localhost:8000"
}

func Handler(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}

	var req extractRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, "invalid json", http.StatusBadRequest)
		return
	}

	if req.URL == "" {
		http.Error(w, "url is required", http.StatusBadRequest)
		return
	}

	// Call the Python yt-dlp extraction service
	extractorURL := getExtractorURL() + "/extract"
	body, _ := json.Marshal(map[string]string{"url": req.URL})

	resp, err := http.Post(extractorURL, "application/json", bytes.NewReader(body))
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

	// Build proxy URL for direct download
	result.ProxyURL = "/api/media?url=" + url.QueryEscape(req.URL)

	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusOK)
	json.NewEncoder(w).Encode(result)
}

func main() {
	http.HandleFunc("/api/download", Handler)
	http.ListenAndServe(":8080", nil)
}
