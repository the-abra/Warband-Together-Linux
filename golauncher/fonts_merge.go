package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"math"
	"path/filepath"
	"sort"
	"strings"
)

func nextPow2(n int) int {
	p := 64
	for p < n {
		p *= 2
	}
	return p
}

// addLetters draws the letters of other that f does not have below the picture of f.
func (f *fontSheet) addLetters(other *fontSheet, plan fontPlan, wanted func(int) bool) (list string, picture []byte, added int) {
	type box struct {
		letter
		x, y, w, h int
	}
	var boxes []box
	for _, l := range other.letters {
		if f.has[l.code] || !wanted(l.code) {
			continue
		}
		grow := func(n int) int { return int(math.Ceil(float64(n)*plan.scale)) + 2*plan.margin }
		if plan.even {
			u, v, w, h := other.ink(l)
			if w <= u || h <= v {
				continue
			}
			l.pre, l.up = 0, l.up-(v-l.v) // from here on the box is what is drawn
			l.u, l.v, l.w, l.h = u, v, w, h
			wide := min(int(math.Round(float64(w-u)*evenWide)), evenMost)
			boxes = append(boxes, box{letter: l, w: max(wide, 2*evenInset+1), h: max(int(math.Round(float64(h-v)*evenHigh)), 2*evenInset+1)})
			continue
		}
		boxes = append(boxes, box{letter: l, w: grow(l.w - l.u), h: grow(l.h - l.v)})
	}
	sort.SliceStable(boxes, func(i, j int) bool { return boxes[i].h > boxes[j].h })
	gap := 2
	if plan.even {
		gap = 4
	}
	x, y, row := gap, f.high+gap, 0
	for i := range boxes {
		if x+boxes[i].w+gap > f.wide {
			x, y, row = gap, y+row+gap, 0
		}
		boxes[i].x, boxes[i].y = x, y
		x, row = x+boxes[i].w+gap, max(row, boxes[i].h)
	}
	// D3D9 under Wine/Proton DXVK requires power-of-two heights for mipmapped DXT3 textures.
	high := nextPow2(y + row)
	if len(boxes) == 0 || high > 8192 {
		return "", nil, 0
	}
	// dots of the new part: how much is covered, and how dark (the outline)
	rows := high - f.high
	alpha, light := make([]uint8, f.wide*rows), bytes.Repeat([]byte{255}, f.wide*rows)
	var out strings.Builder
	out.WriteString(fontHigh.ReplaceAllString(f.head, fmt.Sprintf(`height="%d"`, high)))
	for _, b := range boxes {
		top := b.y - f.high
		if plan.even {
			sx, sy := float64(b.letter.w-b.u)/float64(b.w), float64(b.letter.h-b.v)/float64(b.h)
			left, high := 0.0, 0.0
			if float64(b.letter.w-b.u)*evenWide < float64(b.w)-0.5 { // a dot stays a dot
				sx = 1 / evenWide
				left = (float64(b.w) - float64(b.letter.w-b.u)/sx) / 2
			}
			if float64(b.letter.h-b.v)*evenHigh < float64(b.h)-0.5 {
				sy = 1 / evenHigh
				high = (float64(b.h) - float64(b.letter.h-b.v)/sy) / 2
			}
			for j := 0; j < b.h; j++ {
				for i := 0; i < b.w; i++ {
					value := other.sampleBoth(float64(b.u)+(float64(i)+0.5-left)*sx, float64(b.v)+(float64(j)+0.5-high)*sy, sx, sy, b.letter)
					alpha[(top+j)*f.wide+b.x+i] = uint8(math.Round(value))
				}
			}
			up := int(math.Round(float64(b.up+1)*evenHigh+evenFoot+high)) - evenInset
			fmt.Fprintf(&out, "\r\n    <character code=\"%d\" page=\"0\" u=\"%d\" v=\"%d\" w=\"%d\" h=\"%d\" preshift=\"%d\" yadjust=\"%d\" postshift=\"%d\" />",
				b.code, b.x+evenInset, b.y+evenInset, b.x+b.w-evenInset, b.y+b.h-evenInset, evenMiddle-b.w/2+evenInset, up, evenAfter)
			continue
		}
		for j := 0; j < b.h; j++ {
			for i := 0; i < b.w; i++ {
				value := other.sample(float64(b.u)+(float64(i-plan.margin)+0.5)/plan.scale, float64(b.v)+(float64(j-plan.margin)+0.5)/plan.scale, 1/plan.scale, b.letter)
				alpha[(top+j)*f.wide+b.x+i] = uint8(math.Round(value))
			}
		}
		if plan.outline {
			r := plan.margin
			for j := 0; j < b.h; j++ {
				for i := 0; i < b.w; i++ {
					if alpha[(top+j)*f.wide+b.x+i] < 6 {
						continue
					}
					for dy := -r; dy <= r; dy++ {
						for dx := -r; dx <= r; dx++ {
							if dx*dx+dy*dy <= r*r && j+dy >= 0 && j+dy < b.h && i+dx >= 0 && i+dx < b.w {
								light[(top+j+dy)*f.wide+b.x+i+dx] = 73
							}
						}
					}
				}
			}
		}
		n := func(v int, add float64) int { return int(math.Round(float64(v)*plan.scale + add)) }
		m := float64(plan.margin)
		after := b.post
		if plan.typed { // the texts of the Chinese game have a space after every sign, what a player types has none
			after = max(after, b.pre+b.letter.w-b.u+3)
		}
		up := int(math.Round((float64(b.up)-plan.from)*plan.scale + plan.base + m))
		fmt.Fprintf(&out, "\r\n    <character code=\"%d\" page=\"0\" u=\"%d\" v=\"%d\" w=\"%d\" h=\"%d\" preshift=\"%d\" yadjust=\"%d\" postshift=\"%d\" />",
			b.code, b.x, b.y, b.x+b.w, b.y+b.h, n(b.pre, -m), up, n(after, 0))
	}
	out.WriteString("\r\n" + f.tail)

	head := append([]byte(nil), f.picture[:128]...)
	binary.LittleEndian.PutUint32(head[12:], uint32(high))
	binary.LittleEndian.PutUint32(head[20:], uint32(f.wide*high))
	var body []byte
	oldAt, w, h, r := 128, f.wide, f.high, rows
	levels := 0
	for levels < plan.mips {
		old := w * h // every block of the picture as it was
		body = append(append(body, f.picture[oldAt:oldAt+old]...), encodeDXT3(alpha, light, w, r)...)
		levels++
		oldAt, w, h, r = oldAt+old, w/2, h/2, r/2
		if w%4 != 0 || h%4 != 0 || r%4 != 0 || h == 0 || oldAt+w*h > len(f.picture) {
			break
		}
		alpha, light = halve(alpha, w*2, r*2), halve(light, w*2, r*2)
	}
	binary.LittleEndian.PutUint32(head[28:], 0)
	flags, caps := binary.LittleEndian.Uint32(head[8:])&^0x20000, binary.LittleEndian.Uint32(head[108:])&^0x400008
	if levels > 1 {
		binary.LittleEndian.PutUint32(head[28:], uint32(levels))
		flags, caps = flags|0x20000, caps|0x400008
	}
	binary.LittleEndian.PutUint32(head[8:], flags)
	binary.LittleEndian.PutUint32(head[108:], caps)
	return out.String(), append(head, body...), len(boxes)
}

