package main

import (
	"testing"
)

func TestCoopCmdRoundTrip(t *testing.T) {
	dir := t.TempDir()

	if err := writeCoopCmd(dir, "invalid"); err == nil {
		t.Fatalf("expected invalid command to fail")
	}

	for _, cmd := range []string{"save", "PAUSE", " resume ", "ping", "tick"} {
		if err := writeCoopCmd(dir, cmd); err != nil {
			t.Fatalf("writeCoopCmd(%q) failed: %v", cmd, err)
		}
		got, err := readCoopCmd(dir)
		if err != nil {
			t.Fatalf("readCoopCmd() failed: %v", err)
		}
		want := cmd
		switch cmd {
		case "PAUSE":
			want = "pause"
		case " resume ":
			want = "resume"
		}
		if got != want {
			t.Fatalf("got %q, want %q", got, want)
		}
		// Second read should be empty after clearing
		again, err := readCoopCmd(dir)
		if err != nil || again != "" {
			t.Fatalf("expected empty second read, got %q (err=%v)", again, err)
		}
	}
}

func TestShouldDisableUITimeout(t *testing.T) {
	emptyEnv := func(string) string { return "" }
	if shouldDisableUITimeout(nil, emptyEnv) {
		t.Fatalf("expected timeout enabled by default")
	}
	if !shouldDisableUITimeout([]string{"--no-ui-timeout"}, emptyEnv) {
		t.Fatalf("expected --no-ui-timeout flag to disable timeout")
	}
	if !shouldDisableUITimeout(nil, func(k string) string {
		if k == "STEAM_COMPAT_DATA_PATH" {
			return "/home/user/.local/share/Steam/steamapps/compatdata/48700"
		}
		return ""
	}) {
		t.Fatalf("expected STEAM_COMPAT_DATA_PATH to disable timeout")
	}
	if !shouldDisableUITimeout(nil, func(k string) string {
		if k == "COOP_NO_UI_TIMEOUT" {
			return "1"
		}
		return ""
	}) {
		t.Fatalf("expected COOP_NO_UI_TIMEOUT=1 to disable timeout")
	}
	if shouldSkipBrowser(nil, emptyEnv) {
		t.Fatalf("expected browser enabled by default")
	}
	if !shouldSkipBrowser([]string{"--no-browser"}, emptyEnv) {
		t.Fatalf("expected --no-browser to skip launching browser")
	}
	if !shouldSkipBrowser(nil, func(k string) string {
		if k == "COOP_NO_BROWSER" {
			return "1"
		}
		return ""
	}) {
		t.Fatalf("expected COOP_NO_BROWSER=1 to skip launching browser")
	}
	if got := nextPow2(6272); got != 8192 {
		t.Fatalf("nextPow2(6272) = %d, want 8192", got)
	}
	if got := nextPow2(1024); got != 1024 {
		t.Fatalf("nextPow2(1024) = %d, want 1024", got)
	}
}
