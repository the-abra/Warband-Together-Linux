package main

import (
	"encoding/json"
	"errors"
	"net"
	"strconv"
	"strings"
	"sync"
	"time"
	"unicode"
)

// Worlds of the same house. The host answers a question that somebody in his own network asks, and the answer only says which
// Steam room it is. Joining goes through Steam as always, so everybody needs his own account with the game. Nothing listens
// unless the host ticks the box: a program that listens makes Windows ask about its firewall.

const (
	lanPort    = 7238
	lanAsk     = "WARBAND-TOGETHER-LAN?1"
	lanAnswer  = "WARBAND-TOGETHER-LAN!1"
	lanMax     = 700 // bytes of an answer
	lanWait    = 900 * time.Millisecond
	lanQuiet   = 200 * time.Millisecond // one answer for each address in this time
	lanMaxRoom = 24
)

type lanBeacon struct {
	conn net.PacketConn
	room func() (Lobby, bool)
	mu   sync.Mutex
	last map[string]time.Time
}

func startLANBeacon(addr string, room func() (Lobby, bool)) (*lanBeacon, error) {
	c, err := net.ListenPacket("udp4", addr)
	if err != nil {
		return nil, err
	}
	b := &lanBeacon{conn: c, room: room, last: map[string]time.Time{}}
	go b.loop()
	return b, nil
}

func (b *lanBeacon) loop() {
	buf := make([]byte, 256)
	for {
		n, from, err := b.conn.ReadFrom(buf)
		if err != nil {
			if errors.Is(err, net.ErrClosed) {
				return
			}
			time.Sleep(20 * time.Millisecond) // Windows reports an earlier answer that nobody took
			continue
		}
		if string(buf[:n]) != lanAsk || !lanAddress(from) || !b.may(from) {
			continue
		}
		if room, ok := b.room(); ok {
			if body, err := json.Marshal(room); err == nil && len(body)+len(lanAnswer) <= lanMax {
				_, _ = b.conn.WriteTo(append([]byte(lanAnswer), body...), from)
			}
		}
	}
}

func (b *lanBeacon) may(from net.Addr) bool {
	host, _, _ := net.SplitHostPort(from.String())
	b.mu.Lock()
	defer b.mu.Unlock()
	now := time.Now()
	if now.Sub(b.last[host]) < lanQuiet {
		return false
	}
	if len(b.last) > 256 {
		b.last = map[string]time.Time{}
	}
	b.last[host] = now
	return true
}

func (b *lanBeacon) Close() { _ = b.conn.Close() }

// lanAddress: only addresses of a private network are asked and answered.
func lanAddress(a net.Addr) bool {
	host, _, err := net.SplitHostPort(a.String())
	if err != nil {
		return false
	}
	ip := net.ParseIP(host)
	return ip != nil && (ip.IsPrivate() || ip.IsLoopback() || ip.IsLinkLocalUnicast())
}

// lanTargets: the broadcast address of every network this PC is in.
func lanTargets() []*net.UDPAddr {
	out := []*net.UDPAddr{}
	seen := map[string]bool{}
	ifs, _ := net.Interfaces()
	for _, i := range ifs {
		if i.Flags&net.FlagUp == 0 || i.Flags&net.FlagBroadcast == 0 || i.Flags&net.FlagLoopback != 0 {
			continue
		}
		addrs, _ := i.Addrs()
		for _, a := range addrs {
			n, ok := a.(*net.IPNet)
			if !ok {
				continue
			}
			ip, mask := n.IP.To4(), n.Mask
			if ip == nil || len(mask) != 4 || !(ip.IsPrivate() || ip.IsLinkLocalUnicast()) {
				continue
			}
			to := make(net.IP, 4)
			for k := range to {
				to[k] = ip[k] | ^mask[k]
			}
			if !seen[to.String()] {
				seen[to.String()] = true
				out = append(out, &net.UDPAddr{IP: to, Port: lanPort})
			}
		}
	}
	return out
}

func cleanName(s string, max int) string {
	s = strings.Map(func(r rune) rune {
		if unicode.IsControl(r) || r == unicode.ReplacementChar {
			return -1
		}
		return r
	}, s)
	if r := []rune(s); len(r) > max {
		s = string(r[:max])
	}
	return strings.TrimSpace(s)
}

// askLAN asks three times and collects who answers. What they say is only shown; Steam decides who may join.
func askLAN(targets []*net.UDPAddr, wait time.Duration) ([]Lobby, error) {
	c, err := net.ListenUDP("udp4", &net.UDPAddr{})
	if err != nil {
		return nil, err
	}
	defer c.Close()
	rooms, seen := []Lobby{}, map[uint64]bool{}
	end := time.Now().Add(wait)
	buf := make([]byte, 2048)
	for ask := 0; ask < 3; ask++ {
		for _, t := range targets {
			_, _ = c.WriteToUDP([]byte(lanAsk), t)
		}
		until := time.Now().Add(wait / 3)
		if ask == 2 {
			until = end
		}
		_ = c.SetReadDeadline(until)
		for time.Now().Before(until) {
			n, from, err := c.ReadFromUDP(buf)
			if err != nil {
				if ne, ok := err.(net.Error); ok && ne.Timeout() {
					break
				}
				time.Sleep(20 * time.Millisecond)
				continue
			}
			if n <= len(lanAnswer) || n > lanMax || string(buf[:len(lanAnswer)]) != lanAnswer || !lanAddress(from) {
				continue
			}
			var l Lobby
			if json.Unmarshal(buf[len(lanAnswer):n], &l) != nil || l.LobbyID == 0 || seen[l.LobbyID] || len(rooms) >= lanMaxRoom {
				continue
			}
			l.Name, l.HostName, l.Version, l.LAN = cleanName(l.Name, 64), cleanName(l.HostName, 64), cleanName(l.Version, 12), true
			seen[l.LobbyID] = true
			rooms = append(rooms, l)
		}
	}
	return rooms, nil
}

// lanRoom is what this PC tells about its own world.
func (a *App) lanRoom() (Lobby, bool) {
	a.mu.Lock()
	lid, name, pass, ht, rules := a.hostLobby, a.hostRoom, a.hostPass, a.hostTun, a.hostWorld.Rules
	a.mu.Unlock()
	if lid == 0 || ht == nil {
		return Lobby{}, false
	}
	cheats := false
	if rules != nil {
		cheats = rules.clean().Cheats > 0
	}
	return Lobby{LobbyID: lid, OwnerID: a.steam.SteamID(), Members: 1 + ht.Guests(), MaxMembers: 16, Name: cleanName(name, 64),
		HostName: cleanName(a.steam.PersonaName(), 64), HasPassword: pass != "", Cheats: cheats, Version: versionTag}, true
}

// lanTick opens and closes the beacon with the world and with the box in the settings. Only pollLoop calls it.
func (a *App) lanTick() {
	a.mu.Lock()
	want := a.settings.LAN && a.hostLobby != 0
	a.mu.Unlock()
	if want == (a.lanBeacon != nil) {
		return
	}
	if !want {
		a.lanBeacon.Close()
		a.lanBeacon = nil
		a.log("[LAN] Kapandi")
		return
	}
	if time.Since(a.lanTried) < 15*time.Second {
		return
	}
	a.lanTried = time.Now()
	b, err := startLANBeacon(":"+strconv.Itoa(lanPort), a.lanRoom)
	if err != nil {
		a.logf("[LAN] Port %d acilamadi: %v", lanPort, err)
		return
	}
	a.lanBeacon = b
	a.logf("[LAN] Bu dunya ayni agda gorunuyor (UDP %d)", lanPort)
}
