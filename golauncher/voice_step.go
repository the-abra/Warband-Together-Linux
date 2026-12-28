package main

import (
	"encoding/binary"
	"time"
)

// step runs about a hundred times per second. game is the process of the own game, 0 = it is closed.
func (e *voiceEngine) step(now time.Time, game int) {
	e.mu.Lock()
	defer e.mu.Unlock()
	in := e.on && game != 0 && e.send != nil && e.inScene(now)
	down := e.on && e.send != nil && game != 0 && e.pressed(e.key, game)
	if down && !e.down && e.test == "" {
		switch {
		case !in:
			e.tone = voiceTone(220, 220) // there is no voice here
		case e.hold: // no tone, he hears that he presses
		case e.mic:
			e.mic, e.tone = false, voiceTone(660, 440)
		default:
			e.mic, e.tone = true, voiceTone(440, 660)
		}
	}
	e.down = down
	if e.hold {
		if down && in && e.test == "" {
			e.held = now
		}
		e.mic = !e.held.IsZero() && now.Sub(e.held) < 250*time.Millisecond // the last syllable
	}
	if !in {
		e.mic, e.held = false, time.Time{} // the scene is over
	}
	if e.on && e.send != nil && now.Sub(e.hello) >= time.Second {
		e.hello = now
		e.send(voiceHello, binary.BigEndian.AppendUint32(nil, e.number))
	}
	if e.test == "rec" && now.After(e.testEnd) {
		e.test, e.testEnd, e.testRan = "play", now.Add(time.Duration(len(e.testVoice))*time.Second/voiceRate+300*time.Millisecond), true
		e.tone, e.testVoice = append(append([]int16{}, voiceTone(440, 660)...), e.testVoice...), nil
	} else if e.test == "play" && now.After(e.testEnd) {
		e.test = ""
	}
	want := (e.mic && in) || e.test == "rec"
	if want != e.recording {
		if want {
			if want = e.steam.VoiceStart(); !want {
				e.noMic, e.mic = true, false
				if e.test == "rec" {
					e.test = ""
				}
			}
		} else {
			e.steam.VoiceStop()
		}
		if want {
			e.steam.VoiceRead() // what Steam still holds from the last time belongs to nobody
		}
		e.recording = want
		e.read = now
	}
	if e.recording && now.Sub(e.read) >= 40*time.Millisecond {
		e.read = now
		if data := e.steam.VoiceRead(); len(data) > 0 {
			if e.test == "rec" {
				pcm := e.steam.VoiceDecode(data)
				e.testHeard = e.testHeard || len(pcm) > 0
				e.testVoice = append(e.testVoice, pcm...)
			}
			if e.test == "" && e.mic && in && e.hearers > 0 && len(data) <= voiceMaxPacket {
				e.talk++
				e.send(voiceTalk, append(binary.BigEndian.AppendUint16(binary.BigEndian.AppendUint32(nil, e.place), e.talk), data...))
			}
		}
	}
	for id, s := range e.speakers {
		if len(s.queue) == 0 && now.Sub(s.last) > 30*time.Second {
			delete(e.speakers, id)
		}
	}
	e.play(now)
}

func (e *voiceEngine) stop() {
	e.mu.Lock()
	defer e.mu.Unlock()
	if e.recording {
		e.steam.VoiceStop()
	}
	if e.out != nil {
		e.out.Close()
	}
	e.recording, e.mic, e.out = false, false, nil
}

func (e *voiceEngine) busy() bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	return e.on || e.test != "" || e.recording || e.out != nil || len(e.tone) > 0
}

type voiceView struct {
	On      bool          `json:"on"`
	Key     string        `json:"key"`
	Hold    bool          `json:"hold"`
	Volume  int           `json:"volume"`
	Mic     bool          `json:"mic"`
	Scene   bool          `json:"scene"`
	Hearers int           `json:"hearers"`
	People  []voicePerson `json:"people"`
	Test    string        `json:"test"`
	Result  string        `json:"result"` // of the last test: "", "ok", "silent"
	NoMic   bool          `json:"no_mic"`
	NoSound bool          `json:"no_sound"`
}

func (e *voiceEngine) view(now time.Time) voiceView {
	e.mu.Lock()
	defer e.mu.Unlock()
	v := voiceView{On: e.on, Key: e.key, Hold: e.hold, Volume: e.volume, Mic: e.mic, Scene: e.inScene(now), Hearers: e.hearers,
		Test: e.test, NoMic: e.noMic, NoSound: e.noSound, People: []voicePerson{}}
	if e.testRan {
		v.Result = "silent"
		if e.testHeard {
			v.Result = "ok"
		}
	}
	if v.Scene {
		for _, p := range e.people {
			s := e.speakers[p.ID]
			p.Talking = s != nil && now.Sub(s.last) < 400*time.Millisecond
			p.Muted = e.muted[p.ID]
			v.People = append(v.People, p)
		}
	}
	return v
}

// ---------------------------------------------------------------- the launcher
