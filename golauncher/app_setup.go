package main

import (
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

func (a *App) setBusy(b bool) {
	a.mu.Lock()
	a.busy = b
	a.mu.Unlock()
}

// ---------------------------------------------------------------- acilis

// Setup: modulu kur, Native kaynaklari kopyala, yamali istemciyi uret, Steam'i baslat
func (a *App) Setup() {
	defer func() {
		a.mu.Lock()
		a.setupRunning = false
		a.mu.Unlock()
	}()
	a.recordDiagnostic("setup_begin", 0)
	raisePriority()
	if name, key := clientDependency(a.root); key != "" {
		a.setSetupFailure(key, name)
		return
	}
	a.logf("Surum: %s", buildName)
	a.logf("Warband: %s", a.root)
	modDir := a.path(filepath.Join("Modules", modName))
	if err := checkModuleDestination(modDir, a.root); err != nil {
		a.mu.Lock()
		a.setupError = "err_save_module"
		a.mu.Unlock()
		a.log("[KURULUM] Unexpected module destination.")
		return
	}
	if !sameDir(a.exeDir, modDir) {
		if _, err := os.Stat(filepath.Join(a.exeDir, "module.ini")); err == nil {
			a.setStatus("st_installing", "warn")
			if _, err := syncWorkshopModule(a.exeDir, modDir, a.log); err != nil {
				var bad *incompleteDownload
				if errors.As(err, &bad) {
					a.setSetupFailure("err_download", bad.file)
					a.setStatus("st_download", "err")
					a.logf("[KURULUM] Hata: %v", err)
					return
				}
				a.mu.Lock()
				a.setupError = "err_save_module"
				a.mu.Unlock()
				a.logf("[KURULUM] Hata: %v", err)
				return
			}
		}
	}
	copyNativeResources(a.root, a.log)
	cleanTurkishTexts(a.root, a.log)
	writeTextLists(a.root, a.log)
	if err := prepareLocalNativeMap(a.root); err != nil {
		a.mu.Lock()
		a.setupError = "err_save_module"
		a.mu.Unlock()
		a.log("[KURULUM] Native map did not match the module manifest.")
		return
	}
	ensureClientConfig(a.root, a.log)
	if exePath, err := os.Executable(); err == nil {
		if ensureDesktopShortcut(exePath) {
			a.log("[KURULUM] Masaustu kisayolu olusturuldu (Warband Co-op Campaign.lnk).")
		}
	}
	if e := ensurePatchedClient(a.root); e != "" {
		a.setSetupFailure(e, origExe)
		a.logf("[YAMA] %s", e)
		return
	} else {
		a.logf("[YAMA] Yamali istemci hazir. WSE2 %s", wseOf(a.root).name)
		a.recordDiagnostic("client_dependency_ready", 0)
	}
	// Steam may be started (or finish signing in) after the launcher.
	for lastError := ""; ; {
		err := a.steam.Init(a.root)
		if err == nil {
			break
		}
		if err.Error() != lastError {
			lastError = err.Error()
			a.logf("[STEAM] %v", err)
			a.mu.Lock()
			a.steamError = true
			a.mu.Unlock()
			a.setStatus("st_steam_off", "err")
		}
		select {
		case <-a.stopPoll:
			return
		case <-time.After(5 * time.Second):
		}
	}
	a.mu.Lock()
	a.steamError = false
	a.mu.Unlock()
	a.steam.SetHandlers(a.onSessionRequest, a.onJoinRequested)
	a.mu.Lock()
	direct, lan := a.settings.Direct, a.settings.LAN
	a.mu.Unlock()
	if direct {
		a.steam.SetDirect(true)
	}
	a.steam.SetLAN(lan)
	a.steam.SetFailureHandler(func(peer uint64, reason int) {
		a.logf("[STEAM] Oturum koptu (neden=%d)", reason)
		a.connectionMetric("steam_session_failed", -time.Millisecond, reason)
		a.recordDiagnostic("steam_session_failed", reason)
	})
	a.log("Steam OK")
	a.recordDiagnostic("steam_initialized", 0)
	a.refreshFriends()
	a.setStatus("st_idle", "")
	go a.pollLoop()
	go a.voiceLoop()
}

func (a *App) setSetupFailure(key, filename string) {
	a.mu.Lock()
	a.setupError, a.setupFile = key, filename
	a.addDiagnosticLocked(key, 0)
	a.mu.Unlock()
}

func (a *App) selectWarbandRoot(input string) bool {
	root := filepath.Clean(strings.TrimSpace(strings.Trim(input, "\"")))
	if !filepath.IsAbs(root) {
		a.fail("err_invalid_warband", "file", "mb_warband.exe")
		return false
	}
	if missing := warbandRootProblem(root); missing != "" {
		a.logf("[KURULUM] Gecersiz Warband klasoru (%s): eksik=%s", root, missing)
		a.fail("err_invalid_warband", "file", missing)
		return false
	}
	a.mu.Lock()
	if a.setupRunning || a.setupError == "" || a.steam.Ready() {
		a.mu.Unlock()
		return false
	}
	a.root, a.settings.WarbandRoot = root, root
	a.setupError, a.setupFile, a.setupRunning = "", "", true
	saveSettings(a.settings)
	a.mu.Unlock()
	go a.Setup()
	return true
}

func (a *App) onSessionRequest(peer uint64) {
	a.mu.Lock()
	t := a.hostTun
	a.mu.Unlock()
	if t != nil {
		t.OnSessionRequest(peer)
	}
}

func (a *App) onJoinRequested(lobby, friend uint64) {
	a.mu.Lock()
	inRoom := a.hostLobby != 0 || a.clientLobby != 0 || a.serverCmd != nil
	a.mu.Unlock()
	if inRoom {
		a.fail("err_invite_busy")
		return
	}
	a.setStatus("st_invite_recv", "warn")
	go func() {
		if a.Join(lobby, "") == "need_password" {
			a.mu.Lock()
			a.pendingJoinPwd = lobby
			a.mu.Unlock()
		}
	}()
}

// createRoom opens a lobby and publishes everything a guest checks before connecting.
func (a *App) createRoom(roomName, password string) (uint64, int) {
	started := time.Now()
	lid, result := a.steam.CreateLobby(16)
	a.connectionMetric("lobby_create", time.Since(started), result)
	if lid == 0 {
		return 0, result
	}
	locked := "0"
	if password != "" {
		locked = "1"
	}
	a.mu.Lock()
	run := a.metricRun
	compatibility, roomToken := a.hostCompatibility, a.hostRoomToken
	cheatsOn := "0"
	if a.hostWorld.Rules != nil && a.hostWorld.Rules.clean().Cheats > 0 {
		cheatsOn = "1"
	}
	a.mu.Unlock()
	if reportLabel.MatchString(run) {
		a.steam.SetLobbyData(lid, "diagnostic_run", run)
	}
	for _, kv := range [][2]string{{lobbyTagKey, lobbyTagVal}, {"name", roomName}, {"host_name", a.steam.PersonaName()},
		{"has_password", locked}, {"cheats", cheatsOn}, {"version", versionTag}, {"compatibility", compatibility}, {"room_token", roomToken}, {"host_sid", strconv.FormatUint(a.steam.SteamID(), 10)}} {
		a.steam.SetLobbyData(lid, kv[0], kv[1])
	}
	a.log("Lobi hazir")
	return lid, result
}
