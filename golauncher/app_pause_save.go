package main

import (
	"os"
	"strconv"
	"time"
)

// Join: password bos ve oda sifreliyse arayuze "need_password" doner
func (a *App) Join(lobby uint64, password string) (result string) {
	// A room search that is still running must not swallow the click or the invite.
	for wait := time.Now(); time.Since(wait) < 10*time.Second; time.Sleep(100 * time.Millisecond) {
		a.mu.Lock()
		searching := a.busy && a.clientLobby == 0 && a.hostLobby == 0 && a.serverCmd == nil
		a.mu.Unlock()
		if !searching {
			break
		}
	}
	a.mu.Lock()
	if a.busy || a.clientLobby != 0 || a.hostLobby != 0 || !a.steam.Ready() {
		a.mu.Unlock()
		return "busy"
	}
	a.busy = true
	a.diagnosticRole = "guest"
	name := ""
	for _, l := range a.lobbies {
		if l.LobbyID == lobby {
			name = l.Name
		}
	}
	for _, l := range a.lanRooms {
		if l.LobbyID == lobby {
			name = l.Name
		}
	}
	shown := a.settings.LAN
	a.mu.Unlock()
	defer a.setBusy(false)
	a.steam.SetLAN(shown || a.isLANRoom(lobby)) // counts for this connection
	if _, err := os.Stat(a.path(clientExe)); err != nil {
		a.fail("err_exe", "path", a.path(clientExe))
		return "error"
	}
	compatibility := roomIdentity(a.root)
	if compatibility == "" {
		a.fail("err_save_module")
		return "error"
	}
	a.beginSession("guest")
	defer func() {
		if result != "ok" {
			a.endSession("guest")
		}
	}()
	a.setStatus("st_joining", "warn", "name", name)
	joined := false
	lobbyStart := time.Now()
	resultCode := -1
	for try := 0; try < 3 && !joined; try++ {
		if try > 0 {
			time.Sleep(time.Second)
		}
		started := time.Now()
		joined, resultCode = a.steam.JoinLobby(lobby)
		a.connectionMetric("lobby_join_attempt", time.Since(started), resultCode)
	}
	a.connectionMetric("lobby_join", time.Since(lobbyStart), resultCode)
	if !joined {
		a.setStatus("st_idle", "")
		a.fail("err_lobby_join")
		return "error"
	}
	a.recordDiagnostic("steam_lobby_joined", 0)
	if name == "" {
		name = a.steam.LobbyData(lobby, "name")
	}
	hostVersion := a.steam.LobbyData(lobby, "version")
	hostCompatibility := a.steam.LobbyData(lobby, "compatibility")
	roomToken := a.steam.LobbyData(lobby, "room_token")
	for wait := time.Now(); (hostVersion == "" || hostCompatibility == "" || roomToken == "") && time.Since(wait) < 5*time.Second; hostVersion = a.steam.LobbyData(lobby, "version") {
		a.steam.Pump() // room data can arrive shortly after the join
		time.Sleep(100 * time.Millisecond)
		hostCompatibility = a.steam.LobbyData(lobby, "compatibility")
		roomToken = a.steam.LobbyData(lobby, "room_token")
	}
	if hostVersion != versionTag || a.steam.LobbyData(lobby, lobbyTagKey) != lobbyTagVal {
		a.steam.LeaveLobby(lobby)
		a.setStatus("st_idle", "")
		a.failVersion(hostVersion)
		return "error"
	}
	if hostCompatibility != compatibility || len(roomToken) != 32 {
		a.steam.LeaveLobby(lobby)
		a.setStatus("st_idle", "")
		if theirs, mine, other := otherWSE(hostCompatibility, compatibility); other {
			a.fail("err_wse2_room", "host", theirs, "mine", mine)
			return "error"
		}
		a.fail("err_package_compatibility")
		return "error"
	}
	if a.steam.LobbyData(lobby, "has_password") == "1" && password == "" {
		a.steam.LeaveLobby(lobby)
		a.setStatus("st_idle", "")
		return "need_password"
	}
	host := a.steam.LobbyOwner(lobby)
	advertised, _ := strconv.ParseUint(a.steam.LobbyData(lobby, "host_sid"), 10, 64)
	if host == 0 || (advertised != 0 && advertised != host) {
		a.steam.LeaveLobby(lobby)
		a.setStatus("st_idle", "")
		a.fail("err_host_id")
		return "error"
	}
	if run := a.steam.LobbyData(lobby, "diagnostic_run"); reportLabel.MatchString(run) {
		a.mu.Lock()
		a.metricRun = run
		a.mu.Unlock()
		a.connectionMetric("room_linked", 0, 0)
	}
	a.log("Dunyaya baglaniliyor")
	ct := NewClientTunnel(a.steam, host, serverPort, password, battlePorts(), a.log)
	ct.compatibility, ct.room = compatibility, roomToken
	ct.onState = func(state string) { a.onLinkState(ct, state) }
	ct.onWorld = func(bool) { a.onWorldState(ct) }
	a.guestMu.Lock()
	a.guestRelaunch, a.guestWorld = false, 0
	a.guestMu.Unlock()
	if code, err := ct.ConnectAndStart(60 * time.Second); err != nil {
		a.steam.LeaveLobby(lobby)
		a.setStatus("st_idle", "")
		a.log("[TUNEL-ISTEMCI] Baglanti basarisiz")
		switch code {
		case "bad_pass":
			a.fail("err_bad_pass")
		case "bad_package", "bad_room":
			a.fail("err_package_compatibility")
		case "duplicate":
			a.fail("err_duplicate_connection")
		case "bad_version":
			a.failVersion(ct.hostVersion)
		case "port":
			a.fail("err_port")
		default:
			if a.steam.RelayAvailable() != 100 {
				a.fail("err_relay")
			} else {
				a.fail("err_host_timeout")
			}
		}
		return "error"
	}
	a.mu.Lock()
	a.clientLobby = lobby
	a.clientTun = ct
	a.mu.Unlock()
	if ct.hostClosed.Load() {
		a.onLinkState(ct, "closed")
		return "error"
	}
	a.recordDiagnostic("tunnel_authenticated", 0)
	if !ct.WorldUp() { // joined while the host's world restarts: open the game when it is back
		a.guestMu.Lock()
		a.guestRelaunch = true
		a.guestMu.Unlock()
		a.setStatus("st_world_recovering", "warn")
		if ct.WorldUp() { // it came back in between
			a.onWorldState(ct)
		}
		return "ok"
	}
	a.setStatus("st_join_ready", "ok")
	if result := a.LaunchGame(); result != "ok" && result != "running" {
		a.Leave()
		return "error"
	}
	return "ok"
}

func (a *App) failVersion(host string) {
	if host == "" {
		host = "?"
	}
	a.fail("err_lobby_version", "host", host, "mine", versionTag)
}

// onLinkState runs on the tunnel goroutine: only report, and leave from another goroutine.
func (a *App) onLinkState(ct *ClientTunnel, state string) {
	a.mu.Lock()
	current := a.clientTun == ct
	a.mu.Unlock()
	if !current {
		return
	}
	a.recordDiagnostic("tunnel_state_"+state, 0)
	a.connectionMetric("link_"+state, 0, 0)
	switch state {
	case "weak":
		a.setStatus("st_link_weak", "warn")
	case "lost":
		a.setStatus("st_link_lost", "err")
	case "ok":
		a.setStatus("st_link_ok", "ok")
	case "closed":
		go func() {
			a.Leave()
			a.fail("err_host_closed")
		}()
	}
}
