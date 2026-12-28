package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"os"
	"path/filepath"
)

// ---------------------------------------------------------------- istemci yamasi

const (
	origSHA    = "deee000a11e534acbc8d768896b3dbb8df14041759568c51b14f8317748bfeda"
	patchedSHA = "78b59e1eb584a36886b02a182f426e62d9dc34437d226d6307de84f792c12d70"
	clientExe  = "mb_warband_wse2_x64_coop5.exe"
	origExe    = "mb_warband_wse2_x64.exe"
	serverExe  = "mb_warband_wse2_dedicated_campaign_x64.exe"
	battleExe  = "mb_warband_wse2_dedicated_x64.exe"

	patchedServerExe = "mb_warband_wse2_dedicated_campaign_x64_coop.exe"
	serverOrigSHA    = "fb06a2a39de838f699f30236194d62d313f3803dfc23439b319d470cec505000"
	serverPatchedSHA = "113f671aaeddb03691ea09bdd8797c9c02c6144434e6b69da407eb39636acf4d"
	serverLeaveSHA   = "6501e03567a6f83a6c88aa8edff4ceb2af4b11f31eed1f3da8ae5f28b60951b3" // serverLeavePatches, v56
	serverSaveSHA    = "dc8fc99b3e229ed277f8b4c1d1eef828c521eaf9d238cfe823a23f84a3f14628" // serverSavePatches, v31
	serverPaceSHA    = "64b766bd0b7ada7789384c7a8b24190f7cdd515bd20b62ccb858ac9c4a22504f" // serverPacePatches, v31
	patchedBattleExe = "mb_warband_wse2_dedicated_x64_coop.exe"
	battleOrigSHA    = "ae9bcf66b39e1f22c322f16ab365608da0def5fb1bca29cb8fc0ba116fb2faa3"
	battlePatchedSHA = "7b12ff2519bdca06da5b71235dec4b84d690f3312cae9aa027ad1bad77027fbc"
	serverCrashSHA   = "57bf6c11305444fe0c2fa688fbd41ee844b4c360e08925ec770523be12b57b20" // serverCrashPatches alone
)

type patch struct {
	off      int
	old, new string
}

var serverCrashPatches = []patch{
	{0x220, "29a32c00", "00a42c00"},       // .text now covers the added code
	{0x85a55, "e8c6f4ffff", "e8d64c2400"}, // relation check of a party joining a battle
	// If the other side is gone, answer -1 (hostile: do not join). Otherwise the original check.
	{0x2ca730, "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000", "515241504883ec20e83371dbff4883c42041585a5984c07405e9d2a7dbfff30f100501000000c3000080bf"},
}

// When reliable data piled up, the server sent one packet every 0.1 s whatever the ping was: it divided
// where it had to multiply. Skipping that branch keeps the normal pace.
var serverPacePatches = append(append([]patch{}, serverCrashPatches...), patch{0xC599C, "74", "eb"})

// The scene servers have the same mistake. In a battle the list of men, blows and arrows piles up for whoever plays
// over the internet, and everything, the movements as well, reached him ten times a second instead of thirty.
var battlePatches = []patch{{0xF87EC, "74", "eb"}}

// battleServerExe returns the scene server to start. The original file is never changed.
func battleServerExe(root string) (name, problem string) {
	b := wseOf(root)
	if problem = buildPatched(filepath.Join(root, battleExe), filepath.Join(root, patchedBattleExe), b.battle, b.battleSum, b.battleList); problem != "" {
		return battleExe, problem
	}
	return patchedBattleExe, ""
}

// The server never removes the footprints parties leave on the map: about 1000 per campaign hour, all
// of them in every save. It adds none any more and writes an empty list. Old saves shrink with the next save.
var serverSavePatches = append(append([]patch{}, serverPacePatches...),
	patch{0x80D70, "4c", "c3"}, // add a footprint
	patch{0x80ED0, "40", "c3"}, // the same, second place
	patch{0x7BAE0, "88", "80"}, // save: number of footprints = 0
	patch{0x7BB27, "88", "80"}, // save: skip the footprints
)

