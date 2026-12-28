package main

import (
	"crypto/subtle"
	"net"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

// A crashed or disconnected guest never says BYE.
func (t *HostTunnel) dropSilentPeers() {
	t.mu.Lock()
	silent := []uint64{}
	for p := range t.authorized {
		if time.Since(t.seen[p]) > t.timeout {
			silent = append(silent, p)
		}
	}
	t.mu.Unlock()
	for _, p := range silent {
		t.forget(p)
		t.steam.CloseSession(p)
		logRoute(t.log, "silent", 0, t.timeout.Milliseconds(), -1, -1, -1, 0, 0, 0)
	}
}

// blocked limits password guessing. Repeats of the same wrong answer (retries) count once.
func (t *HostTunnel) blocked(peer uint64) bool {
	t.mu.Lock()
	defer t.mu.Unlock()
	f := t.badPass[peer]
	return f != nil && time.Now().Before(f.until)
}

func (t *HostTunnel) countBadPass(peer uint64, given string) {
	t.mu.Lock()
	defer t.mu.Unlock()
	f := t.badPass[peer]
	if f == nil {
		f = &passFailures{}
		t.badPass[peer] = f
	}
	if f.count == 0 || f.last != given {
		f.last = given
		f.count++
	}
	if f.count >= maxBadPass {
		f.count, f.until = 0, time.Now().Add(badPassBlock)
	}
}

func (t *HostTunnel) handleCtrl(peer uint64, p []byte) {
	s := string(p)
	if strings.HasPrefix(s, "AUTH:") {
		parts := strings.SplitN(s[5:], "\n", 5)
		if len(parts) != 5 || parts[0] != versionTag {
			t.steam.Send(peer, []byte("BAD_VERSION:"+versionTag), chCtrl, true)
			return
		}
		attempt, err := strconv.ParseUint(parts[3], 16, 64)
		if err != nil || attempt == 0 || len(parts[3]) != 16 {
			return
		}
		reply := func(message string) { t.steam.Send(peer, controlMessage(attempt, message), chCtrl, true) }
		if parts[1] != t.compatibility {
			reply("BAD_PACKAGE")
			return
		}
		if parts[2] != t.room {
			reply("BAD_ROOM")
			return
		}
		given := parts[4]
		t.mu.Lock()
		known, active := t.known[peer], t.authorized[peer]
		retired := t.retired[peer][attempt]
		t.mu.Unlock()
		if retired {
			reply("BAD_ROOM")
			return
		}
		if active && known != attempt {
			t.mu.Lock()
			silent := time.Since(t.seen[peer]) > weakAfter
			t.mu.Unlock()
			if !silent {
				reply("DUPLICATE")
				return
			}
			t.forget(peer) // the old launcher stopped answering: Steam vouches for the same account
			active = false
		}
		// A fresh attempt always needs membership. The same authenticated attempt
		// may resume after Steam loses the lobby, but a previous room cannot.
		if known != attempt && t.member != nil && !t.member(peer) {
			reply("WAIT")
			return
		}
		if t.blocked(peer) {
			reply("BAD_PASS")
			return
		}
		if t.password == "" || subtle.ConstantTimeCompare([]byte(given), []byte(t.password)) == 1 {
			t.mu.Lock()
			alreadyAuthorized := t.authorized[peer]
			requested := t.requests[peer]
			delete(t.requests, peer)
			t.authorized[peer] = true
			if known != 0 && known != attempt {
				if t.retired[peer] == nil {
					t.retired[peer] = map[uint64]bool{}
				}
				t.retired[peer][known] = true
			}
			t.known[peer] = attempt
			t.seen[peer] = time.Now()
			delete(t.badPass, peer)
			t.mu.Unlock()
			reply("OK")
			t.sendWorld(peer)
			if !alreadyAuthorized {
				elapsed := int64(-1)
				if !requested.IsZero() {
					elapsed = time.Since(requested).Milliseconds()
				}
				logRoute(t.log, "authorized", 0, elapsed, -1, -1, elapsed, 1, 0, 0)
			}
		} else {
			t.countBadPass(peer, given)
			reply("BAD_PASS")
			t.log("[AUTH] Hatali sifre reddedildi")
		}
		return
	}
	attempt, message, ok := parseControl(p)
	if !ok {
		return
	}
	t.mu.Lock()
	known, active := t.known[peer], t.authorized[peer]
	if known == attempt && active && message == "PING" {
		t.seen[peer] = time.Now()
	}
	t.mu.Unlock()
	if known != attempt {
		return
	}
	switch message {
	case "PING":
		if active {
			t.steam.Send(peer, controlMessage(attempt, "PONG"), chCtrl, true)
			t.sendWorld(peer)
		} else {
			t.steam.Send(peer, controlMessage(attempt, "REAUTH"), chCtrl, true)
		}
	case "BYE":
		t.forget(peer)
		t.mu.Lock()
		delete(t.known, peer)
		if t.retired[peer] == nil {
			t.retired[peer] = map[uint64]bool{}
		}
		t.retired[peer][attempt] = true
		t.mu.Unlock()
		logRoute(t.log, "bye", 0, 0, -1, -1, -1, 0, 0, 0)
	}
}

// ---------------------------------------------------------------- ISTEMCI

type ClientTunnel struct {
	// onState receives "weak", "lost", "ok" and "closed". It must not block or call Stop.
	onState func(string)
	// onWorld receives false when the host's campaign server restarts, true when it is back.
	onWorld     func(up bool)
	world       atomic.Int64 // last WORLD value from the host, 0 = none yet
	hostVersion string       // set when the host refuses this version
	attempt     uint64
	hostClosed  atomic.Bool
	sawHost     bool // any answer arrived while connecting
	stats       sendStats
	ping        time.Duration
	weak, lost  time.Duration
	perf        time.Duration // how often the report lines are written

	steam               Steam
	host                uint64
	chans               []chanPort
	password            string
	compatibility, room string
	log                 func(string)

	mu       sync.Mutex
	socks    map[int]localUDP
	addrs    map[[2]int]*net.UDPAddr // (kanal, kaynak port) -> oyunun adresi
	addrLast map[[2]int]time.Time
	running  bool
	authed   bool
	stop     chan struct{}
	done     chan struct{}
	readers  sync.WaitGroup
}

func NewClientTunnel(s Steam, host uint64, port int, password string, extra []int, log func(string)) *ClientTunnel {
	return &ClientTunnel{ping: pingEvery, weak: weakAfter, lost: lostAfter, perf: perfEvery, steam: s, host: host, chans: buildChannelMap(port, extra), password: password, log: log,
		socks: map[int]localUDP{}, addrs: map[[2]int]*net.UDPAddr{}}
}

// WorldUp is also true for hosts that never report the world state.
func (t *ClientTunnel) WorldUp() bool { v := t.world.Load(); return v == 0 || v%2 == 1 }

func (t *ClientTunnel) noteWorld(msg string) {
	v, err := strconv.ParseInt(strings.TrimPrefix(msg, "WORLD:"), 10, 64)
	last := t.world.Load()
	if err != nil || v <= last {
		return
	}
	t.world.Store(v)
	if last == 0 && v%2 == 1 {
		return // first news and everything is fine
	}
	if t.onWorld != nil {
		t.onWorld(v%2 == 1)
	}
}
