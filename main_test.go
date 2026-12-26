package main

import "testing"

func TestParseArgsValid(t *testing.T) {
	cfg, err := parseArgs([]string{"--email", "you@example.com", "--name", "Jeeves", "run", "/tmp/ws"})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if cfg.email != "you@example.com" || cfg.name != "Jeeves" || cfg.dir != "/tmp/ws" {
		t.Fatalf("unexpected config: %+v", cfg)
	}
	if cfg.model != "http://127.0.0.1:11434/v1" {
		t.Fatalf("unexpected default model: %s", cfg.model)
	}
}

func TestParseArgsEqualsFormAndDefaults(t *testing.T) {
	cfg, err := parseArgs([]string{"--email=you@example.com", "--name=Jeeves", "--model=http://localhost:9999/v1", "run"})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if cfg.model != "http://localhost:9999/v1" || cfg.dir != "." {
		t.Fatalf("unexpected config: %+v", cfg)
	}
}

func TestParseArgsRequiresEmailAndName(t *testing.T) {
	for _, args := range [][]string{
		{"--name", "Jeeves", "run"},
		{"--email", "you@example.com", "run"},
		{"--email", "not-an-email", "--name", "Jeeves", "run"},
		{"--email", "you@example.com", "--name", "Jeeves"},
		{"--email", "you@example.com", "--name", "Jeeves", "--bogus", "x", "run"},
	} {
		if _, err := parseArgs(args); err == nil {
			t.Fatalf("expected error for %v, got nil", args)
		}
	}
}
