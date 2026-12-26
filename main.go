// Command jeeves is the host-side orchestrator: a local-model client plus
// a tool launcher. It is built as a single static binary
// (CGO_ENABLED=0) for Linux, stdlib only. There is no sandbox in v1:
// tools run with full filesystem access as the dedicated jeeves user,
// and isolation is the user's responsibility via a VM or container.
//
// Usage:
//
//	jeeves [--model <endpoint>] run [workspace-dir]
//	jeeves [--model <endpoint>] daemon [workspace-dir]
//
// The workspace is a plain folder, not a git repo. No --email, no
// identity flags: v1 has no git. History lives in wiki/log.txt.
package main

import (
	"fmt"
	"os"
	"strings"
)

func main() {
	os.Exit(runMain(os.Args[1:]))
}

// runMain returns the process exit code: 2 for bad arguments, 1 for
// the current scaffold, 0 once the agent loop lands.
func runMain(args []string) int {
	cfg, err := parseArgs(args)
	if err != nil {
		fmt.Fprintln(os.Stderr, "jeeves:", err)
		fmt.Fprintln(os.Stderr, "usage: jeeves [--model <endpoint>] run [workspace-dir]")
		return 2
	}
	fmt.Fprintf(os.Stderr, "jeeves: mode %s, workspace %s, model %s\n", cfg.mode, cfg.dir, cfg.model)
	fmt.Fprintln(os.Stderr, "jeeves: scaffold only — agent loop not implemented")
	return 1
}

type config struct {
	model string
	mode  string // "run" (one-shot) or "daemon" (always-on)
	dir   string
}

// parseArgs extracts --model (either "--model value" or
// "--model=value") from anywhere in argv, then expects the "run" or
// "daemon" subcommand plus an optional workspace directory.
func parseArgs(args []string) (config, error) {
	var cfg config
	var positional []string

	for i := 0; i < len(args); i++ {
		a := args[i]
		switch {
		case a == "--model":
			if i+1 >= len(args) {
				return cfg, fmt.Errorf("--model requires a value")
			}
			i++
			cfg.model = args[i]
		case strings.HasPrefix(a, "--model="):
			cfg.model = strings.TrimPrefix(a, "--model=")
		case strings.HasPrefix(a, "--"):
			return cfg, fmt.Errorf("unknown flag %q", a)
		default:
			positional = append(positional, a)
		}
	}

	if len(positional) == 0 || (positional[0] != "run" && positional[0] != "daemon") {
		return cfg, fmt.Errorf("expected subcommand 'run' or 'daemon'")
	}
	cfg.mode = positional[0]
	if len(positional) > 2 {
		return cfg, fmt.Errorf("unexpected arguments: %v", positional[2:])
	}
	if cfg.model == "" {
		cfg.model = "http://127.0.0.1:11434/v1"
	}
	cfg.dir = "."
	if len(positional) == 2 {
		cfg.dir = positional[1]
	}
	return cfg, nil
}