// A party can keep the number of a map battle that is over: the end of a battle skips parties that are switched
// off at that moment (22.12.2026: two players after a duel). The number is soon given to a battle of others. Then
// the party stands still for good, and party_leave_cur_battle ended the battle of the others instead of freeing it.
// Now mbParty::leaveBattle ends a battle only for one of its two sides. Everybody else just leaves.
var serverLeavePatches = append(append([]patch{}, serverSavePatches...),
	patch{0xDD543, "e8284ff9ff", "e818d21e00"},
	patch{0x2CA760, "0000000000000000000000000000000000000000000000000000000000000000", "83791001750d8b570c395148740d39514c74088b570ce9558adaffe9f07cdaff"},
)

// v60: sixteen places, more players than that. A place changes hands while its character waits in the savegame, and
// scripts can give experience but never take any. One amount that nothing else uses (coop_xp_wipe in the module)
// now means "back to level 1 without experience". Every other negative amount still counts as 0.
var serverPatches = append(append([]patch{}, serverLeavePatches...),
	patch{0x8504E, "4533c0eb10", "e92d572400"},
	patch{0x2CA780, "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000", "4181f8dcdf19ff75224969fc280a00004803b9003e0100c7878401000000000000c78798010000010000004533c0e9b0a8dbff"},
	// v61: the time of the map (time_multiplier in module.ini) times register 127, if that is 1, 2 or 3. Everything on
	// the map keeps step: parties, days, wages. Scripts set the register on both sides (module_coop_v61.py).
	patch{0x7f72f, "f30f100509e92d00", "e88cb024000f1f00"},
	patch{0x2ca7c0, "0000000000000000000000000000000000000000000000000000000000000000", "f30f1005783809008b055a0b0a00ffc883f802770affc0f30f2ad0f30f59c2c3"},
)

var patches = []patch{
	{0x250, "05", "80"}, // .text covers the added code
	{0x106e3b, "44883db5925700", "90909090909090"},
	{0x106e8d, "04", "06"},
	{0x18a0c2, "0f86c9030000", "909090909090"},
	{0x18a0cf, "0f84bc030000", "909090909090"},
	{0x18a0dc, "74", "eb"},
	{0x18a150, "833d", "eb18"},
	{0x18a26e, "0f8553010000", "909090909090"},
	{0x18b304, "8bc8c1f904", "e9079a3800"},
	{0x514d10, "000000000000000000000000000000000000", "85c00f882067c7ff8bc8c1f904e9e765c7ff"},
	// An arrow in the shield of a man who has just been taken off the field: his model is gone and the game
	// crashed (22.12.2026, mbAgent::attachMissileToShield). The engine checks this for arrows in the body only.
	{0x62ef6, "83b97c0a0000000f8c86010000", "e9271e4b009090909090909090"},
	{0x514d22, "0000000000000000000000000000000000000000000000000000000000000000", "4883b9b00a0000000f8459e3b4ff83b97c0a0000000f8c4ce3b4ffe9c1e1b4ff"},
	// A client introduces itself to a server with a "random" number, but every game starts the same row of numbers.
	// The server tells new clients apart by number and IP alone, and in the tunnel everybody is 127.0.0.1. Two players
	// with the same count of connections who went into a scene together were one client to it: nobody got in
	// (22.12.2026, three times). The row now starts from the clock of the processor.
	{0x180d78, "ba71150000", "0f31929090"},
	// v61: the map runs two or three times as fast, see serverPatches. The client moves the parties between two
	// messages of the server by itself and has to use the same pace.
	{0xdbd5c, "f30f1005bc3f5500", "e8ef8f43000f1f00"},
	{0x514d50, "0000000000000000000000000000000000000000000000000000000000000000", "f30f1005c8af11008b05aa691600ffc883f802770affc0f30f2ad0f30f59c2c3"},
}

func sha(b []byte) string { h := sha256.Sum256(b); return hex.EncodeToString(h[:]) }

// ensurePatchedClient: oyuncunun kendi WSE2 exe'sinden (bkz. wse2.go) yamali istemciyi uretir.
// Donus: "" basari, aksi halde hata anahtari (err_wse2_missing / err_wse2_version / err_patch)
func ensurePatchedClient(root string) string {
	b := wseOf(root)
	return buildPatched(filepath.Join(root, origExe), filepath.Join(root, clientExe), b.client, b.clientSum, b.clientList)
}

