package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"
)

func TestVoiceFileOfTheSceneServer(t *testing.T) {
	number, bodies, ok := parseVoiceFile([]byte("V1 7 12\r\n8421377 -120 5000 33 270 1\r\n5 0 0 0 0 0\r\nEND\r\n"))
	if b := bodies[8421377]; !ok || number != 7 || len(bodies) != 2 || b.scene != 12 || b.x != -1.2 || b.y != 50 || b.turn != 270 || !b.alive || bodies[5].alive {
		t.Fatal(number, bodies, ok)
	}
	for _, half := range []string{"", "V1", "V1 7 1\n5 0 0 0 0 0\n", "V1 7 1\n5 0 0\nEND\n", "V2 7 1\nEND\n", "V1 x 1\nEND\n", "V1 7\nEND\n", "V1 7 0\nEND\n"} {
		if _, _, ok := parseVoiceFile([]byte(half)); ok {
			t.Errorf("%q", half)
		}
	}
	dir := t.TempDir()
	old := filepath.Join(dir, "coop_voice_3.txt")
	os.WriteFile(old, []byte("V1 1\nEND\n"), 0o644)
	h := newVoiceHub(dir, nil, nil, nil, nil)
	if _, err := os.Stat(old); err == nil {
		t.Fatal("the file of an older world")
	}
	if _, err := os.Stat(filepath.Join(dir, voiceOnFile)); err != nil {
		t.Fatal("the scene servers do not hear of it")
	}
	h.close()
	if _, err := os.Stat(filepath.Join(dir, voiceOnFile)); err == nil {
		t.Fatal("still on")
	}
}

func TestVoiceTestOfOnePC(t *testing.T) {
	mic, out := &testVoice{says: 7000}, &testOut{}
	e := newVoiceEngine(mic, func() voiceOut { return out }, func(string, int) bool { return false })
	now := time.Unix(50, 0)
	run := func(d time.Duration) {
		for end := now.Add(d); now.Before(end); now = now.Add(10 * time.Millisecond) {
			out.room = 1
			e.step(now, 0)
		}
	}
	e.startTest(now) // without a world and with the voice turned off
	run(time.Second)
	if !mic.open || e.view(now).Test != "rec" {
		t.Fatal("not recording")
	}
	run(2500 * time.Millisecond)
	if mic.open || e.view(now).Test != "play" {
		t.Fatal("not playing")
	}
	run(4 * time.Second)
	if v := e.view(now); v.Test != "" || v.Result != "ok" || loudest(out.left) != 7000 {
		t.Fatalf("%+v %d", v, loudest(out.left))
	}
	run(6 * time.Second)
	if !out.closed || e.busy() {
		t.Fatal("the loudspeaker stays open")
	}
	mic.silent = true
	e.startTest(now)
	run(5 * time.Second)
	if v := e.view(now); v.Result != "silent" {
		t.Fatalf("%+v", v)
	}
	mic.noDevice = true
	e.startTest(now)
	run(time.Second)
	if v := e.view(now); !v.NoMic || v.Test != "" {
		t.Fatalf("%+v", v)
	}
}

func TestVoiceNumberInTheSettingsOfTheGame(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "Modules", modName, "client", "rgl_config.ini")
	os.MkdirAll(filepath.Dir(path), 0o755)
	os.WriteFile(path, []byte("[General]\r\na=1\r\n[Coop]\r\nnative_orders=1\r\n"), 0o644)
	for _, n := range []int{44, 45} {
		if err := setClientHostKey(root, 7); err != nil {
			t.Fatal(err)
		}
		if err := setClientNumber(root, "voice_key", n); err != nil {
			t.Fatal(err)
		}
	}
	got, _ := os.ReadFile(path)
	want := "[General]\r\na=1\r\n[Coop]\r\nvoice_key=45\r\nhost_key=7\r\nnative_orders=1\r\n"
	if string(got) != want {
		t.Fatalf("%q", got)
	}
}

type voiceSim struct {
	simulatedSteam
	*testVoice
}

func (s voiceSim) NameOf(user uint64) string { return fmt.Sprint("P", user) }

