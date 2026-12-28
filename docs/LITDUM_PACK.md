# Optional Diplomacy 4.litdum Reloaded! Pack (`feat/litdum-pack`)

This optional pack adds authentic **Diplomacy 4.litdum Reloaded!** elite troop trees, flagship gear, and server-authoritative staff officers to Warband-Together **without** shifting Native or co-op indexes and **without** committing third-party copyrighted `.brf`/`.dds` binaries to Git.

## Included Content

- **Troop Trees (18 troops, append-only after `trp_coop_archive_end`):**
  - `litdum_camp_follower` → `litdum_camp_defender` → `litdum_camp_protector` → `litdum_camp_warden` → `litdum_camp_bastion` → **`litdum_camp_valkyrie`**
  - `litdum_camp_follower` → `litdum_camp_huntress` → `litdum_camp_tracker` → `litdum_camp_lurker` → `litdum_camp_stalker` → **`litdum_camp_shadowkiller`**
  - `litdum_camp_defender` → `litdum_camp_cavalry` → `litdum_camp_squire` → `litdum_camp_knight` → **`litdum_camp_warmaiden`**
  - Staff officers: **`litdum_chamberlain`**, **`litdum_constable`**, **`litdum_chancellor`**
- **Custom Items (96 items, append-only after `itm_ccoop_new_items_end`):**
  - Valkyrie set (`valk_armor`, `valkhelm`, `hourglass_gauntlets_ornate_brass`), Shadowkiller set (`dark_war_bow`, `dark_arrows`, `heavy_merc_mailcloak`), `kingstabber`, `dplmc_coat_of_plates_red_constable`, Kingship sets, and all equipment worn by the 18 troops.
- **Staff System (`module_system/module_coop_litdum_staff.py`, Camp → Litdum Hall):**
  - **Chamberlain (Muhasebeci):** Treasury deposits/withdrawals (capped at `1,000,000` / `100,000` per transfer) and tax rate cycling (`75% / 100% / 125%`).
  - **Constable (Komutan):** Recruit Camp Followers (`5x / 600`), Valkyrie / Shadowkiller / Warmaiden (`1x / 1,200`), and dispatch bounded patrols (`max 3`, `800` denars).
  - **Chancellor (Şansölye):** Send diplomatic gifts (`1,000` denars, `+8` relation, `24h` cooldown).

## Compatibility Warning

All players joining a room built with this pack **must** install the exact same compiled module and imported BRF/DDS assets. Standard Steam Workshop `v65` players cannot join a custom Litdum-pack server.

## Reproducible Local Asset Import (No Binaries in Git)

```bash
# 1. Inspect asset closure without copying binaries
python3 -B tools/import_litdum_pack.py \
  --source "$HOME/Downloads/Diplomacy_4.litdum_Reloaded_V2/Diplomacy 4.litdum Reloaded!" \
  --dry-run

# 2. Extract BRF/DDS closure + SHA-256 manifest to ignored dist/litdum-pack/
python3 -B tools/import_litdum_pack.py \
  --source "$HOME/Downloads/Diplomacy_4.litdum_Reloaded_V2/Diplomacy 4.litdum Reloaded!" \
  --out dist/litdum-pack

# 3. Validate Python 2.7 AST, append-only variables.txt, IDs, upgrade tree, SSOT economy, TR strings
python3 -B tools/check_litdum_pack.py
python3 -B tools/test_litdum_pack.py
```

When building a custom compiled module with Python 2.7 (`module_system/build_module.bat`):
1. Uncomment the `# load_mod_resource = ...` lines at the bottom of `module_files/module.ini`.
2. Copy `dist/litdum-pack/{Resource,Textures}` into your custom module folder (do **not** overwrite live Workshop `v65` installs unless playing exclusively with friends on the same pack).
3. `golauncher/files_pack.go` allows flat `Resource/*.brf` and `Textures/*.dds` entries in `build-manifest.json` up to `netCfg.MaxManifestFiles` (`2048`).
