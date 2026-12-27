package main

import (
	"crypto/rand"
	"encoding/hex"
	"os"
	"path/filepath"
	"strconv"
	"time"
)

func (a *App) DeleteWorld(slot int) {
	a.worldMu.Lock()
	defer a.worldMu.Unlock()
	a.mu.Lock()
	hosting := a.hostLobby != 0
	var name string
	idx := -1
	for i := range a.settings.Worlds {
		if a.settings.Worlds[i].Slot == slot {
			name = a.settings.Worlds[i].Name
			idx = i
		}
	}
	a.mu.Unlock()
	if idx < 0 {
		a.fail("err_select_world")
		return
	}
	if hosting || campaignRunning() {
		a.fail("err_delete_open")
		return
	}
	saves, err := worldSaveFiles(a.root, slot)
	if err != nil {
		a.fail("err_save_inspect")
		return
	}
	if len(saves) > 1 {
		a.fail("err_save_ambiguous")
		return
	}
	if len(saves) == 1 {
		if err := backupWorldSave(saves[0]); err != nil {
			a.fail("err_save_backup")
			return
		}
	}
	n := len(saves)
	a.mu.Lock()
	a.settings.Worlds = append(a.settings.Worlds[:idx], a.settings.Worlds[idx+1:]...)
	saveSettings(a.settings)
	a.mu.Unlock()
	a.logf("[DUNYA] '%s' silindi, %d kayit yedege tasindi.", name, n)
	a.setStatus("st_world_deleted", "ok", "name", name, "n", strconv.Itoa(n))
}

// ---------------------------------------------------------------- ev sahibi

func (a *App) Host(slot int, isNew bool, password, testers string) {
	a.worldMu.Lock()
	defer a.worldMu.Unlock()
	a.mu.Lock()
	if a.busy || a.serverCmd != nil || a.hostLobby != 0 || a.clientLobby != 0 || !a.steam.Ready() {
		a.mu.Unlock()
		return
	}
	var world *World
	for i := range a.settings.Worlds {
		if a.settings.Worlds[i].Slot == slot {
			world = &a.settings.Worlds[i]
		}
	}
	if world == nil {
		a.mu.Unlock()
		a.fail("err_select_world")
		return
	}
	roomName := world.Name
	a.diagnosticRole = "host"
	a.busy = true
	a.mu.Unlock()
	defer a.setBusy(false)

	saves, err := worldSaveFiles(a.root, slot)
	if err != nil {
		a.fail("err_save_inspect")
		return
	}
	if key := campaignStartError(saves, isNew); key != "" {
		a.fail(key)
		return
	}
	if campaignRunning() {
		a.fail("err_campaign_process")
		return
	}
	if _, err := os.Stat(a.path(clientExe)); err != nil {
		a.fail("err_exe", "path", a.path(clientExe))
		return
	}
	compatibility := roomIdentity(a.root)
	if compatibility == "" {
		a.fail("err_save_module")
		return
	}

	for _, name := range []string{serverExe, battleExe} {
		if err := requireRegularFile(a.path(name)); err != nil {
			a.fail("err_host_dependency", "file", name, "path", a.root)
			return
		}
	}
	var roomToken [16]byte
	if _, err := rand.Read(roomToken[:]); err != nil {
		a.fail("err_lobby_create")
		return
	}
	a.beginSession("host")
	a.setStatus("st_server_start", "warn")
	a.mu.Lock()
	a.hostWorld, a.hostTesters, a.recoveries, a.worldPaused = *world, testers, nil, false
	a.hostCompatibility, a.hostRoomToken = compatibility, hex.EncodeToString(roomToken[:])
	a.mu.Unlock()
	started := time.Now()
	ph, mark, ok := a.startCampaign(!isNew)
	code := 0
	if !ok {
		code = 1
	}
	a.connectionMetric("campaign_process_start", time.Since(started), code)
	if !ok {
		a.endSession("host")
		return
	}
	a.mu.Lock()
	world.Last = time.Now().Unix()
	saveSettings(a.settings)
	a.mu.Unlock()
	a.logf("Dunya sunucusu baslatildi (PID %d, yuva %d, yeni=%v)", ph.cmd.Process.Pid, slot, isNew)
	a.recordDiagnostic("campaign_process_started", 0)
	go a.runCampaignTicker(ph, mark, !isNew)
	go a.waitServerThenLaunch(ph, mark, !isNew, roomName, password)
}

