package main

import (
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
)

// The server and the game of the host get the same number, a guest gets none.
func TestHostKeyReachesBothSides(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "Modules", modName, "client", "rgl_config.ini")
	_ = os.MkdirAll(filepath.Dir(path), 0o755)
	for _, end := range []string{"\n", "\r\n"} {
		plain := strings.ReplaceAll("[Network]\niServerPort=7240\n\n[Coop]\nnative_orders=1\nkill_list=1\n", "\n", end)
		_ = os.WriteFile(path, []byte(plain), 0o644)
		for _, key := range []int{4711, 99, 0} {
			if err := setClientHostKey(root, key); err != nil {
				t.Fatal(err)
			}
			b, _ := os.ReadFile(path)
			want := plain
			if key > 0 {
				want = strings.Replace(plain, "[Coop]"+end, "[Coop]"+end+"host_key="+strconv.Itoa(key)+end, 1)
			}
			if string(b) != want {
				t.Fatalf("key %d: %q", key, b)
			}
		}
	}
	_ = os.WriteFile(path, []byte("[Network]\r\n"), 0o644)
	_ = setClientHostKey(root, 5)
	if b, _ := os.ReadFile(path); !strings.HasSuffix(string(b), "[Coop]\r\nhost_key=5\r\n") {
		t.Fatalf("%q", b)
	}
	cfg, err := campaignSessionConfig([]byte("[Coop]\nhost_key=1\nloot=100\n"), 2, false, "", 4711)
	if err != nil || strings.Count(string(cfg), "host_key=") != 1 || !strings.Contains(string(cfg), "host_key=4711\n") {
		t.Fatalf("%q %v", cfg, err)
	}
	for i := 0; i < 1000; i++ {
		if k := newHostKey(); k < 1 || k >= 1<<24 {
			t.Fatal(k)
		}
	}
}

// Ctrl+P in the game changes the button of the launcher as well.
func TestPauseButtonFollowsTheServer(t *testing.T) {
	path := filepath.Join(t.TempDir(), "log")
	add := func(s string) {
		f, _ := os.OpenFile(path, os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o600)
		_, _ = f.WriteString(s)
		_ = f.Close()
	}
	look := func(from int64, paused, found bool) int64 {
		t.Helper()
		data, next := newLines(path, from)
		if p, f := lastPause(data); p != paused || f != found {
			t.Fatalf("%q: %v %v", data, p, f)
		}
		return next
	}
	at := look(0, false, false)
	add("18:00:00 - [COOP] PAUSE STATE: 1\r\n18:00:01 - [COOP] PAUSE")
	at = look(at, true, true)
	at = look(at, false, false) // half a line waits
	add("_STATE: 0\n")
	at = look(at, false, true)
	at = look(at, false, false)
	_ = os.WriteFile(path, []byte("[COOP] PAUSE_STATE: 1\n"), 0o600) // the server was started again
	look(at, true, true)
}
