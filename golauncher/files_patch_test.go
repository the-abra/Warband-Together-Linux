package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestWaitForSave(t *testing.T) {
	process := &procHandle{done: make(chan struct{})}
	calls := 0
	if !waitForSave(process, time.Second, func() bool { calls++; return calls == 3 }) {
		t.Fatal("a finished save was not seen")
	}
	if waitForSave(process, 250*time.Millisecond, func() bool { return false }) {
		t.Fatal("waited for nothing")
	}
	close(process.done)
	start := time.Now()
	if waitForSave(process, 5*time.Second, func() bool { return false }) || time.Since(start) > time.Second {
		t.Fatal("a dead server cannot save")
	}
}

// WARBAND_SERVER_EXE points at the WSE2 1.1.5.8 campaign server to check the real bytes.
func TestCampaignServerPatch(t *testing.T) {
	root := t.TempDir()
	os.WriteFile(filepath.Join(root, serverExe), []byte("another build"), 0o755)
	if name, problem := campaignServerExe(root); name != serverExe || problem != "err_wse2_version" {
		t.Fatalf("unknown build must run unpatched: %s %s", name, problem)
	}
	real := os.Getenv("WARBAND_SERVER_EXE")
	if real == "" {
		t.Skip("no server file")
	}
	data, err := os.ReadFile(real)
	if err != nil {
		t.Fatal(err)
	}
	os.WriteFile(filepath.Join(root, serverExe), data, 0o755)
	for i := 0; i < 2; i++ {
		if name, problem := campaignServerExe(root); name != patchedServerExe || problem != "" {
			t.Fatalf("%s %s", name, problem)
		}
	}
	if after, _ := os.ReadFile(filepath.Join(root, serverExe)); !bytes.Equal(after, data) {
		t.Fatal("the original was changed")
	}
}

// WARBAND_BATTLE_EXE points at the WSE2 1.1.5.8 scene server.
func TestSceneServerPatch(t *testing.T) {
	root := t.TempDir()
	os.WriteFile(filepath.Join(root, battleExe), []byte("another build"), 0o755)
	if name, problem := battleServerExe(root); name != battleExe || problem != "err_wse2_version" {
		t.Fatalf("unknown build must run unpatched: %s %s", name, problem)
	}
	real := os.Getenv("WARBAND_BATTLE_EXE")
	if real == "" {
		t.Skip("no scene server file")
	}
	data, err := os.ReadFile(real)
	if err != nil {
		t.Fatal(err)
	}
	os.WriteFile(filepath.Join(root, battleExe), data, 0o755)
	for i := 0; i < 2; i++ {
		if name, problem := battleServerExe(root); name != patchedBattleExe || problem != "" {
			t.Fatalf("%s %s", name, problem)
		}
	}
	after, _ := os.ReadFile(filepath.Join(root, battleExe))
	copied, _ := os.ReadFile(filepath.Join(root, patchedBattleExe))
	if !bytes.Equal(after, data) || len(copied) != len(data) {
		t.Fatal("the original was changed")
	}
	changed := 0
	for i := range data {
		if data[i] != copied[i] {
			changed++
		}
	}
	if changed != 1 {
		t.Fatalf("%d bytes changed", changed)
	}
}

func TestDirectConnectionIsRemembered(t *testing.T) {
	root := t.TempDir()
	t.Setenv("APPDATA", filepath.Join(root, "appdata"))
	if loadSettings(root).Direct {
		t.Fatal("nobody shows his address without being asked")
	}
	s := loadSettings(root)
	s.Direct = true
	saveSettings(s)
	if !loadSettings(root).Direct {
		t.Fatal("the choice was lost")
	}
}

func TestTheGameSpeaksTheChosenLanguage(t *testing.T) {
	root := t.TempDir()
	t.Setenv("APPDATA", root)
	path := filepath.Join(root, "Mount&Blade Warband WSE2", "language.txt")
	if changed, err := setGameLanguage("tr"); !changed || err != nil {
		t.Fatal(changed, err)
	}
	if changed, err := setGameLanguage("pt"); !changed || err != nil {
		t.Fatal("the game has no Portuguese and must not stay in Turkish", err)
	}
	if b, _ := os.ReadFile(path); string(b) != "en" {
		t.Fatalf("%q", b)
	}
	for _, lang := range []string{"de", "cns"} {
		if changed, err := setGameLanguage(lang); !changed || err != nil {
			t.Fatal(lang, changed, err)
		}
		if b, _ := os.ReadFile(path); string(b) != lang {
			t.Fatalf("%q", b)
		}
		if changed, _ := setGameLanguage(lang); changed {
			t.Fatal("nothing changed")
		}
	}
}

