package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

const modName = "CoopCampaign"

const campaignSaveVersion = 1601

// Compiled data and scripts used by the campaign save layout and checkpoint logic.
// Common compiled gameplay data and server IPC. Local language and user config are excluded.
var campaignModuleFiles = []string{
	"actions.txt", "conversation.txt", "dialog_states.txt", "factions.txt", "game_variables.txt",
	"info_pages.txt", "item_kinds1.txt", "map_icons.txt", "map.txt", "menus.txt", "meshes.txt",
	"mission_templates.txt", "music.txt", "particle_systems.txt", "parties.txt", "party_templates.txt",
	"postfx.txt", "presentations.txt", "quests.txt", "quick_strings.txt", "scene_props.txt", "scenes.txt",
	"scripts.txt", "simple_triggers.txt", "skills.txt", "skins.txt", "sounds.txt", "strings.txt",
	"tableau_materials.txt", "triggers.txt", "troops.txt", "variables.txt", "module.ini", "module_config.ini",
	"lua/main.lua", "lua/coop/battle_ipc.lua", "lua/coop/text.lua",
}

// Optional split Lua submodules introduced in the AIDD refactor; verified whenever present in build-manifest.json.
var splitLuaModuleFiles = []string{
	"lua/coop/config_generated.lua",
	"lua/coop/ipc_db.lua", "lua/coop/ipc_campaign.lua", "lua/coop/ipc_battle.lua",
	"lua/coop/ipc_social.lua", "lua/coop/ipc_control.lua",
	"lua/coop/bridge.lua", "lua/coop/chess.lua",
	"lua/coop/text_parse.lua",
}

func requireRegularFile(path string) error {
	info, err := os.Stat(path)
	if err != nil {
		return err
	}
	if !info.Mode().IsRegular() {
		return fmt.Errorf("not a regular file")
	}
	return nil
}

func clientDependency(root string) (filename, failure string) {
	for _, name := range []string{origExe, "steam_api64.dll"} {
		if err := requireRegularFile(filepath.Join(root, name)); err != nil {
			if os.IsNotExist(err) {
				return name, "err_wse2_missing"
			}
			return name, "err_wse2_unreadable"
		}
	}
	return "", ""
}

func prepareLocalNativeMap(root string) error {
	target := filepath.Join(root, "Modules", modName, "map.txt")
	if _, err := os.Stat(target); err == nil {
		return nil // Existing installations keep their map. The manifest verifies it before launch.
	} else if !os.IsNotExist(err) {
		return err
	}
	data, err := os.ReadFile(filepath.Join(filepath.Dir(target), "build-manifest.json"))
	if err != nil {
		return err
	}
	var manifest struct {
		Files map[string]string `json:"files"`
	}
	if err := json.Unmarshal(data, &manifest); err != nil {
		return err
	}
	source := filepath.Join(root, "Modules", "Native", "map.txt")
	if expected := manifest.Files["map.txt"]; expected == "" || fileSHA256(source) != expected {
		return fmt.Errorf("unexpected Native map digest")
	}
	return copyFile(source, target)
}

func checkModuleDestination(path, boundary string) error {
	for path != boundary {
		if entry, err := os.Lstat(path); err == nil && entry.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("linked module destination is unsupported")
		}
		parent := filepath.Dir(path)
		if parent == path {
			return fmt.Errorf("module destination escaped its boundary")
		}
		path = parent
	}
	return nil
}

// ---------------------------------------------------------------- Warband klasoru

// warbandRootProblem returns the missing file/folder name, or "" when p is a valid Warband root.
func warbandRootProblem(p string) string {
	if st, err := os.Stat(filepath.Join(p, "Modules")); err != nil || !st.IsDir() {
		return "Modules"
	}
	if native, err := os.Stat(filepath.Join(p, "Modules", "Native")); err != nil || !native.IsDir() {
		return filepath.Join("Modules", "Native")
	}
	if requireRegularFile(filepath.Join(p, "mb_warband.exe")) != nil {
		return "mb_warband.exe"
	}
	return ""
}

// isWarbandRoot: Warband klasoru (WSE2 kurulu olmasa da tanınır)
func isWarbandRoot(p string) bool {
	return warbandRootProblem(p) == ""
}

// findWarbandRoot: once programin kendi konumundan yukari (Modules\CoopCampaign\...), sonra
// Steam kutuphaneleri (Workshop klasorunden calisiyorsa).
func findWarbandRoot(exeDir string) string {
	p := exeDir
	for i := 0; i < 5; i++ {
		if isWarbandRoot(p) {
			return p
		}
		np := filepath.Dir(p)
		if np == p {
			break
		}
		p = np
	}
	libs := []string{}
	for _, sr := range steamRoots() {
		libs = append(libs, sr)
		vdf, err := os.ReadFile(filepath.Join(sr, "steamapps", "libraryfolders.vdf"))
		if err == nil {
			re := regexp.MustCompile(`"path"\s+"([^"]+)"`)
			for _, m := range re.FindAllStringSubmatch(string(vdf), -1) {
				libs = append(libs, strings.ReplaceAll(m[1], `\\`, `\`))
			}
		}
	}
	// Workshop klasoru: <kutuphane>\steamapps\workshop\content\48700\<id> -> <kutuphane>
	if i := strings.Index(strings.ToLower(exeDir), `\steamapps\workshop\`); i > 0 {
		libs = append([]string{exeDir[:i]}, libs...)
	}
	libs = append(libs, `C:\Program Files (x86)\Steam`, `C:\Program Files\Steam`)
	return findWarbandInLibraries(libs)
}

func findWarbandInLibraries(libs []string) string {
	manifestDir := regexp.MustCompile(`(?i)"installdir"\s+"([^"]+)"`)
	fallback := ""
	for _, l := range libs {
		dir := "MountBlade Warband"
		if data, err := os.ReadFile(filepath.Join(l, "steamapps", "appmanifest_48700.acf")); err == nil {
			if m := manifestDir.FindSubmatch(data); len(m) == 2 && !strings.ContainsAny(string(m[1]), `\/:`) && m[1][0] != '.' {
				dir = string(m[1])
			}
		}
		c := filepath.Join(l, "steamapps", "common", dir)
		if isWarbandRoot(c) {
			if _, failure := clientDependency(c); failure == "" {
				return c
			}
			if fallback == "" {
				fallback = c
			}
		}
	}
	return fallback
}

// ---------------------------------------------------------------- modul kurulumu

var installSkip = map[string]bool{"launcher_settings.json": true}

var serverTemplateFiles = map[string]bool{
	"server_config.ini": true, "campaign.txt": true,
	"battle_config_0.ini": true, "battle_0.txt": true,
}

func fileSHA256(path string) string {
	b, err := os.ReadFile(path)
	if err != nil {
		return ""
	}
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:])
}

// syncModule: program Modules\CoopCampaign disinda (Workshop klasorunde) calisiyorsa
// modulu oraya kopyalar. SHA-256 ile icerik degisikligini yakalar (Workshop eski timestamp biraksa da gunceller).
func syncModule(srcDir, dstDir string, log func(string)) (int, error) {
	return syncModuleFiles(srcDir, dstDir, nil, log)
}

// incompleteDownload: a file of the package is missing or damaged, so the installed mod is left as it is.
type incompleteDownload struct{ file string }

func (e *incompleteDownload) Error() string { return "Workshop file failed integrity check: " + e.file }
