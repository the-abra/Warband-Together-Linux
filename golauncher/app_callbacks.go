package main

import (
	"fmt"
	"strconv"
	"strings"
	"time"
)

// A Steam outage silently removes the lobby. Players already inside keep their tunnel;
// a new lobby lets others join again.
func (a *App) keepRoomOpen() {
	a.mu.Lock()
	lid, room, pass := a.hostLobby, a.hostRoom, a.hostPass
	a.mu.Unlock()
	if lid == 0 || a.steam.LobbyOwner(lid) == a.steam.SteamID() {
		a.lobbyMisses = 0
		return
	}
	if a.lobbyMisses++; a.lobbyMisses < 3 {
		return
	}
	a.lobbyMisses = 0
	a.log("[STEAM] Oda kaybolmus, yeniden aciliyor.")
	next, result := a.createRoom(room, pass)
	a.recordDiagnostic("steam_lobby_reopened", result)
	if next == 0 {
		return
	}
	a.mu.Lock()
	current := a.hostLobby == lid
	if current {
		a.hostLobby = next
	}
	a.mu.Unlock()
	if !current { // the world was closed meanwhile
		a.steam.LeaveLobby(next)
		return
	}
	a.steam.LeaveLobby(lid)
}

func (a *App) pollLoop() {
	lastRoomCheck := time.Now()
	var lastAwake time.Time
	for {
		a.mu.Lock()
		tunnels := a.hostTun != nil || a.clientTun != nil
		a.mu.Unlock()
		if !tunnels {
			a.steam.Pump()
		}
		r := a.steam.RelayAvailable()
		a.mu.Lock()
		a.relay = r
		srv := a.serverCmd
		ours := a.serverOurs
		hosting := a.hostLobby != 0
		a.mu.Unlock()
		if ours && srv != nil && !srv.alive() {
			a.mu.Lock()
			if a.serverCmd == srv {
				a.serverOurs = false
				a.addDiagnosticLocked("campaign_process_exit", srv.exitCode)
			}
			a.mu.Unlock()
			a.setStatus("st_server_died", "err")
			if hosting {
				a.worldMu.Lock()
				a.mu.Lock()
				current := a.serverCmd == srv
				a.mu.Unlock()
				if current && !a.recoverWorld() {
					a.stopHost()
				}
				a.worldMu.Unlock()
			}
		}
		if (hosting || tunnels) && time.Since(lastAwake) >= 30*time.Second {
			lastAwake = time.Now()
			keepAwake()
		}
		a.lanTick()
		if hosting {
			a.checkBattleServers()
			a.growScenes()
			if time.Since(lastRoomCheck) >= 5*time.Second {
				lastRoomCheck = time.Now()
				a.keepRoomOpen()
			}
		}
		select {
		case <-a.stopPoll:
			if a.lanBeacon != nil {
				a.lanBeacon.Close()
			}
			return
		case <-time.After(500 * time.Millisecond):
		}
	}
}

func (a *App) refreshFriends() {
	if !a.steam.Ready() {
		return
	}
	fr := a.steam.Friends()
	sortFriends(fr)
	a.mu.Lock()
	a.friends = fr
	a.mu.Unlock()
}

func sortFriends(fr []Friend) {
	for i := 1; i < len(fr); i++ {
		for j := i; j > 0; j-- {
			a, b := fr[j-1], fr[j]
			ak := (a.State == 0)
			bk := (b.State == 0)
			if ak && !bk || (ak == bk && strings.ToLower(a.Name) > strings.ToLower(b.Name)) {
				fr[j-1], fr[j] = fr[j], fr[j-1]
			} else {
				break
			}
		}
	}
}

// ---------------------------------------------------------------- dunyalar

func (a *App) NewWorld(name string, testMode bool, rules Rules) (World, bool) {
	return a.newWorld(name, testMode, rules, worldSaveFiles)
}

func (a *App) newWorld(name string, testMode bool, rules Rules, savesForSlot func(string, int) ([]string, error)) (World, bool) {
	a.worldMu.Lock()
	defer a.worldMu.Unlock()
	a.mu.Lock()
	used := map[int]bool{}
	for _, w := range a.settings.Worlds {
		used[w.Slot] = true
	}
	a.mu.Unlock()
	slot := -1
	for i := 0; i < maxWorlds; i++ {
		if used[i] {
			continue
		}
		saves, err := savesForSlot(a.root, i)
		if err != nil {
			a.fail("err_save_inspect")
			return World{}, false
		}
		if len(saves) == 0 {
			slot = i
			break
		}
	}
	if slot < 0 {
		a.fail("err_worlds_full", "n", strconv.Itoa(maxWorlds))
		return World{}, false
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	name = strings.TrimSpace(name)
	if name == "" {
		name = fmt.Sprintf("World %d", len(a.settings.Worlds)+1)
	}
	if len([]rune(name)) > 40 {
		name = string([]rune(name)[:40])
	}
	if testMode {
		name = "[TEST] " + name
	}
	rules = rules.clean()
	w := World{Name: name, Slot: slot, TestMode: testMode, Rules: &rules}
	a.settings.Worlds = append(a.settings.Worlds, w)
	saveSettings(a.settings)
	return w, true
}

// SetRules changes the rules of a world. An open world keeps its rules until it is opened again.
func (a *App) SetRules(slot int, rules Rules) bool {
	a.mu.Lock()
	defer a.mu.Unlock()
	for i := range a.settings.Worlds {
		if a.settings.Worlds[i].Slot == slot {
			rules = rules.clean()
			a.settings.Worlds[i].Rules = &rules
			saveSettings(a.settings)
			return true
		}
	}
	return false
}