func TestTheLauncherSpeaksEveryLanguage(t *testing.T) {
	b, _ := uiFS.ReadFile("ui/strings.json")
	var texts map[string]map[string]string
	if err := json.Unmarshal(b, &texts); err != nil {
		t.Fatal(err)
	}
	page, _ := uiFS.ReadFile("ui/index.html")
	for _, lang := range append([]string{"pt"}, gameLanguages...) {
		if len(texts[lang]) != len(texts["en"]) || !bytes.Contains(page, []byte(`<option value="`+lang+`">`)) {
			t.Errorf("%s: %d of %d texts", lang, len(texts[lang]), len(texts["en"]))
		}
	}
}

func TestClosingSaveMarker(t *testing.T) {
	for _, tc := range []struct {
		line string
		want int
	}{
		{"[COOP] KAYIT ODA: son kayit bitti", 0},
		{"[COOP] KAYIT ODA: failed", -1},
		{"[COOP] KAYIT ODA: verified slot=4", -1},
		{"12:00 - [COOP] KAYIT ODA: verified slot=3", 1},
		{"[COOP] KAYIT ODA: verified slot=30", -1},
		{"[COOP] KAYIT ODA: verified slot=3\n[COOP] KAYIT ODA: failed", -1},
	} {
		if got := closingSaveResult([]byte(tc.line), 3); got != tc.want {
			t.Errorf("%q: got %d, want %d", tc.line, got, tc.want)
		}
	}
}

func TestCampaignSessionConfigSeparatesNormalAndTestWorlds(t *testing.T) {
	input := []byte("[General]\nbHttpServerQueries=false\n[Coop]\nnative_menus=1\ntest_world=1\ntest_uids=444\nsave_slot=0\n")
	normal, err := campaignSessionConfig(input, 9, false, "123", 7)
	if err != nil || !strings.Contains(string(normal), "test_world=0\n") || strings.Contains(string(normal), "444") || !strings.Contains(string(normal), "save_slot=9\n") {
		t.Fatal("normal world did not discard the old test settings")
	}
	test, err := campaignSessionConfig(input, 3, true, "123,invalid,-2,456", 7)
	if err != nil || !strings.Contains(string(test), "test_world=1\n") || !strings.Contains(string(test), "test_uids=123,456\n") || !strings.Contains(string(test), "save_slot=3\n") {
		t.Fatal("wrong test world settings")
	}
	if all, err := campaignSessionConfig(input, 3, true, "", 7); err != nil || !strings.Contains(string(all), "test_uids=all\n") {
		t.Fatal("a test world without named players must be open to everybody in it")
	}
}

// A download that is not finished names the missing file and touches nothing.
func TestIncompleteDownloadIsNamed(t *testing.T) {
	src, dst := t.TempDir(), filepath.Join(t.TempDir(), "Modules", modName)
	files := map[string]string{}
	for _, name := range campaignModuleFiles {
		if name == "map.txt" || name == "build-manifest.json" {
			files[name] = strings.Repeat("0", 64)
			continue
		}
		path := filepath.Join(src, filepath.FromSlash(name))
		_ = os.MkdirAll(filepath.Dir(path), 0o755)
		if err := os.WriteFile(path, []byte(name), 0o644); err != nil {
			t.Fatal(err)
		}
		files[name] = fileSHA256(path)
	}
	var protocol int
	_, _ = fmt.Sscanf(versionTag, "v%d", &protocol)
	raw, _ := json.Marshal(map[string]any{"protocol": protocol, "files": files})
	_ = os.WriteFile(filepath.Join(src, "build-manifest.json"), raw, 0o644)
	_ = os.Remove(filepath.Join(src, "scripts.txt"))
	_, err := syncWorkshopModule(src, dst, func(string) {})
	var bad *incompleteDownload
	if !errors.As(err, &bad) || bad.file != "scripts.txt" {
		t.Fatalf("got %v", err)
	}
	if _, err := os.Stat(dst); err == nil {
		t.Fatal("something was installed")
	}
}
