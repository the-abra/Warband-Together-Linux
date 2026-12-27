package main

import (
	"os"
	"path/filepath"
	"time"
)

func (a *App) Leave() {
	a.mu.Lock()
	ct, lid := a.clientTun, a.clientLobby
	a.clientTun, a.clientLobby = nil, 0
	a.mu.Unlock()
	if ct != nil {
		ct.Stop()
		a.endSession("guest")
	}
	if lid != 0 {
		a.steam.LeaveLobby(lid)
		a.closeGame()
		a.setStatus("st_left", "")
	}
}

// ---------------------------------------------------------------- oyun

func (a *App) LaunchGame() string {
	a.gameMu.Lock()
	defer a.gameMu.Unlock()
	a.mu.Lock()
	gc := a.gameCmd
	canLaunch := !a.waitingServer && ((a.hostLobby != 0 && a.serverOurs) || a.clientLobby != 0)
	a.mu.Unlock()
	if !canLaunch {
		a.fail("err_launch_not_ready")
		return "not_ready"
	}
	if gc != nil && gc.alive() {
		return "running"
	}
	if processRunning(clientExe) {
		a.fail("err_game_process")
		return "error"
	}
	if !verifyCampaignModule(a.path(filepath.Join("Modules", modName))) {
		a.fail("err_save_module")
		return "error"
	}
	if fileSHA256(a.path(clientExe)) != wseOf(a.root).clientSum {
		a.fail("err_wse2_version")
		return "error"
	}
	args := []string{"--config-path", `Modules\CoopCampaign\client\rgl_config.ini`, "--module", modName,
		"--no-intro", "--address", "127.0.0.1", "--campaign"}
	a.useLauncherLanguage()
	a.mu.Lock()
	key := 0
	if a.hostLobby != 0 && a.serverOurs {
		key = a.hostKey
	}
	a.mu.Unlock()
	if err := setClientHostKey(a.root, key); err != nil {
		a.logf("[EV] Ev sahibi numarasi yazilamadi: %v", err) // the first character of the world stays the host
	}
	cursor := newClientLogCursor(clientMetricPath(a.root))
	started := time.Now()
	if steamLaunchEnabled(os.Getenv) {
		reqFile := os.Getenv("COOP_STEAM_REQ_FILE")
		if err := writeSteamLaunchRequest(reqFile, args); err != nil {
			a.logf("[STEAM] Istek yazilamadi, dogrudan baslatiliyor: %v", err)
		} else {
			a.logf("[STEAM] Oyun Steam uzerinden baslatiliyor: %s", steamLaunchURI(appIDWarband))
			a.recordDiagnostic("game_steam_launch", 0)
			return "ok"
		}
	}
	cmd, err := startGameProcess(a.path(clientExe), args, a.root)
	if err != nil {
		a.logf("Oyun baslatilamadi: %v", err)
		a.fail("err_exe", "path", a.path(clientExe))
		return "error"
	}
	ph := newProcHandle(cmd)
	a.mu.Lock()
	a.gameCmd = ph
	a.metricGame++
	game, run, attempt, role := a.metricGame, a.metricRun, a.metricAttempt, a.diagnosticRole
	sessionStart := a.metricStart
	a.mu.Unlock()
	a.logf("Oyun acildi (PID %d)", cmd.Process.Pid)
	a.recordDiagnostic("game_process_started", 0)
	a.connectionMetric("game_process_started", time.Since(started), game)
	go a.watchClientConnection(ph, cursor, started, game, run, attempt, role)
	go func() {
		<-ph.done
		a.recordDiagnostic("game_process_exit", ph.exitCode)
		a.logf("Oyun kapandi: kod=0x%X, %.0f sn acik kaldi", uint32(ph.exitCode), time.Since(started).Seconds()) // v56b: 0 = he left, anything else = it fell
		a.connectionMetricFor(run, attempt, role, sessionStart, "game_process_exit", time.Since(started), ph.exitCode)
	}()
	return "ok"
}

func (a *App) closeGame() {
	a.gameMu.Lock()
	defer a.gameMu.Unlock()
	a.mu.Lock()
	gc := a.gameCmd
	a.gameCmd = nil
	a.mu.Unlock()
	if gc != nil && gc.alive() {
		gc.kill()
		select { // a restart right after this must not find the old game still closing
		case <-gc.done:
		case <-time.After(5 * time.Second):
		}
	}
}

func (a *App) Shutdown() {
	if a.stopPoll != nil {
		close(a.stopPoll)
	}
	a.StopHost()
	a.Leave()
	a.steam.Shutdown()
}
