package main

import (
	"encoding/json"
	"net/http"
)

func Handler(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusOK)
	json.NewEncoder(w).Encode(map[string]string{
		"status":  "ok",
		"service": "snedle-downloader",
		"version": "1.0.0",
	})
}

func main() {
	http.HandleFunc("/api/health", Handler)
	http.ListenAndServe(":8080", nil)
}
