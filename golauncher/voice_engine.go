package main

import (
	"bytes"
	"encoding/binary"
	"strconv"
	"strings"
	"sync"
	"time"
)

// voiceSteam is what the voice needs from Steam: its microphone and its codec.
type voiceSteam interface {
	VoiceStart() bool
	VoiceStop()
	VoiceRead() []byte
	VoiceDecode(data []byte) []int16 // mono, voiceRate
}

// voiceOut is a loudspeaker for stereo frames of voiceFrame samples.
type voiceOut interface {
	Ready() bool
	Write(frame []int16) bool
	Close()
}

type voicePerson struct {
	ID      uint8  `json:"id"`
	Name    string `json:"name"`
	Talking bool   `json:"talking"`
	Muted   bool   `json:"muted"`
}

type voiceSpeaker struct {
	queue       []int16
	playing     bool
	last        time.Time
	number      uint16
	numbered    bool
	left, right float64 // where the volume is now
	toL, toR    float64 // where it goes
}

type voiceEngine struct {
	mu      sync.Mutex
	steam   voiceSteam
	open    func() voiceOut
	pressed func(key string, game int) bool // only while this game is in front

	on     bool
	key    string
	hold   bool // open only while the key is down
	volume int
	number uint32 // key of the own game
	send   func(kind byte, body []byte)

	mic, recording bool
	down           bool
	held           time.Time // hold: the key was down
	scene          time.Time
	place          uint32 // which scene it was
	read, hello    time.Time
	hearers        int
	talk           uint16
	people         []voicePerson
	muted          map[uint8]bool
	speakers       map[uint8]*voiceSpeaker
	tone           []int16

	out                voiceOut
	outTried, outUsed  time.Time
	noSound, noMic     bool
	test               string // "", "rec", "play"
	testEnd            time.Time
	testVoice          []int16
	testHeard, testRan bool
}

func newVoiceEngine(steam voiceSteam, open func() voiceOut, pressed func(string, int) bool) *voiceEngine {
	return &voiceEngine{steam: steam, open: open, pressed: pressed, volume: 100, key: voiceKeyFirst,
		muted: map[uint8]bool{}, speakers: map[uint8]*voiceSpeaker{}}
}

// The key is "vk<number>:<name>": the number Windows gives it and what the player reads. F11 is used by nobody else.
const voiceKeyFirst = "vk122:F11"

// voiceKeyCode: the number of a key, 0 = not possible. Left and right mouse button, Enter, Esc and the Windows keys stay free.
func voiceKeyCode(key string) int {
	number, name, _ := strings.Cut(strings.TrimPrefix(key, "vk"), ":")
	code, err := strconv.Atoi(number)
	if err != nil || !strings.HasPrefix(key, "vk") || name == "" || cleanName(name, 16) != name || code < 4 || code > 254 {
		return 0
	}
	switch code {
	case 13, 27, 91, 92:
		return 0
	}
	return code
}

func (e *voiceEngine) configure(on bool, key string, volume int, hold bool) {
	e.mu.Lock()
	defer e.mu.Unlock()
	e.on, e.volume = on, min(max(volume, 0), 200)
	if voiceKeyCode(key) != 0 {
		if key != e.key {
			e.down = true // he has just pressed it to choose it
		}
		e.key = key
	}
	if !on || hold != e.hold {
		e.mic = false
	}
	e.hold = hold
}

// join connects the engine with a world, send = nil leaves it.
func (e *voiceEngine) join(number uint32, send func(kind byte, body []byte)) {
	e.mu.Lock()
	defer e.mu.Unlock()
	e.number, e.send = number, send
	e.mic, e.scene, e.place, e.hearers, e.people = false, time.Time{}, 0, 0, nil // a new game starts silent as well
	clear(e.muted)
	clear(e.speakers)
}

func (e *voiceEngine) inScene(now time.Time) bool {
	return !e.scene.IsZero() && now.Sub(e.scene) < 2*time.Second
}

func (e *voiceEngine) mute(id uint8, on bool) {
	e.mu.Lock()
	defer e.mu.Unlock()
	if on {
		e.muted[id] = true
		delete(e.speakers, id)
	} else {
		delete(e.muted, id)
	}
}

// startTest records three seconds and plays them: microphone, codec and loudspeaker of one PC without anybody else.
func (e *voiceEngine) startTest(now time.Time) {
	e.mu.Lock()
	defer e.mu.Unlock()
	if e.test == "" {
		e.mic, e.held = false, time.Time{} // he speaks to himself now
		e.test, e.testEnd, e.testVoice, e.testHeard, e.testRan = "rec", now.Add(3*time.Second), nil, false, false
		e.noMic = false
	}
}

// receive takes voiceState and voicePlay of the host.
func (e *voiceEngine) receive(kind byte, body []byte, now time.Time) {
	e.mu.Lock()
	defer e.mu.Unlock()
	if !e.on {
		return
	}
	switch kind {
	case voiceState:
		if len(body) < 6 {
			return
		}
		place := binary.BigEndian.Uint32(body)
		people, rest := []voicePerson{}, body[6:]
		for i := 0; i < int(body[5]); i++ {
			if len(rest) < 2 || len(rest) < 2+int(rest[1]) {
				return
			}
			people = append(people, voicePerson{ID: rest[0], Name: cleanName(string(bytes.ToValidUTF8(rest[2:2+int(rest[1])], nil)), 24)})
			rest = rest[2+int(rest[1]):]
		}
		e.people, e.hearers = people, int(body[4])
		if place != e.place || !e.inScene(now) {
			e.mic, e.held = false, time.Time{} // another scene: nobody finds his microphone open there
			clear(e.speakers)
		}
		e.place, e.scene = place, now
		if place == 0 {
			e.scene = time.Time{}
		}
	case voicePlay:
		if len(body) < 6 || e.muted[body[0]] {
			return
		}
		id, number := body[0], binary.BigEndian.Uint16(body[1:3])
		s := e.speakers[id]
		if s == nil {
			if len(e.speakers) >= 32 {
				return
			}
			s = &voiceSpeaker{}
			e.speakers[id] = s
		}
		if s.numbered && now.Sub(s.last) < 5*time.Second && int16(number-s.number) <= 0 {
			return // late or twice
		}
		s.number, s.numbered = number, true
		pcm := e.steam.VoiceDecode(body[5:])
		volume := float64(body[3]) / 255 * float64(e.volume) / 100
		side := float64(int8(body[4])) / 127
		s.toL, s.toR = volume*(1-0.7*max(0, side)), volume*(1-0.7*max(0, -side))
		s.put(pcm, now)
	}
}
