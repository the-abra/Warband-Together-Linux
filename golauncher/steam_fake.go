package main

// Sahte Steam istemcisi: Windows disi gelistirme ve birim testleri icin.

type fakeSteam struct{ ready bool }

func (s *fakeSteam) Init(root string) error { s.ready = true; return nil }
func (s *fakeSteam) Shutdown()              {}
func (s *fakeSteam) Ready() bool            { return s.ready }
func (s *fakeSteam) SteamID() uint64        { return 76561190000000001 }
func (s *fakeSteam) PersonaName() string    { return "Diablo" }
func (s *fakeSteam) Friends() []Friend {
	return []Friend{{1, "Victuus Mortuus", 1}, {2, "MR.BLOND", 1}, {3, "Pedro", 0}}
}
func (s *fakeSteam) RelayAvailable() int                         { return 100 }
func (s *fakeSteam) Pump()                                       {}
func (s *fakeSteam) CreateLobby(maxMembers int) (uint64, int)    { return 1234, 1 }
func (s *fakeSteam) SetLobbyData(lobby uint64, k, v string) bool { return true }
func (s *fakeSteam) LobbyData(lobby uint64, key string) string   { return "" }
func (s *fakeSteam) LobbyOwner(lobby uint64) uint64              { return s.SteamID() }
func (s *fakeSteam) LobbyHasMember(lobby, user uint64) bool      { return true }
func (s *fakeSteam) SessionInfo(uint64) (SessionStats, bool)     { return SessionStats{}, false }
func (s *fakeSteam) SetDirect(bool)                              {}
func (s *fakeSteam) SetLAN(bool)                                 {}
func (s *fakeSteam) SetFailureHandler(func(uint64, int))         {}
func (s *fakeSteam) ListLobbies() []Lobby {
	return []Lobby{
		{LobbyID: 11, OwnerID: 2, Members: 3, MaxMembers: 16, Name: "Calradia Seferi", HostName: "MR.BLOND", Version: versionTag},
		{LobbyID: 12, OwnerID: 3, Members: 1, MaxMembers: 16, Name: "Pedro's world", HostName: "Pedro", HasPassword: true, Version: versionTag},
	}
}
func (s *fakeSteam) JoinLobby(lobby uint64) (bool, int)                 { return true, steamResultOK }
func (s *fakeSteam) LeaveLobby(lobby uint64)                            {}
func (s *fakeSteam) Invite(lobby, friend uint64) bool                   { return true }
func (s *fakeSteam) AcceptSession(peer uint64) bool                     { return true }
func (s *fakeSteam) CloseSession(peer uint64) bool                      { return true }
func (s *fakeSteam) Send(peer uint64, d []byte, ch int, rel bool) int   { return 1 }
func (s *fakeSteam) Receive(ch, max int) []NetMsg                       { return nil }
func (s *fakeSteam) SetHandlers(a func(uint64), b func(uint64, uint64)) {}
func (s *fakeSteam) NameOf(uint64) string                               { return "Diablo" }
func (s *fakeSteam) VoiceStart() bool                                   { return false }
func (s *fakeSteam) VoiceStop()                                         {}
func (s *fakeSteam) VoiceRead() []byte                                  { return nil }
func (s *fakeSteam) VoiceDecode([]byte) []int16                         { return nil }
