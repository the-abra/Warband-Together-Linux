package main

import (
	"fmt"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

var (
	chData = netCfg.ChData
	chCtrl = netCfg.ChCtrl
)

// Timing of the connection state machine. PING runs every pingEvery in both roles.
var (
	pingEvery    = time.Duration(netCfg.PingEverySec) * time.Second
	weakAfter    = time.Duration(netCfg.WeakAfterSec) * time.Second   // client: warn
	lostAfter    = time.Duration(netCfg.LostAfterSec) * time.Second   // client: report, keep reconnecting
	peerTimeout  = time.Duration(netCfg.PeerTimeoutSec) * time.Second // host: release a silent guest
	perfEvery    = time.Duration(netCfg.PerfEverySec) * time.Second
	routeTimeout = time.Duration(netCfg.RouteTimeoutSec) * time.Second    // Steam may need this long to find a route
	closeLinger  = time.Duration(netCfg.CloseLingerMs) * time.Millisecond // lets the last reliable message leave
	maxBadPass   = netCfg.MaxBadPass
	badPassBlock = time.Duration(netCfg.BadPassBlockSec) * time.Second
	fragmentSize = netCfg.FragmentSize // larger unreliable messages are split by Steam
	maxDatagram  = netCfg.MaxDatagram
)

// sendStats counts what Steam did with game packets. NoDelay drops are otherwise invisible.
type sendStats struct {
	sent, rejected, large, bytes atomic.Uint64
	lastError                    atomic.Int64
	// Busiest second since the last report: shows how much upload a join or a battle needs.
	second, secondBytes, peakBytes atomic.Int64
	flow                           gameFlow
}

func (s *sendStats) count(n int) {
	s.bytes.Add(uint64(n))
	now := time.Now().Unix()
	if old := s.second.Load(); old != now && s.second.CompareAndSwap(old, now) {
		s.secondBytes.Store(0)
	}
	total := s.secondBytes.Add(int64(n))
	for peak := s.peakBytes.Load(); total > peak && !s.peakBytes.CompareAndSwap(peak, total); {
		peak = s.peakBytes.Load()
	}
}

func (s *sendStats) send(steam Steam, peer uint64, data []byte, ch int) {
	if len(data) > fragmentSize {
		s.large.Add(1)
	}
	s.sent.Add(1)
	s.count(len(data))
	if r := steam.Send(peer, data, ch, false); r != steamResultOK {
		s.rejected.Add(1)
		s.lastError.Store(int64(r))
	}
}

// line never contains the peer identity: the incident report exports it.
func (s *sendStats) line(steam Steam, peer uint64) string {
	info, _ := steam.SessionInfo(peer)
	return fmt.Sprintf("[TUNEL-PERF] state=%d ping=%d quality=%d pending=%d sent=%d rejected=%d last_error=%d large=%d kb=%d peak_kbs=%d",
		info.State, info.PingMS, info.Quality, info.PendingUnreliable,
		s.sent.Load(), s.rejected.Load(), s.lastError.Load(), s.large.Load(), s.bytes.Load()>>10, s.peakBytes.Swap(0)>>10)
}

// every calls do until stop closes. The report lines are written this way: a log file on a slow disk must
// not hold back the packet loop of the tunnel.
func every(interval time.Duration, stop <-chan struct{}, do func()) {
	tick := time.NewTicker(interval)
	defer tick.Stop()
	for {
		select {
		case <-stop:
			return
		case <-tick.C:
			do()
		}
	}
}

// AUTH carries the protocol version first, so a mismatch is named instead of timing out.
func authMessage(password, compatibility, room string, attempt uint64) []byte {
	return fmt.Appendf(nil, "AUTH:%s\n%s\n%s\n%016x\n%s", versionTag, compatibility, room, attempt, password)
}

const sessionHeader = 10

// 2-byte UDP port followed by 8-byte attempt

func controlMessage(attempt uint64, message string) []byte {
	return fmt.Appendf(nil, "%016x:%s", attempt, message)
}

func parseControl(data []byte) (uint64, string, bool) {
	if len(data) < 18 || data[16] != ':' {
		return 0, "", false
	}
	attempt, err := strconv.ParseUint(string(data[:16]), 16, 64)
	return attempt, string(data[17:]), err == nil && attempt != 0
}

type chanPort struct{ ch, port int }

func buildChannelMap(primary int, extra []int) []chanPort {
	out := []chanPort{{chData, primary}}
	ch := 2
	for _, p := range extra {
		if p != primary {
			out = append(out, chanPort{ch, p})
			ch++
		}
	}
	return out
}

func portsString(m []chanPort) string {
	parts := []string{}
	for _, cp := range m {
		parts = append(parts, fmt.Sprintf("%d(ch%d)", cp.port, cp.ch))
	}
	return strings.Join(parts, ",")
}

// ---------------------------------------------------------------- HOST

type hostKey struct {
	peer    uint64
	ch      int
	srcPort uint16
}

type hostConn struct {
	conn localUDP
	last time.Time
}

// Log only numeric transport outcomes and monotonic elapsed times. No Steam IDs or AUTH data.
func logRoute(log func(string), event string, code int, elapsed, route, reply, auth int64, attempts, waits, resets int) {
	log(fmt.Sprintf("[COOP-ROUTE] event=%s code=%d elapsed_ms=%d route_ms=%d reply_ms=%d auth_ms=%d attempts=%d waits=%d resets=%d",
		event, code, elapsed, route, reply, auth, attempts, waits, resets))
}

type HostTunnel struct {
	steam               Steam
	chans               []chanPort
	password            string
	compatibility, room string
	log                 func(string)

	// member reports whether a Steam user is in the room; nil accepts everyone (tests).
	member  func(uint64) bool
	timeout time.Duration
	perf    time.Duration // how often the report lines are written
	// Odd = the world is running, even = its server is restarting. Only grows, so guests
	// can tell a repeated or late message from a new state.
	world atomic.Int64

	mu         sync.Mutex
	authorized map[uint64]bool
	known      map[uint64]uint64          // current authenticated attempt; retained through temporary outages
	retired    map[uint64]map[uint64]bool // explicit close or replacement, scoped to this room
	seen       map[uint64]time.Time
	requests   map[uint64]time.Time
	stats      map[uint64]*sendStats
	badPass    map[uint64]*passFailures
	conns      map[hostKey]*hostConn
	running    bool
	stop       chan struct{}
	done       chan struct{}
	readers    sync.WaitGroup
}

type passFailures struct {
	last  string
	count int
	until time.Time
}

func NewHostTunnel(s Steam, port int, password string, extra []int, log func(string)) *HostTunnel {
	t := &HostTunnel{steam: s, chans: buildChannelMap(port, extra), password: password, log: log,
		timeout: peerTimeout, perf: perfEvery, authorized: map[uint64]bool{}, known: map[uint64]uint64{}, retired: map[uint64]map[uint64]bool{}, seen: map[uint64]time.Time{}, requests: map[uint64]time.Time{},
		stats: map[uint64]*sendStats{}, badPass: map[uint64]*passFailures{}, conns: map[hostKey]*hostConn{}}
	t.world.Store(1)
	return t
}

// SetWorld tells every guest that the campaign server went down or is ready again.
// The state is repeated with every PONG, so a guest with a bad moment still learns it.
func (t *HostTunnel) SetWorld(up bool) {
	if v := t.world.Load(); (v%2 == 1) != up {
		t.world.Store(v + 1)
	}
	t.mu.Lock()
	peers := []uint64{}
	for p := range t.authorized {
		peers = append(peers, p)
	}
	t.mu.Unlock()
	for _, p := range peers {
		t.sendWorld(p)
	}
}

func (t *HostTunnel) sendWorld(peer uint64) {
	t.mu.Lock()
	attempt := t.known[peer]
	t.mu.Unlock()
	t.steam.Send(peer, controlMessage(attempt, fmt.Sprintf("WORLD:%d", t.world.Load())), chCtrl, true)
}

func (t *HostTunnel) Start() {
	t.running = true
	t.stop = make(chan struct{})
	t.done = make(chan struct{})
	go t.loop()
	t.readers.Add(1)
	go func() {
		defer t.readers.Done()
		every(t.perf, t.stop, t.logPerf)
	}()
	pw := "YOK"
	if t.password != "" {
		pw = "VAR"
	}
	t.log(fmt.Sprintf("[TUNEL-HOST] Baslatildi (portlar=%s, sifre=%s)", portsString(t.chans), pw))
}
