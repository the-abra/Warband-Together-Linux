package main

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"slices"
	"strconv"
	"time"
)

func registerAPI(mux *http.ServeMux, a *App) {
	mux.HandleFunc("/api/diagnostics", a.serveDiagnostics)
	post := func(path string, fn func(r req) interface{}) {
		mux.HandleFunc(path, func(w http.ResponseWriter, hr *http.Request) {
			// Yalnizca kendi arayuzumuzden gelen istekler (baska sitelerin yerel API'ye erismesini engeller)
			if hr.Method != http.MethodPost || hr.Header.Get("X-Coop") != "1" {
				http.Error(w, "forbidden", 403)
				return
			}
			decoder := json.NewDecoder(http.MaxBytesReader(w, hr.Body, 8192))
			var r *req
			if err := decoder.Decode(&r); err != nil || r == nil || decoder.Decode(new(json.RawMessage)) != io.EOF {
				w.WriteHeader(http.StatusBadRequest)
				writeJSON(w, map[string]string{"result": "error"})
				return
			}
			res := fn(*r)
			if res == nil {
				res = map[string]string{"result": "ok"}
			}
			writeJSON(w, res)
		})
	}
	mux.HandleFunc("/api/state", func(w http.ResponseWriter, hr *http.Request) {
		touchPing()
		a.mu.Lock()
		ws := sortedWorlds(a.settings.Worlds)
		a.mu.Unlock()
		saves := worldsWithSaves(a, ws)
		type wv struct {
			World
			HasSave bool `json:"has_save"`
		}
		wl := []wv{}
		for _, x := range ws {
			wl = append(wl, wv{x, saves[x.Slot]})
		}
		a.mu.Lock()
		defer a.mu.Unlock()
		running := 0
		for _, c := range a.battleCmds {
			if c.alive() {
				running++
			}
		}
		game := a.gameCmd != nil && a.gameCmd.alive()
		logs := a.logLines
		if len(logs) > 200 {
			logs = logs[len(logs)-200:]
		}
		name := ""
		ready := a.steam.Ready()
		if ready {
			name = a.steam.PersonaName()
		}
		invite := ""
		if a.pendingJoinPwd != 0 {
			invite = strconv.FormatUint(a.pendingJoinPwd, 10)
			a.pendingJoinPwd = 0
		}
		writeJSON(w, map[string]interface{}{
			"invite_locked": invite,
			"version":       appVersion,
			"build":         buildName,
			"lang":          a.settings.Lang,
			"direct":        a.settings.Direct,
			"lan":           a.settings.LAN,
			"voice":         a.voice.view(time.Now()),
			"lan_rooms":     a.lanRooms,
			"lan_busy":      a.lanBusy,
			"lan_asked":     a.lanAsked,
			"rules":         defaultRules(),
			"test_build":    testBuild == "1",
			"steam_ready":   ready,
			"steam_error":   a.steamError,
			"persona":       name,
			"relay":         a.relay,
			"busy":          a.busy,
			"hosting":       a.serverCmd != nil,
			"paused":        a.worldPaused,
			"joined":        a.clientLobby != 0,
			"waiting":       a.waitingServer,
			"game":          game,
			"battles":       running,
			"battle_max":    battleSlots,
			"status":        a.status,
			"errors":        a.errors,
			"worlds":        wl,
			"friends":       a.friends,
			"lobbies":       a.lobbies,
			"log":           logs,
			"setup_error":   a.setupError,
			"setup_file":    a.setupFile,
			"root":          a.root,
			"world_max":     maxWorlds,
		})
	})
	post("/api/setup/root", func(r req) interface{} {
		if !a.selectWarbandRoot(r.Root) {
			return map[string]string{"result": "error"}
		}
		worldCache.Lock()
		worldCache.data = nil
		worldCache.Unlock()
		return nil
	})
	mux.HandleFunc("/api/strings", func(w http.ResponseWriter, hr *http.Request) {
		b, _ := uiFS.ReadFile("ui/strings.json")
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.Write(b)
	})
	post("/api/lang", func(r req) interface{} {
		if r.Lang == "pt" || slices.Contains(gameLanguages, r.Lang) {
			a.mu.Lock()
			a.settings.Lang = r.Lang
			saveSettings(a.settings)
			a.mu.Unlock()
			if written, err := setGameLanguage(r.Lang); err != nil {
				a.logf("[DIL] Oyunun dili yazilamadi: %v", err)
			} else if written {
				a.logf("[DIL] Oyunun dili: %s", r.Lang)
				a.setStatus("st_game_lang", "ok")
			}
		}
		return nil
	})
	post("/api/direct", func(r req) interface{} {
		a.mu.Lock()
		a.settings.Direct = r.On
		saveSettings(a.settings)
		a.mu.Unlock()
		a.steam.SetDirect(r.On) // counts for the next connection
		a.logf("[STEAM] Dogrudan baglanti: %v", r.On)
		return nil
	})
	post("/api/voice", func(r req) interface{} { a.SetVoice(r.On, r.Key, r.Volume, r.Hold); return nil })
	post("/api/voice/test", func(r req) interface{} { a.voice.startTest(time.Now()); return nil })
	post("/api/voice/mute", func(r req) interface{} {
		if id, err := strconv.ParseUint(r.ID, 10, 8); err == nil {
			a.voice.mute(uint8(id), r.On)
		}
		return nil
	})
	post("/api/lan", func(r req) interface{} { a.setLAN(r.On); return nil })
	post("/api/lan/search", func(r req) interface{} { go a.SearchLAN(); return nil })
	// The page closes or reloads. A reload is back within the second.
	post("/api/bye", func(r req) interface{} {
		pingMu.Lock()
		uiLeft = true
		pingMu.Unlock()
		return nil
	})
	post("/api/world/rules", func(r req) interface{} {
		if r.Slot == nil || r.Rules == nil || !a.SetRules(*r.Slot, *r.Rules) {
			return map[string]string{"result": "error"}
		}
		return nil
	})
	post("/api/world/new", func(r req) interface{} {
		rules := defaultRules()
		if r.Rules != nil {
			rules = *r.Rules
		}
		w, ok := a.NewWorld(r.Name, r.TestMode && testBuild == "1", rules)
		if !ok {
			return map[string]string{"result": "error"}
		}
		worldCache.Lock()
		worldCache.data = nil
		worldCache.Unlock()
		return map[string]interface{}{"result": "ok", "slot": w.Slot}
	})
	post("/api/world/delete", func(r req) interface{} {
		if r.Slot == nil {
			return map[string]string{"result": "error"}
		}
		a.DeleteWorld(*r.Slot)
		worldCache.Lock()
		worldCache.data = nil
		worldCache.Unlock()
		return nil
	})
	post("/api/host", func(r req) interface{} {
		if r.Slot == nil {
			return map[string]string{"result": "error"}
		}
		go a.Host(*r.Slot, r.New, r.Password, r.Testers)
		return nil
	})
	post("/api/stop", func(r req) interface{} {
		go func() {
			a.StopHost()
			a.setStatus("st_world_closed", "")
		}()
		return nil
	})
	post("/api/pause", func(r req) interface{} {
		if !a.SetWorldPaused(r.On) {
			return map[string]string{"result": "error"}
		}
		return map[string]interface{}{"result": "ok", "paused": r.On}
	})
	post("/api/refresh", func(r req) interface{} {
		go a.RefreshLobbies()
		go a.refreshFriends()
		return nil
	})
	post("/api/join", func(r req) interface{} {
		id, _ := strconv.ParseUint(r.ID, 10, 64)
		return map[string]string{"result": a.Join(id, r.Password)}
	})
	post("/api/leave", func(r req) interface{} { a.Leave(); return nil })
	post("/api/invite", func(r req) interface{} {
		id, _ := strconv.ParseUint(r.ID, 10, 64)
		a.Invite(id)
		return nil
	})
	post("/api/game", func(r req) interface{} {
		res := a.LaunchGame()
		if res == "ok" {
			a.setStatus("st_game", "ok")
		}
		return map[string]string{"result": res}
	})
	post("/api/quit", func(r req) interface{} {
		quitOnce.Do(func() { close(quitCh) })
		return nil
	})
	_ = fmt.Sprint
}
