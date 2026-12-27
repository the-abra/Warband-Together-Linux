# Third-Party Licenses & Credits

This repository contains original co-op campaign code created by **OmerF-CS** alongside modified base files from third-party SDKs/tools. Third-party components retain their own licenses and copyrights:

1. **Mount & Blade: Warband — Native Module System**
   - Copyright (c) TaleWorlds Entertainment.
   - Base Native `.py` files in `module_system/` are derived from the official Mount & Blade: Warband Module System and are provided for modding Mount & Blade: Warband.

2. **Warband Script Enhancer 2 (WSE2)**
   - Created by K700 and contributors.
   - WSE2 executables and runtime binaries are **not** included in this Git repository. Users must obtain WSE2 separately or via official release packages in accordance with WSE2's distribution terms.

3. **Steamworks SDK (`steam_api64.dll`)**
   - Copyright (c) Valve Corporation.
   - Steamworks redistributable binaries are **not** included in this repository. The Go launcher dynamically loads `steam_api64.dll` at runtime on Windows for Steam lobbies and Steam Networking Messages (SDR relay).

4. **Go Standard Library**
   - `golauncher/` is written in pure Go (`go 1.24`) using the Go standard library (BSD-3-Clause).
