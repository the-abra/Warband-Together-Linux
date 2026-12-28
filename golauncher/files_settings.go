package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
)

func defaultRules() Rules {
	return Rules{BattleSize: 200, CombatSpeed: 2, PlayerDamage: 100, FriendlyFire: 0, LordHelp: 3, Loot: 100, Soldier: 1,
		BanditScale: 100, CampaignAI: 2, CombatAI: 2, TimeSpeed: 100, Cheats: 0, StartRoles: 1, MorePlayers: 1, MapSpeed: 1, MapSpeedWho: 1}
}

// clean replaces whatever the interface cannot have sent with the default.
func (r Rules) clean() Rules {
	d := defaultRules()
	if r.BattleSize < battleSizeMin || r.BattleSize > battleSizeMax {
		r.BattleSize = d.BattleSize
	}
	if r.CombatSpeed < 0 || r.CombatSpeed > 4 {
		r.CombatSpeed = d.CombatSpeed
	}
	if r.PlayerDamage != 25 && r.PlayerDamage != 50 && r.PlayerDamage != 100 {
		r.PlayerDamage = d.PlayerDamage
	}
	if r.FriendlyFire != 0 && r.FriendlyFire != 50 && r.FriendlyFire != 100 {
		r.FriendlyFire = d.FriendlyFire
	}
	if r.LordHelp < 0 || r.LordHelp > 3 {
		r.LordHelp = d.LordHelp
	}
	if r.Loot != 100 && r.Loot != 200 && r.Loot != 300 { // a world from before v43 has none
		r.Loot = d.Loot
	}
	if r.Soldier < 1 || r.Soldier > 5 { // a world from before v49 has none
		r.Soldier = d.Soldier
	}
	if r.BanditScale != 50 && r.BanditScale != 100 && r.BanditScale != 150 && r.BanditScale != 200 {
		r.BanditScale = d.BanditScale
	}
	if r.CampaignAI < 1 || r.CampaignAI > 3 {
		r.CampaignAI = d.CampaignAI
	}
	if r.CombatAI < 1 || r.CombatAI > 3 {
		r.CombatAI = d.CombatAI
	}
	if r.TimeSpeed != 50 && r.TimeSpeed != 100 && r.TimeSpeed != 150 && r.TimeSpeed != 200 {
		r.TimeSpeed = d.TimeSpeed
	}
	if r.WorldKind < 0 || r.WorldKind > 2 {
		r.WorldKind = d.WorldKind
	}
	if r.Cheats < 0 || r.Cheats > 2 {
		r.Cheats = d.Cheats
	}
	if r.StartRoles != 1 && r.StartRoles != 2 { // a world from before v58 has none
		r.StartRoles = d.StartRoles
	}
	if r.MorePlayers != 1 && r.MorePlayers != 2 { // a world from before v60 has none
		r.MorePlayers = d.MorePlayers
	}
	if r.MapSpeed < 1 || r.MapSpeed > 3 { // a world from before v61 has none
		r.MapSpeed = d.MapSpeed
	}
	if r.MapSpeedWho != 1 && r.MapSpeedWho != 2 {
		r.MapSpeedWho = d.MapSpeedWho
	}
	if testBuild != "1" { // v54d: the public release has no cheats, also not in a world that was made with them
		r.Cheats = 0
	}
	return r
}

// rulesConfig writes the rules of a world into the [Coop] section of a server INI.
func rulesConfig(data []byte, rules *Rules) ([]byte, error) {
	if rules == nil {
		return data, nil
	}
	r := rules.clean()
	text := regexp.MustCompile(`(?mi)^[ \t]*(battle_size|player_damage|friendly_fire|lord_help|loot|soldier|bandit_scale|campaign_ai|combat_ai|time_speed|world_kind|cheats|start_roles|more_players|map_speed|map_speed_who)[ \t]*=.*\r?\n?`).ReplaceAllString(string(data), "")
	at := regexp.MustCompile(`(?mi)^\[Coop\][ \t]*\r?$`).FindStringIndex(text)
	if at == nil {
		return nil, fmt.Errorf("missing Coop section")
	}
	lines := fmt.Sprintf("\nbattle_size=%d\nplayer_damage=%d\nfriendly_fire=%d\nlord_help=%d\nloot=%d\nsoldier=%d\nbandit_scale=%d\ncampaign_ai=%d\ncombat_ai=%d\ntime_speed=%d\nworld_kind=%d\ncheats=%d\nstart_roles=%d\nmore_players=%d\nmap_speed=%d\nmap_speed_who=%d",
		r.BattleSize, r.PlayerDamage, r.FriendlyFire, r.LordHelp, r.Loot, r.Soldier, r.BanditScale, r.CampaignAI, r.CombatAI, r.TimeSpeed, r.WorldKind, r.Cheats, r.StartRoles, r.MorePlayers, r.MapSpeed, r.MapSpeedWho)
	return []byte(text[:at[1]] + lines + text[at[1]:]), nil
}

