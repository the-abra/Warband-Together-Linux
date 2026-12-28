package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

const coopCmdFileName = "coop_cmd.txt"

var allowedCoopCommands = func() map[string]bool {
	m := make(map[string]bool, len(ipcCfg.AllowedControlCommands))
	for _, cmd := range ipcCfg.AllowedControlCommands {
		m[strings.ToLower(strings.TrimSpace(cmd))] = true
	}
	return m
}()

// coopCmdPath returns the cross-platform control file path inside WSE2 storage.
func coopCmdPath(storageDir string) string {
	return filepath.Join(storageDir, coopCmdFileName)
}

// writeCoopCmd atomically writes a validated control command (save, pause, resume, ping, tick)
// for the campaign server Lua loop (coop_cmd_file_read).
func writeCoopCmd(storageDir, cmd string) error {
	normalized := strings.ToLower(strings.TrimSpace(cmd))
	if !allowedCoopCommands[normalized] {
		return fmt.Errorf("unsupported coop command: %q", cmd)
	}
	if err := os.MkdirAll(storageDir, 0o755); err != nil {
		return err
	}
	target := coopCmdPath(storageDir)
	tmp := target + ".tmp"
	if err := os.WriteFile(tmp, []byte(normalized+"\n"), 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, target)
}

// readCoopCmd reads and clears a pending control command if present.
func readCoopCmd(storageDir string) (string, error) {
	target := coopCmdPath(storageDir)
	data, err := os.ReadFile(target)
	if err != nil {
		if os.IsNotExist(err) {
			return "", nil
		}
		return "", err
	}
	cmd := strings.ToLower(strings.TrimSpace(string(data)))
	_ = os.Remove(target)
	if !allowedCoopCommands[cmd] {
		return "", nil
	}
	return cmd, nil
}
