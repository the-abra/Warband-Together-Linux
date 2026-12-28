package main

// setLAN: Steam may use the addresses of the own network then, never the public one.
func (a *App) setLAN(on bool) {
	a.mu.Lock()
	a.settings.LAN = on
	saveSettings(a.settings)
	a.mu.Unlock()
	a.steam.SetLAN(on)
	a.logf("[LAN] Ayni agda goster: %v", on)
}

func (a *App) SearchLAN() {
	a.mu.Lock()
	if a.lanBusy || a.hostLobby != 0 || a.clientLobby != 0 || !a.steam.Ready() {
		a.mu.Unlock()
		return
	}
	a.lanBusy = true
	a.mu.Unlock()
	rooms, err := askLAN(lanTargets(), lanWait)
	if err != nil {
		a.logf("[LAN] Arama yapilamadi: %v", err)
	}
	a.mu.Lock()
	a.lanBusy, a.lanAsked = false, true
	a.lanRooms = rooms
	a.mu.Unlock()
	a.logf("[LAN] Bulunan dunya: %d", len(rooms))
}

func (a *App) isLANRoom(lobby uint64) bool {
	a.mu.Lock()
	defer a.mu.Unlock()
	for _, l := range a.lanRooms {
		if l.LobbyID == lobby {
			return true
		}
	}
	return false
}
