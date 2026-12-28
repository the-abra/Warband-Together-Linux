package main

import (
	"encoding/binary"
	"errors"
	"net"
	"time"
)

func (t *HostTunnel) Stop() {
	if !t.running {
		return
	}
	t.running = false
	close(t.stop)
	<-t.done
	t.mu.Lock()
	for k, c := range t.conns {
		c.conn.Close()
		delete(t.conns, k)
	}
	peers := []uint64{}
	for p := range t.authorized {
		peers = append(peers, p)
	}
	t.authorized = map[uint64]bool{}
	t.mu.Unlock()
	t.readers.Wait()
	if len(peers) > 0 {
		for _, p := range peers {
			t.steam.Send(p, controlMessage(t.known[p], "HOST_CLOSING"), chCtrl, true)
		}
		t.steam.Pump()
		time.Sleep(closeLinger)
	}
	for _, p := range peers {
		t.steam.CloseSession(p)
	}
	t.log("[TUNEL-HOST] Durduruldu.")
}

func (t *HostTunnel) OnSessionRequest(peer uint64) {
	if peer != 0 {
		t.steam.AcceptSession(peer)
		t.mu.Lock()
		_, known := t.requests[peer]
		if !known {
			if len(t.requests) >= 64 {
				clear(t.requests)
			}
			t.requests[peer] = time.Now()
		}
		t.mu.Unlock()
		if !known {
			logRoute(t.log, "request", 0, 0, -1, -1, -1, 0, 0, 0)
		}
	}
}

func (t *HostTunnel) connFor(k hostKey, target int) localUDP {
	t.mu.Lock()
	defer t.mu.Unlock()
	if c, ok := t.conns[k]; ok {
		c.last = time.Now()
		return c.conn
	}
	conn, err := dialLocal(target)
	if err != nil {
		return nil
	}
	_ = conn.SetReadBuffer(1048576)
	_ = conn.SetWriteBuffer(1048576)
	t.conns[k] = &hostConn{conn: conn, last: time.Now()}
	stats := t.stats[k.peer]
	if stats == nil {
		stats = &sendStats{}
		t.stats[k.peer] = stats
	}
	// Yerel sunucu -> Steam (sabit cerceveleme tamponu, paket basi heap ayirmasi yok)
	attempt := t.known[k.peer]
	t.readers.Add(1)
	go func() {
		defer t.readers.Done()
		framed := make([]byte, sessionHeader+maxDatagram)
		binary.BigEndian.PutUint16(framed[:2], k.srcPort)
		binary.BigEndian.PutUint64(framed[2:sessionHeader], attempt)
		for {
			n, err := conn.Read(framed[sessionHeader:])
			if errors.Is(err, net.ErrClosed) {
				return
			}
			if err != nil {
				// A restarting backend (ICMP refused) must not kill the return path.
				time.Sleep(10 * time.Millisecond)
				continue
			}
			if k.ch == chData {
				stats.flow.noteDown(framed[sessionHeader:sessionHeader+n], time.Now())
			}
			stats.send(t.steam, k.peer, framed[:sessionHeader+n], k.ch)
			t.mu.Lock()
			if c, ok := t.conns[k]; ok {
				c.last = time.Now()
			}
			t.mu.Unlock()
		}
	}()
	return conn
}

// Guests is how many players are connected now.
func (t *HostTunnel) Guests() int {
	t.mu.Lock()
	defer t.mu.Unlock()
	n := 0
	for _, ok := range t.authorized {
		if ok {
			n++
		}
	}
	return n
}

func (t *HostTunnel) loop() {
	defer close(t.done)
	lastClean := time.Now()
	var lastPump time.Time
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
		for _, m := range t.steam.Receive(chCtrl, 32) {
			t.handleCtrl(m.Peer, m.Data)
		}
		got := 0
		for _, cp := range t.chans {
			for _, m := range t.steam.Receive(cp.ch, 128) {
				got++
				t.mu.Lock()
				ok := t.authorized[m.Peer] && len(m.Data) > sessionHeader && binary.BigEndian.Uint64(m.Data[2:sessionHeader]) == t.known[m.Peer]
				if ok {
					t.seen[m.Peer] = time.Now()
					if s := t.stats[m.Peer]; s != nil && cp.ch == chData {
						s.flow.noteUp(time.Now())
					}
				}
				t.mu.Unlock()
				if !ok {
					continue
				}
				k := hostKey{m.Peer, cp.ch, binary.BigEndian.Uint16(m.Data[:2])}
				if c := t.connFor(k, cp.port); c != nil {
					c.Write(m.Data[sessionHeader:])
				}
			}
		}
		if time.Since(lastClean) > min(10*time.Second, t.timeout/2) {
			lastClean = time.Now()
			t.dropSilentPeers()
			t.mu.Lock()
			for k, c := range t.conns {
				// The campaign socket is idle during scene battles. Keep its source
				// port mapping so a returning player retains the same UDP endpoint.
				idleLimit := 5 * time.Minute
				if k.ch == chData {
					idleLimit = 30 * time.Minute
				}
				if time.Since(c.last) > idleLimit {
					c.conn.Close()
					delete(t.conns, k)
				}
			}
			t.mu.Unlock()
		}
		if got == 0 {
			time.Sleep(1 * time.Millisecond)
		}
	}
}

func (t *HostTunnel) logPerf() {
	t.mu.Lock()
	active := map[uint64]*sendStats{}
	for p, s := range t.stats {
		if t.authorized[p] {
			active[p] = s
		}
	}
	t.mu.Unlock()
	for p, s := range active {
		t.log(s.line(t.steam, p))
		if flow := s.flow.line(); flow != "" {
			t.log(flow)
		}
	}
}

// VoiceAllowed: only a guest who is in this room now may use its voice.
func (t *HostTunnel) VoiceAllowed(peer, attempt uint64) bool {
	t.mu.Lock()
	defer t.mu.Unlock()
	return t.authorized[peer] && attempt != 0 && t.known[peer] == attempt
}

// forget releases everything a guest holds except the right to come back.
func (t *HostTunnel) forget(peer uint64) {
	t.mu.Lock()
	defer t.mu.Unlock()
	delete(t.authorized, peer)
	delete(t.seen, peer)
	delete(t.stats, peer)
	delete(t.requests, peer)
	for k, c := range t.conns {
		if k.peer == peer {
			c.conn.Close()
			delete(t.conns, k)
		}
	}
}
