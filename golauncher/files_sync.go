package main

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"unicode/utf8"
)

// cleanTurkishTexts writes clean copies of such lines into the module's own Turkish files, which the game
// reads last. The files of the game and of Native are only read.
func cleanTurkishTexts(root string, log func(string)) {
	own := filepath.Join(root, "Modules", modName, "languages", "tr")
	lines, files := 0, map[string]bool{}
	sources := []string{filepath.Join(root, "Modules", "Native", "languages", "tr"), filepath.Join(root, "languages", "tr")}
	for _, dir := range append([]string{own}, sources...) {
		found, _ := filepath.Glob(filepath.Join(dir, "*.csv"))
		for _, path := range found {
			files[strings.ToLower(filepath.Base(path))] = true
		}
	}
	for name := range files {
		target := filepath.Join(own, name)
		raw, err := os.ReadFile(target)
		if err != nil && !os.IsNotExist(err) {
			continue
		}
		text := strings.TrimPrefix(string(raw), "\ufeff")
		if !utf8.ValidString(text) {
			continue
		}
		clean := cleanSuffixTokens(text)
		have := map[string]bool{}
		for _, line := range strings.Split(clean, "\n") {
			if key, _, ok := strings.Cut(line, "|"); ok {
				have[key] = true
			}
		}
		for _, dir := range sources {
			data, err := os.ReadFile(filepath.Join(dir, name))
			if err != nil || !utf8.Valid(data) {
				continue
			}
			for _, line := range strings.Split(strings.TrimPrefix(string(data), "\ufeff"), "\n") {
				line = strings.TrimRight(line, "\r")
				key, _, ok := strings.Cut(line, "|")
				if !ok || have[key] {
					continue
				}
				fixed := cleanSuffixTokens(line)
				if fixed == line {
					continue
				}
				have[key] = true
				if clean != "" && !strings.HasSuffix(clean, "\n") {
					clean += "\r\n"
				}
				clean += fixed + "\r\n"
				lines++
			}
		}
		if clean == text {
			continue
		}
		if err := os.MkdirAll(own, 0o755); err != nil {
			return
		}
		if err := writeFileAtomic(target, []byte(clean)); err != nil {
			log(fmt.Sprintf("[KURULUM] %s temizlenemedi: %v", name, err))
		}
	}
	if lines > 0 {
		log(fmt.Sprintf("[KURULUM] Turkce metinlerde %d satirin ekleri duzeltildi.", lines))
	}
}

func writeFileAtomic(path string, data []byte) error {
	tmp := path + ".tmp"
	if err := os.WriteFile(tmp, data, 0o644); err != nil {
		return err
	}
	if err := os.Rename(tmp, path); err != nil {
		os.Remove(tmp)
		return err
	}
	return nil
}

// copyNativeResources: Data, languages, Textures... altindaki eksik dosyalari dosya bazli Native'den tamamlar
func copyNativeResources(root string, log func(string)) {
	modDir := filepath.Join(root, "Modules", modName)
	for _, d := range []string{"Data", "languages", "Music", "Resource", "SceneObj", "Sounds", "Textures"} {
		dst := filepath.Join(modDir, d)
		src := filepath.Join(root, "Modules", "Native", d)
		if _, e := os.Stat(src); e != nil {
			continue
		}
		added := copyMissingTree(src, dst)
		if added > 0 {
			log(fmt.Sprintf("[KURULUM] Native %s icinden %d eksik dosya tamamlandi.", d, added))
		}
	}
}

func copyMissingTree(src, dst string) int {
	added := 0
	filepath.Walk(src, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return nil
		}
		rel, _ := filepath.Rel(src, path)
		target := filepath.Join(dst, rel)
		if info.IsDir() {
			return os.MkdirAll(target, 0o755)
		}
		if _, e := os.Stat(target); e == nil {
			return nil // mevcut CoopCampaign dosyasini ezme
		}
		if copyFile(path, target) == nil {
			added++
		}
		return nil
	})
	return added
}

// ensureClientConfig: client/rgl_config.ini yoksa olusturur; varsa grafik ayarlarini bozmadan [Network] satirlarini garantiler
func ensureClientConfig(root string, log func(string)) {
	cfgPath := filepath.Join(root, "Modules", modName, "client", "rgl_config.ini")
	os.MkdirAll(filepath.Dir(cfgPath), 0o755)
	required := [][2]string{
		{"bBreakWarbandCompatibility", "true"},
		{"bHasMultiplayerCampaign", "true"},
		{"iNumPlayersLimit", "250"},
	}
	b, err := os.ReadFile(cfgPath)
	if err != nil {
		var sb strings.Builder
		sb.WriteString("[Network]\r\n")
		for _, kv := range required {
			sb.WriteString(kv[0] + "=" + kv[1] + "\r\n")
		}
		if os.WriteFile(cfgPath, []byte(sb.String()), 0o644) == nil {
			log("[KURULUM] client\\rgl_config.ini varsayilan ag ayarlariyla olusturuldu.")
		}
		return
	}
	t := string(b)
	orig := t
	for _, kv := range required {
		re := regexp.MustCompile(`(?m)^` + regexp.QuoteMeta(kv[0]) + `=.*$`)
		if re.MatchString(t) {
			t = re.ReplaceAllString(t, kv[0]+"="+kv[1])
		} else if idx := strings.Index(t, "[Network]"); idx >= 0 {
			eol := strings.Index(t[idx:], "\n")
			if eol < 0 {
				t += "\r\n" + kv[0] + "=" + kv[1] + "\r\n"
			} else {
				pos := idx + eol + 1
				t = t[:pos] + kv[0] + "=" + kv[1] + "\r\n" + t[pos:]
			}
		} else {
			t = strings.TrimRight(t, "\r\n") + "\r\n[Network]\r\n" + kv[0] + "=" + kv[1] + "\r\n"
		}
	}
	if t != orig {
		_ = os.WriteFile(cfgPath, []byte(t), 0o644)
		log("[KURULUM] client\\rgl_config.ini zorunlu [Network] satirlari dogrulandi.")
	}
}

func sameDir(a, b string) bool {
	aa, _ := filepath.Abs(a)
	bb, _ := filepath.Abs(b)
	return strings.EqualFold(filepath.Clean(aa), filepath.Clean(bb))
}

func copyFile(src, dst string) error {
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	os.MkdirAll(filepath.Dir(dst), 0o755)
	tmp := dst + ".tmp"
	out, err := os.Create(tmp)
	if err != nil {
		return err
	}
	if _, err = io.Copy(out, in); err != nil {
		out.Close()
		os.Remove(tmp)
		return err
	}
	out.Close()
	os.Remove(dst)
	return os.Rename(tmp, dst)
}

func copyTree(src, dst string) {
	filepath.Walk(src, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return nil
		}
		rel, _ := filepath.Rel(src, path)
		if info.IsDir() {
			return os.MkdirAll(filepath.Join(dst, rel), 0o755)
		}
		copyFile(path, filepath.Join(dst, rel))
		return nil
	})
}
