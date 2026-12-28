package main

import (
	"crypto/rand"
	"encoding/binary"
	"errors"
	"fmt"
	"net"
	"strings"
	"time"
)

// Bind every advertised backend before authenticating the persistent session.
func (t *ClientTunnel) ConnectAndStart(timeout time.Duration) (string, error) {
	t0 := time.Now()
	var authStart time.Time
	routeMS, replyMS := int64(-1), int64(-1)
	attempts, waits, resets, outcome := 0, 0, 0, 0
	duplicate := false
	defer func() {
		authMS := int64(-1)
		if !authStart.IsZero() {
			authMS = time.Since(authStart).Milliseconds()
		}
		logRoute(t.log, "initial", outcome, time.Since(t0).Milliseconds(), routeMS, replyMS, authMS, attempts, waits, resets)
	}()
	for _, cp := range t.chans {
		var conn localUDP
		var err error
		for try := 0; try < 8; try++ { // a game or server that is just closing may still hold the port
			if conn, err = listenLocal(cp.port); err == nil {
				break
			}
			time.Sleep(250 * time.Millisecond)
		}
		if err != nil {
			outcome = 1
			t.log(fmt.Sprintf("[TUNEL-ISTEMCI] Yerel UDP %d acilamadi: %v", cp.port, err)) // taken, or refused by the system
			t.closeSocks()
			return "port", fmt.Errorf("yerel UDP %d acilamadi: %w", cp.port, err)
		}
		_ = conn.SetReadBuffer(1048576)
		_ = conn.SetWriteBuffer(1048576)
		t.socks[cp.ch] = conn
	}
	var attemptBytes [8]byte
	if _, err := rand.Read(attemptBytes[:]); err != nil {
		t.closeSocks()
		return "session", err
	}
	t.attempt = binary.BigEndian.Uint64(attemptBytes[:])
	if t.attempt == 0 {
		t.attempt = 1
	}
	authStart = time.Now()
	t.steam.AcceptSession(t.host)
	auth := authMessage(t.password, t.compatibility, t.room, t.attempt)
	var lastAuth time.Time
	lastReset := time.Now()
	t.log("[TUNEL-ISTEMCI] Host dogrulamasi basladi")
	var lastRouteProbe time.Time
	for time.Since(authStart) < timeout && !t.authed {
		t.steam.Pump()
		if time.Since(lastAuth) >= 250*time.Millisecond {
			t.steam.Send(t.host, auth, chCtrl, true)
			lastAuth = time.Now()
			attempts++
		}
		if routeMS < 0 && time.Since(lastRouteProbe) >= 250*time.Millisecond {
			lastRouteProbe = time.Now()
			if state, ok := t.steam.SessionInfo(t.host); ok && state.State == 3 {
				routeMS = time.Since(authStart).Milliseconds()
			}
		}
		if !t.sawHost && time.Since(lastReset) >= routeTimeout {
			// A session stuck in route finding does not recover by itself: start a new one.
			lastReset = time.Now()
			t.steam.CloseSession(t.host)
			resets++
		}
		for _, m := range t.steam.Receive(chCtrl, 16) {
			if m.Peer != t.host {
				continue
			}
			t.sawHost = true
			if replyMS < 0 {
				replyMS = time.Since(authStart).Milliseconds()
			}
			msg := string(m.Data)
			if v, bad := strings.CutPrefix(msg, "BAD_VERSION:"); bad {
				t.hostVersion = v
				outcome = 2
				t.closeSocks()
				t.steam.CloseSession(t.host)
				return "bad_version", fmt.Errorf("surum farkli: host %s, bu bilgisayar %s", v, versionTag)
			}
			attempt, msg, valid := parseControl(m.Data)
			if !valid || attempt != t.attempt {
				continue
			}
			if strings.HasPrefix(msg, "WORLD:") {
				t.noteWorld(msg)
				continue
			}
			switch msg {
			case "OK":
				t.authed = true
			case "WAIT":
				waits++
			case "DUPLICATE":
				duplicate = true // the host may still be waiting for our previous session to time out
			case "BAD_PACKAGE", "BAD_ROOM":
				outcome = 5
				t.closeSocks()
				t.steam.CloseSession(t.host)
				code := map[string]string{"BAD_PACKAGE": "bad_package", "BAD_ROOM": "bad_room"}[msg]
				return code, fmt.Errorf("session rejected")
			case "BAD_PASS":
				outcome = 3
				t.closeSocks()
				t.steam.CloseSession(t.host)
				return "bad_pass", fmt.Errorf("hatali sifre")
			}
		}
		if !t.authed {
			time.Sleep(30 * time.Millisecond)
		}
	}
	if !t.authed {
		outcome = 4
		if replyMS >= 0 {
			outcome = 5
		}
		t.closeSocks()
		t.steam.CloseSession(t.host)
		if duplicate {
			return "duplicate", fmt.Errorf("session rejected")
		}
		return "timeout", fmt.Errorf("host yanit vermedi")
	}
	authElapsed := time.Since(authStart)
	t.running = true
	t.stop = make(chan struct{})
	t.done = make(chan struct{})
	for ch, conn := range t.socks {
		t.readers.Add(1)
		go func() {
			defer t.readers.Done()
			t.readLocal(ch, conn)
		}()
	}
	go t.loop()
	t.readers.Add(1)
	go func() {
		defer t.readers.Done()
		every(t.perf, t.stop, t.logPerf)
	}()
	t.log("[TUNEL-ISTEMCI] Baglandi")
	t.log(fmt.Sprintf("[COOP-PERF] stage=11 auth_ms=%d tunnel_ms=%d bound_ports=%d required_ports=%d",
		authElapsed.Milliseconds(), time.Since(t0).Milliseconds(), len(t.socks), len(t.chans)))
	return "", nil
}

func (t *ClientTunnel) readLocal(ch int, conn localUDP) {
	framed := make([]byte, sessionHeader+maxDatagram)
	binary.BigEndian.PutUint64(framed[2:sessionHeader], t.attempt)
	for {
		n, addr, err := conn.ReadFromUDP(framed[sessionHeader:])
		if errors.Is(err, net.ErrClosed) {
			return
		}
		if err != nil || addr == nil {
			time.Sleep(10 * time.Millisecond)
			continue
		}
		t.mu.Lock()
		t.addrs[[2]int{ch, addr.Port}] = addr
		if t.addrLast == nil {
			t.addrLast = map[[2]int]time.Time{}
		}
		t.addrLast[[2]int{ch, addr.Port}] = time.Now()
		t.mu.Unlock()
		binary.BigEndian.PutUint16(framed[:2], uint16(addr.Port))
		if ch == chData {
			t.stats.flow.noteUp(time.Now())
		}
		t.stats.send(t.steam, t.host, framed[:sessionHeader+n], ch)
	}
}
