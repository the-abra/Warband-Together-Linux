package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

// playSession is one hosted or joined world. The last ones are kept on disk, so a report can
// still be taken after the launcher was closed and opened again.
type playSession struct {
	Role  string    `json:"role"`
	Start time.Time `json:"start"`
	End   time.Time `json:"end"`
}

const (
	sessionsKept = 10
	sessionGap   = 10 * time.Minute // a failed rejoin must not hide the session that broke before it
	logTail      = 600 << 10        // per log file in a report
	repeatLimit  = 30
)

func sessionFile() string { return filepath.Join(settingsDir(), "sessions.json") }

func (a *App) loadSessions() {
	b, err := os.ReadFile(sessionFile())
	if err != nil || json.Unmarshal(b, &a.sessions) != nil {
		a.sessions = nil
		return
	}
	if n := len(a.sessions); n > 0 && a.sessions[n-1].End.IsZero() { // the launcher was killed
		a.sessions[n-1].End = time.Now()
		if st, err := os.Stat(filepath.Join(settingsDir(), "launcher.log")); err == nil {
			a.sessions[n-1].End = st.ModTime()
		}
	}
}

func (a *App) saveSessionsLocked() {
	if len(a.sessions) > sessionsKept {
		a.sessions = a.sessions[len(a.sessions)-sessionsKept:]
	}
	if b, err := json.MarshalIndent(a.sessions, "", "  "); err == nil {
		os.MkdirAll(settingsDir(), 0o755)
		_ = os.WriteFile(sessionFile(), b, 0o644)
	}
}

func (a *App) beginSession(role string) {
	a.mu.Lock()
	a.metricStart = time.Now()
	a.metricAttempt = newDiagnosticID()
	a.metricRun = a.metricAttempt
	a.metricGame = 0
	a.sessions = append(a.sessions, playSession{Role: role, Start: a.metricStart})
	a.saveSessionsLocked()
	direct := a.settings.Direct
	a.mu.Unlock()
	a.logf("[OTURUM] Basladi (%s)", role)
	a.connectionMetric("session_start", 0, 0)
	code := 0
	if direct {
		code = 1
	}
	a.connectionMetric("route_preference", 0, code)
}

func (a *App) endSession(role string) {
	a.mu.Lock()
	n := len(a.sessions)
	open := n > 0 && a.sessions[n-1].Role == role && a.sessions[n-1].End.IsZero()
	if open {
		a.sessions[n-1].End = time.Now()
		a.saveSessionsLocked()
	}
	a.mu.Unlock()
	if open {
		a.logf("[OTURUM] Bitti (%s)", role)
	}
}

// reportWindow covers the last session, plus earlier ones that ended just before it began.
func reportWindow(sessions []playSession, now time.Time) (from, to time.Time, ok bool) {
	i := len(sessions) - 1
	if i < 0 {
		return
	}
	from, to = sessions[i].Start, sessions[i].End
	if to.IsZero() {
		to = now
	}
	for ; i > 0 && from.Sub(sessions[i-1].End) < sessionGap; i-- {
		from = sessions[i-1].Start
	}
	return from, to, true
}

var (
	logClock = regexp.MustCompile(`^(\d\d):(\d\d):(\d\d) - `)
	logKeep  = regexp.MustCompile(`(?i)\[COOP|SCRIPT ERROR|EXCEPTION|^\S+ - - |dumping|commit size|working set|available size|savegame failed|starting map|creating game|launching game|exiting game|closing log|connect|timed out|timeout|lua error|lua:`)
	logDrop  = regexp.MustCompile(`(?i)set_pass|password|token|secret|WARNING: Duplicate`)
	logNoisy = regexp.MustCompile(`SCRIPT ERROR|^\S+ - - `)
	digits   = regexp.MustCompile(`\d+`)

	maskIP    = regexp.MustCompile(`\b\d{1,3}(?:\.\d{1,3}){3}\b`)
	maskSteam = regexp.MustCompile(`\b7656\d{13}\b`)
	maskUID   = regexp.MustCompile(`(?i)\buid[ =:_]*\d+`)
	maskHome  = regexp.MustCompile(`(?i)[A-Z]:\\Users\\[^\\"\r\n]+`)
	// Where the servers write who somebody is. Since v46 this is the name of his character, not that of his account.
	findNames = []*regexp.Regexp{
		regexp.MustCompile(`KATILDI: .*?\bad=(.+?), uid[ =]`),
		regexp.MustCompile(`\[COOP\]   -> #\d+ (.+?) \[ip=`),
		regexp.MustCompile(`oyuncu #\d+ \((.+?), uid=`),
		regexp.MustCompile(`player[_ ]no=\d+ \((.+?)\)`),
		regexp.MustCompile(`KARAKTER: .*?\) ad=(.+?) gecerli=`),
		regexp.MustCompile(`Oyuncu dogdu: #\d+ \((.+?)\) taraf=`),
		regexp.MustCompile(`ARENA DUELLO: (.+?) - (.+?) silah=`),
		regexp.MustCompile(`KICK[_ ]LISTE[_ ]ZAMAN[_ ]ASIMI: (.+?) \(uid=`),
	}
)

// masker replaces everything that identifies a person. The same player keeps the same label.
type masker struct {
	root  string
	names []string
	steam map[string]string
}

func (m *masker) addName(name string) {
	name = strings.TrimSpace(name)
	for _, known := range m.names {
		if known == name {
			return
		}
	}
	if len([]rune(name)) >= 2 {
		m.names = append(m.names, name)
	}
}

func (m *masker) learn(data []byte) {
	for _, form := range findNames {
		for _, found := range form.FindAllSubmatch(data, -1) {
			for _, name := range found[1:] {
				m.addName(string(name))
			}
		}
	}
}

func replaceWord(s, word, with string) string {
	var out strings.Builder
	letter := func(b byte) bool {
		return b == '_' || b >= '0' && b <= '9' || b >= 'a' && b <= 'z' || b >= 'A' && b <= 'Z' || b >= 0x80
	}
	for {
		i := strings.Index(s, word)
		if i < 0 {
			out.WriteString(s)
			return out.String()
		}
		end := i + len(word)
		out.WriteString(s[:i])
		if i > 0 && letter(s[i-1]) && letter(word[0]) || end < len(s) && letter(s[end]) && letter(word[len(word)-1]) {
			out.WriteString(word)
		} else {
			out.WriteString(with)
		}
		s = s[end:]
	}
}

func (m *masker) clean(line string) string {
	order := make([]int, len(m.names))
	for i := range order {
		order[i] = i
	}
	sort.Slice(order, func(a, b int) bool { return len(m.names[order[a]]) > len(m.names[order[b]]) })
	for _, i := range order {
		line = replaceWord(line, m.names[i], fmt.Sprintf("Oyuncu%d", i+1))
	}
	line = maskSteam.ReplaceAllStringFunc(line, func(id string) string {
		if m.steam == nil {
			m.steam = map[string]string{}
		}
		if m.steam[id] == "" {
			m.steam[id] = fmt.Sprintf("Steam%d", len(m.steam)+1)
		}
		return m.steam[id]
	})
	line = maskIP.ReplaceAllStringFunc(line, func(ip string) string {
		if ip == "127.0.0.1" || ip == "1.1.5.8" {
			return ip
		}
		return "IP"
	})
	line = maskUID.ReplaceAllString(line, "uid=gizli")
	if m.root != "" {
		line = strings.ReplaceAll(line, m.root, "<Warband>")
	}
	return maskHome.ReplaceAllString(line, "<kullanici>")
}
