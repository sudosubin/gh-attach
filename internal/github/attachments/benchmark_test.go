package attachments

import (
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"

	"github.com/sudosubin/gh-attach/internal/github/web"
)

const benchmarkUploadSize = 1 << 20

func BenchmarkUploadCloud1MiB(b *testing.B) {
	payload := make([]byte, benchmarkUploadSize)
	for i := range payload {
		payload[i] = byte(i % 251)
	}
	path := filepath.Join(b.TempDir(), "upload.bin")
	if err := os.WriteFile(path, payload, 0o600); err != nil {
		b.Fatalf("WriteFile() error = %v", err)
	}

	mux := http.NewServeMux()
	server := httptest.NewServer(mux)
	b.Cleanup(server.Close)

	mux.HandleFunc("POST /upload/policies/assets", func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, r.Body)
		w.Header().Set("Content-Type", "application/json")
		_, _ = fmt.Fprintf(w, `{"upload_url":%q,"form":{"bench":"form"},"header":{"X-Bench":"header"},"asset_upload_url":"/upload/assets/1","asset_upload_authenticity_token":"bench-token"}`, server.URL+"/storage")
	})
	mux.HandleFunc("POST /storage", func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, r.Body)
		w.Header().Set("Content-Type", "application/json")
		_, _ = io.WriteString(w, `{"id":1,"href":"https://github.test/user-attachments/assets/stored"}`)
	})
	mux.HandleFunc("PUT /upload/assets/1", func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, r.Body)
		w.Header().Set("Content-Type", "application/json")
		_, _ = io.WriteString(w, `{"id":1,"href":"https://github.test/user-attachments/assets/completed"}`)
	})

	uploader := &Uploader{
		baseURL: server.URL,
		client:  web.NewClient(server.Client(), "gh-attach-benchmark", nil),
	}
	refererPage := &RefererPage{
		URL: server.URL + "/owner/repo/issues/new",
		Meta: refererPageMetadata{
			FetchNonce:          "bench-nonce",
			GitHubClientVersion: "bench-client",
		},
	}

	b.SetBytes(benchmarkUploadSize)
	b.ReportAllocs()
	b.ResetTimer()
	for b.Loop() {
		asset, err := uploader.Upload(b.Context(), path, refererPage, 1)
		if err != nil {
			b.Fatalf("Upload() error = %v", err)
		}
		if asset.Href == "" {
			b.Fatal("Upload() returned an empty asset href")
		}
	}
}
