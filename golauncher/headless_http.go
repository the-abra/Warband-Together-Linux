package main

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"
)

func (s *headlessState) handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, r *http.Request) {
		s.mu.RLock()
		active := 0
		if s.gw != nil {
			active = s.gw.activeClients()
		}
		resp := map[string]any{
			"status":         "ok",
			"version":        appVersion,
			"build":          buildName,
			"world_id":       s.worldID,
			"uptime_sec":     int(time.Since(s.startedAt).Seconds()),
			"scene_slots":    s.sceneSlots,
			"paused":         s.paused,
			"last_save_at":   s.lastSaveAt,
			"active_clients": active,
			"direct_udp":     s.directUDPOn,
			"direct_addr":    s.directAddr,
		}
		s.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(resp)
	})

	cmdEndpoint := func(cmd string, update func()) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			if r.Method != http.MethodPost {
				http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
				return
			}
			if !s.authorize(r) {
				http.Error(w, "unauthorized", http.StatusUnauthorized)
				return
			}
			if err := writeCoopCmd(s.storageDir, cmd); err != nil {
				http.Error(w, err.Error(), http.StatusInternalServerError)
				return
			}
			s.mu.Lock()
			if update != nil {
				update()
			}
			s.mu.Unlock()
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(map[string]string{"ok": "true", "cmd": cmd})
		}
	}

	mux.HandleFunc("/admin/save", cmdEndpoint("save", func() {
		s.lastSaveAt = time.Now().UTC().Format(time.RFC3339)
	}))
	mux.HandleFunc("/admin/pause", cmdEndpoint("pause", func() {
		s.paused = true
	}))
	mux.HandleFunc("/admin/resume", cmdEndpoint("resume", func() {
		s.paused = false
	}))
	return mux
}

func runHeadlessServer(args []string) error {
	fs := flag.NewFlagSet("headless", flag.ContinueOnError)
	storageDir := fs.String("storage-dir", envOr("COOP_STORAGE_DIR", "/data/saves"), "WSE2 storage directory for coop_cmd.txt and saves")
	worldID := fs.String("world-id", envOr("COOP_WORLD_ID", "default"), "World identifier")
	adminAddr := fs.String("admin-addr", envOr("COOP_ADMIN_ADDR", "127.0.0.1:7289"), "HTTP health/admin bind address")
	adminToken := fs.String("admin-token", os.Getenv("COOP_ADMIN_TOKEN"), "Bearer token for POST /admin/* endpoints")
	directAddr := fs.String("direct-udp-addr", os.Getenv("COOP_DIRECT_UDP_ADDR"), "Optional Direct UDP gateway listen address (e.g. 0.0.0.0:7290)")
	directToken := fs.String("direct-udp-token", os.Getenv("COOP_DIRECT_UDP_TOKEN"), "Auth token required for Direct UDP clients")
	sceneSlots := fs.Int("scene-slots", battleStart, "Number of scene server slots (1..12)")
	if err := fs.Parse(args); err != nil {
		return err
	}

	state := &headlessState{
		startedAt:  time.Now(),
		storageDir: *storageDir,
		worldID:    *worldID,
		adminToken: *adminToken,
		sceneSlots: *sceneSlots,
	}

	if *directAddr != "" {
		gw, err := newDirectUDPGateway(*directAddr, *directToken, *sceneSlots)
		if err != nil {
			return fmt.Errorf("start direct UDP gateway: %w", err)
		}
		state.gw = gw
		state.directUDPOn = true
		state.directAddr = gw.addr()
		defer gw.Close()
		fmt.Printf("[HEADLESS] Direct UDP gateway listening on %s\n", gw.addr())
	}

	srv := &http.Server{
		Addr:              *adminAddr,
		Handler:           state.handler(),
		ReadHeaderTimeout: 5 * time.Second,
		IdleTimeout:       30 * time.Second,
	}
	errCh := make(chan error, 1)
	go func() {
		fmt.Printf("[HEADLESS] Admin/health HTTP listening on %s (world=%s, slots=%d)\n", *adminAddr, *worldID, *sceneSlots)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			errCh <- err
		}
	}()

	sig := make(chan os.Signal, 1)
	signal.Notify(sig, os.Interrupt, syscall.SIGTERM)
	select {
	case s := <-sig:
		fmt.Printf("[HEADLESS] Received %s, requesting graceful save...\n", s)
		_ = writeCoopCmd(*storageDir, "save")
		time.Sleep(1500 * time.Millisecond)
	case err := <-errCh:
		return err
	}

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	return srv.Shutdown(ctx)
}

func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}
