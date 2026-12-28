package main

import (
	"math"
	"time"
)

func (s *voiceSpeaker) put(pcm []int16, now time.Time) {
	if len(pcm) == 0 {
		return
	}
	s.last = now
	s.queue = append(s.queue, pcm...)
	if most := voiceRate * 6 / 10; len(s.queue) > most { // never let him fall behind for good
		s.queue = append(s.queue[:0], s.queue[len(s.queue)-voiceRate*15/100:]...)
	}
}

// take moves one frame out of the queue. A little is kept back first, so that an uneven connection does not crackle.
func (s *voiceSpeaker) take(now time.Time, mix []float64) {
	if !s.playing {
		if len(s.queue) == 0 || (len(s.queue) < voiceRate*8/100 && now.Sub(s.last) < 120*time.Millisecond) {
			return
		}
		s.playing = true
		s.left, s.right = s.toL, s.toR
	}
	n := min(voiceFrame, len(s.queue))
	for i := 0; i < n; i++ {
		way := float64(i) / voiceFrame
		v := float64(s.queue[i])
		mix[2*i] += v * (s.left + (s.toL-s.left)*way)
		mix[2*i+1] += v * (s.right + (s.toR-s.right)*way)
	}
	s.left, s.right = s.toL, s.toR
	s.queue = s.queue[:copy(s.queue, s.queue[n:])]
	if len(s.queue) == 0 {
		s.playing = false
	}
}

func voiceTone(from, to float64) []int16 {
	n := voiceRate * 14 / 100
	out, phase := make([]int16, n), 0.0
	for i := range out {
		pitch := from
		if i > n/2 {
			pitch = to
		}
		phase += 2 * math.Pi * pitch / voiceRate
		out[i] = int16(math.Sin(phase) * 4500 * math.Sin(math.Pi*float64(i)/float64(n)))
	}
	return out
}

func (e *voiceEngine) sounding() bool {
	if len(e.tone) > 0 {
		return true
	}
	for _, s := range e.speakers {
		if len(s.queue) > 0 {
			return true
		}
	}
	return false
}

func (e *voiceEngine) frame(now time.Time) []int16 {
	mix := make([]float64, 2*voiceFrame)
	for _, s := range e.speakers {
		s.take(now, mix)
	}
	n := min(voiceFrame, len(e.tone))
	for i := 0; i < n; i++ {
		mix[2*i] += float64(e.tone[i])
		mix[2*i+1] += float64(e.tone[i])
	}
	e.tone = e.tone[n:]
	out := make([]int16, len(mix))
	for i, v := range mix {
		out[i] = int16(min(max(v, -32000), 32000))
	}
	return out
}

func (e *voiceEngine) play(now time.Time) {
	if e.out == nil {
		if !e.sounding() || now.Sub(e.outTried) < 3*time.Second && !e.outTried.IsZero() {
			return
		}
		e.outTried = now
		if e.out = e.open(); e.out == nil {
			e.noSound = true
			e.tone = nil
			return
		}
		e.noSound, e.outTried, e.outUsed = false, time.Time{}, now
	}
	if e.sounding() {
		e.outUsed = now
	} else if now.Sub(e.outUsed) > 5*time.Second {
		e.out.Close()
		e.out = nil
		return
	}
	for i := 0; i < 8 && e.out.Ready(); i++ {
		if !e.out.Write(e.frame(now)) { // the device is gone, another one may be there
			e.out.Close()
			e.out, e.outTried = nil, now
			return
		}
	}
}
