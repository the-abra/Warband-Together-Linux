package main

import (
	"fmt"
	"sort"
	"strings"
	"testing"
	"time"
)

func TestVoiceReachesWhoStandsNearAndNobodyElse(t *testing.T) {
	w := newVoiceWorld(t, 4)
	w.where = map[uint64]string{0: "2:0 0 0 0 1", 1: "2:300 0 0 0 1", 2: "2:9000 0 0 0 1", 3: "4:0 0 0 0 1"}
	w.run(2 * time.Second)
	if v := w.people[1].e.view(w.now); !v.Scene || v.Mic || v.Hearers != 1 || len(v.People) != 2 {
		t.Fatalf("%+v", v)
	}
	if l, r := w.listen(0, time.Second); l+r != 0 || w.people[1].mic.starts != 0 {
		t.Fatal("a microphone was open before the key")
	}
	w.press(1)
	w.run(500 * time.Millisecond) // the tone of the key is over
	// He stands three metres to the right of the host.
	l, r := w.listen(0, time.Second)
	if r < 1900 || r > 2100 || l >= r {
		t.Fatalf("near: %d %d", l, r)
	}
	for _, far := range []uint64{2, 3} { // ninety metres away, in another scene
		if l, r := w.listen(far, time.Second); l+r != 0 {
			t.Fatalf("%d hears %d %d", far, l, r)
		}
	}
	if l, _ := w.listen(1, time.Second); l != 0 {
		t.Fatal("he hears himself")
	}
	w.where[1] = "2:0 2500 0 0 1" // away and straight ahead: quieter, from both sides
	w.run(time.Second)
	l, r = w.listen(0, time.Second)
	if l != r || l < 100 || l > 1000 {
		t.Fatalf("25 m: %d %d", l, r)
	}
	for _, p := range w.people[0].e.view(w.now).People {
		if p.Talking != (p.Name == "P1") {
			t.Fatalf("%+v", p)
		}
		if p.Talking {
			w.people[0].e.mute(p.ID, true)
		}
	}
	if l, r := w.listen(0, time.Second); l+r != 0 {
		t.Fatal("muted and heard")
	}
	w.press(1)
	if w.people[1].mic.open || w.people[1].e.view(w.now).Mic {
		t.Fatal("the second press closes it")
	}
}

func TestVoiceFacesTheWayThePlayerLooks(t *testing.T) {
	me := voiceBody{alive: true}
	at := func(x, y float64) voiceBody { return voiceBody{x: x, y: y, alive: true} }
	for _, c := range []struct {
		turn, x, y float64
		side       int8
	}{{0, 10, 0, 127}, {0, -10, 0, -127}, {0, 0, 10, 0}, {90, 0, 10, 127}, {180, 10, 0, -127}, {0, 0.1, 0, 0}} {
		me.turn = c.turn
		if _, side := voiceHearing(me, at(c.x, c.y)); side != c.side {
			t.Errorf("%+v: %d", c, side)
		}
	}
	last := 256
	for d := 0.0; d < 60; d += 3 {
		v, _ := voiceHearing(me, at(0, d))
		if int(v) > last || (d <= 4 && v != 255) || (d >= 45 && v != 0) {
			t.Errorf("%f m: %d", d, v)
		}
		last = int(v)
	}
	dead := voiceBody{}
	if v, _ := voiceHearing(me, dead); v != 0 {
		t.Error("the living hear the fallen")
	}
	if v, _ := voiceHearing(dead, dead); v != 255 {
		t.Error("the fallen do not hear each other")
	}
}

func TestVoiceMicrophoneClosesWithTheScene(t *testing.T) {
	w := newVoiceWorld(t, 2)
	w.run(time.Second)
	w.press(1) // on the map: only a low tone
	if w.people[1].mic.starts != 0 || w.people[1].e.view(w.now).Mic {
		t.Fatal("open on the map")
	}
	w.where = map[uint64]string{0: "0:0 0 0 0 1", 1: "0:100 0 0 0 1"}
	w.run(time.Second)
	w.press(1)
	w.run(time.Second)
	if !w.people[1].mic.open {
		t.Fatal("closed in the scene")
	}
	w.files = false // the scene server has closed, its last file still lies there
	w.run(3 * time.Second)
	if w.people[1].mic.open {
		t.Fatal("still open behind the scene")
	}
	w.run(5 * time.Second)
	w.files = true
	w.run(2 * time.Second)
	if v := w.people[1].e.view(w.now); v.Mic || w.people[1].mic.open || !v.Scene {
		t.Fatalf("open again by itself in the next scene: %+v", v)
	}
}

