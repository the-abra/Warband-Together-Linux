package main

import (
	"bytes"
	"os"
	"path/filepath"
	"time"
)

// recoverWorld starts a crashed campaign server again from its last save. The room and the
// tunnel stay open, and guests reopen their game when the world is back. worldMu must be held.
func (a *App) recoverWorld() bool {
	a.mu.Lock()
	recent := a.recoveries[:0:0]
	for _, at := range a.recoveries {
		if time.Since(at) < recoveryWindow {
			recent = append(recent, at)
		}
	}
	a.recoveries = recent
	ht, world := a.hostTun, a.hostWorld
	a.mu.Unlock()
	saves, err := worldSaveFiles(a.root, world.Slot)
	if ht == nil || len(recent) >= recoveryLimit || err != nil || campaignStartError(saves, false) != "" {
		return false
	}
	a.log("[KURTARMA] Dunya sunucusu kapandi, son kayittan yeniden aciliyor.")
	a.setStatus("st_world_recovering", "warn")
	ht.SetWorld(false)
	a.stopBattleServers()
	a.mu.Lock()
	a.recoveries = append(a.recoveries, time.Now())
	a.mu.Unlock()
	a.recordDiagnostic("campaign_recovery_started", 0)
	a.connectionMetric("campaign_recovery_started", 0, 0)
	relaunch := a.gameWanted()
	a.closeGame()
	ph, mark, ok := a.startCampaign(true)
	if !ok {
		return false
	}
	go a.runCampaignTicker(ph, mark, true)
	go a.finishRecovery(ph, mark, relaunch)
	return true
}

func (a *App) finishRecovery(process *procHandle, mark logMark, relaunch bool) {
	started := time.Now()
	ready, current := a.waitCampaignReady(process, mark, true)
	code := 0
	if !ready {
		code = 1
	}
	a.connectionMetric("campaign_recovery_ready", time.Since(started), code)
	if !current || (!ready && !process.alive()) {
		return // closed by the host, or pollLoop handles the next crash
	}
	a.worldMu.Lock()
	defer a.worldMu.Unlock()
	a.mu.Lock()
	current = a.serverCmd == process
	ht := a.hostTun
	a.mu.Unlock()
	if !current || !process.alive() {
		return
	}
	if !ready {
		a.stopHost()
		a.fail("err_campaign_not_ready")
		return
	}
	a.recordDiagnostic("campaign_recovery_ready", 0)
	a.log("[KURTARMA] Dunya yeniden hazir.")
	a.startBattleServers()
	a.mu.Lock()
	a.waitingServer = false
	a.mu.Unlock()
	a.setStatus("st_world_recovered", "ok")
	if ht != nil {
		ht.SetWorld(true)
	}
	if relaunch {
		a.LaunchGame()
	}
}

// gameWanted reports whether the player had the game open when the world went down.
// The game may close by itself a moment before the launcher hears about the crash.
func (a *App) gameWanted() bool {
	a.mu.Lock()
	gc := a.gameCmd
	a.mu.Unlock()
	return gc != nil && (gc.alive() || time.Since(gc.ended) < 90*time.Second)
}

// onWorldState runs on the tunnel goroutine, so the work happens in another one.
func (a *App) onWorldState(ct *ClientTunnel) {
	go func() {
		a.guestMu.Lock()
		defer a.guestMu.Unlock()
		a.mu.Lock()
		current := a.clientTun == ct
		a.mu.Unlock()
		if !current {
			return
		}
		state := ct.world.Load()
		if state == a.guestWorld {
			return
		}
		a.guestWorld = state
		a.guestRelaunch = a.guestRelaunch || a.gameWanted()
		a.closeGame()
		if state%2 == 0 {
			a.recordDiagnostic("tunnel_world_down", 0)
			a.connectionMetric("world_down", 0, 0)
			a.setStatus("st_world_recovering", "warn")
			return
		}
		a.recordDiagnostic("tunnel_world_up", 0)
		a.connectionMetric("world_up", 0, 0)
		if !a.guestRelaunch {
			a.setStatus("st_link_ok", "ok")
			return
		}
		a.guestRelaunch = false
		a.setStatus("st_world_recovered", "ok")
		a.LaunchGame()
	}()
}

// reconnectSteam opens a new connection to the Steam program. After Steam was restarted, or lost its own line,
// the old one still takes requests but never answers them (22.12.2026: nine lobbies in a row timed out).
func (a *App) reconnectSteam() {
	a.log("[STEAM] Cevap yok, Steam baglantisi yenileniyor")
	a.steam.Shutdown()
	time.Sleep(500 * time.Millisecond)
	err := a.steam.Init(a.root)
	code := 1
	if err != nil {
		a.logf("[STEAM] %v", err)
		code = 0
	}
	a.connectionMetric("steam_reconnect", 0, code)
}

func (a *App) openHostLobby(roomName, password string) bool {
	a.setStatus("st_lobby_creating", "warn")
	var lid uint64
	var result int
	for try := 0; try < 3; try++ {
		if lid, result = a.createRoom(roomName, password); lid != 0 {
			break
		}
		a.recordDiagnostic("steam_lobby_result", result)
		if result == steamNoAnswer {
			a.reconnectSteam()
		}
		time.Sleep(2 * time.Second)
	}
	a.recordDiagnostic("steam_lobby_result", result)
	if lid == 0 {
		if result == 3 {
			a.fail("err_lobby_offline")
		} else if result == steamNoAnswer {
			a.fail("err_steam_silent")
		} else {
			a.fail("err_lobby_create")
		}
		return false
	}
	ht := NewHostTunnel(a.steam, serverPort, password, battlePorts(), a.log)
	a.mu.Lock()
	ht.compatibility, ht.room = a.hostCompatibility, a.hostRoomToken
	a.mu.Unlock()
	ht.member = func(peer uint64) bool {
		a.mu.Lock()
		room := a.hostLobby
		a.mu.Unlock()
		return a.steam.LobbyHasMember(room, peer)
	}
	a.mu.Lock()
	a.hostLobby = lid
	a.hostRoom, a.hostPass = roomName, password
	a.hostTun = ht
	a.mu.Unlock()
	ht.Start()
	a.startBattleServers()
	return true
}

func (a *App) serverLogState() logMark {
	p := a.path(filepath.Join("Logs", "coop_campaign_server.log"))
	st, err := os.Stat(p)
	if err != nil {
		return logMark{}
	}
	b, _ := os.ReadFile(p)
	if len(b) > 120 {
		b = b[:120]
	}
	return logMark{size: st.Size(), head: b}
}

// newServerLog returns what the server wrote after the mark.
func newServerLog(data []byte, mark logMark) []byte {
	if len(mark.head) > 0 && bytes.HasPrefix(data, mark.head) {
		if int64(len(data)) <= mark.size {
			return nil
		}
		data = data[mark.size:]
	}
	return data
}
