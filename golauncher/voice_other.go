//go:build !windows

package main

func openVoiceOut() voiceOut        { return nil }
func voiceKeyDown(key string) bool  { return false }
func voiceInFront(process int) bool { return false }
