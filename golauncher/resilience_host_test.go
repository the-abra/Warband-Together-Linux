package main

import (
	"net"
	"strings"
	"sync"
	"testing"
	"time"
)

type tunnelPair struct {
	link   *simulatedLink
	host   *HostTunnel
	client *ClientTunnel
	port   int // where the guest's game connects
	mu     sync.Mutex
	states []string
}

func (p *tunnelPair) setDead(dead bool) {
	p.link.mu.Lock()
	p.link.dead = dead
	p.link.mu.Unlock()
}

func (p *tunnelPair) waitState(t *testing.T, want string) {
	t.Helper()
	for end := time.Now().Add(5 * time.Second); time.Now().Before(end); time.Sleep(10 * time.Millisecond) {
		p.mu.Lock()
		last := ""
		if len(p.states) > 0 {
			last = p.states[len(p.states)-1]
		}
		p.mu.Unlock()
		if last == want {
			return
		}
	}
	t.Fatalf("state %q not reached: %v", want, p.states)
}

func newTunnelPair(t *testing.T, member func(uint64) bool) *tunnelPair {
	t.Helper()
	backend := echoBackend(t, 1)
	reservation := localSocket(t)
	p := &tunnelPair{link: newSimulatedLink(), port: localPort(reservation)}
	reservation.Close()
	p.host = NewHostTunnel(simulatedSteam{id: 1, link: p.link}, backend, "pw", nil, func(string) {})
	p.host.member = member
	p.host.timeout = 600 * time.Millisecond
	p.client = NewClientTunnel(simulatedSteam{id: 2, link: p.link}, 1, p.port, "pw", nil, func(string) {})
	p.client.ping, p.client.weak, p.client.lost = 50*time.Millisecond, 200*time.Millisecond, 500*time.Millisecond
	p.client.onState = func(s string) { p.mu.Lock(); p.states = append(p.states, s); p.mu.Unlock() }
	p.host.Start()
	return p
}

func (p *tunnelPair) connect(t *testing.T) {
	t.Helper()
	if code, err := p.client.ConnectAndStart(3 * time.Second); err != nil {
		t.Fatalf("connect: %s %v", code, err)
	}
}

func TestLongOutageIsReportedAndRecovers(t *testing.T) {
	p := newTunnelPair(t, nil)
	defer p.host.Stop()
	p.connect(t)
	defer p.client.Stop()
	if s := sampleUDP(t, p.port, 10, 1, time.Second); s.Received != 10 {
		t.Fatalf("before outage: %+v", s)
	}
	p.setDead(true)
	p.waitState(t, "weak")
	p.waitState(t, "lost")
	time.Sleep(500 * time.Millisecond)
	p.host.mu.Lock()
	authorized, conns := len(p.host.authorized), len(p.host.conns)
	p.host.mu.Unlock()
	if authorized != 0 || conns != 0 {
		t.Fatalf("silent guest still holds resources: authorized=%d sockets=%d", authorized, conns)
	}
	p.setDead(false)
	p.waitState(t, "ok")
	time.Sleep(200 * time.Millisecond) // REAUTH round trip
	if s := sampleUDP(t, p.port, 10, 1, time.Second); s.Received != 10 {
		t.Fatalf("after outage: %+v", s)
	}
}

func TestHostClosingReachesGuest(t *testing.T) {
	p := newTunnelPair(t, nil)
	p.connect(t)
	p.host.Stop()
	p.waitState(t, "closed")
	time.Sleep(600 * time.Millisecond)
	p.waitState(t, "closed") // must not turn into weak/lost
	p.client.Stop()
}

