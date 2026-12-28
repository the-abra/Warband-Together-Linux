package main

import (
	"embed"
	"encoding/json"
	"fmt"
	"io/fs"
	"net"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"slices"
	"strconv"
	"sync"
	"time"
)

//go:embed ui
var uiFS embed.FS

var uiAddr = netCfg.UIAddr

const appVersion = "v65"

// The package a player runs. Packages of one protocol look alike otherwise.
const buildName = "v65"

// Only packages for testers offer test worlds with the cheat menu:
// go build -ldflags "-H=windowsgui -X main.testBuild=1"
var testBuild = ""

var (
	lastPing   time.Time
	uiLeft     bool // the page said good-bye and has not been seen since
	pingMu     sync.Mutex
	worldCache struct {
		sync.Mutex
		t    time.Time
		data map[int]bool
	}
)

func touchPing() { pingMu.Lock(); lastPing, uiLeft = time.Now(), false; pingMu.Unlock() }

// uiGone decides that nobody looks at the launcher any more. A browser wakes the page of a covered or
// minimised window only once a minute, and that must not close a world people are playing in.
func uiGone(inSession bool) bool {
	pingMu.Lock()
	defer pingMu.Unlock()
	limit := 8 * time.Second
	if inSession && !uiLeft {
		limit = 150 * time.Second
	}
	return time.Since(lastPing) >= limit
}

func shouldDisableUITimeout(args []string, getenv func(string) string) bool {
	if slices.Contains(args, "--no-ui-timeout") {
		return true
	}
	if getenv("COOP_NO_UI_TIMEOUT") == "1" {
		return true
	}
	// Under Proton GE / Wine, external Linux browsers cannot reliably keep the
	// Windows launcher heartbeat alive when occluded or tab-throttled.
	return getenv("STEAM_COMPAT_DATA_PATH") != "" || getenv("WINEPREFIX") != ""
}

func shouldSkipBrowser(args []string, getenv func(string) string) bool {
	return slices.Contains(args, "--no-browser") || getenv("COOP_NO_BROWSER") == "1"
}

func main() {
	if len(os.Args) >= 2 && os.Args[1] == "--headless" {
		if err := runHeadlessServer(os.Args[2:]); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	if len(os.Args) == 3 && os.Args[1] == "--campaign-tick-helper" {
		pid, err := strconv.ParseUint(os.Args[2], 10, 32)
		if err == nil && pid != 0 {
			err = campaignTickHelper(uint32(pid))
		} else {
			err = fmt.Errorf("invalid campaign process ID")
		}
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	exe, _ := os.Executable()
	exe, _ = filepath.EvalSymlinks(exe)
	exeDir := filepath.Dir(exe)
	if d := os.Getenv("COOP_EXEDIR"); d != "" { // gelistirme
		exeDir = d
	}

	ln, err := net.Listen("tcp", uiAddr)
	if err != nil {
		// zaten acik: mevcut pencereyi tekrar ac
		if !shouldSkipBrowser(os.Args[1:], os.Getenv) {
			openAppWindow("http://"+uiAddr+"/", filepath.Join(settingsDir(), "ui-profile"))
		}
		return
	}

	root := os.Getenv("COOP_ROOT")
	if root == "" {
		if saved := loadSettings("").WarbandRoot; isWarbandRoot(saved) && saved != "" {
			root = saved
		}
	}
	if root == "" {
		root = findWarbandRoot(exeDir)
	}
	app := NewApp(root, exeDir)
	if root == "" || !isWarbandRoot(root) {
		app.setupError = "err_no_warband"
	} else {
		app.setupRunning = true
		go app.Setup()
	}

	mux := http.NewServeMux()
	sub, _ := fs.Sub(uiFS, "ui")
	mux.Handle("/", noCache(http.FileServer(http.FS(sub))))
	registerAPI(mux, app)
	srv := &http.Server{Handler: localUI(mux), ReadHeaderTimeout: 5 * time.Second, IdleTimeout: 30 * time.Second}
	go srv.Serve(ln)

	touchPing()
	noUITimeout := shouldDisableUITimeout(os.Args[1:], os.Getenv)
	var win *exec.Cmd
	if !shouldSkipBrowser(os.Args[1:], os.Getenv) {
		win = openAppWindow("http://"+uiAddr+"/", filepath.Join(settingsDir(), "ui-profile"))
	}
	done := make(chan struct{})
	if noUITimeout {
		// Proton GE / Wine mode: stay alive until interrupted or quit endpoint called.
	} else if win != nil {
		go func() {
			win.Wait()
			// Edge pencereyi baska bir surece devrettiyse hemen biter: o zaman nabza bak
			for !uiGone(app.inSession()) {
				time.Sleep(time.Second)
			}
			close(done)
		}()
	} else {
		go func() {
			time.Sleep(20 * time.Second)
			for !uiGone(app.inSession()) {
				time.Sleep(time.Second)
			}
			close(done)
		}()
	}
	sig := make(chan os.Signal, 1)
	signal.Notify(sig, os.Interrupt)
	select {
	case <-done:
	case <-sig:
	case <-quitCh:
	}
	app.Shutdown()
	srv.Close()
}

var quitCh = make(chan struct{})

var quitOnce sync.Once

func noCache(h http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		h.ServeHTTP(w, r)
	})
}

func localUI(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		origin := r.Header.Get("Origin")
		if r.Host != uiAddr || (origin != "" && origin != "http://"+uiAddr) ||
			r.Header.Get("Sec-Fetch-Site") == "cross-site" {
			http.Error(w, "forbidden", http.StatusForbidden)
			return
		}
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("Referrer-Policy", "no-referrer")
		next.ServeHTTP(w, r)
	})
}

func writeJSON(w http.ResponseWriter, v interface{}) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	json.NewEncoder(w).Encode(v)
}

type req struct {
	On       bool   `json:"on"`
	TestMode bool   `json:"test_mode"`
	Testers  string `json:"testers"`
	Name     string `json:"name"`
	Slot     *int   `json:"slot"`
	New      bool   `json:"new"`
	Password string `json:"password"`
	ID       string `json:"id"`
	Lang     string `json:"lang"`
	Root     string `json:"root"`
	Rules    *Rules `json:"rules"`
	Key      string `json:"key"`
	Volume   int    `json:"volume"`
	Hold     bool   `json:"hold"`
}
