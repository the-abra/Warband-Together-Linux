//go:build windows

package main

import (
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"sync/atomic"
	"syscall"
	"unsafe"
)

const (
	cbGameLobbyJoinRequested = 333
	cbAPICallCompleted       = 703
	cbMsgSessionRequest      = 1251
	cbMsgSessionFailed       = 1252

	sendUnreliableNoDelay = 0 | 1 | 4 | 32
	sendReliable          = 8 | 32
)

type winSteam struct {
	mu      sync.Mutex
	dll     *syscall.DLL
	procs   map[string]*syscall.Proc
	pipe    uintptr
	user    uintptr
	friends uintptr
	mm      uintptr
	netMsg  uintptr
	netUtil uintptr
	live    bool        // guarded by mu: the DLL may be called
	ready   atomic.Bool // Init finished
	direct  bool        // SetDirect
	lan     bool        // SetLAN
	results map[uint64]callResult
	ids     map[uint64][]byte // cached SteamNetworkingIdentity per peer
	recv    [128]uintptr

	onSession func(uint64)
	onJoin    func(lobby, friend uint64)
	onFailed  func(peer uint64, reason int)
}

// Resolved once in Init, so a missing export is a start-up error and never a crash later.
var requiredSteamProcs = []string{
	"SteamAPI_GetHSteamPipe",
	"SteamAPI_ISteamFriends_GetFriendByIndex",
	"SteamAPI_ISteamFriends_GetFriendCount",
	"SteamAPI_ISteamFriends_GetFriendPersonaName",
	"SteamAPI_ISteamFriends_GetFriendPersonaState",
	"SteamAPI_ISteamFriends_GetPersonaName",
	"SteamAPI_ISteamMatchmaking_AddRequestLobbyListDistanceFilter",
	"SteamAPI_ISteamMatchmaking_AddRequestLobbyListResultCountFilter",
	"SteamAPI_ISteamMatchmaking_AddRequestLobbyListStringFilter",
	"SteamAPI_ISteamMatchmaking_CreateLobby",
	"SteamAPI_ISteamMatchmaking_GetLobbyByIndex",
	"SteamAPI_ISteamMatchmaking_GetLobbyData",
	"SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex",
	"SteamAPI_ISteamMatchmaking_GetLobbyMemberLimit",
	"SteamAPI_ISteamMatchmaking_GetLobbyOwner",
	"SteamAPI_ISteamMatchmaking_GetNumLobbyMembers",
	"SteamAPI_ISteamMatchmaking_InviteUserToLobby",
	"SteamAPI_ISteamMatchmaking_JoinLobby",
	"SteamAPI_ISteamMatchmaking_LeaveLobby",
	"SteamAPI_ISteamMatchmaking_RequestLobbyList",
	"SteamAPI_ISteamMatchmaking_SetLobbyData",
	"SteamAPI_ISteamNetworkingMessages_AcceptSessionWithUser",
	"SteamAPI_ISteamNetworkingMessages_CloseSessionWithUser",
	"SteamAPI_ISteamNetworkingMessages_ReceiveMessagesOnChannel",
	"SteamAPI_ISteamNetworkingMessages_SendMessageToUser",
	"SteamAPI_ISteamNetworkingUtils_GetRelayNetworkStatus",
	"SteamAPI_ISteamNetworkingUtils_InitRelayNetworkAccess",
	"SteamAPI_ISteamUser_GetSteamID",
	"SteamAPI_Init",
	"SteamAPI_ManualDispatch_FreeLastCallback",
	"SteamAPI_ManualDispatch_GetAPICallResult",
	"SteamAPI_ManualDispatch_GetNextCallback",
	"SteamAPI_ManualDispatch_Init",
	"SteamAPI_ManualDispatch_RunFrame",
	"SteamAPI_Shutdown",
	"SteamAPI_SteamFriends_v017",
	"SteamAPI_SteamMatchmaking_v009",
	"SteamAPI_SteamNetworkingIdentity_Clear",
	"SteamAPI_SteamNetworkingIdentity_GetSteamID64",
	"SteamAPI_SteamNetworkingIdentity_SetSteamID64",
	"SteamAPI_SteamNetworkingMessage_t_Release",
	"SteamAPI_SteamNetworkingMessages_SteamAPI_v002",
	"SteamAPI_SteamNetworkingUtils_SteamAPI_v004",
	"SteamAPI_SteamUser_v023",
}

type callResult struct {
	id     int32
	data   []byte
	failed bool
}

