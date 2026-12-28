package main

import (
	"bytes"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

func campaignWorldLog(data []byte, mark logMark, loadSave bool) []byte {
	data = newServerLog(data, mark)
	marker := []byte("[COOP] Campaign server world initialized")
	if loadSave {
		marker = []byte("[COOP] Kampanya sunucusu kayit yuklendi")
	}
	world := bytes.LastIndex(data, marker)
	if world < 0 {
		return nil
	}
	return data[world+len(marker):]
}

func campaignReady(data []byte, mark logMark, loadSave bool) bool {
	afterWorld := campaignWorldLog(data, mark, loadSave)
	return bytes.Contains(afterWorld, []byte("[COOP] HAZIR:")) &&
		bytes.Contains(afterWorld, []byte("[COOP] Konsol IPC tetigi aktif."))
}

// waitCampaignReady returns current=false when the host closed the world meanwhile.
func (a *App) waitCampaignReady(process *procHandle, mark logMark, loadSave bool) (ready, current bool) {
	t0 := time.Now()
	for time.Since(t0) < serverReadyTimeout {
		a.mu.Lock()
		current = a.serverCmd == process
		a.mu.Unlock()
		if !current {
			return false, false
		}
		if !process.alive() {
			break
		}
		data, err := os.ReadFile(a.path(filepath.Join("Logs", "coop_campaign_server.log")))
		if err == nil && campaignReady(data, mark, loadSave) {
			return true, true
		}
		a.setStatus("st_server_wait", "warn", "sec", strconv.Itoa(int(time.Since(t0).Seconds())))
		time.Sleep(500 * time.Millisecond)
	}
	return false, true
}

func (a *App) waitServerThenLaunch(process *procHandle, mark logMark, loadSave bool, roomName, password string) {
	started := time.Now()
	ready, current := a.waitCampaignReady(process, mark, loadSave)
	code := 0
	if !ready {
		code = 1
	}
	if !current {
		code = 2
	}
	a.connectionMetric("campaign_ready", time.Since(started), code)
	if !current {
		return
	}
	a.worldMu.Lock()
	defer a.worldMu.Unlock()
	a.mu.Lock()
	hosting := a.serverCmd == process
	a.mu.Unlock()
	if !hosting {
		return
	}
	if !ready || !process.alive() {
		a.stopHost()
		a.fail("err_campaign_not_ready")
		return
	}
	a.recordDiagnostic("campaign_ready", 0)
	if !a.openHostLobby(roomName, password) {
		a.stopServers()
		a.setStatus("st_idle", "")
		return
	}
	a.mu.Lock()
	a.waitingServer = false
	a.mu.Unlock()
	a.setStatus("st_host_ready", "ok")
	a.LaunchGame()
}

// A private console helper posts the tick to WSE2's game loop. The HTTP query
// worker must never execute campaign scripts or touch the shared Lua VM.
// watchSaveSize writes the size of the world file to the launcher log after every save.
func (a *App) watchSaveSize(process *procHandle) {
	a.mu.Lock()
	slot := a.hostWorld.Slot
	a.mu.Unlock()
	var seen, pending time.Time
	for {
		if files, err := worldSaveFiles(a.root, slot); err == nil && len(files) == 1 {
			if info, err := os.Stat(files[0]); err == nil {
				at := info.ModTime()
				if seen.IsZero() {
					seen = at // this one was loaded
				}
				if at.Equal(pending) && !at.Equal(seen) { // unchanged since the last look: complete
					seen = at
					a.logf("[KAYIT] dunya dosyasi %d bayt", info.Size())
				}
				pending = at
			}
		}
		select {
		case <-process.done:
			return
		case <-time.After(3 * time.Second):
		}
	}
}

func (a *App) runCampaignTicker(process *procHandle, mark logMark, loadSave bool) {
	go a.watchSaveSize(process)
	go a.watchPause(process, mark.size)
	// WSE2 replaces its console during startup. Wait for the world to initialize
	// before opening the console input handle.
	for process.alive() {
		data, err := os.ReadFile(a.path(filepath.Join("Logs", "coop_campaign_server.log")))
		if err == nil && bytes.Contains(campaignWorldLog(data, mark, loadSave), []byte("[COOP] HAZIR:")) {
			break
		}
		select {
		case <-process.done:
			return
		case <-time.After(250 * time.Millisecond):
		}
	}
	for process.alive() {
		err := runCampaignTickerProcess(process.cmd.Process.Pid)
		if err == nil || !process.alive() {
			return
		}
		a.logf("[TICK] Kampanya konsolu tetigi kesildi, yeniden deneniyor: %v", err)
		select {
		case <-process.done:
			return
		case <-time.After(time.Second):
		}
	}
}

func (a *App) startBattleServers() {
	a.stopBattleServers()
	if _, err := os.Stat(a.path(battleExe)); err != nil {
		a.logf("[SAVAS] Bulunamadi: %s", a.path(battleExe))
		return
	}
	exe, problem := battleServerExe(a.root)
	if problem != "" {
		a.logf("[SAVAS] Sahne sunucusu yamasiz calisiyor: %s", problem)
	}
	a.mu.Lock()
	a.battleRun = exe
	a.mu.Unlock()
	names := []string{}
	for s := 0; s < battleSlots; s++ {
		names = append(names, fmt.Sprintf("coop_battle_%d.log", s))
	}
	archiveLogs(a.root, time.Now(), a.log, names...)
	_ = os.Remove(a.scenePoolPath())
	for s := 0; s < battleStart; s++ {
		a.launchBattle(s)
	}
}

// WSE2 keeps the storage of the dedicated servers under the game folder.
func (a *App) scenePoolPath() string {
	return a.path(filepath.Join("WSE", modName, scenePoolFile))
}

// wantedScenes: how many scene servers the campaign server asked for (battle_ipc.lua scene_pool_tick).
func (a *App) wantedScenes() int {
	b, err := os.ReadFile(a.scenePoolPath())
	if err != nil || len(b) > 8 {
		return 0
	}
	n, err := strconv.Atoi(strings.TrimSpace(string(b)))
	if err != nil {
		return 0
	}
	return min(max(n, 0), battleSlots)
}
