package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// writeFont makes the letters for one language. Without them the game draws with its own, as before.
func writeFont(root, lang string, log func(string)) {
	if root == "" {
		return
	}
	// Under Proton/Wine DXVK, skipping font merge for Western/Turkish/Cyrillic languages
	// keeps Warband's crisp native 2048x1024 POT font (which already includes TR glyphs).
	if os.Getenv("COOP_SKIP_FONT_MERGE") == "1" ||
		(lang != "cns" && (os.Getenv("STEAM_COMPAT_DATA_PATH") != "" || os.Getenv("WINEPREFIX") != "")) {
		list, picture := fontFiles(root, lang)
		_ = os.Remove(list)
		_ = os.Remove(picture)
		return
	}
	west := []string{filepath.Join(root, "Data", "font_data.xml"), filepath.Join(root, "Textures", "font.dds")}
	china := []string{filepath.Join(root, "Data", "languages", "cns", "font_data.xml"), filepath.Join(root, "Textures", "languages", "cns", "font.dds")}
	list, picture := fontFiles(root, lang)
	stamp := "<!-- " + strings.Replace(filesStamp(append(append([]string{}, west...), china...)), "#v1", "#font4", 1) + " -->"
	if old, err := os.ReadFile(list); err == nil && strings.HasSuffix(strings.TrimSpace(string(old)), stamp) {
		if st, err := os.Stat(picture); err == nil && st.Size() > 1<<20 {
			return
		}
	}
	a, err := readFont(west[0], west[1])
	var b *fontSheet
	if err == nil {
		b, err = readFont(china[0], china[1])
	}
	if err != nil {
		log(fmt.Sprintf("[DIL] Yazi tipi birlestirilmedi: %v", err))
		return
	}
	common := map[int]bool{}
	for _, r := range commonChinese {
		common[int(r)] = true
	}
	plan, wanted := fontPlan{scale: 1.6, margin: 5, base: 0, from: 2, outline: true, typed: true, mips: 7}, func(c int) bool { return c < 0x4e00 || c > 0x9fff || common[c] }
	if lang == "cns" {
		a, b = b, a
		plan, wanted = fontPlan{mips: 1, even: true}, func(int) bool { return true }
	}
	text, dds, added := a.addLetters(b, plan, wanted)
	if added == 0 {
		return
	}
	// The list last: without a picture that fits it must not be read.
	os.Remove(list)
	for _, path := range []string{picture, list} {
		if err = os.MkdirAll(filepath.Dir(path), 0o755); err == nil {
			data := dds
			if path == list {
				data = []byte(strings.TrimRight(text, "\r\n ") + "\r\n" + stamp + "\r\n")
			}
			err = writeFileAtomic(path, data)
		}
		if err != nil {
			os.Remove(list)
			os.Remove(picture)
			log(fmt.Sprintf("[DIL] Yazi tipi yazilamadi: %v", err))
			return
		}
	}
	log(fmt.Sprintf("[DIL] Yazi tipine %d harf eklendi (%s).", added, lang))
}
