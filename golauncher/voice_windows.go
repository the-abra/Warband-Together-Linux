//go:build windows

package main

import (
	"syscall"
	"unsafe"
)

var (
	voiceUser32 = syscall.NewLazyDLL("user32.dll")
	voiceKeyNow = voiceUser32.NewProc("GetAsyncKeyState")
	voiceFront  = voiceUser32.NewProc("GetForegroundWindow")
	voiceOwner  = voiceUser32.NewProc("GetWindowThreadProcessId")

	winmm            = syscall.NewLazyDLL("winmm.dll")
	waveOutOpen      = winmm.NewProc("waveOutOpen")
	waveOutPrepare   = winmm.NewProc("waveOutPrepareHeader")
	waveOutUnprepare = winmm.NewProc("waveOutUnprepareHeader")
	waveOutWrite     = winmm.NewProc("waveOutWrite")
	waveOutReset     = winmm.NewProc("waveOutReset")
	waveOutClose     = winmm.NewProc("waveOutClose")
	virtualAlloc     = syscall.NewLazyDLL("kernel32.dll").NewProc("VirtualAlloc")
	virtualFree      = syscall.NewLazyDLL("kernel32.dll").NewProc("VirtualFree")
)

func voiceKeyDown(key string) bool {
	code := voiceKeyCode(key)
	if code == 0 {
		return false
	}
	r, _, _ := voiceKeyNow.Call(uintptr(code))
	return r&0x8000 != 0
}

func voiceInFront(process int) bool {
	window, _, _ := voiceFront.Call()
	if window == 0 {
		return false
	}
	var owner uint32
	voiceOwner.Call(window, uintptr(unsafe.Pointer(&owner)))
	return process > 0 && int(owner) == process
}

type waveFormat struct {
	tag, channels       uint16
	perSecond, bytes    uint32
	align, bits, extras uint16
}

type waveHeader struct {
	data     uintptr
	length   uint32
	recorded uint32
	user     uintptr
	flags    uint32
	loops    uint32
	next     uintptr
	reserved uintptr
}

const (
	waveBuffers     = 5 // of 20 ms
	waveBytes       = voiceFrame * 4
	waveHeaderSpace = 64
	waveDone        = 1
	waveMapper      = 0xFFFFFFFF
)

// winVoiceOut plays through the default device of Windows. Its buffers lie outside of the memory of Go, because Windows
// reads and writes them after the call has returned.
type winVoiceOut struct {
	device  uintptr
	memory  uintptr
	writing [waveBuffers]bool
	next    int
}

func openVoiceOut() voiceOut {
	if winmm.Load() != nil {
		return nil
	}
	o := &winVoiceOut{}
	format := waveFormat{tag: 1, channels: 2, perSecond: voiceRate, bytes: voiceRate * 4, align: 4, bits: 16}
	if r, _, _ := waveOutOpen.Call(uintptr(unsafe.Pointer(&o.device)), waveMapper, uintptr(unsafe.Pointer(&format)), 0, 0, 0); r != 0 || o.device == 0 {
		return nil
	}
	o.memory, _, _ = virtualAlloc.Call(0, waveBuffers*(waveHeaderSpace+waveBytes), 0x3000, 4) // reserve + commit, read and write
	if o.memory == 0 {
		waveOutClose.Call(o.device)
		return nil
	}
	for i := 0; i < waveBuffers; i++ {
		h := o.header(i)
		h.data, h.length = o.memory+uintptr(waveBuffers*waveHeaderSpace+i*waveBytes), waveBytes
		if r, _, _ := waveOutPrepare.Call(o.device, uintptr(unsafe.Pointer(h)), unsafe.Sizeof(*h)); r != 0 {
			o.Close()
			return nil
		}
	}
	return o
}

func (o *winVoiceOut) header(i int) *waveHeader {
	at := o.memory + uintptr(i*waveHeaderSpace)
	return *(**waveHeader)(unsafe.Pointer(&at))
}

func (o *winVoiceOut) Ready() bool {
	return o.device != 0 && (!o.writing[o.next] || o.header(o.next).flags&waveDone != 0)
}

func (o *winVoiceOut) Write(frame []int16) bool {
	h := o.header(o.next)
	data := h.data
	copy(unsafe.Slice(*(**int16)(unsafe.Pointer(&data)), waveBytes/2), frame)
	h.flags &^= waveDone
	if r, _, _ := waveOutWrite.Call(o.device, uintptr(unsafe.Pointer(h)), unsafe.Sizeof(*h)); r != 0 {
		return false
	}
	o.writing[o.next] = true
	o.next = (o.next + 1) % waveBuffers
	return true
}

func (o *winVoiceOut) Close() {
	if o.device == 0 {
		return
	}
	waveOutReset.Call(o.device)
	for i := 0; i < waveBuffers; i++ {
		h := o.header(i)
		waveOutUnprepare.Call(o.device, uintptr(unsafe.Pointer(h)), unsafe.Sizeof(*h))
	}
	waveOutClose.Call(o.device)
	virtualFree.Call(o.memory, 0, 0x8000)
	o.device, o.memory = 0, 0
}
