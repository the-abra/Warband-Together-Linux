//go:build !windows

package main

import (
	"fmt"
	"os"
	"path/filepath"
	"time"
)

// On non-Windows hosts (Linux / Docker headless), campaign console control uses
// the cross-platform coop_cmd.txt file channel instead of Win32 AttachConsole.
func runCampaignTickerProcess(pid int) error {
	storageDir := os.Getenv("COOP_STORAGE_DIR")
	if storageDir == "" {
		return nil
	}
	saveReq := saveRequestFile(pid)
	pauseReq := pauseRequestFile(pid)
	resumeReq := resumeRequestFile(pid)
	for {
		switch {
		case os.Remove(saveReq) == nil:
			_ = writeCoopCmd(storageDir, "save")
		case os.Remove(pauseReq) == nil:
			_ = writeCoopCmd(storageDir, "pause")
		case os.Remove(resumeReq) == nil:
			_ = writeCoopCmd(storageDir, "resume")
		default:
			if _, err := os.Stat(coopCmdPath(storageDir)); os.IsNotExist(err) {
				_ = writeCoopCmd(storageDir, "tick")
			}
		}
		time.Sleep(50 * time.Millisecond)
		if !filepath.IsAbs(storageDir) {
			break
		}
	}
	return nil
}

func campaignTickHelper(pid uint32) error {
	storageDir := os.Getenv("COOP_STORAGE_DIR")
	if storageDir == "" {
		return fmt.Errorf("COOP_STORAGE_DIR is required on non-Windows hosts")
	}
	return writeCoopCmd(storageDir, "tick")
}