// campaignServerExe returns the campaign server to start. Every crash seen so far was an AI party
// joining a battle whose other side had just left the map: the engine then reads party -1. The
// patched copy makes the party skip that battle. The original file is never changed, and another
// WSE2 build keeps using it.
func campaignServerExe(root string) (name, problem string) {
	b := wseOf(root)
	for _, set := range b.serverSets {
		problem = buildPatched(filepath.Join(root, serverExe), filepath.Join(root, patchedServerExe), b.server, set.sum, set.list)
		if problem != "err_patch" { // the crash must stay away even if a later change does not fit
			break
		}
	}
	if problem != "" {
		return serverExe, problem
	}
	return patchedServerExe, ""
}

func campaignRunning() bool { return processRunning(serverExe) || processRunning(patchedServerExe) }

func buildPatched(src, dst, wantSrc, wantDst string, list []patch) string {
	if b, err := os.ReadFile(dst); err == nil && sha(b) == wantDst {
		return ""
	}
	data, err := os.ReadFile(src)
	if err != nil {
		return "err_wse2_missing"
	}
	if sha(data) != wantSrc {
		return "err_wse2_version"
	}
	for _, p := range list {
		o, _ := hex.DecodeString(p.old)
		n, _ := hex.DecodeString(p.new)
		if p.off+len(o) > len(data) || !bytes.Equal(data[p.off:p.off+len(o)], o) {
			return "err_patch"
		}
		copy(data[p.off:], n)
	}
	if sha(data) != wantDst {
		return "err_patch"
	}
	if os.WriteFile(dst, data, 0o755) != nil {
		return "err_patch"
	}
	return ""
}

// ---------------------------------------------------------------- ayarlar ve dunyalar

type World struct {
	TestMode bool   `json:"test_mode,omitempty"`
	Name     string `json:"name"`
	Slot     int    `json:"slot"`
	Last     int64  `json:"last"`
	Rules    *Rules `json:"rules,omitempty"` // nil = a world from before v38, server_config.ini decides
}

// Rules are what the host chooses for a world. They are read when the world opens, so a change
// counts from the next opening on.
type Rules struct {
	BattleSize   int `json:"battle_size"`   // men on the field at the same time, both sides together
	CombatSpeed  int `json:"combat_speed"`  // engine value, 0 slowest ... 4 fastest
	PlayerDamage int `json:"player_damage"` // percent of the damage players take: 25, 50, 100
	FriendlyFire int `json:"friendly_fire"` // percent of the damage between friends: 0, 50, 100
	LordHelp     int `json:"lord_help"`     // who joins a running battle: 0 nobody, 1 friends, 2 everybody, 3 who follows the player
	Loot         int `json:"loot"`          // percent of the Native spoils after a battle: 100, 200, 300
	Soldier      int `json:"soldier"`       // who falls goes on as one of his own soldiers: 1 any, 2 not at all, 3 a weak one, 4 a middling one, 5 the best
	BanditScale  int `json:"bandit_scale"`  // bandit progression & density percent: 50, 100, 150, 200
	CampaignAI   int `json:"campaign_ai"`   // map/NPC AI: 1 poor, 2 average, 3 good
	CombatAI     int `json:"combat_ai"`     // battle AI: 1 poor, 2 average, 3 good
	TimeSpeed    int `json:"time_speed"`    // campaign map time speed percent: 50, 100, 150, 200
	WorldKind    int `json:"world_kind"`    // only read when a world is made: 0 Calradia, 1 chaos, 2 six kingdoms start at war
	Cheats       int `json:"cheats"`        // cheat menu: 0 off, 1 host only, 2 everyone
	StartRoles   int `json:"start_roles"`   // a new character may begin as a king or a lord: 1 yes, 2 no
	MorePlayers  int `json:"more_players"`  // more than 16 characters, those without land wait in the savegame: 1 yes, 2 no
	MapSpeed     int `json:"map_speed"`     // how fast the map runs when the world is opened: 1, 2, 3 times
	MapSpeedWho  int `json:"map_speed_who"` // who may change it in the game: 1 the host, 2 everybody
}

const (
	battleSizeMin = 100
	battleSizeMax = 500
)