// battleRules sets the console commands of a scene server. How much a friend is hurt is decided by the
// module (friendly_fire in [Coop]), the engine only has to let the blow through.
func battleRules(text string, rules *Rules) string {
	r := defaultRules()
	if rules != nil {
		r = rules.clean()
	}
	hit := 0
	if r.FriendlyFire > 0 {
		hit = 1
	}
	for _, kv := range []struct {
		key   string
		value int
	}{{"set_combat_speed", r.CombatSpeed}, {"set_friendly_fire", hit}, {"set_melee_friendly_fire", hit},
		{"set_friendly_fire_damage_friend_ratio", hit * 100}, {"set_friendly_fire_damage_self_ratio", 0}} {
		line := fmt.Sprintf("%s %d", kv.key, kv.value)
		re := regexp.MustCompile(`(?m)^` + kv.key + `[ \t]+\d+`)
		if re.MatchString(text) {
			text = re.ReplaceAllString(text, line)
		} else {
			text = regexp.MustCompile(`(?m)^start\b`).ReplaceAllString(text, line+"\r\nstart")
		}
	}
	return text
}

func applyBattleRules(path string, rules *Rules) {
	b, err := os.ReadFile(path)
	if err != nil {
		return
	}
	if t := battleRules(string(b), rules); t != string(b) {
		_ = os.WriteFile(path, []byte(t), 0o644)
	}
}

type Settings struct {
	Lang        string  `json:"lang"`
	Worlds      []World `json:"worlds"`
	WarbandRoot string  `json:"warband_root,omitempty"`
	Direct      bool    `json:"direct,omitempty"` // allow Steam to connect players without a relay
	LAN         bool    `json:"lan,omitempty"`    // show the own world to players of the same network
	Voice       bool    `json:"voice,omitempty"`  // voice_proto.go, off until the player wants it
	VoiceKey    string  `json:"voice_key,omitempty"`
	VoiceVolume int     `json:"voice_volume,omitempty"`
	VoiceHold   bool    `json:"voice_hold,omitempty"`
}

const maxWorlds = 10

func settingsDir() string {
	d := os.Getenv("APPDATA")
	if d == "" {
		d, _ = os.UserConfigDir()
	}
	return filepath.Join(d, "WarbandCoopCampaign")
}

// launcherLanguage: the language of Windows for somebody who has not picked one yet.
func launcherLanguage(id uint16) string {
	languages := map[uint16]string{0x1f: "tr", 0x04: "cns", 0x15: "pl", 0x07: "de", 0x0c: "fr", 0x0a: "es", 0x19: "ru", 0x16: "pt"}
	if lang := languages[id&0x3ff]; lang != "" {
		return lang
	}
	return "en"
}

// loadSettings: yeni yer %APPDATA%; yoksa eski Python baslaticisinin ayari (dunyalar kaybolmasin)
func loadSettings(root string) Settings {
	s := Settings{Lang: launcherLanguage(systemLanguageID())}
	paths := []string{
		filepath.Join(settingsDir(), "settings.json"),
		filepath.Join(root, "Modules", modName, "launcher", "launcher_settings.json"),
	}
	for _, p := range paths {
		if b, err := os.ReadFile(p); err == nil && json.Unmarshal(b, &s) == nil {
			break
		}
	}
	if s.Lang == "" {
		s.Lang = "tr"
	}
	if s.Worlds == nil {
		s.Worlds = []World{{Name: "CoopCampaign", Slot: 0}}
	}
	if len(s.Worlds) > maxWorlds {
		s.Worlds = s.Worlds[:maxWorlds]
	}
	return s
}

func saveSettings(s Settings) {
	os.MkdirAll(settingsDir(), 0o755)
	b, _ := json.MarshalIndent(s, "", "  ")
	os.WriteFile(filepath.Join(settingsDir(), "settings.json"), b, 0o644)
}

func sortedWorlds(ws []World) []World {
	out := append([]World(nil), ws...)
	sort.SliceStable(out, func(i, j int) bool { return out[i].Last > out[j].Last })
	return out
}

func commonDocumentsDirs() []string {
	home, _ := os.UserHomeDir()
	out := []string{}
	for _, env := range []string{"OneDrive", "OneDriveConsumer", "OneDriveCommercial"} {
		if v := os.Getenv(env); v != "" {
			out = append(out, filepath.Join(v, "Documents"), filepath.Join(v, "Belgeler"))
		}
	}
	return append(out, filepath.Join(home, "Documents"), filepath.Join(home, "Belgeler"),
		filepath.Join(home, "OneDrive", "Documents"), filepath.Join(home, "OneDrive", "Belgeler"))
}