func TestAuthChecksVersionMembershipAndPassword(t *testing.T) {
	link := newSimulatedLink()
	allowed := false
	host := NewHostTunnel(simulatedSteam{id: 1, link: link}, 1, "pw", nil, func(string) {})
	host.member = func(uint64) bool { return allowed }
	ask := func(message string) string {
		host.handleCtrl(2, []byte(message))
		got := simulatedSteam{id: 2, link: link}.Receive(chCtrl, 8) // the world state follows an OK
		if len(got) == 0 {
			t.Fatal("no answer")
		}
		if _, message, ok := parseControl(got[0].Data); ok {
			return message
		}
		return string(got[0].Data)
	}
	good := string(authMessage("pw", "", "", 1))
	for message, want := range map[string]string{"AUTH:pw": "BAD_VERSION:" + versionTag, "AUTH:v1\npw": "BAD_VERSION:" + versionTag, good: "WAIT"} {
		if got := ask(message); got != want {
			t.Fatalf("%q: got %q want %q", message, got, want)
		}
	}
	allowed = true
	if got := ask(good); got != "OK" {
		t.Fatal(got)
	}
	allowed = false // Steam lost the lobby: a known guest may still return
	host.forget(2)
	if got := ask(good); got != "OK" {
		t.Fatal("known guest rejected: " + got)
	}
	for i := 0; i < 20; i++ { // the same answer, retried by the client
		ask(string(authMessage("typo", "", "", 1)))
	}
	if got := ask(good); got != "OK" {
		t.Fatal("retries of one typo locked the guest out")
	}
	for i := 0; i < maxBadPass; i++ {
		ask(string(authMessage(strings.Repeat("x", i+1), "", "", 1)))
	}
	if got := ask(good); got != "BAD_PASS" {
		t.Fatal("password guessing was not limited: " + got)
	}
}

func TestAuthRejectsDifferentPackageAndOldRoom(t *testing.T) {
	link := newSimulatedLink()
	host := NewHostTunnel(simulatedSteam{id: 1, link: link}, 1, "pw", nil, func(string) {})
	host.compatibility, host.room = "package-a", "room-a"
	for _, tc := range []struct{ compatibility, room, want string }{
		{"package-b", "room-a", "BAD_PACKAGE"},
		{"package-a", "room-old", "BAD_ROOM"},
		{"package-a", "room-a", "OK"},
	} {
		host.handleCtrl(2, authMessage("pw", tc.compatibility, tc.room, 1))
		messages := simulatedSteam{id: 2, link: link}.Receive(chCtrl, 8)
		if len(messages) == 0 {
			t.Fatalf("expected %s", tc.want)
		}
		_, message, _ := parseControl(messages[0].Data)
		if message != tc.want {
			t.Fatalf("expected %s got %s", tc.want, message)
		}
	}
}

func TestActiveAttemptRejectsDuplicateAndStaleBye(t *testing.T) {
	link := newSimulatedLink()
	host := NewHostTunnel(simulatedSteam{id: 1, link: link}, 1, "pw", nil, func(string) {})
	host.handleCtrl(2, authMessage("pw", "", "", 1))
	simulatedSteam{id: 2, link: link}.Receive(chCtrl, 8)
	host.handleCtrl(2, authMessage("pw", "", "", 2))
	packets := simulatedSteam{id: 2, link: link}.Receive(chCtrl, 8)
	if len(packets) != 1 {
		t.Fatal("missing duplicate refusal")
	}
	_, response, ok := parseControl(packets[0].Data)
	if !ok || response != "DUPLICATE" {
		t.Fatal("duplicate attempt accepted")
	}
	host.handleCtrl(2, controlMessage(2, "BYE"))
	if !host.authorized[2] || host.known[2] != 1 {
		t.Fatal("stale BYE ended current session")
	}
	host.handleCtrl(2, controlMessage(1, "BYE"))
	if host.authorized[2] {
		t.Fatal("current BYE was ignored")
	}
	host.handleCtrl(2, authMessage("pw", "", "", 1))
	if host.authorized[2] {
		t.Fatal("retired AUTH reopened the closed attempt")
	}

}

func TestGuestLearnsHostVersion(t *testing.T) {
	link := newSimulatedLink()
	reservation := localSocket(t)
	port := localPort(reservation)
	reservation.Close()
	simulatedSteam{id: 1, link: link}.Send(2, []byte("BAD_VERSION:v99"), chCtrl, true)
	client := NewClientTunnel(simulatedSteam{id: 2, link: link}, 1, port, "", nil, func(string) {})
	if code, _ := client.ConnectAndStart(time.Second); code != "bad_version" || client.hostVersion != "v99" {
		t.Fatalf("code=%q host=%q", code, client.hostVersion)
	}
}

func TestBusyPortIsRetried(t *testing.T) {
	p := newTunnelPair(t, nil)
	defer p.host.Stop()
	blocker, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1), Port: p.port})
	if err != nil {
		t.Fatal(err)
	}
	time.AfterFunc(500*time.Millisecond, func() { blocker.Close() })
	p.connect(t)
	p.client.Stop()
}

type refusingSteam struct{ simulatedSteam }
