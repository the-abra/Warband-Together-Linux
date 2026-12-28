package main

import (
	"crypto/rand"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"
)

// campaignSessionConfig produces a per-process server INI without modifying the source.
func campaignSessionConfig(data []byte, slot int, testMode bool, testers string, hostKey int) ([]byte, error) {
	text := regexp.MustCompile(`(?mi)^[ \t]*(test_world|test_uids|save_slot|host_key)[ \t]*=.*\r?\n`).ReplaceAllString(string(data), "")
	section := regexp.MustCompile(`(?mi)^\[Coop\][ \t]*\r?$`)
	at := section.FindStringIndex(text)
	if at == nil {
		return nil, fmt.Errorf("missing Coop section")
	}
	flag := "0"
	allowed := []string{}
	if testMode {
		flag = "1"
		for _, field := range strings.Split(testers, ",") {
			if uid, err := strconv.ParseUint(strings.TrimSpace(field), 10, 31); err == nil && uid > 0 {
				allowed = append(allowed, strconv.FormatUint(uid, 10))
			}
		}
		if len(allowed) == 0 {
			allowed = append(allowed, "all") // the game does not show a player his number
		}
	}
	if slot < 0 || slot >= maxWorlds {
		return nil, fmt.Errorf("invalid save slot")
	}
	return []byte(text[:at[1]] + "\n" + "save_slot=" + strconv.Itoa(slot) + "\n" + "host_key=" + strconv.Itoa(hostKey) + "\n" + "test_world=" + flag + "\n" + "test_uids=" + strings.Join(allowed, ",") + text[at[1]:]), nil
}

// genAdminPassword: her oturum icin kriptografik rastgele 12 karakterli admin sifresi uretir
func genAdminPassword() string {
	const chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
	b := make([]byte, 12)
	if _, err := rand.Read(b); err != nil {
		return fmt.Sprintf("Cp%010d", time.Now().UnixNano()%10000000000)
	}
	for i := range b {
		b[i] = chars[int(b[i])%len(chars)]
	}
	return string(b)
}

// applyAdminPass: campaign.txt veya battle_N.txt icindeki set_pass_admin satirini gunceller
func applyAdminPass(path, pass string) {
	if pass == "" {
		return
	}
	b, err := os.ReadFile(path)
	if err != nil {
		return
	}
	re := regexp.MustCompile(`(?m)^set_pass_admin\s+\S+`)
	t := string(b)
	if re.MatchString(t) {
		t = re.ReplaceAllString(t, "set_pass_admin "+pass)
	} else {
		startRe := regexp.MustCompile(`(?m)^start\b`)
		if startRe.MatchString(t) {
			t = startRe.ReplaceAllString(t, "set_pass_admin "+pass+"\r\nstart")
		} else {
			t = strings.TrimRight(t, "\r\n") + "\r\nset_pass_admin " + pass + "\r\n"
		}
	}
	_ = os.WriteFile(path, []byte(t), 0o644)
}

// ensureBattleFiles: battle_N.txt / battle_config_N.ini yoksa slot 0'inkilerden uretir; varsa iMaxFrameRate=60 uygular
func ensureBattleFiles(root string, slot int, log func(string)) {
	sdir := filepath.Join(root, "Modules", modName, "server")
	port := 7241 + 2*slot
	fpsRe := regexp.MustCompile(`(?m)^iMaxFrameRate=\d+`)
	for _, pr := range [][2]string{{fmt.Sprintf("battle_%d.txt", slot), "battle_0.txt"},
		{fmt.Sprintf("battle_config_%d.ini", slot), "battle_config_0.ini"}} {
		dst := filepath.Join(sdir, pr[0])
		if _, e := os.Stat(dst); e == nil {
			if strings.HasSuffix(pr[0], ".ini") {
				if eb, rerr := os.ReadFile(dst); rerr == nil {
					et := string(eb)
					if nt := fpsRe.ReplaceAllString(et, "iMaxFrameRate=60"); nt != et {
						_ = os.WriteFile(dst, []byte(nt), 0o644)
					}
				}
			} else if strings.HasSuffix(pr[0], ".txt") {
				if eb, rerr := os.ReadFile(dst); rerr == nil {
					et := string(eb)
					if !strings.Contains(et, "set_melee_friendly_fire") {
						nt := regexp.MustCompile(`(?m)^start\b`).ReplaceAllString(et, "set_melee_friendly_fire 0\r\nset_friendly_fire_damage_friend_ratio 0\r\nset_friendly_fire_damage_self_ratio 0\r\nstart")
						if nt != et {
							_ = os.WriteFile(dst, []byte(nt), 0o644)
						}
					}
				}
			}
			continue
		}
		b, err := os.ReadFile(filepath.Join(sdir, pr[1]))
		if err != nil {
			continue
		}
		t := string(b)
		t = regexp.MustCompile(`(?m)^set_port\s+\d+`).ReplaceAllString(t, fmt.Sprintf("set_port %d", port))
		t = regexp.MustCompile(`(?m)^set_server_name\s+\S+`).ReplaceAllString(t, fmt.Sprintf("set_server_name CoopBattle%d", slot))
		t = regexp.MustCompile(`(?m)^iServerPort=\d+`).ReplaceAllString(t, fmt.Sprintf("iServerPort=%d", port))
		t = fpsRe.ReplaceAllString(t, "iMaxFrameRate=60")
		t = regexp.MustCompile(`(?m)^sLogPath=.*$`).ReplaceAllString(t, fmt.Sprintf("sLogPath=Logs/coop_battle_%d.log", slot))
		if os.WriteFile(dst, []byte(t), 0o644) == nil {
			log(fmt.Sprintf("[SAVAS] %s olusturuldu (port %d).", pr[0], port))
		}
	}
}
