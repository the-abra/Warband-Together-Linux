package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// SetWorldPaused lets only the host pause or resume campaign map time via the local console helper.
func (a *App) SetWorldPaused(paused bool) bool {
	a.mu.Lock()
	cmd, ours, waiting := a.serverCmd, a.serverOurs, a.waitingServer
	a.mu.Unlock()
	if !ours || waiting || cmd == nil || !cmd.alive() || cmd.cmd == nil || cmd.cmd.Process == nil {
		return false
	}
	pid := cmd.cmd.Process.Pid
	var target, opposite string
	if paused {
		target, opposite = pauseRequestFile(pid), resumeRequestFile(pid)
	} else {
		target, opposite = resumeRequestFile(pid), pauseRequestFile(pid)
	}
	_ = os.Remove(opposite)
	if os.WriteFile(target, nil, 0o600) != nil {
		return false
	}
	a.mu.Lock()
	a.worldPaused = paused
	a.mu.Unlock()
	if paused {
		a.log("[HARITA] Ev sahibi haritayi duraklatma istegi gonderdi.")
	} else {
		a.log("[HARITA] Ev sahibi haritayi devam ettirme istegi gonderdi.")
	}
	return true
}

const closingSaveLimit = 10 * time.Second

// closingSaveResult only accepts the explicit verification marker for the selected slot.
func closingSaveResult(data []byte, slot int) int {
	result := 0
	for _, line := range strings.Split(string(data), "\n") {
		line = strings.ReplaceAll(line, "KAYIT_ODA:", "KAYIT ODA:")
		_, value, ok := strings.Cut(line, "[COOP] KAYIT ODA: ")
		if !ok {
			continue
		}
		value = strings.TrimSpace(value)
		if value == fmt.Sprintf("verified slot=%d", slot) {
			result = 1
		} else if value == "failed" || strings.HasPrefix(value, "verified slot=") {
			result = -1
		}
	}
	return result
}

// closeSaveDigest checks the actual selected file; an absent file is valid for a new world.
func closeSaveDigest(root string, slot int, backup bool) (string, bool) {
	paths, err := worldSaveFiles(root, slot)
	if err != nil || len(paths) > 1 {
		return "", false
	}
	if len(paths) == 0 {
		return "", true
	}
	data, err := os.ReadFile(paths[0])
	if err != nil || len(data) == 0 {
		return "", false
	}
	digest := sha(data)
	if backup {
		// Keep one independently verified prior file per slot, outside the save scan.
		target := paths[0] + ".closing-backup"
		if err := writeFileAtomic(target, data); err != nil {
			return "", false
		}
		copy, err := os.ReadFile(target)
		if err != nil || sha(copy) != digest {
			return "", false
		}
	}
	return digest, true
}

// saveBeforeClosing asks the running world for a verified final save. Retry once on an explicit failure.
func (a *App) saveBeforeClosing(process *procHandle, slot int) {
	if process.cmd == nil || process.cmd.Process == nil {
		return
	}
	before, inspectOK := closeSaveDigest(a.root, slot, true)
	request := saveRequestFile(process.cmd.Process.Pid)
	defer os.Remove(request)
	deadline := time.Now().Add(closingSaveLimit)
	a.logf("[KAYIT] Oda kapanmadan dunya kaydediliyor (yuva %d) / Saving world before closing", slot)
	for attempt := 0; attempt < 2 && inspectOK && process.alive() && time.Now().Before(deadline); attempt++ {
		mark := a.serverLogState()
		if os.WriteFile(request, nil, 0o600) != nil {
			break
		}
		result := 0
		received := waitForSave(process, time.Until(deadline), func() bool {
			data, err := os.ReadFile(a.path(filepath.Join("Logs", "coop_campaign_server.log")))
			if err != nil {
				return false
			}
			result = closingSaveResult(newServerLog(data, mark), slot)
			return result != 0
		})
		if !received {
			break
		}
		if result == 1 {
			after, ok := closeSaveDigest(a.root, slot, false)
			if ok && after != "" && after != before {
				a.log("[KAYIT] Dunya kaydi dogrulandi. / World save verified.")
				return
			}
		}
	}
	a.log("[KAYIT] Son kayit dogrulanamadi; ilerleme kaybi olabilir. / Final save could not be verified; progress may be lost.")
}

func waitForSave(process *procHandle, limit time.Duration, saved func() bool) bool {
	for end := time.Now().Add(limit); time.Now().Before(end) && process.alive(); time.Sleep(100 * time.Millisecond) {
		if saved() {
			return true
		}
	}
	return false
}

func (a *App) StopHost() {
	a.worldMu.Lock()
	defer a.worldMu.Unlock()
	a.stopHost()
}

func (a *App) stopHost() {
	a.mu.Lock()
	ht, lid := a.hostTun, a.hostLobby
	a.hostTun, a.hostLobby = nil, 0
	a.mu.Unlock()
	if ht != nil {
		ht.Stop()
	}
	if lid != 0 {
		a.steam.LeaveLobby(lid)
	}
	a.stopServers()
	a.closeGame()
	if lid != 0 {
		a.log("Dunya kapatildi.")
	}
}

func (a *App) Invite(friend uint64) {
	a.mu.Lock()
	lid := a.hostLobby
	name := ""
	for _, f := range a.friends {
		if f.SteamID == friend {
			name = f.Name
		}
	}
	a.mu.Unlock()
	if lid == 0 {
		return
	}
	if a.steam.Invite(lid, friend) {
		a.setStatus("st_invite_sent", "ok", "name", name)
	} else {
		a.setStatus("st_invite_sent", "err", "name", name)
	}
}

// ---------------------------------------------------------------- katilma

func (a *App) RefreshLobbies() {
	a.mu.Lock()
	if a.busy || !a.steam.Ready() || a.clientLobby != 0 {
		a.mu.Unlock()
		return
	}
	a.busy = true
	own := a.hostLobby
	a.mu.Unlock()
	defer a.setBusy(false)
	a.setStatus("st_searching", "")
	ls := []Lobby{}
	for _, l := range a.steam.ListLobbies() {
		if l.LobbyID != own {
			ls = append(ls, l)
		}
	}
	a.mu.Lock()
	a.lobbies = ls
	a.mu.Unlock()
	a.setStatus("st_rooms", "", "count", strconv.Itoa(len(ls)))
}
