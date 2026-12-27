package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
)

// sessionLines keeps the useful lines of a WSE2 log that fall into the window. The log has no
// dates: its last line was written at the file's modification time.
func sessionLines(in io.Reader, modified, from, to time.Time) []string {
	scanner := bufio.NewScanner(in)
	scanner.Buffer(make([]byte, 64<<10), 1<<20)
	var out []string
	repeats := map[string]int{}
	inside := false
	y, mo, d := modified.Date()
	for scanner.Scan() {
		line := strings.TrimRight(scanner.Text(), "\r ")
		if c := logClock.FindStringSubmatch(line); c != nil {
			var h, mi, s int
			fmt.Sscan(c[1], &h)
			fmt.Sscan(c[2], &mi)
			fmt.Sscan(c[3], &s)
			at := time.Date(y, mo, d, h, mi, s, 0, modified.Location())
			if at.After(modified.Add(time.Hour)) {
				at = at.AddDate(0, 0, -1)
			}
			inside = !at.Before(from) && !at.After(to)
		}
		if !inside || !logKeep.MatchString(line) || logDrop.MatchString(line) {
			continue
		}
		if logNoisy.MatchString(line) {
			key := digits.ReplaceAllString(line, "#")
			if repeats[key]++; repeats[key] > repeatLimit {
				continue
			}
		}
		out = append(out, line)
	}
	skipped := 0
	for _, n := range repeats {
		skipped += max(0, n-repeatLimit)
	}
	if skipped > 0 {
		out = append(out, fmt.Sprintf("(%d tekrarlanan hata satiri atlandi)", skipped))
	}
	return out
}

// launcherLines reads launcher.log, whose lines carry the full date.
func launcherLines(in io.Reader, from, to time.Time) []string {
	scanner := bufio.NewScanner(in)
	scanner.Buffer(make([]byte, 64<<10), 1<<20)
	var out []string
	for scanner.Scan() {
		line := strings.TrimRight(scanner.Text(), "\r ")
		if len(line) < 21 || line[0] != '[' {
			continue
		}
		at, err := time.ParseInLocation(time.DateTime, line[1:20], from.Location())
		if err == nil && !at.Before(from) && !at.After(to) && !logDrop.MatchString(line) {
			out = append(out, line)
		}
	}
	return out
}

func writeLines(out io.Writer, m *masker, lines []string) {
	if len(lines) == 0 {
		fmt.Fprintln(out, "bu zaman araliginda kayit yok")
		return
	}
	size := 0
	first := len(lines)
	for first > 0 && size < logTail {
		first--
		size += len(lines[first]) + 1
	}
	if first > 0 {
		fmt.Fprintf(out, "(ilk %d satir sigmadi, son kisim asagida)\n", first)
	}
	for _, line := range lines[first:] {
		if clean, ok := connectionLine(line); ok {
			fmt.Fprintln(out, clean)
		} else if !strings.Contains(line, "[COOP-LINK]") && !strings.Contains(line, "[COOP-CONN]") && !strings.Contains(line, "[COOP-ROUTE]") && !strings.Contains(line, "[COOP-OBS]") {
			fmt.Fprintln(out, m.clean(line))
		}
	}
}

const (
	oldLogDir      = "eski"
	oldLogSessions = 10
)

// WSE2 opens the configured log directly. A fresh install has no earlier log to archive.
func prepareServerLogs(root string) error {
	dir := filepath.Join(root, "Logs")
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	probe, err := os.CreateTemp(dir, ".coop-write-*")
	if err != nil {
		return err
	}
	if err := probe.Close(); err != nil {
		os.Remove(probe.Name())
		return err
	}
	return os.Remove(probe.Name())
}

// archiveLogs moves the logs of the last room out of the way: a starting server overwrites its own log.
// The time of the last line names the copy. The files of the last oldLogSessions rooms are kept.
func archiveLogs(root string, now time.Time, log func(string), names ...string) {
	dir := filepath.Join(root, "Logs", oldLogDir)
	for _, name := range names {
		path := filepath.Join(root, "Logs", name)
		st, err := os.Lstat(path)
		if err != nil || !st.Mode().IsRegular() || st.Size() == 0 {
			continue
		}
		if err := os.MkdirAll(dir, 0o755); err != nil {
			log("[GUNLUK] eski klasoru acilamadi: " + err.Error())
			return
		}
		stamp := st.ModTime()
		if stamp.After(now) {
			stamp = now
		}
		target := filepath.Join(dir, stamp.Format("2006-01-02_15.04.05")+"_"+name)
		if err := os.Rename(path, target); err != nil {
			log("[GUNLUK] " + name + " tasinamadi: " + err.Error())
		}
	}
	kinds := []string{"coop_campaign_server.log"}
	for slot := 0; slot < battleSlots; slot++ {
		kinds = append(kinds, fmt.Sprintf("coop_battle_%d.log", slot))
	}
	for _, kind := range kinds {
		old, _ := filepath.Glob(filepath.Join(dir, "????-??-??_??.??.??_"+kind))
		sort.Strings(old)
		for len(old) > oldLogSessions {
			os.Remove(old[0])
			old = old[1:]
		}
	}
}

// WSE2 writes one numeric measurement file per campaign/worker process.
func writeRuntimeMeasurements(out io.Writer, root string, host bool, from, to time.Time) {
	if root == "" {
		return
	}
	directory := filepath.Join(root, "WSE", modName)
	patterns := []string{"coop_metrics_client.log"}
	if host {
		patterns = append(patterns, "coop_metrics_campaign_*.log", "coop_metrics_worker_*.log")
	}
	for _, pattern := range patterns {
		paths, _ := filepath.Glob(filepath.Join(directory, pattern))
		for i, path := range paths {
			info, err := os.Lstat(path)
			if err != nil || !info.Mode().IsRegular() || info.ModTime().Before(from) {
				continue
			}
			file, err := os.Open(path)
			if err != nil {
				continue
			}
			lines := launcherLines(file, from, to)
			file.Close()
			if len(lines) == 0 {
				continue
			}
			kind := "client"
			if strings.Contains(pattern, "campaign") {
				kind = "campaign"
			} else if strings.Contains(pattern, "worker") {
				kind = "worker"
			}
			fmt.Fprintf(out, "\n== %s metrics %d ==\n", kind, i+1)
			writeMeasurementLines(out, lines)
		}
	}
}

// writeSessionLogs exports the logs of one play session: the launcher, the player's game and,
// for the host, the campaign and scene servers including the copies that crashes leave behind.
func writeMeasurementLines(out io.Writer, lines []string) {
	for _, line := range lines {
		if clean, ok := connectionLine(line); ok {
			fmt.Fprintln(out, clean)
		} else if f := diagnosticPatterns[0].FindStringSubmatch(line); f != nil {
			fmt.Fprintf(out, "[COOP-PERF] stage=%s slot=%s bid=%s gen=%s t_ms=%s\n", f[1], f[2], f[3], f[4], f[5])
		}
	}
}
