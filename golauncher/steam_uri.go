package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// steamLaunchEnabled reports whether game launch should be handed off to the
// host Steam client via the Steam Launch Options wrapper (tools/linux/steam-launch-wrapper.sh).
func steamLaunchEnabled(getenv func(string) string) bool {
	return getenv("COOP_LAUNCH_VIA_STEAM") == "1" && strings.TrimSpace(getenv("COOP_STEAM_REQ_FILE")) != ""
}

// writeSteamLaunchRequest atomically writes one-arg-per-line WSE2 arguments so the
// native Linux Steam watcher invokes `steam steam://rungameid/48700`.
func writeSteamLaunchRequest(reqPath string, args []string) error {
	if strings.TrimSpace(reqPath) == "" {
		return fmt.Errorf("empty steam launch request path")
	}
	if err := os.MkdirAll(filepath.Dir(reqPath), 0o755); err != nil {
		return err
	}
	var b strings.Builder
	for _, arg := range args {
		b.WriteString(arg)
		b.WriteByte('\n')
	}
	tmp := reqPath + ".tmp"
	if err := os.WriteFile(tmp, []byte(b.String()), 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, reqPath)
}

func steamLaunchURI(appID int) string {
	return fmt.Sprintf("steam://rungameid/%d", appID)
}
