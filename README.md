# Mount & Blade: Warband — Warband Together (Co-op Campaign Mod, v65)

A cooperative multiplayer campaign mod for **Mount & Blade: Warband** powered by **WSE2 1.1.5.8** — featuring a shared Calradia world map, persistent characters, a dedicated battle/siege server pool, real-time map speed control, and a privacy-first Steam SDR relay launcher.

- **Steam Workshop:** https://steamcommunity.com/sharedfiles/filedetails/?id=3856770358
- **Controls, Map Speed & Features Guide (9 Languages):** [docs/CONTROLS_AND_FEATURES.md](docs/CONTROLS_AND_FEATURES.md)
- **Discord (Bug Reports & Community):** https://discord.gg/uDBuCU4fqW

> **Creator:** OmerF-CS  
> **License:** [CC BY-NC-SA 4.0](LICENSE) — Free to use, share, and adapt for non-commercial projects and mods as long as you credit **OmerF-CS** and link back to this repository. Commercial use requires prior written permission.

---

## Highlights (v65)

- **Shared Calradia Campaign Map:** Players roam the same live world simultaneously with persistent parties, inventories, companions, enterprises, fiefs, diplomacy, and kingdoms — supporting up to 16 online slots (tested with 2–4 players so far) and up to 64 registered characters per world via a validated in-save archive (`module_coop_v60.py`).
- **Real Map Speed Control:** Keys `0` (pause), `1` (1x), `2` (2x), and `3` (3x) above the letters keep parties, days, and wages synchronized across host and guests, automatically returning to `1x` whenever any player enters a battle, tavern, or castle (`module_coop_v61.py`).
- **Flexible Character Starts & World Modes:** Begin as an adventurer (with Native starting attribute/skill/weapon points), take over a king's throne or a lord's fiefs and army, or spawn beside a friend on the map (`module_coop_v58.py`). Choose between Native Calradia, **Chaos** (all 22 towns as separate warring kingdoms, `module_coop_v56.py`), or **Six Kingdoms at War**.
- **Dedicated Battle & Siege Server Pool:** Field battles, sieges (with disconnect handover, `module_coop_v59.py`), bandit lairs, 64-fighter tournaments, arena duels, tavern scenes, and lord's halls run concurrently on background WSE2 scene servers coordinated via SQLite WAL IPC (`module_files/lua/`).
- **Taverns, Social Features & Polish:** Real 3D tavern chess table with betting (`F10`, `module_coop_v56b.py`), sitting/drinking/arm-wrestling/weddings, `F1` battle flag orders, 3D armor sync across scenes, persistent caravan trade, direct Guild Master / Village Elder menu talks, and a clean scene-transition loading picture (`Resource/coop_ui.brf`).
- **Voice Chat in Scenes (experimental, off by default):** Players near each other in battles, taverns, castles, villages and towns can talk, quieter with distance (not on the map). The voice travels between launchers over the existing Steam connection (`golauncher/voice.go`); turn it on in the launcher settings, the microphone key (`F11` by default) can be changed there.
- **IP-Hidden Steam SDR Networking:** The pure-Go launcher (`golauncher/`) connects players over Steam Lobbies and Steam Networking Messages (SDR relay) — no VPN, no Hamachi, no port forwarding, and player IP addresses remain hidden by default (direct connection is opt-in and off by default).
- **Cross-Language Support & Merged Fonts:** 8 in-game languages (`EN`, `TR`, `ZH-Hans`, `RU`, `DE`, `PL`, `FR`, `ES`) plus Portuguese (`PT`) in the launcher. Every player sees menus, talks, town descriptions, and companion stories in their own language regardless of the host's language, with merged Western/Chinese/Turkish/Cyrillic fonts (`golauncher/fonts.go`, `module_files/lua/coop/text.lua`). *(Native does not ship Russian language files, so original Native lines stay English in Russian.)*

---

## Repository Layout

| Directory | Contents |
|---|---|
| `module_system/` | Warband Module System + `module_coop_*.py` co-op campaign & battle scripts, plus the `variables.txt` savegame compatibility seed |
| `module_files/` | WSE2 Lua IPC & translation modules (`lua/`), multi-language CSVs (`languages/`), `module.ini`, custom BRF/audio assets (`Resource/`, `Sounds/`), and server config templates |
| `golauncher/` | Pure-Go (`go 1.24`, stdlib-only) desktop launcher, Steam SDR tunnel, WSE2 binary patcher, font merger, and web UI (`ui/`) |
| `tools/` | Build, validation (`validate_release.py`), localization generator (`make_languages.py`), and automated Python/Lua/WSE2 test suites |
| `docs/` | Protocol specification (`PROTOCOL.md`), changelog (`CHANGELOG.md`), Native feature matrix, and combat architecture docs |

*(Compiled module `.txt` outputs, `map.txt`, WSE2 executables, `CoopCampaignLauncher.exe`, saves, and logs are excluded from Git — playable builds are distributed via the Steam Workshop.)*

---

## Building from Source

### Requirements
- Mount & Blade: Warband (`v1.174`) + **WSE2 1.1.5.8**
- Python 2.7 (for the Warband Module System compiler) + Python 3.10+ (for build/test tools)
- Go 1.24+ (for `golauncher/`)

### Steps
1. Set `export_dir` in `module_system/module_info.py` to your Warband `Modules/CoopCampaign/` directory.
2. Compile the Module System:
   ```bat
   cd module_system
   build_module.bat
   ```
3. Build the Go launcher (public build without developer cheat menu):
   ```bat
   cd golauncher
   go build -trimpath -ldflags="-H=windowsgui" -o CoopCampaignLauncher.exe .
   ```
   *(For local developer/test builds with the test-world cheat menu enabled, add `-X main.testBuild=1` to `-ldflags`.)*
4. Copy `module_files/` into your target module directory (or run `python tools/validate_release.py all` to build and verify an isolated release candidate).

---

## Porting to Other Mods

> **Note for players:** You cannot drag-and-drop this mod onto another mod's folder (such as Gekokujo, Diplomacy, Floris, etc.). Warband mods ship standalone compiled files and do not stack.

**Mod developers** are welcome to use this repository as a foundation to bring co-op campaign support to their own mods or other open-source Warband mods:

- **Reusable core infrastructure:**
  - `golauncher/` — IP-hidden Steam SDR relay tunnel, lobby handling, world rules, font merging, and battle server pool management
  - `module_files/lua/` — WSE2 campaign ↔ scene server SQLite IPC bridge and cross-language client translation
  - Player party pool (`p_coop_player_00..15`), in-save archive (`trp_coop_archive_00..47`), network message protocol, synchronization, captivity/trading, and shared battle flow architecture
- **Per-mod porting work required:**
  - You must have the target mod's **Module System (`.py`) source code**.
  - The target mod's map, faction/center/troop/item ranges, custom menus, dialogs, and custom mechanics must be integrated with `module_coop_*.py`.

---

## License & Attribution

Original co-op scripts, Go launcher, Lua IPC & translation modules, localization tooling, and custom assets are created by **OmerF-CS** and licensed under **[CC BY-NC-SA 4.0](LICENSE)**.

Third-party components (Mount & Blade: Warband Native Module System, WSE2, Steamworks SDK, Go standard library) retain their respective licenses; see [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md).
