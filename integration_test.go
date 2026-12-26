//go:build integration

package main

import (
	"os"
	"os/exec"
	"runtime"
	"strconv"
	"strings"
	"testing"
)

// TestIntegrationPrereqs is the gate for every integration test. The
// sandbox tests land with the sandbox runner, one at a time; until then
// this only verifies the environment, and skips cleanly everywhere
// else (macOS, runners without Landlock or cgroup delegation).
func TestIntegrationPrereqs(t *testing.T) {
	if runtime.GOOS != "linux" {
		t.Skip("integration tests require Linux")
	}
	if _, err := exec.LookPath("unshare"); err != nil {
		t.Skip("unshare not found")
	}
	if _, err := exec.LookPath("git"); err != nil {
		t.Skip("git not found")
	}
	out, err := exec.Command("uname", "-r").Output()
	if err != nil {
		t.Skip("cannot read kernel version")
	}
	parts := strings.SplitN(strings.TrimSpace(string(out)), ".", 3)
	if len(parts) < 2 {
		t.Skip("cannot parse kernel version")
	}
	major, _ := strconv.Atoi(parts[0])
	minor, _ := strconv.Atoi(parts[1])
	if major < 5 || (major == 5 && minor < 13) {
		t.Skip("Landlock needs kernel 5.13+")
	}
	if _, err := os.Stat("/sys/fs/cgroup"); err != nil {
		t.Log("cgroup v2 not mounted; cgroup tests will skip")
	}
}
