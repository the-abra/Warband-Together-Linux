package main

// v65: the voice of the shared 3D scenes (battle, tavern, castle, village, town, arena). It never runs on the map.
//
// It goes from launcher to launcher over the Steam connection that is there anyway, on a channel of its own, and never
// through the game. The scene server only writes down who stands where (coop_voice_<slot>.txt, main.lua). The launcher of
// the host reads that, decides who hears whom and how loud, and passes the voice on to nobody else. A guest never learns
// another guest's address, and nothing is recorded anywhere.
//
// Off until a player turns it on in the settings. The microphone opens with a key and only inside a scene, and it closes by
// itself when the scene is over.

import (
	"encoding/binary"
	"math"
	"strconv"
	"strings"
	"time"
)

const (
	chVoice        = 900 // far behind the scene ports of the tunnel
	voiceRate      = 24000
	voiceFrame     = voiceRate / 50 // 20 ms
	voiceFull      = 4.0            // metres: as loud as it gets
	voiceEnd       = 45.0           // metres: nothing any more
	voiceFresh     = 1500 * time.Millisecond
	voiceTalkers   = 4    // so many at once in one pair of ears
	voiceMaxPacket = 2000 // bytes of compressed voice, normally 100 to 400
	voicePerSecond = 8000 // bytes one player may send, normally about 3000
	voiceHeader    = 9    // kind, attempt
	voiceOnFile    = "coop_voice_on.txt"
	voiceBacklog   = 64 << 10 // so much waits for a guest already: the game comes first
)

// What travels on the channel. Guest to host: voiceHello, voiceTalk. Host to guest: voiceState, voicePlay.
const (
	voiceHello byte = 'H' // key 4
	voiceTalk  byte = 'V' // scene 4, number 2, voice
	voiceState byte = 'L' // scene 4 (0 = in no scene), listeners, people, then for each: id, length, name
	voicePlay  byte = 'S' // id, number 2, volume, side, voice
)

func voiceMessage(kind byte, attempt uint64, body []byte) []byte {
	out := make([]byte, voiceHeader, voiceHeader+len(body))
	out[0] = kind
	binary.BigEndian.PutUint64(out[1:], attempt)
	return append(out, body...)
}

func parseVoice(data []byte) (kind byte, attempt uint64, body []byte, ok bool) {
	if len(data) < voiceHeader {
		return 0, 0, nil, false
	}
	return data[0], binary.BigEndian.Uint64(data[1:voiceHeader]), data[voiceHeader:], true
}

// ---------------------------------------------------------------- where everybody stands

type voiceBody struct {
	slot    int
	scene   uint32  // this scene and no later one of the same server
	x, y, z float64 // metres
	turn    float64 // degrees against the clock, 0 looks along y
	alive   bool
	seen    time.Time
}

// parseVoiceFile reads "V1 <number> <scene>", one line for each player and "END". Half a file counts as none.
func parseVoiceFile(data []byte) (number uint64, bodies map[uint32]voiceBody, ok bool) {
	lines := strings.Split(strings.ReplaceAll(string(data), "\r", ""), "\n")
	if len(lines) < 2 || !strings.HasPrefix(lines[0], "V1 ") {
		return 0, nil, false
	}
	head := strings.Fields(lines[0])
	if len(head) != 3 {
		return 0, nil, false
	}
	number, err := strconv.ParseUint(head[1], 10, 64)
	if err != nil {
		return 0, nil, false
	}
	scene, err := strconv.ParseUint(head[2], 10, 32)
	if err != nil || scene == 0 {
		return 0, nil, false
	}
	bodies = map[uint32]voiceBody{}
	for _, line := range lines[1:] {
		if line == "END" {
			return number, bodies, true
		}
		if line == "" {
			continue
		}
		f := strings.Fields(line)
		if len(f) != 6 {
			return 0, nil, false
		}
		var v [6]int64
		for i := range f {
			if v[i], err = strconv.ParseInt(f[i], 10, 64); err != nil {
				return 0, nil, false
			}
		}
		if v[0] <= 0 || v[0] > math.MaxUint32 {
			continue
		}
		bodies[uint32(v[0])] = voiceBody{scene: uint32(scene), x: float64(v[1]) / 100, y: float64(v[2]) / 100, z: float64(v[3]) / 100, turn: float64(v[4]), alive: v[5] == 1}
	}
	return 0, nil, false
}

// voiceHearing: how loud (0 to 255) and from which side (-127 left, 127 right) this listener hears that speaker.
func voiceHearing(listener, speaker voiceBody) (volume uint8, side int8) {
	if listener.slot != speaker.slot || listener.scene != speaker.scene {
		return 0, 0
	}
	if !speaker.alive { // the fallen talk among themselves
		if !listener.alive {
			return 255, 0
		}
		return 0, 0
	}
	if !listener.alive { // who fell only looks on
		return 128, 0
	}
	dx, dy, dz := speaker.x-listener.x, speaker.y-listener.y, speaker.z-listener.z
	distance := math.Sqrt(dx*dx + dy*dy + dz*dz)
	if distance >= voiceEnd {
		return 0, 0
	}
	loud := 1.0
	if distance > voiceFull {
		left := (voiceEnd - distance) / (voiceEnd - voiceFull)
		loud = left * left
	}
	if flat := math.Hypot(dx, dy); flat > 0.5 {
		turn := listener.turn * math.Pi / 180
		right := (dx*math.Cos(turn) + dy*math.Sin(turn)) / flat
		side = int8(math.Round(right * 127 * min(1, flat/voiceFull)))
	}
	return uint8(max(1, math.Round(loud*255))), side
}

// ---------------------------------------------------------------- host: who hears whom
