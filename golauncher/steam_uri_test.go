package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestSteamLaunchEnabledAndRequestFile(t *testing.T) {
	if steamLaunchEnabled(func(string) string { return "" }) {
		t.Fatalf("expected disabled by default")
	}
	if steamLaunchEnabled(func(k string) string {
		if k == "COOP_LAUNCH_VIA_STEAM" {
			return "1"
		}
		return ""
	}) {
		t.Fatalf("expected disabled without COOP_STEAM_REQ_FILE")
	}
	reqFile := filepath.Join(t.TempDir(), "steam-launch-request.txt")
	env := func(k string) string {
		switch k {
		case "COOP_LAUNCH_VIA_STEAM":
			return "1"
		case "COOP_STEAM_REQ_FILE":
			return reqFile
		default:
			return ""
		}
	}
	if !steamLaunchEnabled(env) {
		t.Fatalf("expected enabled when both env vars are set")
	}

	args := []string{"--module", "CoopCampaign", "--no-intro", "--address", "127.0.0.1", "--campaign"}
	if err := writeSteamLaunchRequest(reqFile, args); err != nil {
		t.Fatalf("writeSteamLaunchRequest: %v", err)
	}
	data, err := os.ReadFile(reqFile)
	if err != nil {
		t.Fatalf("ReadFile: %v", err)
	}
	got := strings.Split(strings.TrimSpace(string(data)), "\n")
	if len(got) != len(args) || got[1] != "CoopCampaign" || got[5] != "--campaign" {
		t.Fatalf("unexpected args payload: %#v", got)
	}
	if uri := steamLaunchURI(appIDWarband); uri != "steam://rungameid/48700" {
		t.Fatalf("unexpected URI: %q", uri)
	}
}
