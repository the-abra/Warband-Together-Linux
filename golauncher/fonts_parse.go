package main

import (
	_ "embed"
	"encoding/binary"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
)

// v56b. The letters of the game are one picture and a list. Only the picture of the Chinese game has Chinese signs, so what a
// Chinese player wrote stayed empty for everybody else; and that picture has no ğ, ş or Cyrillic. Both pictures lie in every
// installation. For the language of this player the launcher puts them together and lays the result into the folder of the
// mod, where WSE2 looks first: Data\languages\<code>\font_data.xml and Textures\languages\<code>\font.dds.dds.

//go:embed gb2312.txt
var commonChinese string

// the 3755 signs of the first level of GB 2312: nearly everything that is written

type letter struct{ code, u, v, w, h, pre, up, post int }

type fontSheet struct {
	head    string // the list before its letters
	tail    string
	letters []letter
	has     map[int]bool
	wide    int
	high    int
	picture []byte
}

var fontLetter = regexp.MustCompile(`<character code="(\d+)" page="0" u="(\d+)" v="(\d+)" w="(\d+)" h="(\d+)" preshift="(-?\d+)" yadjust="(-?\d+)" postshift="(-?\d+)" */>`)

var fontHigh = regexp.MustCompile(`height="\d+"`)

func readFont(list, picture string) (*fontSheet, error) {
	data, err := os.ReadFile(list)
	if err != nil {
		return nil, err
	}
	f := &fontSheet{has: map[int]bool{}}
	if f.picture, err = os.ReadFile(picture); err != nil {
		return nil, err
	}
	p := f.picture
	if len(p) < 128 || string(p[:4]) != "DDS " || string(p[84:88]) != "DXT3" {
		return nil, fmt.Errorf("%s: unexpected picture", filepath.Base(picture))
	}
	f.high, f.wide = int(binary.LittleEndian.Uint32(p[12:])), int(binary.LittleEndian.Uint32(p[16:]))
	if f.wide%4 != 0 || f.high%4 != 0 || f.wide > 8192 || f.high > 8192 || len(p) < 128+f.wide*f.high {
		return nil, fmt.Errorf("%s: unexpected size", filepath.Base(picture))
	}
	text := string(data)
	for _, m := range regexp.MustCompile(`<character code="(\d+)"`).FindAllStringSubmatch(text, -1) {
		code, _ := strconv.Atoi(m[1])
		f.has[code] = true
	}
	for _, m := range fontLetter.FindAllStringSubmatch(text, -1) {
		var n [8]int
		for i := range n {
			n[i], _ = strconv.Atoi(m[i+1])
		}
		l := letter{n[0], n[1], n[2], n[3], n[4], n[5], n[6], n[7]}
		if l.w <= f.wide && l.h <= f.high && l.w > l.u && l.h > l.v {
			f.letters = append(f.letters, l)
		}
	}
	end := strings.Index(text, "</FontDetails>")
	if end < 0 || len(f.letters) < 200 {
		return nil, fmt.Errorf("%s: unexpected list", filepath.Base(list))
	}
	f.head, f.tail = strings.TrimRight(text[:end], " \t\r\n"), text[end:]
	return f, nil
}

// shape reads how much of a dot is covered (0..15), from the four bits that DXT3 has for it.
func (f *fontSheet) shape(x, y int) float64 {
	if x < 0 || y < 0 || x >= f.wide || y >= f.high {
		return 0
	}
	at := 128 + (y/4*(f.wide/4)+x/4)*16 + (y%4*4+x%4)/2
	b := f.picture[at]
	if x%2 == 1 {
		b >>= 4
	}
	return float64(b & 15)
}

type fontPlan struct {
	scale      float64 // size of the added letters
	margin     int     // room round a letter that belongs to it: the outline of the western picture
	base, from float64 // height of the line the letters stand on, in the picture and in the other one
	outline    bool
	typed      bool // Chinese signs that stand without spaces
	mips       int
	even       bool // v61b: letters that stand as wide as those of the Chinese picture, see evenCell
}

// The boxes in the Chinese list are three dots smaller on every side than the letters in its picture: the game reads
// and draws three dots more. What was added with its full size stood too high, too small, and with a piece of its
// neighbour beside it (27.12.2026, Turkish text in a Chinese game). x there is 14 dots high and stands one below the
// line, the middle of every letter lies 6 dots behind its beginning, and the next one follows after 18.
const (
	evenInset  = 3
	evenHigh   = 0.53
	evenWide   = 0.56
	evenMost   = 15
	evenFoot   = -1
	evenMiddle = 6
	evenAfter  = 18
)

// ink: the part of the box of a letter in which something is drawn.
func (f *fontSheet) ink(l letter) (u, v, w, h int) {
	u, v = l.w, l.h
	for y := l.v; y < l.h; y++ {
		for x := l.u; x < l.w; x++ {
			if f.shape(x, y) > 7 {
				u, v, w, h = min(u, x), min(v, y), max(w, x+1), max(h, y+1)
			}
		}
	}
	return
}
