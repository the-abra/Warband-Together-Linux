package main

import (
	"fmt"
	"sort"
	"strings"
	"sync"
	"time"
)

// A jam needs traffic in both directions: the events wait because a round trip carries only one packet of them.
// When the server or the game is silent this long (a scene visit, a lost connection, a restarted game) the
// jam has ended before the silence. down_gap_ms and up_gap_ms tell that silence, jam_ms does not.
const jamSilence = 2 * time.Second

// gameFlow watches the campaign traffic of one guest. The engine sends events (menus, talks, party changes)
// again in every packet until they are confirmed. When they do not fit into one packet the packet is marked,
// and the game shows nothing new until a packet without that mark arrives. A guest then sits in front of a
// frozen menu although his connection is good. This log line tells such a jam from a network gap.
type gameFlow struct {
	mu                 sync.Mutex
	packets, jammed    int
	jamSince           time.Time
	longestJam         time.Duration
	down, up           gapMeter
	events, mostEvents int
	first              map[string]int
}

type gapMeter struct {
	count   int
	last    time.Time
	longest time.Duration
}

func (g *gapMeter) hit(now time.Time) {
	if !g.last.IsZero() {
		g.longest = max(g.longest, now.Sub(g.last))
	}
	g.last = now
	g.count++
}

// packetBits reads n bits from a packet of the engine. The lowest bit comes first.
func packetBits(b []byte, at, n int) (uint32, bool) {
	if at+n > len(b)*8 {
		return 0, false
	}
	var v uint32
	for i := 0; i < n; i++ {
		v |= uint32(b[(at+i)>>3]>>((at+i)&7)&1) << i
	}
	return v, true
}

// Packet of the server: size 11, flag 1, [player 8], random 12, number 16, confirmed 16,
// [0 = more events wait] 8, events+1 8, width-1 4, then the events: kind 6, age, data.
func (f *gameFlow) noteDown(b []byte, now time.Time) {
	f.mu.Lock()
	defer f.mu.Unlock()
	if now.Sub(f.down.last) > jamSilence || (!f.up.last.IsZero() && now.Sub(f.up.last) > jamSilence) {
		f.jamSince = time.Time{}
	}
	f.down.hit(now)
	size, ok := packetBits(b, 0, 11)
	if !ok || int(size) > len(b) || size < 8 {
		return
	}
	at := 24
	if flag, _ := packetBits(b, 11, 1); flag == 1 {
		at = 32
	}
	if number, ok := packetBits(b, at, 16); !ok || number == 0 {
		return
	}
	at += 32
	count, ok := packetBits(b, at, 8)
	if !ok {
		return
	}
	at += 8
	f.packets++
	jam := count == 0
	if jam {
		if count, ok = packetBits(b, at, 8); !ok {
			return
		}
		at += 8
		f.jammed++
		if f.jamSince.IsZero() {
			f.jamSince = now
		}
		f.longestJam = max(f.longestJam, now.Sub(f.jamSince))
	} else if !f.jamSince.IsZero() {
		f.longestJam = max(f.longestJam, now.Sub(f.jamSince))
		f.jamSince = time.Time{}
	}
	if count < 2 {
		return
	}
	f.events += int(count) - 1
	f.mostEvents = max(f.mostEvents, int(count)-1)
	width, _ := packetBits(b, at, 4)
	kind, ok := packetBits(b, at+4, 6)
	if !ok || !jam {
		return
	}
	// The kind of the oldest waiting event and its first 16 bits name the message that jams the line.
	head, _ := packetBits(b, at+10+int(width)+1, 16)
	if f.first == nil {
		f.first = map[string]int{}
	}
	if key := fmt.Sprintf("%d.%04x", kind, head); f.first[key] > 0 || len(f.first) < 64 {
		f.first[key]++
	}
}

func (f *gameFlow) noteUp(now time.Time) {
	f.mu.Lock()
	// A silent guest confirms nothing: the jam that is running stops counting at the last server packet.
	if !f.jamSince.IsZero() && !f.up.last.IsZero() && now.Sub(f.up.last) > jamSilence {
		f.jamSince = f.down.last
	}
	f.up.hit(now)
	f.mu.Unlock()
}

// line reports and clears. It returns "" when the campaign line was silent.
func (f *gameFlow) line() string {
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.down.count == 0 && f.up.count == 0 {
		return ""
	}
	keys := make([]string, 0, len(f.first))
	for k := range f.first {
		keys = append(keys, k)
	}
	sort.Slice(keys, func(i, j int) bool {
		if f.first[keys[i]] != f.first[keys[j]] {
			return f.first[keys[i]] > f.first[keys[j]]
		}
		return keys[i] < keys[j]
	})
	top := []string{}
	for _, k := range keys[:min(len(keys), 4)] {
		top = append(top, fmt.Sprintf("%sx%d", k, f.first[k]))
	}
	if len(top) == 0 {
		top = []string{"-"}
	}
	s := fmt.Sprintf("[TUNEL-OYUN] down=%d down_gap_ms=%d up=%d up_gap_ms=%d jammed=%d jam_ms=%d events=%d most=%d first=%s",
		f.down.count, f.down.longest.Milliseconds(), f.up.count, f.up.longest.Milliseconds(),
		f.jammed, f.longestJam.Milliseconds(), f.events, f.mostEvents, strings.Join(top, ","))
	f.packets, f.jammed, f.longestJam, f.events, f.mostEvents, f.first = 0, 0, 0, 0, 0, nil
	f.down.count, f.down.longest, f.up.count, f.up.longest = 0, 0, 0, 0
	return s
}
