package main

import (
	"bytes"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestCampaignStartChecksSaveVersionBeforeLaunch(t *testing.T) {
	for _, test := range []struct {
		name   string
		isNew  bool
		saves  int
		header []byte
		want   string
	}{
		{"empty", true, 0, nil, ""},
		{"occupied", true, 1, nil, "err_save_exists"},
		{"missing", false, 0, nil, "err_save_missing"},
		{"ambiguous", false, 2, nil, "err_save_ambiguous"},
		{"unversioned", false, 1, saveHeader("WRDR", 1174, 0), "err_save_incompatible"},
		{"future", false, 1, saveHeader("WRDR", 1174, campaignSaveVersion+1), "err_save_incompatible"},
		{"wrong-engine", false, 1, saveHeader("WRDR", 1143, campaignSaveVersion), "err_save_incompatible"},
		{"invalid-format", false, 1, saveHeader("BAD!", 1174, campaignSaveVersion), "err_save_incompatible"},
		{"short", false, 1, []byte("WRDR"), "err_save_incompatible"},
		{"current", false, 1, saveHeader("WRDR", 1174, campaignSaveVersion), ""},
	} {
		t.Run(test.name, func(t *testing.T) {
			dir := t.TempDir()
			var paths []string
			for i := 0; i < test.saves; i++ {
				path := filepath.Join(dir, fmt.Sprintf("sg%02d.sav", i))
				if err := os.WriteFile(path, test.header, 0o600); err != nil {
					t.Fatal(err)
				}
				paths = append(paths, path)
			}
			if got := campaignStartError(paths, test.isNew); got != test.want {
				t.Fatalf("got %q, want %q", got, test.want)
			}
			for _, path := range paths {
				source, err := os.ReadFile(path)
				if err != nil || !bytes.Equal(source, test.header) {
					t.Fatal("save preflight changed the input")
				}
			}
		})
	}
}

func saveHeader(magic string, gameVersion, moduleVersion uint32) []byte {
	header := binary.LittleEndian.AppendUint32([]byte(magic), gameVersion)
	return binary.LittleEndian.AppendUint32(header, moduleVersion)
}

func TestExistingLegacySaveIsRejectedWithoutWriting(t *testing.T) {
	path := os.Getenv("COOP_TEST_LEGACY_SAVE")
	if path == "" {
		t.Skip("COOP_TEST_LEGACY_SAVE is unset")
	}
	before := fileSHA256(path)
	if before == "" {
		t.Fatal("could not read the legacy fixture")
	}
	if got := campaignStartError([]string{path}, false); got != "err_save_incompatible" {
		t.Fatalf("unexpected compatibility decision: %q", got)
	}
	if after := fileSHA256(path); after != before {
		t.Fatal("legacy fixture changed")
	}
}

func TestCampaignModuleVersionRequiresBothFields(t *testing.T) {
	path := filepath.Join(t.TempDir(), "module.ini")
	current := fmt.Sprintf("module_version = %d # schema\r\ncompatible_savegame_module_version = %d\r\n",
		campaignSaveVersion, campaignSaveVersion)
	for _, test := range []struct {
		ini  string
		want bool
	}{
		{current, true},
		{"#" + current, false},
		{current + "module_version = 0\n", false},
		{"module_version = 0\ncompatible_savegame_module_version = 0\n", false},
	} {
		if err := os.WriteFile(path, []byte(test.ini), 0o600); err != nil {
			t.Fatal(err)
		}
		if campaignModuleVersionMatches(path) != test.want {
			t.Fatalf("unexpected result for %q", test.ini)
		}
	}
}

func TestCampaignModuleRejectsPartialInstallation(t *testing.T) {
	dir := t.TempDir()
	hashes := make(map[string]string, len(campaignModuleFiles))
	for _, name := range campaignModuleFiles {
		path := filepath.Join(dir, filepath.FromSlash(name))
		if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
			t.Fatal(err)
		}
		payload := name
		if name == "module.ini" {
			payload = fmt.Sprintf("module_version = %d\ncompatible_savegame_module_version = %d\n",
				campaignSaveVersion, campaignSaveVersion)
		}
		if err := os.WriteFile(path, []byte(payload), 0o600); err != nil {
			t.Fatal(err)
		}
		hashes[name] = fileSHA256(path)
	}
	var protocol int
	if _, err := fmt.Sscanf(versionTag, "v%d", &protocol); err != nil {
		t.Fatal(err)
	}
	manifest, err := json.Marshal(map[string]any{"protocol": protocol, "files": hashes})
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dir, "build-manifest.json"), manifest, 0o600); err != nil {
		t.Fatal(err)
	}
	if !verifyCampaignModule(dir) {
		t.Fatal("complete campaign module rejected")
	}
	if err := os.WriteFile(filepath.Join(dir, "factions.txt"), []byte("older layout"), 0o600); err != nil {
		t.Fatal(err)
	}
	if verifyCampaignModule(dir) {
		t.Fatal("mixed module was accepted with the new save version")
	}
}

