package main

import (
	"embed"
	"encoding/json"
	"fmt"
)

//go:embed config/*.json
var embeddedConfigs embed.FS

type networkConfig struct {
	ServerPort            int    `json:"serverPort"`
	BattleSlots           int    `json:"battleSlots"`
	BattleStart           int    `json:"battleStart"`
	BattleBasePort        int    `json:"battleBasePort"`
	BattlePortStep        int    `json:"battlePortStep"`
	BattleMinFreeMB       int    `json:"battleMinFreeMB"`
	ScenePoolFile         string `json:"scenePoolFile"`
	UIAddr                string `json:"uiAddr"`
	AdminDefaultAddr      string `json:"adminDefaultAddr"`
	DirectUDPDefaultPort  int    `json:"directUDPDefaultPort"`
	ServerReadyTimeoutSec int    `json:"serverReadyTimeoutSec"`
	ChData                int    `json:"chData"`
	ChCtrl                int    `json:"chCtrl"`
	PingEverySec          int    `json:"pingEverySec"`
	WeakAfterSec          int    `json:"weakAfterSec"`
	LostAfterSec          int    `json:"lostAfterSec"`
	PeerTimeoutSec        int    `json:"peerTimeoutSec"`
	PerfEverySec          int    `json:"perfEverySec"`
	RouteTimeoutSec       int    `json:"routeTimeoutSec"`
	CloseLingerMs         int    `json:"closeLingerMs"`
	MaxBadPass            int    `json:"maxBadPass"`
	BadPassBlockSec       int    `json:"badPassBlockSec"`
	FragmentSize          int    `json:"fragmentSize"`
	MaxDatagram           int    `json:"maxDatagram"`
	MaxManifestFiles      int    `json:"maxManifestFiles"`
}

type ipcCommandsConfig struct {
	AllowedControlCommands []string `json:"allowedControlCommands"`
}

type rulesDefaultsConfig struct {
	Defaults map[string]int `json:"defaults"`
}

var (
	netCfg   = mustLoadJSON[networkConfig]("config/network.json")
	ipcCfg   = mustLoadJSON[ipcCommandsConfig]("config/ipc_commands.json")
	rulesCfg = mustLoadJSON[rulesDefaultsConfig]("config/rules_defaults.json")
)

func mustLoadJSON[T any](path string) T {
	var out T
	data, err := embeddedConfigs.ReadFile(path)
	if err != nil {
		panic(fmt.Sprintf("embedded config missing (%s): %v", path, err))
	}
	if err := json.Unmarshal(data, &out); err != nil {
		panic(fmt.Sprintf("embedded config invalid (%s): %v", path, err))
	}
	return out
}
