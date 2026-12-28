//go:build windows

package main

import (
	"runtime"
	"unsafe"
)

const (
	steamVoiceStart  = "SteamAPI_ISteamUser_StartVoiceRecording"
	steamVoiceStop   = "SteamAPI_ISteamUser_StopVoiceRecording"
	steamVoiceGet    = "SteamAPI_ISteamUser_GetVoice"
	steamVoiceDecode = "SteamAPI_ISteamUser_DecompressVoice"
)

func (s *winSteam) NameOf(user uint64) string {
	if user == 0 {
		return s.PersonaName()
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	return gostr(s.call("SteamAPI_ISteamFriends_GetFriendPersonaName", s.friends, uintptr(user)))
}

// The voice of Steam: its microphone (the one picked in Steam), its noise gate and its codec.
// A Steam without these functions only has no voice.
func (s *winSteam) voiceCall(name string) bool {
	if !s.live {
		return false
	}
	if s.procs[name] == nil {
		pr, err := s.dll.FindProc(name)
		if err != nil {
			return false
		}
		s.procs[name] = pr
	}
	return true
}

func (s *winSteam) VoiceStart() bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, name := range []string{steamVoiceStart, steamVoiceStop, steamVoiceGet, steamVoiceDecode} {
		if !s.voiceCall(name) {
			return false
		}
	}
	s.call(steamVoiceStart, s.user)
	return true
}

func (s *winSteam) VoiceStop() {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.voiceCall(steamVoiceStop) {
		s.call(steamVoiceStop, s.user)
	}
}

// VoiceRead returns what was said since the last call, compressed; nothing while it is quiet.
func (s *winSteam) VoiceRead() []byte {
	s.mu.Lock()
	defer s.mu.Unlock()
	if !s.voiceCall(steamVoiceGet) {
		return nil
	}
	buf, n := make([]byte, 8<<10), uint32(0)
	r := s.call(steamVoiceGet, s.user, 1, uintptr(unsafe.Pointer(&buf[0])), uintptr(len(buf)),
		uintptr(unsafe.Pointer(&n)), 0, 0, 0, 0, 0)
	runtime.KeepAlive(buf)
	if int32(r) != 0 || n == 0 || int(n) > len(buf) { // k_EVoiceResultOK
		return nil
	}
	return buf[:n]
}

func (s *winSteam) VoiceDecode(data []byte) []int16 {
	if len(data) == 0 {
		return nil
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if !s.voiceCall(steamVoiceDecode) {
		return nil
	}
	for size := 22 << 10; size <= 176<<10; size *= 2 {
		pcm, n := make([]int16, size/2), uint32(0)
		r := s.call(steamVoiceDecode, s.user, uintptr(unsafe.Pointer(&data[0])), uintptr(len(data)),
			uintptr(unsafe.Pointer(&pcm[0])), uintptr(size), uintptr(unsafe.Pointer(&n)), voiceRate)
		runtime.KeepAlive(data)
		if int32(r) == 4 { // k_EVoiceResultBufferTooSmall
			continue
		}
		if int32(r) != 0 || int(n) > size {
			return nil
		}
		return pcm[:n/2]
	}
	return nil
}
