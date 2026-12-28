package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

var (
	serverPort         = netCfg.ServerPort
	battleSlots        = netCfg.BattleSlots // module_coop_constants.coop_battle_max_slots ile ayni
	battleStart        = netCfg.BattleStart // dunya acilirken; gerisini kampanya sunucusu isteyince (scenePoolFile)
	battleMinFreeMB    = netCfg.BattleMinFreeMB
	scenePoolFile      = netCfg.ScenePoolFile
	serverReadyTimeout = time.Duration(netCfg.ServerReadyTimeoutSec) * time.Second
)

func battlePorts() []int {
	out := []int{}
	for i := 0; i < battleSlots; i++ {
		out = append(out, netCfg.BattleBasePort+netCfg.BattlePortStep*i)
	}
	return out
}

type Status struct {
	Key    string            `json:"key"`
	Params map[string]string `json:"params"`
	Tone   string            `json:"tone"` // "", ok, warn, err
	Seq    int               `json:"seq"`
}

type App struct {
	mu       sync.Mutex
	worldMu  sync.Mutex
	gameMu   sync.Mutex
	root     string
	exeDir   string
	settings Settings
	steam    Steam
	relay    int

	hostLobby         uint64
	clientLobby       uint64
	hostTun           *HostTunnel
	clientTun         *ClientTunnel
	hostRoom          string
	hostPass          string
	hostCompatibility string
	hostRoomToken     string
	lobbyMisses       int
	battleRetry       map[int]battleBackoff
	stopPoll          chan struct{}

	serverCmd                *procHandle
	serverOurs               bool
	adminPass                string
	battleCmds               map[int]*procHandle
	battleRun                string    // file name of the scene server, see battleServerExe
	sceneGrown               time.Time // last extra scene server, see growScenes
	sceneMemoryLow           bool
	gameCmd                  *procHandle
	waitingServer            bool
	worldPaused              bool
	hostKey                  int   // the server and the game of the host know it, see newHostKey
	hostWorld                World // what the recovery needs to start the same world again
	hostTesters              string
	recoveries               []time.Time
	guestMu                  sync.Mutex // serializes reactions to the host's world state
	guestRelaunch            bool       // guarded by guestMu: the game was open when the world went down
	guestWorld               int64      // guarded by guestMu: last world state acted on
	diagnosticRole           string
	diagnosticID             string
	diagnosticLog            []diagnosticEvent
	metricRun, metricAttempt string
	metricStart              time.Time
	metricGame               int
	sessions                 []playSession
	busy                     bool
	friends                  []Friend
	lobbies                  []Lobby
	status                   Status
	errors                   []Status
	logLines                 []string
	setupError               string
	setupFile                string
	setupRunning             bool
	steamError               bool
	pendingJoinPwd           uint64 // sifreli odaya Steam daveti: arayuz parola sorar
	lastPoll                 time.Time
	lanBeacon                *lanBeacon // pollLoop only, see lan.go
	lanTried                 time.Time  // pollLoop only
	lanRooms                 []Lobby
	lanBusy, lanAsked        bool

	voice       *voiceEngine
	voiceNumber uint32   // of the game that runs: the scene server knows its player by it
	voiceOwn    [][]byte // voiceLoop only: what the host himself says
}

type battleBackoff struct {
	started time.Time
	wait    time.Duration
}

type logMark struct {
	size int64
	head []byte
}

type procHandle struct {
	cmd      *exec.Cmd
	done     chan struct{}
	exitCode int
	ended    time.Time // valid once done is closed
}

func newProcHandle(cmd *exec.Cmd) *procHandle {
	h := &procHandle{cmd: cmd, done: make(chan struct{})}
	go func() {
		_ = cmd.Wait()
		h.exitCode = cmd.ProcessState.ExitCode()
		h.ended = time.Now()
		close(h.done)
	}()
	return h
}

func (h *procHandle) alive() bool {
	if h == nil {
		return false
	}
	select {
	case <-h.done:
		return false
	default:
		return true
	}
}

func (h *procHandle) kill() {
	if h != nil && h.alive() && h.cmd != nil && h.cmd.Process != nil {
		_ = h.cmd.Process.Kill()
	}
}

func NewApp(root, exeDir string) *App {
	a := &App{root: root, exeDir: exeDir, steam: newSteam(), battleCmds: map[int]*procHandle{},
		battleRetry: map[int]battleBackoff{}, stopPoll: make(chan struct{})}
	a.settings = loadSettings(root)
	if a.settings.VoiceVolume == 0 {
		a.settings.VoiceVolume = 100
	}
	a.voice = newVoiceEngine(a.steam, openVoiceOut, voicePressed)
	a.voice.configure(a.settings.Voice, a.settings.VoiceKey, a.settings.VoiceVolume, a.settings.VoiceHold)
	trimLauncherLog()
	a.loadSessions()
	a.status = Status{Key: "st_idle"}
	a.diagnosticID = newDiagnosticID()
	return a
}

// ---------------------------------------------------------------- yardimcilar

func (a *App) logf(format string, args ...interface{}) {
	now, text := time.Now(), fmt.Sprintf(format, args...)
	line := fmt.Sprintf("[%s] %s", now.Format("15:04:05"), text)
	a.mu.Lock()
	a.logLines = append(a.logLines, line)
	if len(a.logLines) > 400 {
		a.logLines = a.logLines[len(a.logLines)-400:]
	}
	a.mu.Unlock()
	os.MkdirAll(settingsDir(), 0o755)
	if f, err := os.OpenFile(filepath.Join(settingsDir(), "launcher.log"), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644); err == nil {
		f.WriteString("[" + now.Format(time.DateTime) + "] " + text + "\n")
		f.Close()
	}
}

func (a *App) log(s string) { a.logf("%s", s) }

func (a *App) setStatus(key, tone string, kv ...string) {
	p := map[string]string{}
	for i := 0; i+1 < len(kv); i += 2 {
		p[kv[i]] = kv[i+1]
	}
	a.mu.Lock()
	a.status = Status{Key: key, Params: p, Tone: tone, Seq: a.status.Seq + 1}
	if key != "st_server_wait" {
		a.addDiagnosticLocked(key, 0)
	}
	a.mu.Unlock()
}

func (a *App) fail(key string, kv ...string) {
	p := map[string]string{}
	for i := 0; i+1 < len(kv); i += 2 {
		p[kv[i]] = kv[i+1]
	}
	a.mu.Lock()
	a.errors = append(a.errors, Status{Key: key, Params: p, Tone: "err", Seq: len(a.errors) + 1})
	a.addDiagnosticLocked(key, 0)
	active := len(a.sessions) > 0 && a.sessions[len(a.sessions)-1].End.IsZero()
	a.mu.Unlock()
	if active && diagnosticKey.MatchString(key) {
		a.connectionMetric(key, -time.Millisecond, 0)
	}
}

// path accepts the Windows spelling the server arguments use; the tests also run elsewhere.
func (a *App) path(rel string) string {
	return filepath.Join(a.root, filepath.FromSlash(strings.ReplaceAll(rel, `\`, "/")))
}

// inSession reports whether closing the launcher would end somebody's game.
func (a *App) inSession() bool {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.serverCmd != nil || a.hostLobby != 0 || a.clientLobby != 0
}