// The loops of two real launchers with a real tunnel between them: the guest talks, the host hears him, and the other way.
func TestVoiceThroughTheTunnelOfTwoLaunchers(t *testing.T) {
	t.Setenv("APPDATA", t.TempDir())
	link := newSimulatedLink()
	game := exec.Command("sleep", "60")
	if err := game.Start(); err != nil {
		t.Skip(err)
	}
	defer game.Process.Kill()
	root := t.TempDir()
	dir := filepath.Join(root, "WSE", modName)
	os.MkdirAll(dir, 0o755)
	type side struct {
		app  *App
		mic  *testVoice
		down atomic.Bool
		out  *testOut
	}
	sides := [2]*side{{mic: &testVoice{says: 3000}, out: &testOut{room: 1 << 30}}, {mic: &testVoice{says: 5000}, out: &testOut{room: 1 << 30}}}
	for i, s := range sides {
		steam := voiceSim{simulatedSteam{id: uint64(i + 1), link: link}, s.mic}
		s.app = &App{root: root, steam: steam, stopPoll: make(chan struct{}), voiceNumber: uint32(501 + i), gameCmd: &procHandle{cmd: game, done: make(chan struct{})}}
		s.app.settings.Voice = true
		s.app.voice = newVoiceEngine(steam, func() voiceOut { return s.out }, func(_ string, pid int) bool { return pid == game.Process.Pid && s.down.Load() })
		s.app.voice.configure(true, voiceKeyFirst, 100, false)
	}
	quiet := func(string) {}
	ht := NewHostTunnel(sides[0].app.steam, 0, "", nil, quiet)
	ht.Start()
	defer ht.Stop()
	ct := NewClientTunnel(sides[1].app.steam, 1, 0, "", nil, quiet)
	if _, err := ct.ConnectAndStart(5 * time.Second); err != nil {
		t.Fatal(err)
	}
	defer ct.Stop()
	sides[0].app.hostTun, sides[1].app.clientTun = ht, ct
	for _, s := range sides {
		ended := make(chan struct{})
		go func() { s.app.voiceLoop(); close(ended) }()
		defer func() { close(s.app.stopPoll); <-ended }()
	}
	stop := make(chan struct{})
	defer close(stop)
	go func() {
		for n := 1; ; n++ {
			select {
			case <-stop:
				return
			case <-time.After(250 * time.Millisecond):
				if _, err := os.Stat(filepath.Join(dir, voiceOnFile)); err == nil {
					os.WriteFile(filepath.Join(dir, "coop_voice_4.txt"), []byte(fmt.Sprintf("V1 %d 9\n501 0 0 0 0 1\n502 100 0 0 0 1\nEND\n", n)), 0o644)
				}
			}
		}
	}()
	until := func(what string, ok func() bool) {
		t.Helper()
		for end := time.Now().Add(8 * time.Second); time.Now().Before(end); time.Sleep(20 * time.Millisecond) {
			if ok() {
				return
			}
		}
		t.Fatal(what)
	}
	view := func(i int) voiceView { return sides[i].app.voice.view(time.Now()) }
	until("nobody is in the scene", func() bool { return view(0).Scene && view(1).Scene && view(0).Hearers == 1 && view(1).Hearers == 1 })
	for i := range sides {
		sides[i].down.Store(true)
		until("the key does nothing", func() bool { return view(i).Mic })
		sides[i].down.Store(false)
		until(fmt.Sprint("he is not heard ", i), func() bool { p := view(1 - i).People; return len(p) == 1 && p[0].Talking })
	}
	sides[0].app.SetVoice(false, "vk36:Home", 80, true) // the host turns it off: for everybody
	until("the guest still thinks there is voice", func() bool { return !view(1).Scene })
	if _, err := os.Stat(filepath.Join(dir, voiceOnFile)); err == nil {
		t.Fatal("the scene servers go on writing")
	}
	if s := loadSettings(root); s.Voice || s.VoiceKey != "vk36:Home" || !s.VoiceHold || s.VoiceVolume != 80 {
		t.Fatalf("%+v", s)
	}
}

func TestVoiceHoldToTalkAndEveryKey(t *testing.T) {
	w := newVoiceWorld(t, 2)
	w.people[1].e.configure(true, "vk84:T", 100, true)
	w.where = map[uint64]string{0: "0:0 0 0 0 1", 1: "0:100 0 0 0 1"}
	w.run(time.Second)
	if w.people[1].mic.starts != 0 {
		t.Fatal("open without the key")
	}
	w.people[1].down = true
	if l, r := w.listen(0, time.Second); l+r == 0 || !w.people[1].mic.open {
		t.Fatal("not heard while he holds it")
	}
	w.people[1].down = false
	w.run(time.Second)
	if l, r := w.listen(0, time.Second); l+r != 0 || w.people[1].mic.open {
		t.Fatal("still open")
	}
	w.people[1].down = true // held through the door into the next scene and through a test
	w.run(time.Second)
	w.people[1].e.startTest(w.now)
	w.run(500 * time.Millisecond)
	if l, r := w.listen(0, 2*time.Second); l+r != 0 {
		t.Fatal("the test is heard")
	}
	for key, want := range map[string]int{"vk122:F11": 122, "vk5:Mouse 4": 5, "vk186:\u015f": 186, "vk1:x": 0, "vk2:x": 0, "vk13:Enter": 0, "vk27:Esc": 0,
		"vk91:Win": 0, "vk999:x": 0, "vk-5:x": 0, "f11": 0, "": 0, "vk65": 0, "vk65:\n": 0, "vk65:12345678901234567": 0} {
		if got := voiceKeyCode(key); got != want {
			t.Errorf("%q: %d", key, got)
		}
	}
	e := w.people[0].e
	e.configure(true, "nonsense", 100, false)
	if e.view(w.now).Key != voiceKeyFirst {
		t.Fatal("a wrong key is taken")
	}
}
