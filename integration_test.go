//go:build integration

package main

import (
	"runtime"
	"testing"
)

// TestIntegrationPrereqs is the gate for every integration test. No
// sandbox prerequisites exist in v1: integration tests run the agent
// end to end against a fake model server and skip cleanly off Linux.
func TestIntegrationPrereqs(t *testing.T) {
	if runtime.GOOS != "linux" {
		t.Skip("integration tests require Linux")
	}
}
