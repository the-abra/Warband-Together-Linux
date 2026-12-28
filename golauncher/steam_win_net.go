//go:build windows

package main

import (
	"encoding/binary"
	"math"
	"runtime"
	"time"
	"unsafe"
)

func (s *winSteam) ListLobbies() []Lobby {
	s.mu.Lock()
	s.call("SteamAPI_ISteamMatchmaking_AddRequestLobbyListDistanceFilter", s.mm, 3)
	kb := cstr(lobbyTagKey)
	vb := cstr(lobbyTagVal)
	s.call("SteamAPI_ISteamMatchmaking_AddRequestLobbyListStringFilter", s.mm,
		uintptr(unsafe.Pointer(&kb[0])), uintptr(unsafe.Pointer(&vb[0])), 0)
	runtime.KeepAlive(kb)
	runtime.KeepAlive(vb)
	s.call("SteamAPI_ISteamMatchmaking_AddRequestLobbyListResultCountFilter", s.mm, 50)
	h := uint64(s.call("SteamAPI_ISteamMatchmaking_RequestLobbyList", s.mm))
	s.mu.Unlock()
	r, ok := s.wait(h, 8*time.Second)
	if !ok || r.failed || len(r.data) < 4 {
		return nil
	}
	n := int(binary.LittleEndian.Uint32(r.data[0:4]))
	out := []Lobby{}
	for i := 0; i < n; i++ {
		s.mu.Lock()
		id := uint64(s.call("SteamAPI_ISteamMatchmaking_GetLobbyByIndex", s.mm, uintptr(i)))
		owner := uint64(s.call("SteamAPI_ISteamMatchmaking_GetLobbyOwner", s.mm, uintptr(id)))
		mem := int(int32(s.call("SteamAPI_ISteamMatchmaking_GetNumLobbyMembers", s.mm, uintptr(id))))
		max := int(int32(s.call("SteamAPI_ISteamMatchmaking_GetLobbyMemberLimit", s.mm, uintptr(id))))
		s.mu.Unlock()
		out = append(out, Lobby{
			LobbyID: id, OwnerID: owner, Members: mem, MaxMembers: max,
			Name: s.LobbyData(id, "name"), HostName: s.LobbyData(id, "host_name"),
			HasPassword: s.LobbyData(id, "has_password") == "1", Cheats: s.LobbyData(id, "cheats") == "1",
			Version: s.LobbyData(id, "version"),
		})
	}
	return out
}

func (s *winSteam) JoinLobby(lobby uint64) (bool, int) {
	s.mu.Lock()
	h := uint64(s.call("SteamAPI_ISteamMatchmaking_JoinLobby", s.mm, uintptr(lobby)))
	s.mu.Unlock()
	r, ok := s.wait(h, 8*time.Second)
	if !ok {
		return false, -1
	}
	if r.failed || len(r.data) < 20 {
		return false, -2
	}
	result := int(binary.LittleEndian.Uint32(r.data[16:20]))
	return result == steamResultOK, result
}

func (s *winSteam) LeaveLobby(lobby uint64) {
	if lobby == 0 {
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.call("SteamAPI_ISteamMatchmaking_LeaveLobby", s.mm, uintptr(lobby))
}

func (s *winSteam) Invite(lobby, friend uint64) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.call("SteamAPI_ISteamMatchmaking_InviteUserToLobby", s.mm, uintptr(lobby), uintptr(friend))&0xff != 0
}

func (s *winSteam) LobbyHasMember(lobby, user uint64) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	n := int(int32(s.call("SteamAPI_ISteamMatchmaking_GetNumLobbyMembers", s.mm, uintptr(lobby))))
	for i := 0; i < n; i++ {
		if uint64(s.call("SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex", s.mm, uintptr(lobby), uintptr(i))) == user {
			return true
		}
	}
	return false
}

