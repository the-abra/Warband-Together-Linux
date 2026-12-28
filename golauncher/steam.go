package main

// Steam katmani: platformdan bagimsiz arayuz. Gercek uygulama steam_windows.go'da
// (steam_api64.dll, ManualDispatch), diger sistemlerde steam_other.go (arayuz testi icin sahte).

const (
	appIDWarband    = 48700
	lobbyTagKey     = "coop_app"
	lobbyTagVal     = "WARBAND_COOP_V1"
	versionTag      = "v65"
	lobbyTypePublic = 2
)

type Friend struct {
	SteamID uint64 `json:"id,string"`
	Name    string `json:"name"`
	State   int    `json:"state"`
}

type Lobby struct {
	LobbyID     uint64 `json:"id,string"`
	OwnerID     uint64 `json:"owner,string"`
	Members     int    `json:"members"`
	MaxMembers  int    `json:"max"`
	Name        string `json:"name"`
	HostName    string `json:"host"`
	HasPassword bool   `json:"locked"`
	Cheats      bool   `json:"cheats,omitempty"`
	Version     string `json:"version"`
	LAN         bool   `json:"lan,omitempty"` // found in the same network
}

type NetMsg struct {
	Peer uint64
	Data []byte
}

// SessionStats is the live state of one Steam Networking Messages session.
type SessionStats struct {
	State             int // ESteamNetworkingConnectionState (3 = connected)
	PingMS            int
	Quality           int // delivery percentage, worse direction; -1 = unknown
	PendingUnreliable int
	PendingReliable   int
}

const steamResultOK = 1

// CreateLobby: Steam took the request and never answered.
const steamNoAnswer = -1

type Steam interface {
	Init(root string) error
	Shutdown()
	Ready() bool
	SteamID() uint64
	PersonaName() string
	Friends() []Friend
	RelayAvailable() int
	Pump()
	CreateLobby(maxMembers int) (lobby uint64, result int)
	SetLobbyData(lobby uint64, key, val string) bool
	LobbyData(lobby uint64, key string) string
	LobbyOwner(lobby uint64) uint64
	ListLobbies() []Lobby
	JoinLobby(lobby uint64) (bool, int)
	LeaveLobby(lobby uint64)
	Invite(lobby, friend uint64) bool
	LobbyHasMember(lobby, user uint64) bool
	SessionInfo(peer uint64) (SessionStats, bool)
	AcceptSession(peer uint64) bool
	CloseSession(peer uint64) bool
	Send(peer uint64, data []byte, ch int, reliable bool) int
	Receive(ch, max int) []NetMsg
	SetHandlers(onSession func(uint64), onJoinRequested func(lobby, friend uint64))
	SetDirect(on bool)
	SetLAN(on bool)
	SetFailureHandler(onFailed func(peer uint64, reason int))
	NameOf(user uint64) string // 0 = the own name
	voiceSteam
}
