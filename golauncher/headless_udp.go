package main

import (
	"crypto/subtle"
	"encoding/binary"
	"errors"
	"net"
	"net/http"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

const (
	directPktAuth    byte = 1
	directPktAuthOK  byte = 2
	directPktAuthBad byte = 3
	directPktData    byte = 4
	directPktPing    byte = 5
	directPktPong    byte = 6
)

// directUDPGateway provides an opt-in, token-authenticated UDP multiplexer for
// headless Linux dedicated servers where no personal Steam account is logged in.
// Steam SDR remains the default for normal player-hosted sessions.
type directUDPGateway struct {
	token    []byte
	conn     *net.UDPConn
	backends map[byte]*net.UDPAddr // channel 0 = campaign, 2..13 = scene slots
	mu       sync.RWMutex
	clients  map[string]time.Time
	closed   atomic.Bool
	done     chan struct{}
}

func newDirectUDPGateway(listenAddr, token string, sceneSlots int) (*directUDPGateway, error) {
	if strings.TrimSpace(token) == "" {
		return nil, errors.New("direct UDP gateway requires a non-empty auth token")
	}
	if sceneSlots < 1 || sceneSlots > battleSlots {
		sceneSlots = battleStart
	}
	addr, err := net.ResolveUDPAddr("udp", listenAddr)
	if err != nil {
		return nil, err
	}
	conn, err := net.ListenUDP("udp", addr)
	if err != nil {
		return nil, err
	}
	backends := map[byte]*net.UDPAddr{
		byte(chData): {IP: net.IPv4(127, 0, 0, 1), Port: serverPort},
	}
	for s := 0; s < sceneSlots; s++ {
		backends[byte(2+s)] = &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1), Port: 7241 + 2*s}
	}
	gw := &directUDPGateway{
		token:    []byte(token),
		conn:     conn,
		backends: backends,
		clients:  map[string]time.Time{},
		done:     make(chan struct{}),
	}
	go gw.serve()
	return gw, nil
}

func (g *directUDPGateway) serve() {
	defer close(g.done)
	buf := make([]byte, maxDatagram)
	for {
		n, remote, err := g.conn.ReadFromUDP(buf)
		if err != nil {
			if g.closed.Load() {
				return
			}
			continue
		}
		if n < 1 {
			continue
		}
		pktType := buf[0]
		key := remote.String()
		switch pktType {
		case directPktAuth:
			if n < 3 {
				_, _ = g.conn.WriteToUDP([]byte{directPktAuthBad}, remote)
				continue
			}
			tokLen := int(binary.BigEndian.Uint16(buf[1:3]))
			if 3+tokLen != n {
				_, _ = g.conn.WriteToUDP([]byte{directPktAuthBad}, remote)
				continue
			}
			if subtle.ConstantTimeCompare(buf[3:3+tokLen], g.token) == 1 {
				g.mu.Lock()
				g.clients[key] = time.Now()
				g.mu.Unlock()
				_, _ = g.conn.WriteToUDP([]byte{directPktAuthOK}, remote)
			} else {
				_, _ = g.conn.WriteToUDP([]byte{directPktAuthBad}, remote)
			}
		case directPktPing:
			g.mu.Lock()
			if _, ok := g.clients[key]; ok {
				g.clients[key] = time.Now()
				g.mu.Unlock()
				_, _ = g.conn.WriteToUDP([]byte{directPktPong}, remote)
			} else {
				g.mu.Unlock()
			}
		case directPktData:
			if n < 2 {
				continue
			}
			g.mu.RLock()
			_, authed := g.clients[key]
			backend, ok := g.backends[buf[1]]
			g.mu.RUnlock()
			if !authed || !ok {
				continue
			}
			g.mu.Lock()
			g.clients[key] = time.Now()
			g.mu.Unlock()
			_, _ = g.conn.WriteToUDP(buf[2:n], backend)
		}
	}
}

func (g *directUDPGateway) activeClients() int {
	cutoff := time.Now().Add(-peerTimeout)
	g.mu.Lock()
	defer g.mu.Unlock()
	for k, seen := range g.clients {
		if seen.Before(cutoff) {
			delete(g.clients, k)
		}
	}
	return len(g.clients)
}

func (g *directUDPGateway) addr() string {
	return g.conn.LocalAddr().String()
}

func (g *directUDPGateway) Close() error {
	if g.closed.Swap(true) {
		return nil
	}
	err := g.conn.Close()
	<-g.done
	return err
}

type headlessState struct {
	mu          sync.RWMutex
	startedAt   time.Time
	storageDir  string
	worldID     string
	adminToken  string
	sceneSlots  int
	paused      bool
	lastSaveAt  string
	directUDPOn bool
	directAddr  string
	gw          *directUDPGateway
}

func (s *headlessState) authorize(r *http.Request) bool {
	if s.adminToken == "" {
		return false
	}
	auth := r.Header.Get("Authorization")
	const prefix = "Bearer "
	if !strings.HasPrefix(auth, prefix) {
		return false
	}
	got := []byte(strings.TrimPrefix(auth, prefix))
	return subtle.ConstantTimeCompare(got, []byte(s.adminToken)) == 1
}
