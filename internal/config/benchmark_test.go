package config

import (
	"os"
	"path/filepath"
	"testing"
)

const benchmarkConfigYAML = `browsers:
  - browser: chrome
    profile: Default
  - browser: firefox
    profile: default-release
    cookie_store_path: /tmp/gh-attach-benchmark/cookies.sqlite
  - browser: safari
    profile: Personal
`

var benchmarkConfigSink Config

func BenchmarkLoadConfig(b *testing.B) {
	path := filepath.Join(b.TempDir(), "attach.yml")
	if err := os.WriteFile(path, []byte(benchmarkConfigYAML), 0o600); err != nil {
		b.Fatalf("WriteFile() error = %v", err)
	}

	b.ReportAllocs()
	b.ResetTimer()
	for b.Loop() {
		cfg, err := LoadConfig(path)
		if err != nil {
			b.Fatalf("LoadConfig() error = %v", err)
		}
		benchmarkConfigSink = cfg
	}
}
