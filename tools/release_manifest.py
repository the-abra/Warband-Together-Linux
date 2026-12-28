"""Release manifest, checksum, layout, and localization validation helpers."""
import hashlib, json, re, sys, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_languages

GAME_LANGUAGES = make_languages.LANGUAGES
ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "module_system"


def checksums(root, include):
    return {f.relative_to(root).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(root.rglob("*")) if f.is_file() and include(f)}




def compatibility_id(files):
    names = sorted(name for name in files if ("/" not in name and name.endswith(".txt") and name not in ("tag_uses.txt", "variable_uses.txt"))
                   or name in ("module.ini", "module_config.ini", "lua/main.lua", "lua/coop/config_generated.lua", "lua/coop/battle_ipc.lua", "lua/coop/ipc_db.lua", "lua/coop/ipc_campaign.lua", "lua/coop/ipc_battle.lua", "lua/coop/ipc_social.lua", "lua/coop/ipc_control.lua", "lua/coop/bridge.lua", "lua/coop/chess.lua", "lua/coop/text.lua", "lua/coop/text_parse.lua"))
    return hashlib.sha256("".join(f"{name}\n{files[name]}\n" for name in names).encode("ascii")).hexdigest()


def archive(output, stage, inputs, seed_hash):
    protocol = re.search(r"^coop_protocol_version\s*=\s*(\d+)",
                         (MODULE / "module_coop_constants.py").read_text(encoding="utf-8"), re.M)
    launcher_protocol = re.search(r'versionTag\s*=\s*"v(\d+)"',
                                  (ROOT / "golauncher/steam.go").read_text(encoding="utf-8"))
    if not protocol or not launcher_protocol or protocol[1] != launcher_protocol[1]:
        raise RuntimeError("Module System and Go lobby protocol versions differ.")
    payload = checksums(output, lambda f: f.name not in {"build-manifest.json", "tag_uses.txt", "variable_uses.txt"})
    validate_layout(output, payload)
    manifest = {"protocol": int(protocol[1]), "source_sha256": inputs,
                "variable_seed_sha256": seed_hash, "files": payload, "compatibility_id": compatibility_id(payload)}
    manifest_path = output / "build-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    target = stage / "WarbandTogether-Workshop-candidate.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as package:
        for name in sorted([*payload, manifest_path.name]):
            package.writestr(zipfile.ZipInfo(name), (output / name).read_bytes(), zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(target) as package:
        if sorted(package.namelist()) != sorted([*payload, manifest_path.name]):
            raise RuntimeError("Workshop ZIP contents differ from the build manifest.")
        if json.loads(package.read(manifest_path.name)) != manifest:
            raise RuntimeError("Workshop ZIP manifest differs from staged manifest.")
        for name, expected in payload.items():
            if hashlib.sha256(package.read(name)).hexdigest() != expected:
                raise RuntimeError(f"Workshop ZIP payload mismatch: {name}")
    print(f"Verified unpublished Workshop candidate: {target}")


def validate_layout(output, payload):
    save_version = re.search(r"(?m)^const campaignSaveVersion = (\d+)$",
                             (ROOT / "golauncher/files_core.go").read_text(encoding="utf-8"))
    ini = (output / "module.ini").read_text(encoding="utf-8")
    for key in ("module_version", "compatible_savegame_module_version"):
        versions = re.findall(rf"(?m)^[ \t]*{key}[ \t]*=[ \t]*(\d+)[ \t]*(?:#[^\n]*)?$", ini)
        if not save_version or versions != [save_version[1]]:
            raise RuntimeError(f"Launcher and module save versions differ: {key}")
    required = {"CoopCampaignLauncher.exe", "mission_templates.txt", "module.ini", "module_config.ini",
                "scripts.txt", "variables.txt", "map.txt", "lua/main.lua", "lua/coop/config_generated.lua", "lua/coop/battle_ipc.lua", "lua/coop/ipc_db.lua", "lua/coop/ipc_campaign.lua", "lua/coop/ipc_battle.lua", "lua/coop/ipc_social.lua", "lua/coop/ipc_control.lua", "lua/coop/bridge.lua", "lua/coop/chess.lua", "lua/coop/text.lua", "lua/coop/text_parse.lua",
                "server/campaign.txt", "server/server_config.ini", "server/battle_0.txt",
                "server/battle_config_0.ini", "server/migrations/001_v17_fsm_txlog.sql",
                "languages/tr/game_menus.csv", "languages/tr/quick_strings.csv", "languages/tr/strings.csv",
                *(f"languages/{code}/z_coop.csv" for code in GAME_LANGUAGES)}
    if missing := required.difference(payload):
        raise RuntimeError(f"Workshop payload is missing expected files: {sorted(missing)}")
    for name in payload:
        path = Path(name)
        if (".yedek_" in path.name.lower() or path.name.lower().startswith(("test_", "launcher_settings"))
                or path.suffix.lower() in {".bak", ".sav", ".log", ".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm"}):
            raise RuntimeError(f"Private, backup or test artifact in Workshop payload: {name}")
        if name.startswith("server/") and path.suffix == ".txt":
            for line in (output / name).read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if parts and parts[0] in {"set_pass", "set_pass_admin", "set_server_password"}:
                    if parts[1:] not in ([], ["DEGISTIR"]):
                        raise RuntimeError(f"Non-placeholder server credential in {name}")
    if b"FRAME-PROBE" in (output / "quick_strings.txt").read_bytes():
        raise RuntimeError("Test-only frame instrumentation in Workshop payload.")
    validate_localizations(output)


def validate_localizations(output):
    locales = json.loads((ROOT / "golauncher/ui/strings.json").read_text(encoding="utf-8"))
    english = locales["en"]
    variables = re.compile(r"\{[^{}]+\}")
    for language, entries in locales.items():
        if entries.keys() != english.keys() or any(
            sorted(variables.findall(text)) != sorted(variables.findall(english[key]))
            for key, text in entries.items()
        ):
            raise RuntimeError(f"Launcher localization keys or placeholders differ in {language}.")

    compiled = {}
    for line in (output / "quick_strings.txt").read_text(encoding="utf-8").splitlines()[1:]:
        fields = line.split(None, 1)
        if len(fields) == 2:
            compiled[fields[0]] = fields[1]
    register = re.compile(r"\{((?:reg|s)\d+)(?=[}?])")
    for filename in ("game_menus.csv", "quick_strings.csv"):
        keys = set()
        for line in (output / "languages/tr" / filename).read_text(encoding="utf-8-sig").splitlines():
            if "|" not in line:
                continue
            key, translation = line.split("|", 1)
            if key in keys:
                raise RuntimeError(f"Duplicate Turkish localization key in {filename}: {key}")
            keys.add(key)
            if filename == "quick_strings.csv" and (key not in compiled or
                    set(register.findall(translation)) - set(register.findall(compiled[key]))):
                raise RuntimeError(f"Turkish quick string has an unknown key or register: {key}")


    english = make_languages.built(str(output))
    texts = {key: text for lines in english.values() for key, text in lines.items()}
    for language in GAME_LANGUAGES:
        rows = [line.split("|", 1) for line in (output / "languages" / language / "z_coop.csv").read_text(encoding="utf-8").splitlines()]
        if len(rows) < 700 or len(rows) != len({key for key, _ in rows}):
            raise RuntimeError(f"Too few or double lines: {language}")
        for key, text in rows:
            if key not in texts or make_languages.registers(text) - make_languages.registers(texts[key]) - (make_languages.SPEAKER if key.startswith("str_coop_dt_") else set()) or text.count("{") != text.count("}"):
                raise RuntimeError(f"Unknown key or register in {language}: {key}")


def source_hashes():
    files = {}
    for directory in ("module_system", "module_files", "golauncher", "tools"):
        root = ROOT / directory
        files.update({f"{directory}/{p}": digest for p, digest in
                      checksums(root, lambda f: f.suffix not in (".pyc", ".bak", ".exe", ".log")
                                and "__pycache__" not in f.parts).items()})
    return files


