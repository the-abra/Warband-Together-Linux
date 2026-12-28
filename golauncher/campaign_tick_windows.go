//go:build windows

package main

import (
	"fmt"
	"os"
	"strconv"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

// INPUT_RECORD: KEY_EVENT_RECORD, with the Win32 union aligned to four bytes.
type consoleKeyEvent struct {
	eventType    uint16
	_            uint16
	down         int32
	repeat       uint16
	virtualKey   uint16
	scanCode     uint16
	character    uint16
	controlState uint32
}

func runCampaignTickerProcess(pid int) error {
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	output, err := hiddenCmd(exe, "--campaign-tick-helper", strconv.Itoa(pid)).CombinedOutput()
	if err != nil {
		return fmt.Errorf("%w: %s", err, strings.TrimSpace(string(output)))
	}
	return nil
}

// The helper and the campaign must be sibling processes created by this launcher.
func campaignConsoleOwned(pid, parent uint32) bool {
	snapshot, err := syscall.CreateToolhelp32Snapshot(syscall.TH32CS_SNAPPROCESS, 0)
	if err != nil {
		return false
	}
	defer syscall.CloseHandle(snapshot)
	var entry syscall.ProcessEntry32
	entry.Size = uint32(unsafe.Sizeof(entry))
	for err = syscall.Process32First(snapshot, &entry); err == nil; err = syscall.Process32Next(snapshot, &entry) {
		if entry.ProcessID == pid {
			name := syscall.UTF16ToString(entry.ExeFile[:])
			return entry.ParentProcessID == parent && (strings.EqualFold(name, serverExe) || strings.EqualFold(name, patchedServerExe))
		}
	}
	return false
}

func campaignTickHelper(pid uint32) error {
	parent := uint32(os.Getppid())
	campaign, err := syscall.OpenProcess(syscall.SYNCHRONIZE, false, pid)
	if err != nil {
		return err
	}
	defer syscall.CloseHandle(campaign)
	if parent == 0 || !campaignConsoleOwned(pid, parent) {
		return fmt.Errorf("campaign console is not owned by the launcher")
	}
	launcher, err := syscall.OpenProcess(syscall.SYNCHRONIZE, false, parent)
	if err != nil {
		return err
	}
	defer syscall.CloseHandle(launcher)

	attach := k32Job.NewProc("AttachConsole")
	detach := k32Job.NewProc("FreeConsole")
	// This hidden helper has no console of its own; only attach to the owned process.
	detach.Call()
	if ok, _, err := attach.Call(uintptr(pid)); ok == 0 {
		return fmt.Errorf("attach campaign console: %w", err)
	}
	defer detach.Call()
	inputName, _ := syscall.UTF16PtrFromString("CONIN$")
	input, err := syscall.CreateFile(inputName, syscall.GENERIC_READ|syscall.GENERIC_WRITE, syscall.FILE_SHARE_READ|syscall.FILE_SHARE_WRITE, nil, syscall.OPEN_EXISTING, 0, 0)
	if err != nil {
		return fmt.Errorf("open campaign console input: %w", err)
	}
	defer syscall.CloseHandle(input)
	peek := k32Job.NewProc("PeekConsoleInputW")
	write := k32Job.NewProc("WriteConsoleInputW")
	mapKey := syscall.NewLazyDLL("user32.dll").NewProc("MapVirtualKeyW")
	command := func(text string) (events []consoleKeyEvent) {
		for _, ch := range text + "\r" {
			key := uint16(ch)
			if key >= 'a' && key <= 'z' {
				key -= 'a' - 'A'
			}
			scan, _, _ := mapKey.Call(uintptr(key), 0)
			events = append(events, consoleKeyEvent{eventType: 1, down: 1, repeat: 1, virtualKey: key, scanCode: uint16(scan), character: uint16(ch)},
				consoleKeyEvent{eventType: 1, repeat: 1, virtualKey: key, scanCode: uint16(scan), character: uint16(ch)})
		}
		return events
	}
	tick, save, pause, resume := command("w"), command("wsave"), command("wpause"), command("wresume")
	request := saveRequestFile(int(pid))
	pauseReq := pauseRequestFile(int(pid))
	resumeReq := resumeRequestFile(int(pid))
	os.Remove(request) // of an older process with the same number
	os.Remove(pauseReq)
	os.Remove(resumeReq)
	// A ticker drops the beats it missed, so a late round is never followed by a burst of commands.
	pace := time.NewTicker(25 * time.Millisecond)
	defer pace.Stop()
	for {
		<-pace.C
		status, err := syscall.WaitForSingleObject(campaign, 0)
		if err != nil {
			return err
		}
		if status != syscall.WAIT_TIMEOUT {
			return nil
		}
		status, err = syscall.WaitForSingleObject(launcher, 0)
		if err != nil {
			return err
		}
		if status != syscall.WAIT_TIMEOUT {
			return nil
		}

		// Do not queue another command while WSE2 is still processing input.
		var pending [32]consoleKeyEvent
		var count uint32
		if ok, _, err := peek.Call(uintptr(input), uintptr(unsafe.Pointer(&pending[0])), uintptr(len(pending)), uintptr(unsafe.Pointer(&count))); ok == 0 {
			return fmt.Errorf("peek campaign console: %w", err)
		}
		busy := false
		for _, event := range pending[:count] {
			if event.eventType == 1 && event.down != 0 {
				busy = true
				break
			}
		}
		if busy {
			continue
		}
		events := tick
		if os.Remove(request) == nil {
			events = save
		} else if os.Remove(pauseReq) == nil {
			events = pause
		} else if os.Remove(resumeReq) == nil {
			events = resume
		}
		var written uint32
		if ok, _, err := write.Call(uintptr(input), uintptr(unsafe.Pointer(&events[0])), uintptr(len(events)), uintptr(unsafe.Pointer(&written))); ok == 0 {
			return fmt.Errorf("write campaign console: %w", err)
		}
		if written != uint32(len(events)) {
			return fmt.Errorf("incomplete campaign console command")
		}
	}
}