// sampleBoth: the covering of the part that one dot of the new letter stands for.
func (f *fontSheet) sampleBoth(x, y, sx, sy float64, l letter) float64 {
	sum := 0.0
	for j := 0; j < 4; j++ {
		for i := 0; i < 4; i++ {
			a, b := int(math.Floor(x+(float64(i)-1.5)/4*sx)), int(math.Floor(y+(float64(j)-1.5)/4*sy))
			if a >= l.u && b >= l.v && a < l.w && b < l.h {
				sum += f.shape(a, b)
			}
		}
	}
	return sum / 16
}

// sample: the covering at a place, over an area when the letter gets smaller. Nothing of the neighbours.
func (f *fontSheet) sample(x, y, step float64, l letter) float64 {
	at := func(i, j int) float64 {
		if i < l.u || j < l.v || i >= l.w || j >= l.h {
			return 0
		}
		return f.shape(i, j)
	}
	if step > 1 {
		sum, n := 0.0, 0
		for j := int(math.Floor(y - step/2)); float64(j) < y+step/2; j++ {
			for i := int(math.Floor(x - step/2)); float64(i) < x+step/2; i++ {
				sum += at(i, j)
				n++
			}
		}
		return sum / float64(max(n, 1))
	}
	x, y = x-0.5, y-0.5
	i, j := int(math.Floor(x)), int(math.Floor(y))
	a, b := x-float64(i), y-float64(j)
	return (at(i, j)*(1-a)+at(i+1, j)*a)*(1-b) + (at(i, j+1)*(1-a)+at(i+1, j+1)*a)*b
}

func halve(dots []uint8, w, h int) []uint8 {
	out := make([]uint8, w/2*(h/2))
	for y := 0; y < h/2; y++ {
		for x := 0; x < w/2; x++ {
			sum := int(dots[2*y*w+2*x]) + int(dots[2*y*w+2*x+1]) + int(dots[(2*y+1)*w+2*x]) + int(dots[(2*y+1)*w+2*x+1])
			out[y*(w/2)+x] = uint8((sum + 2) / 4)
		}
	}
	return out
}

func encodeDXT3(alpha, light []uint8, w, h int) []byte {
	gray := func(v uint8) uint16 { return uint16(v>>3)<<11 | uint16(v>>2)<<5 | uint16(v>>3) }
	out := make([]byte, 0, w*h)
	for by := 0; by < h; by += 4 {
		for bx := 0; bx < w; bx += 4 {
			var block [16]byte
			low, high := uint8(255), uint8(0)
			for i := 0; i < 16; i++ {
				at := (by+i/4)*w + bx + i%4
				block[i/2] |= alpha[at] & 15 << (i % 2 * 4)
				low, high = min(low, light[at]), max(high, light[at])
			}
			a, b := gray(high), gray(low)
			binary.LittleEndian.PutUint16(block[8:], a)
			binary.LittleEndian.PutUint16(block[10:], b)
			if a > b {
				var pick uint32
				for i := 0; i < 16; i++ {
					t := int(high-light[(by+i/4)*w+bx+i%4]) * 3 / max(int(high-low), 1)
					pick |= [4]uint32{0, 2, 3, 1}[t] << (2 * i)
				}
				binary.LittleEndian.PutUint32(block[12:], pick)
			}
			out = append(out, block[:]...)
		}
	}
	return out
}

func fontFiles(root, lang string) (list, picture string) {
	mod := filepath.Join(root, "Modules", modName)
	return filepath.Join(mod, "Data", "languages", lang, "font_data.xml"), filepath.Join(mod, "Textures", "languages", lang, "font.dds.dds")
}
