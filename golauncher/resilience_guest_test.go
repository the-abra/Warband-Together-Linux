package main

import (
	"os"
	"regexp"
	"strings"
	"testing"
	"time"
)

func (refusingSteam) Send(uint64, []byte, int, bool) int { return 25 }

// k_EResultLimitExceeded

func TestRejectedPacketsAreCountedAndExported(t *testing.T) {
	var stats sendStats
	steam := refusingSteam{simulatedSteam{id: 1, link: newSimulatedLink()}}
	stats.send(steam, 76561190000000001, make([]byte, fragmentSize+1), chData)
	line := stats.line(steam, 76561190000000001)
	var out strings.Builder
	collectDiagnosticEvents(&out, strings.NewReader("[10:11:12] "+line+"\n"))
	if !strings.Contains(out.String(), "sent=1 rejected=1 last_error=25 large=1") || strings.Contains(out.String(), "7656") {
		t.Fatalf("line=%q report=%q", line, out.String())
	}
}

// Every Steam export must be resolved in Init; only SessionInfo may be missing.
func TestSteamExportsAreResolvedUpFront(t *testing.T) {
	var all strings.Builder
	for _, name := range []string{"steam_win_core.go", "steam_win_lobby.go", "steam_win_net.go"} {
		data, err := os.ReadFile(name)
		if err != nil {
			t.Fatal(err)
		}
		all.Write(data)
		all.WriteByte('\n')
	}
	source := all.String()
	_, list, _ := strings.Cut(source, "var requiredSteamProcs = []string{")
	list, _, _ = strings.Cut(list, "\n}")
	for _, m := range regexp.MustCompile(`s\.call\("([A-Za-z0-9_]+)"`).FindAllStringSubmatch(source, -1) {
		if !strings.Contains(list, `"`+m[1]+`"`) {
			t.Errorf("%s is not in requiredSteamProcs", m[1])
		}
	}
}

// The guest loses the connection, leaves (BYE cannot arrive) and joins again as soon as the network is back.
func TestGuestComesBackAfterLostGoodbye(t *testing.T) {
	p := newTunnelPair(t, func(uint64) bool { return true })
	defer p.host.Stop()
	p.host.timeout = peerTimeout // the real value: the host still counts the old session as connected
	p.connect(t)
	p.setDead(true)
	p.client.Stop()
	p.setDead(false)
	again := NewClientTunnel(simulatedSteam{id: 2, link: p.link}, 1, p.port, "pw", nil, func(string) {})
	started := time.Now()
	if code, err := again.ConnectAndStart(30 * time.Second); err != nil {
		t.Fatalf("refused: %s %v", code, err)
	}
	defer again.Stop()
	if waited := time.Since(started); waited > weakAfter+3*time.Second {
		t.Fatalf("waited %s", waited)
	}
	if s := sampleUDP(t, p.port, 10, 1, time.Second); s.Received != 10 {
		t.Fatalf("after coming back: %+v", s)
	}
}
