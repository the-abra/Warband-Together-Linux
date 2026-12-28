package main

import (
	"crypto/rand"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
)

// worldSaveFiles: <Belgeler>\Mount&Blade Warband*\CoopCampaign\Savegames\sgNN.sav
func worldSaveFiles(root string, slot int) ([]string, error) {
	dirs := []string{}
	for _, base := range append(documentsDirs(), root) {
		if base == "" {
			continue
		}
		dirs = append(dirs, filepath.Join(base, "Mount&Blade Warband WSE2", modName, "Savegames"))
		for _, pattern := range []string{"Mount&Blade Warband*", "*Savegames*"} {
			matches, err := filepath.Glob(filepath.Join(base, pattern))
			if err != nil {
				return nil, err
			}
			for _, match := range matches {
				dir := filepath.Join(match, modName)
				if pattern == "Mount&Blade Warband*" {
					dir = filepath.Join(dir, "Savegames")
				}
				dirs = append(dirs, dir)
			}
		}
	}
	return findWorldSaves(dirs, slot)
}

func findWorldSaves(dirs []string, slot int) ([]string, error) {
	if slot < 0 || slot >= maxWorlds {
		return nil, fmt.Errorf("invalid save slot: %d", slot)
	}
	pat := regexp.MustCompile(fmt.Sprintf(`(?i)^sg0*%d\.sav$`, slot))
	seen := map[string]bool{}
	found := []string{}
	for _, dir := range dirs {
		resolved, err := filepath.EvalSymlinks(dir)
		if os.IsNotExist(err) {
			continue
		}
		if err != nil {
			return nil, err
		}
		key := strings.ToLower(filepath.Clean(resolved))
		if seen[key] {
			continue
		}
		seen[key] = true
		entries, err := os.ReadDir(resolved)
		if err != nil {
			return nil, err
		}
		for _, entry := range entries {
			if pat.MatchString(entry.Name()) {
				if !entry.Type().IsRegular() {
					return nil, fmt.Errorf("invalid file type in save slot %d", slot)
				}
				found = append(found, filepath.Join(resolved, entry.Name()))
			}
		}
	}
	return found, nil
}

func campaignStartError(saves []string, isNew bool) string {
	if len(saves) > 1 {
		return "err_save_ambiguous"
	}
	if isNew {
		if len(saves) != 0 {
			return "err_save_exists"
		}
		return ""
	}
	if len(saves) == 0 {
		return "err_save_missing"
	}
	file, err := os.Open(saves[0])
	if err != nil {
		return "err_save_inspect"
	}
	defer file.Close()
	var header [12]byte
	if _, err := io.ReadFull(file, header[:]); err != nil {
		return "err_save_incompatible"
	}
	if string(header[:4]) != "WRDR" || binary.LittleEndian.Uint32(header[4:8]) != 1174 ||
		binary.LittleEndian.Uint32(header[8:12]) != campaignSaveVersion {
		return "err_save_incompatible"
	}
	return ""
}

func campaignModuleVersionMatches(path string) bool {
	data, err := os.ReadFile(path)
	if err != nil {
		return false
	}
	for _, key := range []string{"module_version", "compatible_savegame_module_version"} {
		field := regexp.MustCompile(`(?m)^[ \t]*` + key + `[ \t]*=[ \t]*(\d+)[ \t]*(?:#[^\r\n]*)?\r?$`)
		values := field.FindAllSubmatch(data, -1)
		if len(values) != 1 || string(values[0][1]) != fmt.Sprint(campaignSaveVersion) {
			return false
		}
	}
	return true
}

func campaignCompatibility(dir string) string {
	if !campaignModuleVersionMatches(filepath.Join(dir, "module.ini")) {
		return ""
	}
	data, err := os.ReadFile(filepath.Join(dir, "build-manifest.json"))
	if err != nil {
		return ""
	}
	var manifest struct {
		Protocol      int               `json:"protocol"`
		Files         map[string]string `json:"files"`
		Compatibility string            `json:"compatibility_id"`
	}
	if json.Unmarshal(data, &manifest) != nil || fmt.Sprintf("v%d", manifest.Protocol) != versionTag {
		return ""
	}
	active := append([]string(nil), campaignModuleFiles...)
	for _, name := range splitLuaModuleFiles {
		if _, ok := manifest.Files[name]; ok {
			active = append(active, name)
		}
	}
	for _, name := range active {
		if want := manifest.Files[name]; want == "" || fileSHA256(filepath.Join(dir, filepath.FromSlash(name))) != want {
			return ""
		}
	}
	sort.Strings(active)
	var canonical strings.Builder
	for _, name := range active {
		fmt.Fprintf(&canonical, "%s\n%s\n", name, manifest.Files[name])
	}
	identity := sha([]byte(canonical.String()))
	if manifest.Compatibility != "" && manifest.Compatibility != identity {
		return ""
	}
	return identity
}

func verifyCampaignModule(dir string) bool { return campaignCompatibility(dir) != "" }

// Move only an unambiguous save to a new directory on the same volume.
func backupWorldSave(path string) error {
	dir := filepath.Join(filepath.Dir(path), "_silinen")
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	backup, err := os.MkdirTemp(dir, "world-")
	if err != nil {
		return err
	}
	return os.Rename(path, filepath.Join(backup, filepath.Base(path)))
}

// newHostKey: a number of 24 bits, never 0. The server and the game of the host get the same one, so the server
// knows the host whichever place his character has in the world.
func newHostKey() int {
	b := make([]byte, 3)
	if _, err := rand.Read(b); err != nil {
		return int(time.Now().UnixNano()&0xfffffe) + 1
	}
	return max(int(b[0])<<16|int(b[1])<<8|int(b[2]), 1)
}

// setClientHostKey writes the number into the settings of the game, 0 takes it out (a guest).
func setClientHostKey(root string, key int) error { return setClientNumber(root, "host_key", key) }

func setClientNumber(root, name string, key int) error {
	path := filepath.Join(root, "Modules", modName, "client", "rgl_config.ini")
	b, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	text := regexp.MustCompile(`(?mi)^[ \t]*`+regexp.QuoteMeta(name)+`[ \t]*=.*(?:\n|$)`).ReplaceAllString(string(b), "")
	if key > 0 {
		line := name + "=" + strconv.Itoa(key)
		if at := regexp.MustCompile(`(?mi)^\[Coop\][ \t]*\r?$`).FindStringIndex(text); at != nil {
			text = text[:at[1]] + "\n" + line + "\r" + text[at[1]:]
			if !strings.Contains(string(b), "\r\n") {
				text = strings.Replace(text, line+"\r", line, 1)
			}
		} else {
			text = strings.TrimRight(text, "\r\n") + "\r\n\r\n[Coop]\r\n" + line + "\r\n"
		}
	}
	if text == string(b) {
		return nil
	}
	return os.WriteFile(path, []byte(text), 0o644)
}
