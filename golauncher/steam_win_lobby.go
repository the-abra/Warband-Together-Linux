//go:build windows

package main

import (
	"encoding/binary"
	"fmt"
	"runtime"
	"time"
	"unsafe"
)

// 104=P2P_Transport_ICE_Enable: 1 = relay, 2 = private, 4 = public addresses; -1 = Steam's default.
func (s *winSteam) applyPaths() {
	if s.dll == nil {
		return
	}
	value := uintptr(0xFFFFFFFF)
	if s.lan {
		value = 3
	}
	if s.direct {
		value = 7
	}
	if pr, err := s.dll.FindProc("SteamAPI_ISteamNetworkingUtils_SetGlobalConfigValueInt32"); err == nil {
		pr.Call(s.netUtil, 104, value)
	}
}

func (s *winSteam) Ready() bool { return s.ready.Load() }

func (s *winSteam) SetHandlers(onSession func(uint64), onJoin func(lobby, friend uint64)) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.onSession = onSession
	s.onJoin = onJoin
}

func (s *winSteam) SetFailureHandler(onFailed func(peer uint64, reason int)) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.onFailed = onFailed
}

func (s *winSteam) SteamID() uint64 {
	s.mu.Lock()
	defer s.mu.Unlock()
	return uint64(s.call("SteamAPI_ISteamUser_GetSteamID", s.user))
}

func (s *winSteam) PersonaName() string {
	s.mu.Lock()
	defer s.mu.Unlock()
	return gostr(s.call("SteamAPI_ISteamFriends_GetPersonaName", s.friends))
}

func (s *winSteam) Friends() []Friend {
	s.mu.Lock()
	defer s.mu.Unlock()
	n := int(int32(s.call("SteamAPI_ISteamFriends_GetFriendCount", s.friends, 0x04)))
	out := []Friend{}
	for i := 0; i < n; i++ {
		id := uint64(s.call("SteamAPI_ISteamFriends_GetFriendByIndex", s.friends, uintptr(i), 0x04))
		st := int(int32(s.call("SteamAPI_ISteamFriends_GetFriendPersonaState", s.friends, uintptr(id))))
		name := gostr(s.call("SteamAPI_ISteamFriends_GetFriendPersonaName", s.friends, uintptr(id)))
		if name == "" {
			name = fmt.Sprint(id)
		}
		out = append(out, Friend{SteamID: id, Name: name, State: st})
	}
	return out
}

func (s *winSteam) RelayAvailable() int {
	s.mu.Lock()
	defer s.mu.Unlock()
	var buf [16 + 256]byte
	r := int(int32(s.call("SteamAPI_ISteamNetworkingUtils_GetRelayNetworkStatus", s.netUtil, uintptr(unsafe.Pointer(&buf[0])))))
	runtime.KeepAlive(&buf)
	return r
}

