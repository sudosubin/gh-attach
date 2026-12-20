package web

import (
	"io"
	"os"
	"path/filepath"
	"testing"
)

const benchmarkPayloadSize = 1 << 20

var benchmarkPayloadSink int64

func BenchmarkMultipartPayload1MiB(b *testing.B) {
	payload := make([]byte, benchmarkPayloadSize)
	for i := range payload {
		payload[i] = byte(i % 251)
	}
	path := filepath.Join(b.TempDir(), "payload.bin")
	if err := os.WriteFile(path, payload, 0o600); err != nil {
		b.Fatalf("WriteFile() error = %v", err)
	}

	fields := map[string]string{
		"repository_id": "1",
		"name":          "payload.bin",
		"size":          "1048576",
		"content_type":  "application/octet-stream",
	}

	b.SetBytes(benchmarkPayloadSize)
	b.ReportAllocs()
	b.ResetTimer()
	for b.Loop() {
		multipart, err := newMultipartPayload(fields, path)
		if err != nil {
			b.Fatalf("newMultipartPayload() error = %v", err)
		}
		body, err := multipart.open()
		if err != nil {
			b.Fatalf("open() error = %v", err)
		}
		n, err := io.Copy(io.Discard, body)
		if err != nil {
			_ = body.Close()
			b.Fatalf("reading payload: %v", err)
		}
		if err := body.Close(); err != nil {
			b.Fatalf("closing payload: %v", err)
		}
		if n != multipart.contentLength {
			b.Fatalf("payload bytes = %d, want %d", n, multipart.contentLength)
		}
		benchmarkPayloadSink = multipart.contentLength
	}
}