func newSteam() Steam {
	return &winSteam{procs: map[string]*syscall.Proc{}, results: map[uint64]callResult{}, ids: map[uint64][]byte{}}
}

// call: tum Steam cagrilari tek kilit altinda (ManualDispatch thread-safe degil)
// Pointer arguments must escape: a stack move between the uintptr conversion and
// the DLL call would otherwise leave Steam writing to a stale Go stack address.
//
//go:uintptrescapes
func (s *winSteam) call(name string, args ...uintptr) uintptr {
	pr := s.procs[name]
	if !s.live || pr == nil { // before Init or after Shutdown
		return 0
	}
	r, _, _ := pr.Call(args...)
	return r
}

func cstr(s string) []byte {
	return append([]byte(s), 0)
}

func gostr(p uintptr) string {
	if p == 0 {
		return ""
	}
	var b []byte
	for i := 0; i < 4096; i++ {
		c := *(*byte)(unsafe.Pointer(p + uintptr(i)))
		if c == 0 {
			break
		}
		b = append(b, c)
	}
	return string(b)
}

func (s *winSteam) Init(root string) error {
	os.Setenv("SteamAppId", fmt.Sprint(appIDWarband))
	os.Setenv("SteamGameId", fmt.Sprint(appIDWarband))
	path := filepath.Join(root, "steam_api64.dll")
	dll, err := syscall.LoadDLL(path)
	if err != nil {
		return fmt.Errorf("steam_api64.dll yuklenemedi: %v", err)
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.dll = dll
	for _, name := range requiredSteamProcs {
		pr, err := dll.FindProc(name)
		if err != nil {
			return fmt.Errorf("steam_api64.dll uyumsuz: %s yok", name)
		}
		s.procs[name] = pr
	}
	clear(s.results)
	s.live = true
	defer func() { s.live = s.ready.Load() }()
	if s.call("SteamAPI_Init")&0xff == 0 {
		return fmt.Errorf("SteamAPI_Init basarisiz (Steam acik mi?)")
	}
	s.call("SteamAPI_ManualDispatch_Init")
	s.pipe = s.call("SteamAPI_GetHSteamPipe")
	s.user = s.call("SteamAPI_SteamUser_v023")
	s.friends = s.call("SteamAPI_SteamFriends_v017")
	s.mm = s.call("SteamAPI_SteamMatchmaking_v009")
	s.netMsg = s.call("SteamAPI_SteamNetworkingMessages_SteamAPI_v002")
	s.netUtil = s.call("SteamAPI_SteamNetworkingUtils_SteamAPI_v004")
	if s.pipe == 0 || s.user == 0 || s.friends == 0 || s.mm == 0 || s.netMsg == 0 || s.netUtil == 0 {
		s.call("SteamAPI_Shutdown")
		return fmt.Errorf("Steam arayuzleri alinamadi")
	}
	// Leave room for campaign sync bursts. Keep the lower bound modest: it is a floor
	// per player, and a higher one would flood a host with a weak upload line.
	// 9=SendBufferSize, 10=SendRateMin, 11=SendRateMax (ESteamNetworkingConfigValue).
	// 24=TimeoutInitial, 25=TimeoutConnected in ms: Steam gives up after 10 s by default, which
	// tears the session down during a short internet cut that the game itself would survive.
	if pr, err := dll.FindProc("SteamAPI_ISteamNetworkingUtils_SetGlobalConfigValueInt32"); err == nil {
		for _, kv := range [][2]uintptr{{9, 4 << 20}, {11, 2 << 20}, {10, 256 << 10}, {24, 20000}, {25, 20000}} {
			pr.Call(s.netUtil, kv[0], kv[1])
		}
	}
	s.call("SteamAPI_ISteamNetworkingUtils_InitRelayNetworkAccess", s.netUtil)
	s.ready.Store(true)
	return nil
}

func (s *winSteam) Shutdown() {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.ready.Swap(false) {
		s.call("SteamAPI_Shutdown")
	}
	s.live = false
}

// SetDirect lets Steam try a direct path (ICE) next to its relays and pick the faster one.
// It works only when both players allow it, and it shows them each other's IP address.
func (s *winSteam) SetDirect(on bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.direct = on
	s.applyPaths()
}

// SetLAN allows only the addresses of the own network: two PCs of one house talk without the way through the internet.
func (s *winSteam) SetLAN(on bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.lan = on
	s.applyPaths()
}