// Pump: callback kuyrugunu bosaltir (asenkron cagri sonuclari, oturum istekleri, davetler)
func (s *winSteam) Pump() {
	s.mu.Lock()
	var sessions []uint64
	var joins, failures [][2]uint64
	if s.live {
		s.call("SteamAPI_ManualDispatch_RunFrame", s.pipe)
		var cb [24]byte
		for s.call("SteamAPI_ManualDispatch_GetNextCallback", s.pipe, uintptr(unsafe.Pointer(&cb[0])))&0xff != 0 {
			id := int32(binary.LittleEndian.Uint32(cb[4:8]))
			param := uintptr(binary.LittleEndian.Uint64(cb[8:16]))
			size := int32(binary.LittleEndian.Uint32(cb[16:20]))
			switch {
			case id == cbAPICallCompleted && param != 0:
				h := *(*uint64)(unsafe.Pointer(param))
				expected := *(*int32)(unsafe.Pointer(param + 8))
				cub := *(*uint32)(unsafe.Pointer(param + 12))
				if cub == 0 {
					cub = 1
				}
				buf := make([]byte, cub)
				var failed byte
				got := s.call("SteamAPI_ManualDispatch_GetAPICallResult", s.pipe, uintptr(h),
					uintptr(unsafe.Pointer(&buf[0])), uintptr(cub), uintptr(expected), uintptr(unsafe.Pointer(&failed)))
				if got&0xff != 0 {
					if len(s.results) > 32 { // answers nobody waits for any more
						clear(s.results)
					}
					s.results[h] = callResult{id: expected, data: buf, failed: failed != 0}
				}
			case id == cbMsgSessionRequest && param != 0:
				peer := uint64(s.call("SteamAPI_SteamNetworkingIdentity_GetSteamID64", param))
				sessions = append(sessions, peer)
			case id == cbMsgSessionFailed && param != 0 && size >= 184:
				// SteamNetConnectionInfo_t: identity at 0, m_eEndReason at 180.
				peer := uint64(s.call("SteamAPI_SteamNetworkingIdentity_GetSteamID64", param))
				reason := *(*int32)(unsafe.Pointer(param + 180))
				failures = append(failures, [2]uint64{peer, uint64(reason)})
			case id == cbGameLobbyJoinRequested && param != 0 && size >= 16:
				lobby := *(*uint64)(unsafe.Pointer(param))
				friend := *(*uint64)(unsafe.Pointer(param + 8))
				joins = append(joins, [2]uint64{lobby, friend})
			}
			s.call("SteamAPI_ManualDispatch_FreeLastCallback", s.pipe)
		}
	}
	onSession, onJoin, onFailed := s.onSession, s.onJoin, s.onFailed
	s.mu.Unlock()
	for _, p := range sessions {
		if onSession != nil {
			onSession(p)
		}
	}
	for _, f := range failures {
		if onFailed != nil {
			onFailed(f[0], int(f[1]))
		}
	}
	for _, j := range joins {
		if onJoin != nil {
			onJoin(j[0], j[1])
		}
	}
}

func (s *winSteam) wait(h uint64, timeout time.Duration) (callResult, bool) {
	t0 := time.Now()
	for time.Since(t0) < timeout {
		s.Pump()
		s.mu.Lock()
		r, ok := s.results[h]
		if ok {
			delete(s.results, h)
		}
		s.mu.Unlock()
		if ok {
			return r, true
		}
		time.Sleep(20 * time.Millisecond)
	}
	return callResult{}, false
}

func (s *winSteam) CreateLobby(maxMembers int) (uint64, int) {
	s.mu.Lock()
	h := uint64(s.call("SteamAPI_ISteamMatchmaking_CreateLobby", s.mm, lobbyTypePublic, uintptr(maxMembers)))
	s.mu.Unlock()
	if h == 0 {
		return 0, -2
	}
	r, ok := s.wait(h, 15*time.Second)
	if !ok {
		return 0, steamNoAnswer
	}
	if r.failed || r.id != 513 || len(r.data) < 16 {
		return 0, -3
	}
	result := int(binary.LittleEndian.Uint32(r.data[0:4]))
	if result != 1 {
		return 0, result
	}
	return binary.LittleEndian.Uint64(r.data[8:16]), result
}

func (s *winSteam) SetLobbyData(lobby uint64, key, val string) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	kb := cstr(key)
	vb := cstr(val)
	r := s.call("SteamAPI_ISteamMatchmaking_SetLobbyData", s.mm, uintptr(lobby),
		uintptr(unsafe.Pointer(&kb[0])), uintptr(unsafe.Pointer(&vb[0])))
	runtime.KeepAlive(kb)
	runtime.KeepAlive(vb)
	return r&0xff != 0
}

func (s *winSteam) LobbyData(lobby uint64, key string) string {
	s.mu.Lock()
	defer s.mu.Unlock()
	kb := cstr(key)
	r := s.call("SteamAPI_ISteamMatchmaking_GetLobbyData", s.mm, uintptr(lobby),
		uintptr(unsafe.Pointer(&kb[0])))
	runtime.KeepAlive(kb)
	return gostr(r)
}

func (s *winSteam) LobbyOwner(lobby uint64) uint64 {
	s.mu.Lock()
	defer s.mu.Unlock()
	return uint64(s.call("SteamAPI_ISteamMatchmaking_GetLobbyOwner", s.mm, uintptr(lobby)))
}
