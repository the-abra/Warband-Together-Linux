package main

import (
	"encoding/binary"
	"strings"
	"time"
)

func (t *ClientTunnel) loop() {
	defer close(t.done)
	lastPing, lastPong := time.Now(), time.Now() // lastPong: anything heard from the host
	lastClean, lastPerf, lastReset := time.Now(), time.Now(), time.Now()
	var lastPump time.Time
	state := "ok"
	var impairedSince, reauthSince time.Time
	setState := func(next string) {
		if state != next {
			state = next
			if (next == "weak" || next == "lost") && impairedSince.IsZero() {
				impairedSince = time.Now()
			}
			event := next
			elapsed := int64(0)
			if !impairedSince.IsZero() {
				elapsed = time.Since(impairedSince).Milliseconds()
			}
			if next == "ok" {
				event = "restored"
				impairedSince = time.Time{}
			}
			logRoute(t.log, event, 0, elapsed, -1, -1, -1, 0, 0, 0)
			t.log("[TUNEL-ISTEMCI] Baglanti durumu: " + next)
			if t.onState != nil {
				t.onState(next)
			}
		}
	}
	for {
		select {
		case <-t.stop:
			return
		default:
		}
		if time.Since(lastPump) >= 5*time.Millisecond {
			lastPump = time.Now()
			t.steam.Pump()
		}
		for _, m := range t.steam.Receive(chCtrl, 16) {
			if m.Peer != t.host {
				continue
			}
			attempt, msg, valid := parseControl(m.Data)
			if !valid || attempt != t.attempt {
				continue
			}
			lastPong = time.Now()
			if strings.HasPrefix(msg, "WORLD:") {
				t.noteWorld(msg)
				continue
			}
			switch msg {
			case "REAUTH":
				if reauthSince.IsZero() {
					reauthSince = time.Now()
					logRoute(t.log, "reauth", 0, 0, -1, -1, -1, 1, 0, 0)
				}
				t.steam.Send(t.host, authMessage(t.password, t.compatibility, t.room, t.attempt), chCtrl, true)
			case "OK", "BAD_PASS":
				if !reauthSince.IsZero() {
					event, code := "reauth_ok", 0
					if msg == "BAD_PASS" {
						event, code = "reauth_failed", 3
					}
					logRoute(t.log, event, code, time.Since(reauthSince).Milliseconds(), -1, -1, -1, 0, 0, 0)
					reauthSince = time.Time{}
				}
			case "HOST_CLOSING":
				t.hostClosed.Store(true)
				setState("closed")
			}
		}
		if state != "closed" {
			silent := time.Since(lastPong)
			switch {
			case silent >= t.lost:
				setState("lost")
			case silent >= t.weak:
				setState("weak")
			default:
				setState("ok")
			}
			if time.Since(lastPing) >= t.ping {
				lastPing = time.Now()
				if state == "lost" && time.Since(lastReset) >= t.lost {
					// Drop the broken Steam session; the next send opens a fresh one.
					lastReset = time.Now()
					t.steam.CloseSession(t.host)
				}
				t.steam.Send(t.host, controlMessage(t.attempt, "PING"), chCtrl, true)
			}
		}
		if time.Since(lastPerf) >= perfEvery {
			lastPerf = time.Now()
			t.log(t.stats.line(t.steam, t.host))
			if flow := t.stats.flow.line(); flow != "" {
				t.log(flow)
			}
		}
		if time.Since(lastClean) >= 10*time.Second {
			lastClean = time.Now()
			t.mu.Lock()
			for k, ts := range t.addrLast {
				idleLimit := 5 * time.Minute
				if k[0] == chData {
					idleLimit = 30 * time.Minute
				}
				if time.Since(ts) > idleLimit {
					delete(t.addrLast, k)
					delete(t.addrs, k)
				}
			}
			t.mu.Unlock()
		}
		got := 0
		for ch, conn := range t.socks {
			for _, m := range t.steam.Receive(ch, 128) {
				got++
				if m.Peer != t.host || len(m.Data) <= sessionHeader || binary.BigEndian.Uint64(m.Data[2:sessionHeader]) != t.attempt {
					continue
				}
				lastPong = time.Now()
				if ch == chData {
					t.stats.flow.noteDown(m.Data[sessionHeader:], lastPong)
				}
				src := int(binary.BigEndian.Uint16(m.Data[:2]))
				t.mu.Lock()
				addr := t.addrs[[2]int{ch, src}]
				t.mu.Unlock()
				if addr == nil {
					continue
				}
				conn.WriteToUDP(m.Data[sessionHeader:], addr)
			}
		}
		if got == 0 {
			time.Sleep(1 * time.Millisecond)
		}
	}
}

func (t *ClientTunnel) closeSocks() {
	for ch, c := range t.socks {
		c.Close()
		delete(t.socks, ch)
	}
}

func (t *ClientTunnel) Stop() {
	if t.running {
		t.running = false
		close(t.stop)
		<-t.done
	}
	t.closeSocks()
	t.readers.Wait()
	clear(t.addrs)
	if t.authed {
		t.steam.Send(t.host, controlMessage(t.attempt, "BYE"), chCtrl, true)
		t.steam.Pump()
		time.Sleep(closeLinger)
	}
	t.steam.CloseSession(t.host)
	t.authed = false
	t.log("[TUNEL-ISTEMCI] Durduruldu.")
}
