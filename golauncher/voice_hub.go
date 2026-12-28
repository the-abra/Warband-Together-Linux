package main

import (
	"encoding/binary"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"sync"
	"time"
)

type voicePeer struct {
	key     uint32
	id      uint8
	name    string
	attempt uint64
	hello   time.Time
	told    time.Time
	// token bucket against somebody who floods the host
	tokens float64
	filled time.Time
	ears   map[uint8]voiceEar
	full   bool // the game has a backlog for him, voice waits
}

type voiceEar struct {
	last   time.Time
	volume uint8
}

type voiceFileState struct {
	number uint64
	known  bool
}

// voiceHub lives in the launcher of the host. Peer 0 is the host himself.
type voiceHub struct {
	mu     sync.Mutex
	dir    string
	files  map[int]*voiceFileState
	bodies map[uint32]voiceBody
	peers  map[uint64]*voicePeer
	nextID uint8
	looked time.Time

	allowed func(peer, attempt uint64) bool
	name    func(peer uint64) string
	backlog func(peer uint64) int
	send    func(peer uint64, message []byte)
}

func newVoiceHub(dir string, allowed func(peer, attempt uint64) bool, name func(uint64) string, backlog func(uint64) int, send func(uint64, []byte)) *voiceHub {
	h := &voiceHub{dir: dir, files: map[int]*voiceFileState{}, bodies: map[uint32]voiceBody{}, peers: map[uint64]*voicePeer{},
		allowed: allowed, name: name, backlog: backlog, send: send}
	for slot := 0; slot < battleSlots; slot++ {
		os.Remove(h.file(slot)) // of an older world
	}
	os.WriteFile(filepath.Join(dir, voiceOnFile), []byte("1"), 0o644) // from here the scene servers write
	return h
}

func (h *voiceHub) file(slot int) string {
	return filepath.Join(h.dir, "coop_voice_"+strconv.Itoa(slot)+".txt")
}

func (h *voiceHub) close() { os.Remove(filepath.Join(h.dir, voiceOnFile)) }

func (h *voiceHub) look(now time.Time) {
	for slot := 0; slot < battleSlots; slot++ {
		data, err := os.ReadFile(h.file(slot))
		if err != nil || len(data) > 8192 {
			continue
		}
		number, bodies, ok := parseVoiceFile(data)
		if !ok {
			continue // the scene server is just writing it
		}
		state := h.files[slot]
		if state == nil {
			state = &voiceFileState{}
			h.files[slot] = state
		}
		if state.known && state.number == number {
			continue // nothing new: what is known grows old
		}
		state.number, state.known = number, true
		for key, body := range h.bodies {
			if body.slot == slot {
				delete(h.bodies, key)
			}
		}
		for key, body := range bodies {
			body.slot, body.seen = slot, now
			h.bodies[key] = body
		}
	}
}

func (h *voiceHub) body(p *voicePeer, now time.Time) (voiceBody, bool) {
	b, ok := h.bodies[p.key]
	return b, ok && p.key != 0 && now.Sub(b.seen) < voiceFresh
}

// receive takes a message of a guest, or of the host himself (peer 0).
func (h *voiceHub) receive(peer uint64, data []byte, now time.Time) {
	kind, attempt, body, ok := parseVoice(data)
	if !ok || (peer != 0 && !h.allowed(peer, attempt)) {
		return
	}
	h.mu.Lock()
	defer h.mu.Unlock()
	p := h.peers[peer]
	switch kind {
	case voiceHello:
		if len(body) != 4 {
			return
		}
		if p == nil {
			if len(h.peers) >= 64 {
				return
			}
			h.nextID++
			p = &voicePeer{id: h.nextID, name: cleanName(h.name(peer), 24), tokens: voicePerSecond, filled: now, ears: map[uint8]voiceEar{}}
			h.peers[peer] = p
		}
		p.key, p.attempt, p.hello = binary.BigEndian.Uint32(body), attempt, now
	case voiceTalk:
		if p == nil || len(body) < 7 || len(body) > 6+voiceMaxPacket {
			return
		}
		p.tokens = min(voicePerSecond, p.tokens+now.Sub(p.filled).Seconds()*voicePerSecond)
		p.filled = now
		if p.tokens < float64(len(body)) {
			return
		}
		p.tokens -= float64(len(body))
		from, ok := h.body(p, now)
		if !ok || binary.BigEndian.Uint32(body) != from.scene { // he said it somewhere else
			return
		}
		body = body[4:]
		for other, l := range h.peers {
			if other == peer || l.full {
				continue
			}
			at, ok := h.body(l, now)
			if !ok {
				continue
			}
			volume, side := voiceHearing(at, from)
			if volume == 0 || !l.takes(p.id, volume, now) {
				continue
			}
			out := append([]byte{p.id, body[0], body[1], volume, byte(side)}, body[2:]...)
			h.send(other, voiceMessage(voicePlay, l.attempt, out))
		}
	}
}

// takes keeps a crowd understandable, and the upload of the host small: the loudest voices win.
func (p *voicePeer) takes(id uint8, volume uint8, now time.Time) bool {
	quietest, least := uint8(0), uint8(255)
	for other, ear := range p.ears {
		if now.Sub(ear.last) > 400*time.Millisecond {
			delete(p.ears, other)
		} else if other != id && ear.volume <= least {
			quietest, least = other, ear.volume
		}
	}
	if _, have := p.ears[id]; !have && len(p.ears) >= voiceTalkers {
		if volume <= least {
			return false
		}
		delete(p.ears, quietest)
	}
	p.ears[id] = voiceEar{now, volume}
	return true
}

// tick looks where everybody stands and tells each player who is around him.
func (h *voiceHub) tick(now time.Time) {
	h.mu.Lock()
	defer h.mu.Unlock()
	if now.Sub(h.looked) < 100*time.Millisecond {
		return
	}
	h.looked = now
	h.look(now)
	for peer, p := range h.peers {
		if now.Sub(p.hello) > 10*time.Second || (peer != 0 && !h.allowed(peer, p.attempt)) {
			delete(h.peers, peer)
			continue
		}
		if now.Sub(p.told) < 500*time.Millisecond {
			continue
		}
		p.told = now
		if peer != 0 {
			p.full = h.backlog(peer) > voiceBacklog
		}
		h.send(peer, voiceMessage(voiceState, p.attempt, h.around(peer, p, now)))
	}
}

func (h *voiceHub) around(peer uint64, p *voicePeer, now time.Time) []byte {
	at, in := h.body(p, now)
	if !in {
		return make([]byte, 6)
	}
	listeners, people := 0, []*voicePeer{}
	for other, l := range h.peers {
		if other == peer {
			continue
		}
		if there, ok := h.body(l, now); ok && there.slot == at.slot && there.scene == at.scene {
			people = append(people, l)
			if volume, _ := voiceHearing(there, at); volume > 0 {
				listeners++
			}
		}
	}
	sort.Slice(people, func(i, j int) bool { return people[i].id < people[j].id })
	out := append(binary.BigEndian.AppendUint32(nil, at.scene), byte(min(listeners, 255)), byte(len(people)))
	for _, l := range people {
		name := l.name
		for len(name) > 60 { // bytes, whole letters
			r := []rune(name)
			name = string(r[:len(r)-1])
		}
		out = append(append(out, l.id, byte(len(name))), name...)
	}
	return out
}

// ---------------------------------------------------------------- everybody: microphone and loudspeaker