// startCampaign starts the server process of a.hostWorld. worldMu must be held.
func (a *App) startCampaign(load bool) (*procHandle, logMark, bool) {
	if err := prepareServerLogs(a.root); err != nil {
		a.logf("[GUNLUK] Logs hazirlanamadi: %v", err)
		a.fail("err_server_logs")
		return nil, logMark{}, false
	}
	a.mu.Lock()
	world, testers := a.hostWorld, a.hostTesters
	if a.hostKey == 0 {
		a.hostKey = newHostKey()
	}
	hostKey := a.hostKey // the same after a recovery: the game of the host may still be open
	a.adminPass = genAdminPassword()
	apass := a.adminPass
	a.mu.Unlock()
	a.useLauncherLanguage()
	args := []string{"--config-path", `Modules\CoopCampaign\server\server_config.ini`,
		"-r", `Modules\CoopCampaign\server\campaign.txt`, "--module", modName}
	if load {
		args = append(args, "--load-game")
	}
	args = append(args, "--save-no", strconv.Itoa(world.Slot))
	applyAdminPass(a.path(`Modules\CoopCampaign\server\campaign.txt`), apass)
	archiveLogs(a.root, time.Now(), a.log, "coop_campaign_server.log")
	mark := a.serverLogState()
	// A new test world is explicitly marked by the local launch configuration.
	// The campaign persists that flag; loading an old normal save cannot enable it.
	cfg, err := os.ReadFile(a.path(args[1]))
	if err != nil {
		a.fail("err_save_inspect")
		return nil, mark, false
	}
	if cfg, err = rulesConfig(cfg, world.Rules); err == nil {
		cfg, err = campaignSessionConfig(cfg, world.Slot, world.TestMode && testBuild == "1", testers, hostKey)
	}
	if err != nil {
		a.fail("err_save_inspect")
		return nil, mark, false
	}
	file, err := os.CreateTemp(filepath.Dir(a.path(args[1])), "campaign-session-*.ini")
	if err != nil {
		a.fail("err_save_inspect")
		return nil, mark, false
	}
	_, writeErr := file.Write(cfg)
	closeErr := file.Close()
	if writeErr != nil || closeErr != nil {
		os.Remove(file.Name())
		a.fail("err_save_inspect")
		return nil, mark, false
	}
	args[1] = filepath.Join(filepath.Dir(args[1]), filepath.Base(file.Name()))
	time.AfterFunc(2*time.Minute, func() { os.Remove(file.Name()) })
	exe, problem := campaignServerExe(a.root)
	if problem != "" {
		a.logf("[YAMA] Sunucu yamasi uygulanamadi (%s), orijinali kullaniliyor", problem)
	} else if fileSHA256(a.path(exe)) != wseOf(a.root).serverSets[0].sum {
		a.logf("[YAMA] Yamali sunucu hazir, ama son yamalar (ayak izi, kayit boyutu) uymadi")
	} else {
		a.logf("[YAMA] Yamali sunucu hazir")
	}
	cmd, err := startServerProcess(a.path(exe), args, a.root)
	if err != nil {
		a.logf("[SUNUCU] baslatilamadi: %v", err)
		a.fail("err_exe", "path", a.path(exe))
		return nil, mark, false
	}
	ph := newProcHandle(cmd)
	a.mu.Lock()
	a.serverCmd, a.serverOurs = ph, true
	a.waitingServer = true
	a.mu.Unlock()
	return ph, mark, true
}

const (
	recoveryLimit  = 3
	recoveryWindow = 15 * time.Minute
)
