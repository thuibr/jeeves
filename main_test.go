package main

import "testing"

func TestParseArgsValid(t *testing.T) {
	cfg, err := parseArgs([]string{"--model", "http://localhost:9999/v1", "run", "/tmp/ws"})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if cfg.model != "http://localhost:9999/v1" || cfg.mode != "run" || cfg.dir != "/tmp/ws" {
		t.Fatalf("unexpected config: %+v", cfg)
	}
}

func TestParseArgsDefaults(t *testing.T) {
	cfg, err := parseArgs([]string{"run"})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if cfg.model != "http://127.0.0.1:11434/v1" || cfg.mode != "run" || cfg.dir != "." {
		t.Fatalf("unexpected config: %+v", cfg)
	}
}

func TestParseArgsDaemonMode(t *testing.T) {
	cfg, err := parseArgs([]string{"--model=http://localhost:9999/v1", "daemon", "/tmp/ws"})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if cfg.mode != "daemon" || cfg.dir != "/tmp/ws" {
		t.Fatalf("unexpected config: %+v", cfg)
	}
}

func TestParseArgsInvalid(t *testing.T) {
	for _, args := range [][]string{
		{},
		{"run", "a", "b"},
		{"--email", "you@example.com", "run"},
		{"--bogus", "x", "run"},
		{"--model"},
		{"bogus"},
	} {
		if _, err := parseArgs(args); err == nil {
			t.Fatalf("expected error for %v, got nil", args)
		}
	}
}

func TestRunMainExitCodes(t *testing.T) {
	if code := runMain([]string{"run", "a", "b"}); code != 2 {
		t.Fatalf("expected exit 2 for bad arguments, got %d", code)
	}
	if code := runMain([]string{"run"}); code != 1 {
		t.Fatalf("expected exit 1 for scaffold, got %d", code)
	}
	if code := runMain([]string{"daemon"}); code != 1 {
		t.Fatalf("expected exit 1 for scaffold, got %d", code)
	}
}