func TestVoiceMicrophoneNeverFollowsIntoTheNextScene(t *testing.T) {
	for _, away := range []time.Duration{0, 300 * time.Millisecond, 2500 * time.Millisecond, 4 * time.Second} {
		w := newVoiceWorld(t, 2)
		w.where = map[uint64]string{0: "0:0 0 0 0 1", 1: "0:100 0 0 0 1"}
		w.run(time.Second)
		w.press(1)
		if !w.people[1].mic.open {
			t.Fatal("closed in the scene")
		}
		w.where = map[uint64]string{}
		w.files = away == 0
		w.run(away)
		w.files = true
		w.where = map[uint64]string{0: "3:0 0 0 0 1", 1: "3:100 0 0 0 1"}
		w.run(3 * time.Second)
		if v := w.people[1].e.view(w.now); v.Mic || w.people[1].mic.open || !v.Scene {
			t.Fatalf("%v away: %+v", away, v)
		}
	}
}

// The scene server starts another scene, and nobody saw an exit in between.
func TestVoiceMicrophoneClosesInANewSceneOfTheSameServer(t *testing.T) {
	w := newVoiceWorld(t, 2)
	w.where = map[uint64]string{0: "0:0 0 0 0 1", 1: "0:100 0 0 0 1"}
	w.run(time.Second)
	w.press(1)
	w.run(time.Second)
	w.visit++
	w.run(time.Second)
	if l, r := w.listen(0, time.Second); w.people[1].mic.open || l+r != 0 {
		t.Fatalf("open: %v, heard %d %d", w.people[1].mic.open, l, r)
	}
	w.press(1)
	if l, r := w.listen(0, 2*time.Second); l+r == 0 {
		t.Fatal("the key does not open it again")
	}
	w.people[1].e.step(w.now, 0) // his game has ended
	if w.people[1].mic.open {
		t.Fatal("open without a game")
	}
}

func TestVoiceTestIsHeardByNobodyElse(t *testing.T) {
	for _, first := range []bool{true, false} { // the microphone was open or not
		w := newVoiceWorld(t, 2)
		w.where = map[uint64]string{0: "0:0 0 0 0 1", 1: "0:100 0 0 0 1"}
		w.run(time.Second)
		if first {
			w.press(1)
			w.run(time.Second)
		}
		w.people[1].e.startTest(w.now)
		w.run(500 * time.Millisecond) // what was on its way
		w.press(1)                    // the key does nothing now
		if l, r := w.listen(0, 6*time.Second); l+r != 0 {
			t.Fatalf("the other one hears the test: %d %d", l, r)
		}
		w.press(1)
		if l, r := w.listen(0, time.Second); l+r == 0 {
			t.Fatal("nobody hears him behind the test")
		}
	}
}

func TestVoiceCrowdFloodAndStrangers(t *testing.T) {
	w := newVoiceWorld(t, 9)
	for i := uint64(0); i < 9; i++ {
		w.where[i] = fmt.Sprintf("1:%d 0 0 0 1", i*300)
	}
	w.run(time.Second)
	for i := uint64(1); i < 9; i++ {
		w.press(i)
	}
	w.run(2 * time.Second)
	talking := []string{}
	for _, p := range w.people[0].e.view(w.now).People {
		if p.Talking {
			talking = append(talking, p.Name)
		}
	}
	sort.Strings(talking)
	if strings.Join(talking, " ") != "P1 P2 P3 P4" {
		t.Fatal(talking)
	}
	// One guest sends as much as he can.
	w.bytes = 0
	for i := 0; i < 1000; i++ {
		body := append([]byte{0, 0, 0, 11, byte(i >> 8), byte(i)}, make([]byte, 1500)...)
		w.hub.receive(1, voiceMessage(voiceTalk, 101, body), w.now)
	}
	if w.bytes > 9*2*voicePerSecond {
		t.Fatalf("%d bytes came through", w.bytes)
	}
	// A wrong session, and somebody the tunnel does not know any more.
	w.bytes = 0
	w.run(5 * time.Second)
	w.bytes = 0
	w.hub.receive(1, voiceMessage(voiceTalk, 999, []byte{0, 0, 0, 11, 1, 1, 1, 1}), w.now)
	w.gone[1] = true
	w.hub.receive(1, voiceMessage(voiceTalk, 101, []byte{0, 0, 0, 11, 1, 1, 1, 1}), w.now)
	if w.bytes != 0 {
		t.Fatal("a stranger was heard")
	}
	w.run(time.Second)
	if _, have := w.hub.peers[1]; have {
		t.Fatal("he is still there")
	}
	for _, junk := range [][]byte{nil, {1}, voiceMessage('V', 102, nil), voiceMessage('H', 102, []byte{1}), voiceMessage('?', 102, []byte{1, 2, 3})} {
		w.hub.receive(2, junk, w.now)
	}
	for _, junk := range [][]byte{nil, {1, 1}, {1, 1, 9, 5}, {1, 1, 1, 5, 200, 'a'}} {
		w.people[2].e.receive(voiceState, junk, w.now)
		w.people[2].e.receive(voicePlay, junk, w.now)
	}
}
