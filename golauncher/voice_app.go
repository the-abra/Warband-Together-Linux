package main

import (
	"path/filepath"
	"time"
)

// voiceLoop belongs to the whole launcher. Without voice it only empties the channel.
func (a *App) voiceLoop() {
	e := a.voice
	defer e.stop()
	var hub *voiceHub
	var hubTun *HostTunnel
	var joined any
	defer func() {
		if hub != nil {
			hub.close()
		}
	}()
	for {
		wait := 10 * time.Millisecond
		if !e.busy() {
			wait = 250 * time.Millisecond
		}
		select {
		case <-a.stopPoll:
			return
		case <-time.After(wait):
		}
		now := time.Now()
		a.mu.Lock()
		on, ht, ct, number, game := a.settings.Voice, a.hostTun, a.clientTun, a.voiceNumber, a.gameCmd
		a.mu.Unlock()
		process := 0
		if game != nil && game.cmd != nil && game.cmd.Process != nil && game.alive() {
			process = game.cmd.Process.Pid
		}

		if hub != nil && (!on || ht != hubTun) {
			hub.close()
			hub, hubTun, joined = nil, nil, nil
			e.join(0, nil)
		}
		if hub == nil && on && ht != nil {
			hubTun = ht
			hub = newVoiceHub(filepath.Dir(a.scenePoolPath()), ht.VoiceAllowed, a.steam.NameOf,
				func(peer uint64) int {
					info, _ := a.steam.SessionInfo(peer)
					return info.PendingUnreliable + info.PendingReliable
				},
				func(peer uint64, message []byte) {
					if peer != 0 {
						a.steam.Send(peer, message, chVoice, false)
					} else if kind, _, body, ok := parseVoice(message); ok {
						e.receive(kind, body, time.Now()) // not the time at which the hub was made
					}
				})
			joined = nil
			a.log("[SES] Sahnelerde sesli konusma acik")
		}
		// The own way into the world: the host talks to his hub directly.
		var mine any
		if on && hub != nil {
			mine = [2]any{hub, number}
		} else if on && ct != nil {
			mine = [2]any{ct, number}
		}
		if mine != joined {
			joined = mine
			switch {
			case mine == nil:
				e.join(0, nil)
			case hub != nil:
				e.join(number, func(kind byte, body []byte) { a.voiceOwn = append(a.voiceOwn, voiceMessage(kind, 0, body)) })
			default:
				tunnel := ct
				e.join(number, func(kind byte, body []byte) {
					a.steam.Send(tunnel.host, voiceMessage(kind, tunnel.attempt, body), chVoice, false)
				})
			}
		}
		if ht != nil || ct != nil {
			for _, m := range a.steam.Receive(chVoice, 64) {
				if hub != nil {
					hub.receive(m.Peer, m.Data, now)
				} else if ct != nil && on && m.Peer == ct.host {
					if kind, attempt, body, ok := parseVoice(m.Data); ok && attempt == ct.attempt {
						e.receive(kind, body, now)
					}
				}
			}
		}
		e.step(now, process)
		own := a.voiceOwn
		a.voiceOwn = nil
		if hub != nil {
			for _, message := range own {
				hub.receive(0, message, now)
			}
			hub.tick(now)
		}
	}
}

// voicePressed: the key counts only while the game is in front, nobody opens his microphone from the desktop.
func voicePressed(key string, game int) bool { return voiceKeyDown(key) && voiceInFront(game) }

func (a *App) SetVoice(on bool, key string, volume int, hold bool) {
	a.voice.configure(on, key, volume, hold)
	v := a.voice.view(time.Now())
	a.mu.Lock()
	a.settings.Voice, a.settings.VoiceKey, a.settings.VoiceVolume, a.settings.VoiceHold = v.On, v.Key, v.Volume, v.Hold
	saveSettings(a.settings)
	a.mu.Unlock()
}
