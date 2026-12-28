package main

import (
	"strings"
	"testing"
	"time"
)

type bitWriter struct {
	b []byte
	n int
}

func (w *bitWriter) put(v uint32, n int) {
	for i := 0; i < n; i++ {
		if w.n%8 == 0 {
			w.b = append(w.b, 0)
		}
		w.b[w.n/8] |= byte(v>>i&1) << (w.n % 8)
		w.n++
	}
}

// campaignPacket has the layout of mbnetPlayer::fillPacket in the campaign server.
func campaignPacket(jam bool, events int) []byte {
	w := &bitWriter{}
	w.put(40, 11)
	w.put(1, 1)
	w.put(3, 8)
	w.put(77, 12)
	w.put(500, 16)
	w.put(499, 16)
	if jam {
		w.put(0, 8)
	}
	w.put(uint32(events+1), 8)
	w.put(4, 4) // ages have 5 bits
	w.put(24, 6)
	w.put(9, 5)
	w.put(0x1234, 16)
	for len(w.b) < 40 {
		w.put(0, 8)
	}
	return w.b
}

func TestGameFlowNamesTheJam(t *testing.T) {
	f, now := &gameFlow{}, time.Now()
	f.noteDown(campaignPacket(false, 2), now)
	for i := 1; i <= 90; i++ {
		f.noteDown(campaignPacket(true, 30), now.Add(time.Duration(i)*33*time.Millisecond))
	}
	f.noteUp(now)
	f.noteUp(now.Add(2 * time.Second))
	line := f.line()
	for _, want := range []string{"down=91 ", "jammed=90 ", "jam_ms=2937 ", "most=30 ", "first=24.1234x90", "up_gap_ms=2000 "} {
		if !strings.Contains(line+" ", want) {
			t.Errorf("%q misses %q", line, want)
		}
	}
	var out strings.Builder
	collectDiagnosticEvents(&out, strings.NewReader("[2026-12-22 21:45:44] "+line+"\n"))
	if !strings.Contains(out.String(), "game_flow down=91") {
		t.Errorf("report misses the line: %q", out.String())
	}
	if f.line() != "" {
		t.Error("a silent line must not be reported")
	}
	// Anything short or strange is counted and left alone.
	for _, b := range [][]byte{nil, {1}, {255, 255, 255}, make([]byte, 5)} {
		f.noteDown(b, now)
	}
}

// wantInLine checks fields of a report line.
func wantInLine(t *testing.T, line string, fields ...string) {
	t.Helper()
	for _, want := range fields {
		if !strings.Contains(line+" ", want+" ") {
			t.Errorf("%q misses %q", line, want)
		}
	}
}

// A scene visit, a lost connection or a restarted game leaves the campaign line silent. That is a network
// gap (down_gap_ms) and not a jam, whether the first packet after it is marked or not.
func TestGameFlowSilenceIsNotAJam(t *testing.T) {
	for _, c := range []struct {
		marked bool
		jam    string
	}{{false, "jam_ms=100"}, {true, "jam_ms=200"}} {
		f, start := &gameFlow{}, time.Now()
		f.noteDown(campaignPacket(true, 30), start)
		f.noteDown(campaignPacket(true, 30), start.Add(100*time.Millisecond))
		back := start.Add(3 * time.Minute)
		f.noteDown(campaignPacket(c.marked, 30), back)
		f.noteDown(campaignPacket(c.marked, 30), back.Add(200*time.Millisecond))
		wantInLine(t, f.line(), c.jam, "down_gap_ms=179900")
	}
}

// The silence may lie between two report lines.
func TestGameFlowSilenceAcrossReports(t *testing.T) {
	f, start := &gameFlow{}, time.Now()
	f.noteDown(campaignPacket(true, 30), start)
	wantInLine(t, f.line(), "jammed=1", "jam_ms=0")
	f.noteDown(campaignPacket(true, 30), start.Add(5*time.Minute))
	wantInLine(t, f.line(), "jammed=1", "jam_ms=0", "down_gap_ms=300000")
}

// On the host the server keeps sending while a guest's connection is gone, and nothing gets confirmed.
// The guest's own silence tells this from a jam; after he is back a jam counts again.
func TestGameFlowSilentGuestIsNotAJam(t *testing.T) {
	f, start := &gameFlow{}, time.Now()
	step := 100 * time.Millisecond
	f.noteUp(start)
	for i := 0; i <= 200; i++ { // 20 s of server packets, no answer
		f.noteDown(campaignPacket(true, 30), start.Add(time.Duration(i)*step))
	}
	wantInLine(t, f.line(), "jammed=201", "jam_ms=2000")
	for i := 201; i <= 230; i++ { // the guest is back and the events still do not fit
		now := start.Add(time.Duration(i) * step)
		f.noteUp(now)
		f.noteDown(campaignPacket(true, 30), now)
	}
	// The jam that is left begins with the last packet before the guest was heard again.
	wantInLine(t, f.line(), "jammed=30", "jam_ms=3000")
}

// The guest can be heard again before the next server packet shows how long he was gone.
func TestGameFlowGuestSilenceSeenOnHisReturn(t *testing.T) {
	f, start := &gameFlow{}, time.Now()
	at := func(ms int) time.Time { return start.Add(time.Duration(ms) * time.Millisecond) }
	f.noteUp(start)
	f.noteDown(campaignPacket(true, 30), start)
	f.noteDown(campaignPacket(true, 30), at(1800))
	f.noteUp(at(3000))
	f.noteDown(campaignPacket(true, 30), at(3100))
	// 1.8 s before he fell silent; the 3 s without him are not part of a jam.
	wantInLine(t, f.line(), "jammed=3", "jam_ms=1800")
}

// A real jam, with packets going both ways, keeps its full length over report lines.
func TestGameFlowLongJamIsKept(t *testing.T) {
	f, start := &gameFlow{}, time.Now()
	for i := 0; i <= 350; i++ {
		now := start.Add(time.Duration(i) * 100 * time.Millisecond)
		f.noteUp(now)
		f.noteDown(campaignPacket(true, 30), now)
		if i == 300 {
			wantInLine(t, f.line(), "jam_ms=30000")
		}
	}
	// A stall of half a second is part of it.
	end := start.Add(35500 * time.Millisecond)
	f.noteUp(end)
	f.noteDown(campaignPacket(false, 2), end)
	wantInLine(t, f.line(), "jam_ms=35500")
}

type silentSteam struct {
	fakeSteam
	answers, asked, starts int
}

func (s *silentSteam) Init(string) error { s.starts++; return nil }
func (s *silentSteam) CreateLobby(int) (uint64, int) {
	if s.asked++; s.starts == 0 {
		return 0, steamNoAnswer
	}
	return 99, steamResultOK
}

func TestSteamConnectionIsRenewedWhenItNeverAnswers(t *testing.T) {
	s := &silentSteam{}
	a := &App{steam: s}
	a.reconnectSteam()
	if lobby, _ := s.CreateLobby(16); lobby != 99 || s.starts != 1 {
		t.Fatalf("lobby=%d starts=%d", lobby, s.starts)
	}
}
