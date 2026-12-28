package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// v54d: only the test build has the cheat rule.
func asBuild(t *testing.T, kind string) {
	old := testBuild
	testBuild = kind
	t.Cleanup(func() { testBuild = old })
}

func TestPublicReleaseHasNoCheats(t *testing.T) {
	r := defaultRules()
	r.Cheats = 2
	asBuild(t, "")
	if got := r.clean().Cheats; got != 0 {
		t.Fatalf("the public release keeps cheats=%d", got)
	}
	out, err := rulesConfig([]byte("[Coop]\r\ncheats=2\r\n"), &r)
	if err != nil || !strings.Contains(string(out), "\ncheats=0") || strings.Contains(string(out), "cheats=2") {
		t.Fatalf("%v\n%s", err, out)
	}
	asBuild(t, "1")
	if got := r.clean().Cheats; got != 2 {
		t.Fatalf("the test build lost its cheats: %d", got)
	}
}

func TestSixKingdomsWarIsAnInitialWorldChoice(t *testing.T) {
	for kind, want := range map[int]string{0: "0", 1: "1", 2: "2", 3: "0", -1: "0"} {
		out, err := rulesConfig([]byte("[Coop]\nworld_kind=1\n"), &Rules{WorldKind: kind})
		if err != nil || strings.Count(string(out), "world_kind=") != 1 || !strings.Contains(string(out), "world_kind="+want) {
			t.Fatalf("kind %d: %v %s", kind, err, out)
		}
	}
}

// v58: a world from before knows nothing of it and keeps the default.
func TestStartRolesIsOnUnlessTheHostSaysNo(t *testing.T) {
	for value, want := range map[int]string{0: "1", 1: "1", 2: "2", 3: "1", -1: "1"} {
		out, err := rulesConfig([]byte("[Coop]\nstart_roles=2\n"), &Rules{StartRoles: value})
		if err != nil || strings.Count(string(out), "start_roles=") != 1 || !strings.Contains(string(out), "start_roles="+want) {
			t.Fatalf("value %d: %v %s", value, err, out)
		}
	}
}

// v60: the same for the characters that wait for a place.
func TestMorePlayersIsOnUnlessTheHostSaysNo(t *testing.T) {
	for value, want := range map[int]string{0: "1", 1: "1", 2: "2", 3: "1", -1: "1"} {
		out, err := rulesConfig([]byte("[Coop]\nmore_players=2\n"), &Rules{MorePlayers: value})
		if err != nil || strings.Count(string(out), "more_players=") != 1 || !strings.Contains(string(out), "more_players="+want) {
			t.Fatalf("value %d: %v %s", value, err, out)
		}
	}
}

// v61: the map never begins faster than three times, and only the host may change it unless he says so.
func TestMapSpeedIsNativeUnlessTheHostSaysMore(t *testing.T) {
	for value, want := range map[int]string{0: "1", 1: "1", 2: "2", 3: "3", 4: "1", 5: "1", -1: "1"} {
		out, err := rulesConfig([]byte("[Coop]\nmap_speed=2\nmap_speed_who=2\n"), &Rules{MapSpeed: value, MapSpeedWho: value})
		if err != nil || strings.Count(string(out), "map_speed=") != 1 || !strings.Contains(string(out), "map_speed="+want+"\n") {
			t.Fatalf("value %d: %v %s", value, err, out)
		}
		who := "1"
		if value == 2 {
			who = "2"
		}
		if strings.Count(string(out), "map_speed_who=") != 1 || !strings.Contains(string(out), "map_speed_who="+who) {
			t.Fatalf("value %d: %s", value, out)
		}
	}
}

