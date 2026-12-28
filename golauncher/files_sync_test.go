package main

import (
	"bytes"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

func TestSteamInstallDirAndGuestDependencies(t *testing.T) {
	base := t.TempDir()
	unrelated, library := filepath.Join(base, "workshop library"), filepath.Join(base, "oyun kütüphanesi")
	apps := filepath.Join(library, "steamapps")
	root := filepath.Join(apps, "common", "Warband Özel")
	if err := os.MkdirAll(filepath.Join(root, "Modules", "Native"), 0o700); err != nil {
		t.Fatal(err)
	}
	put := func(path, body string) {
		t.Helper()
		if err := os.WriteFile(path, []byte(body), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	put(filepath.Join(apps, "appmanifest_48700.acf"), `"installdir" "Warband Özel"`)
	put(filepath.Join(root, "mb_warband.exe"), "")
	if got := findWarbandInLibraries([]string{unrelated, library}); got != root {
		t.Fatalf("incorrect appmanifest location: %q", got)
	}
	name, reason := clientDependency(root)
	if name != origExe || reason != "err_wse2_missing" {
		t.Fatalf("missing client: %s, %s", name, reason)
	}
	put(filepath.Join(root, origExe), "wrong binary")
	put(filepath.Join(root, "steam_api64.dll"), "")
	if name, reason = clientDependency(root); name != "" || reason != "" {
		t.Fatalf("guest requires host dependency: %s, %s", name, reason)
	}
	if got := ensurePatchedClient(root); got != "err_wse2_version" {
		t.Fatalf("wrong WSE2 binary accepted: %s", got)
	}
}

func TestGameCannotStartBeforeHostReadiness(t *testing.T) {
	app := &App{hostLobby: 10, serverOurs: true, waitingServer: true}
	if result := app.LaunchGame(); result != "not_ready" {
		t.Fatalf("launch during startup returned %s", result)
	}
}

func TestFailedCampaignStartupClearsPendingSession(t *testing.T) {
	process := &procHandle{done: make(chan struct{})}
	close(process.done)
	app := &App{serverCmd: process, waitingServer: true}
	app.waitServerThenLaunch(process, logMark{}, false, "", "")
	if app.serverCmd != nil || app.waitingServer || len(app.errors) != 1 || app.errors[0].Key != "err_campaign_not_ready" {
		t.Fatal("failed campaign startup left a pending host session")
	}
}

func TestModuleSyncCleanAndUpgrade(t *testing.T) {
	packageDir, installDir := t.TempDir(), t.TempDir()
	log := func(string) {}
	put := func(root, name, content string) {
		t.Helper()
		path := filepath.Join(root, name)
		if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(content), 0644); err != nil {
			t.Fatal(err)
		}
	}
	check := func(name, want string) {
		t.Helper()
		data, err := os.ReadFile(filepath.Join(installDir, name))
		if err != nil || string(data) != want {
			t.Fatalf("%s = %q, %v; want %q", name, data, err, want)
		}
	}
	put(packageDir, "scripts.txt", "v1")
	put(packageDir, "lua/coop/battle_ipc.lua", "ipc-v1")
	put(packageDir, "server/battle_config_0.ini", "template-v1")
	put(packageDir, "server/battle_config_2.ini", "default")
	if count, err := syncModule(packageDir, installDir, log); err != nil || count != 4 {
		t.Fatalf("clean install copied %d files: %v", count, err)
	}
	check("scripts.txt", "v1")
	check("lua/coop/battle_ipc.lua", "ipc-v1")

	put(installDir, "server/battle_config_2.ini", "local override")
	put(packageDir, "scripts.txt", "v2")
	put(packageDir, "lua/coop/battle_ipc.lua", "ipc-v2")
	put(packageDir, "server/battle_config_0.ini", "template-v2")
	if count, err := syncModule(packageDir, installDir, log); err != nil || count != 3 {
		t.Fatalf("upgrade copied %d files: %v", count, err)
	}
	check("scripts.txt", "v2")
	check("lua/coop/battle_ipc.lua", "ipc-v2")
	check("server/battle_config_0.ini", "template-v2")
	check("server/battle_config_2.ini", "local override")
	if count, err := syncModule(packageDir, installDir, log); err != nil || count != 0 {
		t.Fatalf("identical upgrade copied %d files: %v", count, err)
	}
}

func TestServerPatchList(t *testing.T) {
	want := append(append([]patch{}, serverCrashPatches...), patch{0xC599C, "74", "eb"},
		patch{0x80D70, "4c", "c3"}, patch{0x80ED0, "40", "c3"}, patch{0x7BAE0, "88", "80"}, patch{0x7BB27, "88", "80"},
		patch{0xDD543, "e8284ff9ff", "e818d21e00"},
		patch{0x2CA760, "0000000000000000000000000000000000000000000000000000000000000000", "83791001750d8b570c395148740d39514c74088b570ce9558adaffe9f07cdaff"})
	if !reflect.DeepEqual(serverLeavePatches, want) || !reflect.DeepEqual(serverPacePatches, want[:len(serverCrashPatches)+1]) ||
		!reflect.DeepEqual(serverSavePatches, want[:len(want)-2]) {
		t.Fatalf("%+v", serverLeavePatches)
	}
	if !reflect.DeepEqual(serverPatches[:len(want)], want) || len(serverPatches) != len(want)+4 {
		t.Fatalf("%+v", serverPatches)
	}
	// The amount that empties the experience of a troop is the same in both builds and in the module (coop_xp_wipe).
	for _, list := range [][]patch{serverPatches, server1159} {
		if last := list[len(list)-3].new; !strings.HasPrefix(last, "4181f8dcdf19ff7522") {
			t.Fatal(last)
		}
	}
	// v61: the same few instructions in both programs of both builds, only the two addresses differ.
	for _, list := range [][]patch{serverPatches, server1159, patches, client1159} {
		last := list[len(list)-1].new
		if last[:8] != "f30f1005" || last[16:20] != "8b05" || last[28:] != "ffc883f802770affc0f30f2ad0f30f59c2c3" {
			t.Fatal(last)
		}
	}
	for i, p := range serverCrashPatches {
		if serverPatches[i] != p || len(p.old) != len(p.new) {
			t.Fatalf("crash patch %d changed", i)
		}
	}
}

func TestBuildPatchedReplacesAnOlderCopy(t *testing.T) {
	root := t.TempDir()
	src, dst := filepath.Join(root, "a"), filepath.Join(root, "b")
	os.WriteFile(src, []byte{1, 0x74, 3}, 0o644)
	os.WriteFile(dst, []byte("older patch"), 0o644)
	want := []byte{1, 0xeb, 3}
	for i := 0; i < 2; i++ {
		if problem := buildPatched(src, dst, sha([]byte{1, 0x74, 3}), sha(want), []patch{{1, "74", "eb"}}); problem != "" {
			t.Fatal(problem)
		}
		if got, _ := os.ReadFile(dst); !bytes.Equal(got, want) {
			t.Fatalf("%x", got)
		}
	}
	if problem := buildPatched(src, dst, sha([]byte{1, 0x74, 3}), "other", []patch{{1, "74", "eb"}}); problem != "err_patch" {
		t.Fatal(problem)
	}
}

func TestServerSettingsSurviveAnUpdate(t *testing.T) {
	src, dst := t.TempDir(), t.TempDir()
	name := filepath.Join("server", "server_config.ini")
	for _, dir := range []string{src, dst} {
		os.MkdirAll(filepath.Join(dir, "server"), 0o755)
	}
	os.WriteFile(filepath.Join(src, name), []byte("[Network]\r\niServerPort=7240\r\n[Coop]\r\nnative_menus=1\r\nbattle_size=150\r\n"), 0o644)
	os.WriteFile(filepath.Join(dst, name), []byte("[Network]\r\niServerPort=1\r\n[Coop]\r\nbattle_size=220\r\n"), 0o644)
	for i := 0; i < 2; i++ {
		n, err := syncModule(src, dst, func(string) {})
		if err != nil || n != 1-i {
			t.Fatal(i, n, err)
		}
		got, _ := os.ReadFile(filepath.Join(dst, name))
		if string(got) != "[Network]\r\niServerPort=7240\r\n[Coop]\r\nnative_menus=1\r\nbattle_size=220\r\n" {
			t.Fatalf("%q", got)
		}
	}
}

func TestOldDefaultBattleSizeIsReplaced(t *testing.T) {
	fresh := "[Coop]\r\n# varsayilan 200\r\nbattle_size=200\r\n"
	if got := keepCoopSettings(fresh, "[Coop]\r\nbattle_size=150\r\n"); got != fresh {
		t.Fatalf("%q", got)
	}
	if got := keepCoopSettings(fresh, "[Coop]\r\n# varsayilan 200\r\nbattle_size=150\r\n"); !strings.Contains(got, "battle_size=150") {
		t.Fatalf("%q", got)
	}
}

func TestTurkishSuffixTokens(t *testing.T) {
	for in, want := range map[string]string{
		"{s1}{.e} git": "{s1}'e git", "{s1}{'nin} adamı": "{s1}'nin adamı", "{s1}'{.den}": "{s1}'den",
		"{reg1?s:} {sir/madam} {!}{s5}": "{reg1?s:} {sir/madam} {!}{s5}", "{s1}{.ın}": "{s1}'ın",
	} {
		if got := cleanSuffixTokens(in); got != want {
			t.Fatalf("%q -> %q, want %q", in, got, want)
		}
	}
	root := t.TempDir()
	put := func(path, text string) string {
		full := filepath.Join(root, path)
		os.MkdirAll(filepath.Dir(full), 0o755)
		os.WriteFile(full, []byte(text), 0o644)
		return full
	}
	game := put("languages/tr/quests.csv", "\ufeffqst_a|{s1}{.e} mektup\r\nqst_b|düz\r\n")
	native := put("Modules/Native/languages/tr/quests.csv", "qst_c|{s2}{'nin} işi\r\n")
	own := put("Modules/CoopCampaign/languages/tr/quests.csv", "qst_c|bizim\r\n")
	for i := 0; i < 2; i++ {
		cleanTurkishTexts(root, func(string) {})
		if got, _ := os.ReadFile(own); string(got) != "qst_c|bizim\r\nqst_a|{s1}'e mektup\r\n" {
			t.Fatalf("%q", got)
		}
	}
	for _, path := range []string{game, native} {
		if got, _ := os.ReadFile(path); !bytes.Contains(got, []byte("{")) || !bytes.Contains(got, []byte("}")) || cleanSuffixTokens(string(got)) == string(got) {
			t.Fatal("a game file was changed")
		}
	}
}
