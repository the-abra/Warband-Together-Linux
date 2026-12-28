package main

import (
	"math/rand"
	"net"
	"sync"
	"testing"
	"time"
)

type scheduledPacket struct {
	message NetMsg
	due     time.Time
}

type simulatedLink struct {
	mu        sync.Mutex
	random    *rand.Rand
	inbox     map[uint64]map[int][]scheduledPacket
	rtt       time.Duration
	jitter    time.Duration
	loss      int
	blocked   bool
	dead      bool // nothing at all gets through, reliable or not
	closed    int
	authCount int
	dropAuth  bool
	badMode   int
	maxQueue  int
	dropped   int
}

type simulatedSteam struct {
	Steam
	id   uint64
	link *simulatedLink
}

func newSimulatedLink() *simulatedLink {
	return &simulatedLink{
		random: rand.New(rand.NewSource(1234)),
		inbox:  map[uint64]map[int][]scheduledPacket{1: {}, 2: {}},
	}
}

func (s simulatedSteam) Pump() {}

func (s simulatedSteam) AcceptSession(uint64) bool { return true }

func (s simulatedSteam) CloseSession(uint64) bool {
	s.link.mu.Lock()
	defer s.link.mu.Unlock()
	s.link.closed++
	return true
}

func (s simulatedSteam) SessionInfo(uint64) (SessionStats, bool) { return SessionStats{State: 3}, true }

func (s simulatedSteam) Send(peer uint64, data []byte, channel int, reliable bool) int {
	link := s.link
	link.mu.Lock()
	defer link.mu.Unlock()
	if channel == chCtrl && s.id == 2 && len(data) >= 5 && string(data[:5]) == "AUTH:" {
		link.authCount++
		if link.dropAuth && link.authCount == 1 {
			return 0
		}
	}
	if link.dead {
		link.dropped++
		return 1
	}
	if reliable != (channel == chCtrl) {
		link.badMode++
	}
	delay := link.rtt / 2
	if !reliable {
		if link.blocked || link.random.Intn(100) < link.loss {
			link.dropped++
			return 1
		}
		if link.jitter > 0 {
			delay += time.Duration(link.random.Int63n(int64(2*link.jitter)+1)) - link.jitter
		}
	}
	queue := append(link.inbox[peer][channel], scheduledPacket{
		message: NetMsg{Peer: s.id, Data: append([]byte(nil), data...)},
		due:     time.Now().Add(delay),
	})
	link.inbox[peer][channel] = queue
	link.maxQueue = max(link.maxQueue, len(queue))
	return 1
}

func (s simulatedSteam) Receive(channel, limit int) []NetMsg {
	link := s.link
	link.mu.Lock()
	defer link.mu.Unlock()
	queue := link.inbox[s.id][channel]
	waiting := queue[:0]
	var received []NetMsg
	now := time.Now()
	for _, packet := range queue {
		if len(received) < limit && !packet.due.After(now) {
			received = append(received, packet.message)
		} else {
			waiting = append(waiting, packet)
		}
	}
	clear(queue[len(waiting):])
	link.inbox[s.id][channel] = waiting
	return received
}

func localSocket(t *testing.T) *net.UDPConn {
	t.Helper()
	conn, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { conn.Close() })
	return conn
}

func localPort(conn *net.UDPConn) int {
	return conn.LocalAddr().(*net.UDPAddr).Port
}

func echoBackend(t *testing.T, marker byte) int {
	t.Helper()
	conn := localSocket(t)
	go func() {
		buffer := make([]byte, 32)
		for {
			n, addr, err := conn.ReadFromUDP(buffer[1:])
			if err != nil {
				return
			}
			buffer[0] = marker
			conn.WriteToUDP(buffer[:n+1], addr)
		}
	}()
	return localPort(conn)
}

func TestClientTunnelRequiresEveryPortBeforeAuth(t *testing.T) {
	campaignReservation, takenScene := localSocket(t), localSocket(t)
	campaignPort := localPort(campaignReservation)
	campaignReservation.Close()
	link := newSimulatedLink()
	client := NewClientTunnel(simulatedSteam{id: 2, link: link}, 1, campaignPort, "", []int{localPort(takenScene)}, func(message string) { t.Log(message) })
	code, err := client.ConnectAndStart(time.Second)
	if code != "port" || err == nil || link.authCount != 0 || len(client.socks) != 0 {
		t.Fatalf("binding failure: code=%q err=%v auth=%d sockets=%d", code, err, link.authCount, len(client.socks))
	}
}

func TestClientTunnelRetriesFirstAuthSend(t *testing.T) {
	reservation := localSocket(t)
	port := localPort(reservation)
	reservation.Close()
	link := newSimulatedLink()
	link.dropAuth = true
	host := NewHostTunnel(simulatedSteam{id: 1, link: link}, port, "test", nil, func(string) {})
	host.Start()
	defer host.Stop()
	client := NewClientTunnel(simulatedSteam{id: 2, link: link}, 1, port, "test", nil, func(string) {})
	if code, err := client.ConnectAndStart(2 * time.Second); err != nil {
		t.Fatalf("auth retry failed: %s %v", code, err)
	}
	defer client.Stop()
	link.mu.Lock()
	defer link.mu.Unlock()
	if link.authCount < 2 {
		t.Fatal("expected retry")
	}
}

type tunnelMetrics struct {
	Sent     int     `json:"sent"`
	Received int     `json:"received"`
	MedianMS float64 `json:"median_ms"`
	P95MS    float64 `json:"p95_ms"`
	MaxMS    float64 `json:"max_ms"`
}