func TestWorldRulesReachTheServers(t *testing.T) {
	asBuild(t, "1")
	config, err := os.ReadFile("../module_files/server/server_config.ini")
	if err != nil {
		t.Fatal(err)
	}
	rules := &Rules{BattleSize: 400, CombatSpeed: 3, PlayerDamage: 50, FriendlyFire: 50, LordHelp: 0, Loot: 300, Soldier: 5,
		BanditScale: 150, CampaignAI: 3, CombatAI: 1, TimeSpeed: 150, WorldKind: 1, Cheats: 1, StartRoles: 2, MorePlayers: 2, MapSpeed: 3, MapSpeedWho: 2}
	out, err := rulesConfig(config, rules)
	if err != nil {
		t.Fatal(err)
	}
	if out, err = campaignSessionConfig(out, 2, false, "", 77); err != nil {
		t.Fatal(err)
	}
	coop := string(out)[strings.Index(string(out), "[Coop]"):]
	for _, want := range []string{"battle_size=400", "player_damage=50", "friendly_fire=50", "lord_help=0", "loot=300", "soldier=5",
		"bandit_scale=150", "campaign_ai=3", "combat_ai=1", "time_speed=150", "world_kind=1", "cheats=1", "start_roles=2", "more_players=2", "map_speed=3", "map_speed_who=2", "save_slot=2", "native_menus=1"} {
		if strings.Count(coop, "\n"+want) != 1 {
			t.Fatalf("%s is not there exactly once:\n%s", want, coop)
		}
	}
	if same, _ := rulesConfig(config, nil); string(same) != string(config) {
		t.Fatal("a world without rules changed server_config.ini")
	}
	battle, err := os.ReadFile("../module_files/server/battle_0.txt")
	if err != nil {
		t.Fatal(err)
	}
	text := battleRules(string(battle), rules)
	for _, want := range []string{"set_combat_speed 3", "set_friendly_fire 1", "set_melee_friendly_fire 1", "set_friendly_fire_damage_friend_ratio 100", "set_friendly_fire_damage_self_ratio 0"} {
		if strings.Count(text, want) != 1 {
			t.Fatalf("%s is not there exactly once:\n%s", want, text)
		}
	}
	// The next world on the same files gets its own rules back.
	if back := battleRules(text, nil); back != string(battle) {
		t.Fatalf("the defaults were not restored:\n%s", back)
	}
	if !strings.HasSuffix(strings.TrimSpace(battleRules("set_port 1\r\nstart\r\n", rules)), "start") {
		t.Fatal("a missing command must be added before start")
	}
}

func TestWorldRulesAreCleanedAndKept(t *testing.T) {
	root := t.TempDir()
	t.Setenv("APPDATA", filepath.Join(root, "appdata"))
	a := &App{root: root, settings: Settings{Worlds: []World{{Name: "old", Slot: 0}}}}
	// Slot 0 belongs to the old world. Unlisted saves can occupy slots 1..6.
	// Keep discovery inside the fixture even if Windows redirects Documents.
	for _, name := range []string{"sg01.sav", "sg02.sav", "sg03.sav", "sg04.sav", "sg05.sav", "sg06.sav"} {
		if err := os.WriteFile(filepath.Join(root, name), []byte("occupied"), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	localSaves := func(dir string, slot int) ([]string, error) {
		return findWorldSaves([]string{dir}, slot)
	}
	w, ok := a.newWorld("w", false, Rules{BattleSize: 9999, CombatSpeed: -1, PlayerDamage: 33, FriendlyFire: 7, LordHelp: 5, Loot: 7, Soldier: 0, WorldKind: 9}, localSaves)
	if !ok || w.Slot != 7 {
		t.Fatalf("expected first free slot 7, got %+v (ok=%v)", w, ok)
	}
	if w.Rules == nil || *w.Rules != defaultRules() {
		t.Fatalf("%+v", w.Rules)
	}
	asBuild(t, "1")
	want := Rules{BattleSize: 500, CombatSpeed: 4, PlayerDamage: 25, FriendlyFire: 100, LordHelp: 2, Loot: 200, Soldier: 2,
		BanditScale: 200, CampaignAI: 3, CombatAI: 1, TimeSpeed: 50, Cheats: 2, StartRoles: 2, MorePlayers: 2, MapSpeed: 2, MapSpeedWho: 2}
	if !a.SetRules(w.Slot, want) || a.SetRules(8, want) {
		t.Fatal("rules went to the wrong world")
	}
	read := loadSettings(root)
	if len(read.Worlds) != 2 || read.Worlds[0].Rules != nil || read.Worlds[1].Slot != w.Slot || read.Worlds[1].Rules == nil || *read.Worlds[1].Rules != want {
		t.Fatalf("%+v", read.Worlds)
	}
	if got := warbandRootProblem(root); got != "Modules" {
		t.Fatalf("expected missing Modules, got %q", got)
	}
	_ = os.MkdirAll(filepath.Join(root, "Modules", "Native"), 0o755)
	if got := warbandRootProblem(root); got != "mb_warband.exe" {
		t.Fatalf("expected missing mb_warband.exe, got %q", got)
	}
	_ = os.WriteFile(filepath.Join(root, "mb_warband.exe"), []byte("ok"), 0o600)
	if got := warbandRootProblem(root); got != "" {
		t.Fatalf("expected valid root, got %q", got)
	}
}

func TestCoveredWindowDoesNotCloseTheWorld(t *testing.T) {
	set := func(ago time.Duration, left bool) {
		pingMu.Lock()
		lastPing, uiLeft = time.Now().Add(-ago), left
		pingMu.Unlock()
	}
	defer touchPing()
	for _, c := range []struct {
		ago           time.Duration
		session, left bool
		gone          bool
	}{{time.Second, false, false, false}, {10 * time.Second, false, false, true}, {70 * time.Second, true, false, false},
		{200 * time.Second, true, false, true}, {10 * time.Second, true, true, true}} {
		if set(c.ago, c.left); uiGone(c.session) != c.gone {
			t.Fatalf("%+v", c)
		}
	}
}
