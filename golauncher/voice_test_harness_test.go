package main

import (
	"encoding/binary"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// A microphone that always says its own number, and a codec that repeats it for 40 ms.
type testVoice struct {
	says     int16
	open     bool
	starts   int
	silent   bool
	noDevice bool
}

func (v *testVoice) VoiceStart() bool { v.open, v.starts = !v.noDevice, v.starts+1; return !v.noDevice }
func (v *testVoice) VoiceStop()       { v.open = false }
func (v *testVoice) VoiceRead() []byte {
	if !v.open || v.silent {
		return nil
	}
	return binary.BigEndian.AppendUint16(nil, uint16(v.says))
}
func (v *testVoice) VoiceDecode(data []byte) []int16 {
	if len(data) < 2 {
		return nil
	}
	pcm := make([]int16, voiceRate*40/1000)
	for i := range pcm {
		pcm[i] = int16(binary.BigEndian.Uint16(data))
	}
	return pcm
}

type testOut struct {
	left, right []int16
	room        int
	closed      bool
}

func (o *testOut) Ready() bool { return o.room > 0 }
func (o *testOut) Write(frame []int16) bool {
	o.room--
	for i := 0; i < len(frame); i += 2 {
		o.left, o.right = append(o.left, frame[i]), append(o.right, frame[i+1])
	}
	return true
}
func (o *testOut) Close() { o.closed = true }

func loudest(s []int16) (most int) {
	for _, v := range s {
		most = max(most, int(v), -int(v))
	}
	return
}

type voicePlayer struct {
	e    *voiceEngine
	mic  *testVoice
	out  *testOut
	down bool
}

// A world with real files of a scene server, the hub of the host and an engine for every player.
type voiceWorld struct {
	t      *testing.T
	dir    string
	hub    *voiceHub
	now    time.Time
	number int
	visit  int // a later scene of the same server
	people map[uint64]*voicePlayer
	where  map[uint64]string
	gone   map[uint64]bool
	bytes  int
	queue  []func()
	files  bool
}

func newVoiceWorld(t *testing.T, players int) *voiceWorld {
	w := &voiceWorld{t: t, dir: t.TempDir(), now: time.Unix(1000, 0), people: map[uint64]*voicePlayer{}, where: map[uint64]string{}, gone: map[uint64]bool{}, files: true}
	w.hub = newVoiceHub(w.dir, func(peer, attempt uint64) bool { return attempt == peer+100 && !w.gone[peer] },
		func(peer uint64) string { return fmt.Sprintf("P%d", peer) }, func(uint64) int { return 0 },
		func(peer uint64, message []byte) {
			w.bytes += len(message)
			kind, attempt, body, _ := parseVoice(message)
			if peer != 0 && attempt != peer+100 {
				t.Fatal("wrong session")
			}
			w.people[peer].e.receive(kind, body, w.now)
		})
	for i := 0; i < players; i++ {
		peer := uint64(i)
		p := &voicePlayer{mic: &testVoice{says: int16(1000 * (i + 1))}, out: &testOut{}}
		p.e = newVoiceEngine(p.mic, func() voiceOut { return p.out }, func(string, int) bool { return p.down })
		p.e.configure(true, voiceKeyFirst, 100, false)
		attempt := peer + 100
		if i == 0 {
			attempt = 0
		}
		p.e.join(uint32(500+i), func(kind byte, body []byte) {
			message := voiceMessage(kind, attempt, append([]byte{}, body...))
			w.queue = append(w.queue, func() { w.hub.receive(peer, message, w.now) })
		})
		w.people[peer] = p
	}
	return w
}

func (w *voiceWorld) run(d time.Duration) {
	for end := w.now.Add(d); w.now.Before(end); w.now = w.now.Add(10 * time.Millisecond) {
		ms := w.now.UnixMilli()
		if w.files && ms%250 == 0 {
			w.number++
			slots := map[string][]string{}
			for peer, at := range w.where {
				slot, body, _ := strings.Cut(at, ":")
				slots[slot] = append(slots[slot], fmt.Sprintf("%d %s", 500+peer, body))
			}
			for slot, lines := range slots {
				os.WriteFile(filepath.Join(w.dir, "coop_voice_"+slot+".txt"), []byte(fmt.Sprintf("V1 %d %d%s\n%s\nEND\n", w.number, w.visit+1, slot, strings.Join(lines, "\n"))), 0o644)
			}
		}
		for _, p := range w.people {
			if ms%20 == 0 {
				p.out.room = min(p.out.room+1, 5)
			}
			p.e.step(w.now, 1)
		}
		queue := w.queue
		w.queue = nil
		for _, deliver := range queue {
			deliver()
		}
		w.hub.tick(w.now)
	}
}

func (w *voiceWorld) press(peer uint64) {
	w.people[peer].down = true
	w.run(50 * time.Millisecond)
	w.people[peer].down = false
	w.run(50 * time.Millisecond)
}

func (w *voiceWorld) listen(peer uint64, d time.Duration) (left, right int) {
	o := w.people[peer].out
	o.left, o.right = nil, nil
	w.run(d)
	return loudest(o.left), loudest(o.right)
}