// SessionInfo reads SteamNetConnectionRealTimeStatus_t. The export is optional.
func (s *winSteam) SessionInfo(peer uint64) (SessionStats, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	const name = "SteamAPI_ISteamNetworkingMessages_GetSessionConnectionInfo"
	if s.procs[name] == nil && s.live {
		if pr, err := s.dll.FindProc(name); err == nil {
			s.procs[name] = pr
		}
	}
	id := s.identity(peer)
	buf := make([]byte, 256)
	state := int(int32(s.call(name, s.netMsg, uintptr(unsafe.Pointer(&id[0])), 0, uintptr(unsafe.Pointer(&buf[0])))))
	runtime.KeepAlive(id)
	if state == 0 {
		return SessionStats{}, false
	}
	i32 := func(at int) int { return int(int32(binary.LittleEndian.Uint32(buf[at:]))) }
	f32 := func(at int) float32 { return math.Float32frombits(binary.LittleEndian.Uint32(buf[at:])) }
	quality := -1
	if q := min(f32(8), f32(12)); q >= 0 {
		quality = int(q * 100)
	}
	return SessionStats{State: state, PingMS: i32(4), Quality: quality, PendingUnreliable: i32(36), PendingReliable: i32(40)}, true
}

// identity must be called with the lock held. Steam only reads the buffer.
func (s *winSteam) identity(peer uint64) []byte {
	if id, ok := s.ids[peer]; ok {
		return id
	}
	if len(s.ids) > 64 {
		clear(s.ids)
	}
	buf := make([]byte, 256)
	s.call("SteamAPI_SteamNetworkingIdentity_Clear", uintptr(unsafe.Pointer(&buf[0])))
	s.call("SteamAPI_SteamNetworkingIdentity_SetSteamID64", uintptr(unsafe.Pointer(&buf[0])), uintptr(peer))
	if s.live {
		s.ids[peer] = buf
	}
	return buf
}

func (s *winSteam) AcceptSession(peer uint64) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	id := s.identity(peer)
	r := s.call("SteamAPI_ISteamNetworkingMessages_AcceptSessionWithUser", s.netMsg, uintptr(unsafe.Pointer(&id[0])))
	runtime.KeepAlive(id)
	return r&0xff != 0
}

func (s *winSteam) CloseSession(peer uint64) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	id := s.identity(peer)
	r := s.call("SteamAPI_ISteamNetworkingMessages_CloseSessionWithUser", s.netMsg, uintptr(unsafe.Pointer(&id[0])))
	runtime.KeepAlive(id)
	return r&0xff != 0
}

func (s *winSteam) Send(peer uint64, data []byte, ch int, reliable bool) int {
	if len(data) == 0 {
		return 0
	}
	flags := sendUnreliableNoDelay
	if reliable {
		flags = sendReliable
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	id := s.identity(peer)
	r := int(int32(s.call("SteamAPI_ISteamNetworkingMessages_SendMessageToUser", s.netMsg,
		uintptr(unsafe.Pointer(&id[0])), uintptr(unsafe.Pointer(&data[0])), uintptr(len(data)), uintptr(flags), uintptr(ch))))
	runtime.KeepAlive(id)
	runtime.KeepAlive(data)
	return r
}

func (s *winSteam) Receive(ch, max int) []NetMsg {
	if max <= 0 {
		return nil
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	arr := &s.recv
	max = min(max, len(arr))
	n := int(int32(s.call("SteamAPI_ISteamNetworkingMessages_ReceiveMessagesOnChannel", s.netMsg, uintptr(ch),
		uintptr(unsafe.Pointer(&arr[0])), uintptr(max))))
	if n <= 0 {
		return nil
	}
	out := make([]NetMsg, 0, n)
	for i := 0; i < n; i++ {
		p := arr[i]
		data := *(*uintptr)(unsafe.Pointer(p))
		size := *(*int32)(unsafe.Pointer(p + 8))
		peer := uint64(s.call("SteamAPI_SteamNetworkingIdentity_GetSteamID64", p+16))
		var payload []byte
		if data != 0 && size > 0 {
			payload = make([]byte, size)
			copy(payload, unsafe.Slice((*byte)(unsafe.Pointer(data)), size))
		}
		out = append(out, NetMsg{Peer: peer, Data: payload})
		s.call("SteamAPI_SteamNetworkingMessage_t_Release", p)
	}
	return out
}
