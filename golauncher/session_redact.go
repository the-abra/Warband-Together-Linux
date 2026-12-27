package main

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
)

func writeSessionLogs(out io.Writer, root, persona string, host, metricsOnly bool, from, to time.Time) {
	from = from.Truncate(time.Second).Add(-5 * time.Second)
	to = to.Add(90 * time.Second) // a closing server still writes its last lines
	type source struct {
		name     string
		modified time.Time
		data     []byte
	}
	m := &masker{root: root}
	var logs []source
	seen := map[[32]byte]bool{}
	patterns := []string{filepath.Join(root, "rgl_log.txt"), filepath.Join(root, "Logs", "rgl_log_*.txt")}
	if host {
		patterns = append(patterns, filepath.Join(root, "Logs", "coop_campaign_server*"), filepath.Join(root, "Logs", "coop_battle_*"),
			filepath.Join(root, "Logs", oldLogDir, "*.log"))
	}
	for _, pattern := range patterns {
		if root == "" {
			break
		}
		paths, _ := filepath.Glob(pattern)
		// WSE2 copies a log when it closes or crashes: keep the copy that names the crash.
		sort.SliceStable(paths, func(i, j int) bool {
			return strings.Contains(paths[i], "_crash") && !strings.Contains(paths[j], "_crash")
		})
		for _, path := range paths {
			st, err := os.Lstat(path)
			if err != nil || !st.Mode().IsRegular() || st.ModTime().Before(from) {
				continue
			}
			data, err := os.ReadFile(path)
			if err != nil {
				if !metricsOnly {
					fmt.Fprintf(out, "\n== %s ==\nokunamadi\n", filepath.Base(path))
				}
				continue
			}
			if sum := sha256.Sum256(data); seen[sum] {
				continue
			} else {
				seen[sum] = true
			}
			if !metricsOnly {
				m.learn(data)
			}
			logs = append(logs, source{filepath.Base(path), st.ModTime(), data})
		}
	}
	m.addName(persona)
	fmt.Fprintln(out, "\n== launcher ==")
	if data, err := os.ReadFile(filepath.Join(settingsDir(), "launcher.log")); err == nil {
		lines := launcherLines(bytes.NewReader(data), from, to)
		if metricsOnly {
			writeMeasurementLines(out, lines)
		} else {
			writeLines(out, m, lines)
		}
	} else {
		fmt.Fprintln(out, "okunamadi")
	}
	writeRuntimeMeasurements(out, root, host, from, to)
	sort.SliceStable(logs, func(i, j int) bool { return logs[i].modified.Before(logs[j].modified) })
	for i, log := range logs {
		lines := sessionLines(bytes.NewReader(log.data), log.modified, from, to)
		if len(lines) == 0 {
			continue // nothing from this session, for example an unused scene server
		}
		if metricsOnly {
			kind := "client"
			if strings.Contains(log.name, "coop_campaign_server") {
				kind = "campaign"
			} else if strings.Contains(log.name, "coop_battle_") {
				kind = "worker"
			}
			fmt.Fprintf(out, "\n== %s %d ==\n", kind, i+1)
			writeMeasurementLines(out, lines)
		} else {
			fmt.Fprintf(out, "\n== %s (son yazim %s) ==\n", log.name, log.modified.Format(time.DateTime))
			writeLines(out, m, lines)
		}
	}
}

// trimLauncherLog keeps the file from growing forever.
func trimLauncherLog() {
	path := filepath.Join(settingsDir(), "launcher.log")
	if st, err := os.Stat(path); err != nil || st.Size() < 4<<20 {
		return
	}
	if data, err := os.ReadFile(path); err == nil {
		data = data[len(data)-1<<20:]
		if i := bytes.IndexByte(data, '\n'); i >= 0 {
			data = data[i+1:]
		}
		_ = os.WriteFile(path, data, 0o644)
	}
}
