package main

import (
	"bytes"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"time"
)

// growScenes starts one more scene server when the open ones are nearly all in use. They stay until the world closes.
func (a *App) growScenes() {
	want := a.wantedScenes()
	a.mu.Lock()
	if want <= len(a.battleCmds) || len(a.battleCmds) == 0 || time.Since(a.sceneGrown) < 3*time.Second {
		a.mu.Unlock()
		return
	}
	slot := 0
	for a.battleCmds[slot] != nil {
		slot++
	}
	low := a.sceneMemoryLow
	a.sceneGrown = time.Now()
	a.mu.Unlock()
	if slot >= battleSlots {
		return
	}
	if free := freeMemoryMB(); free >= 0 && free < battleMinFreeMB {
		if !low {
			a.logf("[SAVAS] Bos bellek az (%d MB), yeni sahne sunucusu acilmadi", free)
		}
		a.mu.Lock()
		a.sceneMemoryLow = true
		a.mu.Unlock()
		return
	}
	a.mu.Lock()
	a.sceneMemoryLow = false
	a.mu.Unlock()
	a.logf("[SAVAS] Sahne sunuculari dolmak uzere, CoopBattle_%d aciliyor (istenen %d)", slot, want)
	a.launchBattle(slot)
}

func (a *App) launchBattle(slot int) {
	if err := prepareServerLogs(a.root); err != nil {
		a.logf("[GUNLUK] CoopBattle_%d icin Logs hazirlanamadi: %v", slot, err)
		return
	}
	ensureBattleFiles(a.root, slot, a.log)
	cmdFile := fmt.Sprintf(`Modules\CoopCampaign\server\battle_%d.txt`, slot)
	if _, err := os.Stat(a.path(cmdFile)); err != nil {
		a.logf("[SAVAS] Komut dosyasi yok: %s", cmdFile)
		return
	}
	a.mu.Lock()
	apass, rules, exe := a.adminPass, a.hostWorld.Rules, a.battleRun
	a.mu.Unlock()
	if exe == "" {
		exe = battleExe
	}
	applyAdminPass(a.path(cmdFile), apass)
	applyBattleRules(a.path(cmdFile), rules)
	args := []string{"--config-path", fmt.Sprintf(`Modules\CoopCampaign\server\battle_config_%d.ini`, slot),
		"-r", cmdFile, "--module", modName}
	cmd, err := startServerProcess(a.path(exe), args, a.root)
	if err != nil {
		a.logf("[SAVAS] CoopBattle_%d baslatilamadi: %v", slot, err)
		return
	}
	ph := newProcHandle(cmd)
	a.mu.Lock()
	a.battleCmds[slot] = ph
	if a.battleRetry != nil {
		retry := a.battleRetry[slot]
		retry.started = time.Now()
		a.battleRetry[slot] = retry
	}
	a.mu.Unlock()
	a.logf("[SAVAS] CoopBattle_%d baslatildi (PID %d, UDP %d)", slot, cmd.Process.Pid, 7241+2*slot)
}

func (a *App) checkBattleServers() {
	a.mu.Lock()
	dead := []int{}
	for s, c := range a.battleCmds {
		if c.alive() {
			continue
		}
		// Back off when a scene server dies soon after each start (1, 2, 4 ... 30 s).
		retry := a.battleRetry[s]
		if time.Since(retry.started) < retry.wait {
			continue
		}
		if time.Since(retry.started) > time.Minute+retry.wait {
			retry.wait = time.Second
		} else {
			retry.wait = min(max(2*retry.wait, time.Second), 30*time.Second)
		}
		retry.started = time.Now()
		a.battleRetry[s] = retry
		dead = append(dead, s)
	}
	a.mu.Unlock()
	for _, s := range dead {
		a.logf("[SAVAS] CoopBattle_%d kapandi, yeniden baslatiliyor...", s)
		a.launchBattle(s)
	}
}

func (a *App) stopBattleServers() {
	a.mu.Lock()
	cmds := a.battleCmds
	a.battleCmds = map[int]*procHandle{}
	a.mu.Unlock()
	for s, c := range cmds {
		if c.alive() {
			c.kill()
			a.logf("[SAVAS] CoopBattle_%d durduruldu", s)
		}
	}
}

func (a *App) stopServers() {
	a.mu.Lock()
	cmd, ours := a.serverCmd, a.serverOurs
	ready, slot := !a.waitingServer, a.hostWorld.Slot
	a.serverCmd, a.serverOurs = nil, false // pollLoop must not take this for a crash
	a.waitingServer = false
	a.worldPaused = false
	a.mu.Unlock()
	if ours && ready && cmd != nil && cmd.alive() {
		a.saveBeforeClosing(cmd, slot)
	}
	a.stopBattleServers()
	if ours && cmd != nil && cmd.alive() {
		cmd.kill()
	}
	a.endSession("host")
}

// saveRequestFile is a mark for the console helper of one campaign server: save the world now.
func saveRequestFile(pid int) string {
	return filepath.Join(os.TempDir(), fmt.Sprintf("coop_save_%d", pid))
}

func pauseRequestFile(pid int) string {
	return filepath.Join(os.TempDir(), fmt.Sprintf("coop_pause_%d", pid))
}

func resumeRequestFile(pid int) string {
	return filepath.Join(os.TempDir(), fmt.Sprintf("coop_resume_%d", pid))
}

var pauseState = regexp.MustCompile(`\[COOP\] PAUSE[ _]STATE: ([01])`)

// lastPause: what the server said last about a pause in this piece of its log.
func lastPause(log []byte) (paused, found bool) {
	all := pauseState.FindAllSubmatch(log, -1)
	if len(all) == 0 {
		return false, false
	}
	return all[len(all)-1][1][0] == '1', true
}

// newLines reads the whole lines written behind the offset and returns where the next look starts.
func newLines(path string, from int64) ([]byte, int64) {
	f, err := os.Open(path)
	if err != nil {
		return nil, from
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || info.Size() == from {
		return nil, from
	}
	if info.Size() < from {
		from = 0 // a new log
	}
	data := make([]byte, info.Size()-from)
	n, _ := f.ReadAt(data, from)
	end := bytes.LastIndexByte(data[:n], '\n') + 1
	return data[:end], from + int64(end)
}

// watchPause: the host can pause the map in the game too (Ctrl+P, camp menu). The button follows the server.
func (a *App) watchPause(process *procHandle, from int64) {
	path := a.path(filepath.Join("Logs", "coop_campaign_server.log"))
	for {
		var data []byte
		data, from = newLines(path, from)
		if paused, found := lastPause(data); found {
			a.mu.Lock()
			if a.serverCmd == process {
				a.worldPaused = paused
			}
			a.mu.Unlock()
		}
		select {
		case <-process.done:
			return
		case <-time.After(time.Second):
		}
	}
}
