package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"time"
)

func syncWorkshopModule(srcDir, dstDir string, log func(string)) (int, error) {
	raw, err := os.ReadFile(filepath.Join(srcDir, "build-manifest.json"))
	if err != nil {
		return 0, err
	}
	var manifest struct {
		Protocol int               `json:"protocol"`
		Files    map[string]string `json:"files"`
	}
	if err := json.Unmarshal(raw, &manifest); err != nil {
		return 0, err
	}
	if fmt.Sprintf("v%d", manifest.Protocol) != versionTag || len(manifest.Files) > maxManifestFiles() {
		return 0, fmt.Errorf("unexpected Workshop manifest")
	}
	for _, name := range campaignModuleFiles {
		if manifest.Files[name] == "" {
			return 0, fmt.Errorf("missing required module file")
		}
	}
	allowed := map[string]bool{"build-manifest.json": true}
	for name, hash := range manifest.Files {
		if !validWorkshopPath(name) || len(hash) != 64 {
			return 0, fmt.Errorf("unexpected Workshop file entry")
		}
		if name == "map.txt" {
			continue // Restored from the player's Native installation.
		}
		path := filepath.Join(srcDir, filepath.FromSlash(name))
		ok := false
		for attempt := 0; attempt < 3; attempt++ {
			info, err := os.Lstat(path)
			if err == nil && info.Mode().IsRegular() && fileSHA256(path) == hash {
				ok = true
				break
			}
			if attempt < 2 {
				time.Sleep(400 * time.Millisecond)
			}
		}
		if !ok {
			return 0, &incompleteDownload{name}
		}
		allowed[name] = true
	}
	return syncModuleFiles(srcDir, dstDir, allowed, log)
}

// gameLanguages: what the game itself can speak. Codes are the folder names of Native; Russian comes from WSE2 and from us.
var gameLanguages = []string{"tr", "en", "cns", "pl", "de", "fr", "es", "ru"}

// ownTexts is read after the files of Native: one file for each language but Turkish, which has three of its own.
const ownTexts = "z_coop.csv"

// The launcher also offers Portuguese. WSE2 uses English assets for that selection.
func gameLanguage(lang string) string {
	if slices.Contains(gameLanguages, lang) {
		return lang
	}
	return "en"
}

// setGameLanguage writes the file from which WSE2 (game and servers) takes the language at its start.
// Called when the player picks a language here and before the servers or the game start. False: nothing to change.
func setGameLanguage(lang string) (bool, error) {
	lang = gameLanguage(lang)
	dir := filepath.Join(filepath.Dir(settingsDir()), "Mount&Blade Warband WSE2")
	path := filepath.Join(dir, "language.txt")
	if old, err := os.ReadFile(path); err == nil && strings.TrimSpace(string(old)) == lang {
		return false, nil
	}
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return false, err
	}
	return true, writeFileAtomic(path, []byte(lang))
}

func validWorkshopPath(name string) bool {
	if validPackAssetPath(name) {
		return true
	}
	if lang, ok := strings.CutSuffix(strings.TrimPrefix(name, "languages/"), "/"+ownTexts); ok && strings.HasPrefix(name, "languages/") {
		return slices.Contains(gameLanguages, lang)
	}
	switch name {
	case "module.ini", "module_config.ini", "CoopCampaignLauncher.exe",
		"client/rgl_config.ini", "languages/tr/game_menus.csv", "languages/tr/quick_strings.csv", "languages/tr/strings.csv",
		"lua/main.lua", "lua/coop/config_generated.lua", "lua/coop/battle_ipc.lua",
		"lua/coop/ipc_db.lua", "lua/coop/ipc_campaign.lua", "lua/coop/ipc_battle.lua",
		"lua/coop/ipc_social.lua", "lua/coop/ipc_control.lua",
		"lua/coop/bridge.lua", "lua/coop/chess.lua",
		"lua/coop/text.lua", "lua/coop/text_parse.lua",
		"server/campaign.txt", "server/server_config.ini",
		"server/battle_0.txt", "server/battle_1.txt", "server/battle_config_0.ini", "server/battle_config_1.ini",
		"server/migrations/001_v17_fsm_txlog.sql",
		"Resource/coop_chess.brf", "Resource/coop_social.brf", "Resource/coop_ui.brf", // v44: sitting, eating, dancing; v57: the picture between map and scene
		"Sounds/coop_clap.ogg", // v46
		"actions.txt", "conversation.txt", "dialog_states.txt", "factions.txt", "game_variables.txt",
		"info_pages.txt", "item_kinds1.txt", "map_icons.txt", "map.txt", "menus.txt", "meshes.txt",
		"mission_templates.txt", "music.txt", "particle_systems.txt", "parties.txt", "party_templates.txt",
		"postfx.txt", "presentations.txt", "quests.txt", "quick_strings.txt", "scene_props.txt", "scenes.txt",
		"scripts.txt", "simple_triggers.txt", "skills.txt", "skins.txt", "sounds.txt", "strings.txt",
		"tableau_materials.txt", "triggers.txt", "troops.txt", "variables.txt":
		return true
	}
	return false
}