func TestFindWorldSavesDetectsOccupiedAndInvalidSlots(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "sg00.sav")
	if err := os.WriteFile(path, []byte("existing"), 0o600); err != nil {
		t.Fatal(err)
	}
	paths, err := findWorldSaves([]string{dir, dir}, 0)
	if err != nil || len(paths) != 1 || filepath.Base(paths[0]) != "sg00.sav" {
		t.Fatalf("save was not found uniquely: %v %v", paths, err)
	}
	if err := os.Mkdir(filepath.Join(dir, "sg01.sav"), 0o700); err != nil {
		t.Fatal(err)
	}
	if _, err := findWorldSaves([]string{dir}, 1); err == nil {
		t.Fatal("save path with an unexpected file type was treated as empty")
	}
}

func TestWorldAPIDoesNotDefaultMissingSlotToZero(t *testing.T) {
	app := &App{settings: Settings{Worlds: []World{{Slot: 0, Name: "Keep"}}}}
	mux := http.NewServeMux()
	registerAPI(mux, app)
	for _, body := range []string{"{}", `{"slot":null}`, `{"slot":0`, "null", `{"slot":0} {}`} {
		request := httptest.NewRequest(http.MethodPost, "/api/world/delete", strings.NewReader(body))
		request.Header.Set("X-Coop", "1")
		response := httptest.NewRecorder()
		mux.ServeHTTP(response, request)
		if len(app.settings.Worlds) != 1 || !strings.Contains(response.Body.String(), "error") {
			t.Fatalf("unexpected result for %q: %s", body, response.Body.String())
		}
	}
}

func TestCampaignReadinessRequiresFreshWorldConfirmation(t *testing.T) {
	old := []byte("old run\n[COOP] HAZIR: dunya calisiyor\n")
	mark := logMark{head: []byte("old run\n"), size: int64(len(old))}
	worldReady := "[COOP] HAZIR: dunya calisiyor\n"
	consoleReady := "[COOP] Konsol IPC tetigi aktif.\n"
	ready := worldReady + consoleReady
	initialized := "[COOP] Campaign server world initialized (game start).\n"
	loaded := "[COOP] Kampanya sunucusu kayit yuklendi (save no=0)\n"
	for _, test := range []struct {
		log  string
		load bool
		want bool
	}{
		{string(old), false, false},
		{string(old) + "TELEMETRI\n", false, false},
		{loaded, true, false},
		{ready, true, false},
		{ready + loaded, true, false},
		{loaded + worldReady, true, false},
		{consoleReady + loaded + worldReady, true, false},
		{loaded + ready, true, true},
		{ready, false, false},
		{initialized + ready, false, true},
		{initialized + ready + initialized, false, false},
		{string(old) + loaded + ready, true, true},
	} {
		if got := campaignReady([]byte(test.log), mark, test.load); got != test.want {
			t.Fatalf("readiness = %v for load=%v, log=%q", got, test.load, test.log)
		}
	}
}

func TestValidWorkshopPathPackAssetsAndTraversal(t *testing.T) {
	for _, okPath := range []string{
		"Resource/litdum0.brf",
		"Resource/apex_meshes_armory_alt.brf",
		"Textures/valk_armor.dds",
		"Textures/sar_infantry_armor_normalmap.DDS",
	} {
		if !validWorkshopPath(okPath) {
			t.Fatalf("expected valid pack asset path: %s", okPath)
		}
	}
	for _, badPath := range []string{
		"Resource/../map.txt",
		"Resource/sub/foo.brf",
		"Textures/foo.exe",
		"Textures/..evil.dds",
		"Resource/evil.brf.exe",
		"Other/litdum0.brf",
	} {
		if validWorkshopPath(badPath) {
			t.Fatalf("expected rejected pack asset path: %s", badPath)
		}
	}
	if maxManifestFiles() < 96 {
		t.Fatalf("maxManifestFiles() = %d, want >= 96", maxManifestFiles())
	}
}
