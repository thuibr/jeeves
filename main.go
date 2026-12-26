// Command jeeves is the host-side orchestrator: a local-model client plus
// a sandboxed tool launcher. It is built as a single static binary
// (CGO_ENABLED=0) for Linux, stdlib only; the sandbox itself lives in
// the kernel (Landlock, namespaces) and cgroups v2, not in this process.
//
// Usage:
//
//	jeeves --email you@example.com --name Jeeves [--model <endpoint>] run [workspace-dir]
//	jeeves --email you@example.com --name Jeeves [--model <endpoint>] daemon [workspace-dir]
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
		fmt.Fprintln(os.Stderr, "usage: jeeves --email you@example.com --name Jeeves [--model <endpoint>] run [workspace-dir]")
		return 2
	}
	fmt.Fprintf(os.Stderr, "jeeves: identity %s <%s>, mode %s, workspace %s\n", cfg.name, cfg.email, cfg.mode, cfg.dir)
	fmt.Fprintln(os.Stderr, "jeeves: scaffold only — agent loop not implemented")
	return 1
}

type config struct {
	email string
	name  string
	model string
	mode  string // "run" (one-shot) or "daemon" (always-on)
	dir   string
}

// parseArgs extracts --email/--name (either "--flag value" or
// "--flag=value") from anywhere in argv, then expects the "run"
// subcommand plus an optional workspace directory. Commit identity
// comes only from these flags — never from ~/.gitconfig or config files.
func parseArgs(args []string) (config, error) {
	var cfg config
	var positional []string

	for i := 0; i < len(args); i++ {
		a := args[i]
		switch {
		case a == "--email" || a == "--name" || a == "--model":
			if i+1 >= len(args) {
				return cfg, fmt.Errorf("%s requires a value", a)
			}
			i++
			switch a {
			case "--email":
				cfg.email = args[i]
			case "--name":
				cfg.name = args[i]
			case "--model":
				cfg.model = args[i]
			}
		case strings.HasPrefix(a, "--email="):
			cfg.email = strings.TrimPrefix(a, "--email=")
		case strings.HasPrefix(a, "--name="):
			cfg.name = strings.TrimPrefix(a, "--name=")
		case strings.HasPrefix(a, "--model="):
			cfg.model = strings.TrimPrefix(a, "--model=")
		case strings.HasPrefix(a, "--"):
			return cfg, fmt.Errorf("unknown flag %q", a)
		default:
			positional = append(positional, a)
		}
	}

	if cfg.email == "" {
		return cfg, fmt.Errorf("--email is required")
	}
	if !strings.Contains(cfg.email, "@") {
		return cfg, fmt.Errorf("--email %q is not a valid address", cfg.email)
	}
	if cfg.name == "" {
		return cfg, fmt.Errorf("--name is required")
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