func syncModuleFiles(srcDir, dstDir string, allowed map[string]bool, log func(string)) (int, error) {
	if sameDir(srcDir, dstDir) {
		return 0, nil
	}
	n := 0
	err := filepath.Walk(srcDir, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return err
		}
		rel, _ := filepath.Rel(srcDir, path)
		if rel == "." {
			return nil
		}
		if info.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("linked module input is unsupported")
		}
		if info.IsDir() {
			return nil // Checked destinations are created only for files being copied.
		}
		if allowed != nil && !allowed[filepath.ToSlash(rel)] {
			return nil
		}
		low := strings.ToLower(info.Name())
		if installSkip[low] || strings.HasSuffix(low, ".exe") || strings.HasSuffix(low, ".log") {
			return nil
		}
		dst := filepath.Join(dstDir, rel)
		if err := checkModuleDestination(dst, filepath.Dir(dstDir)); err != nil {
			return err
		}
		if strings.HasPrefix(strings.ToLower(rel), "server"+string(filepath.Separator)) && !serverTemplateFiles[low] {
			if _, e := os.Stat(dst); e == nil {
				return nil // kullanicinin ozel sunucu dosyalarini ezme; 4 temel sablonu guncelle
			}
		}
		if filepath.ToSlash(strings.ToLower(rel)) == "server/server_config.ini" {
			fresh, e := os.ReadFile(path)
			if e != nil {
				return e
			}
			if old, e := os.ReadFile(dst); e == nil {
				kept := keepCoopSettings(string(fresh), string(old))
				if kept == string(old) {
					return nil
				}
				if kept != string(fresh) {
					if e := os.WriteFile(dst, []byte(kept), 0o644); e != nil {
						return e
					}
					n++
					return nil
				}
			}
		}
		if di, e := os.Stat(dst); e == nil && di.Size() == info.Size() && fileSHA256(path) == fileSHA256(dst) {
			return nil
		}
		if e := copyFile(path, dst); e != nil {
			return e
		}
		n++
		return nil
	})
	if n > 0 {
		log(fmt.Sprintf("[KURULUM] %d dosya Modules\\%s klasorune guncellendi.", n, modName))
	}
	return n, err
}

var coopSetting = regexp.MustCompile(`(?m)^[ \t]*([A-Za-z_]+)[ \t]*=[ \t]*(-?\d+)[ \t]*\r?$`)

// keepCoopSettings returns the new server_config.ini with the numbers the player wrote under [Coop].
func keepCoopSettings(fresh, old string) string {
	i, j := strings.Index(fresh, "[Coop]"), strings.Index(old, "[Coop]")
	if i < 0 || j < 0 {
		return fresh
	}
	own := map[string]string{}
	for _, m := range coopSetting.FindAllStringSubmatch(old[j:], -1) {
		own[m[1]] = m[2]
	}
	// The default was 150 before v34. Nobody chose that number, so the new default replaces it.
	if own["battle_size"] == "150" && !strings.Contains(old, "varsayilan 200") {
		delete(own, "battle_size")
	}
	return fresh[:i] + coopSetting.ReplaceAllStringFunc(fresh[i:], func(line string) string {
		m := coopSetting.FindStringSubmatch(line)
		if v, ok := own[m[1]]; ok && v != m[2] {
			end := ""
			if strings.HasSuffix(line, "\r") {
				end = "\r"
			}
			return m[1] + "=" + v + end
		}
		return line
	})
}

// Turkish suffixes such as {.e} or {'nin}. Some game builds print them as UNRECOGNIZED TOKEN.
var suffixToken = regexp.MustCompile(`['’]?\{[.'’]([^\s{}/?:]*)\}`)

func cleanSuffixTokens(s string) string {
	return suffixToken.ReplaceAllStringFunc(s, func(m string) string {
		if word := suffixToken.FindStringSubmatch(m)[1]; word != "" {
			return "'" + word
		}
		return ""
	})
}
