"use strict";
const $ = (id) => document.getElementById(id);
let S = {};          // dil metinleri
let st = null;       // son durum
let view = "home";
let selSlot = null;
let lastErr = 0;
let errInit = false;
let modalOpen = false;
// The moving background is a matter of taste and of this PC, so it is kept here and not in the settings of the game.
// Names of keys that write no letter. The number is the one Windows uses, a browser knows it as keyCode.
const VOICE_KEYS = { 4: "Mouse 3", 5: "Mouse 4", 6: "Mouse 5", 8: "Backspace", 9: "Tab", 16: "Shift", 17: "Ctrl", 18: "Alt", 19: "Pause", 20: "Caps Lock", 32: "Space", 33: "Page Up", 34: "Page Down", 35: "End", 36: "Home", 37: "\u2190", 38: "\u2191", 39: "\u2192", 40: "\u2193", 44: "Print", 45: "Insert", 46: "Delete", 93: "Menu", 106: "Num *", 107: "Num +", 109: "Num -", 110: "Num .", 111: "Num /", 144: "Num Lock", 145: "Scroll Lock" };
let voiceWaits = false; // for the key he wants
function voiceKeyName(code, letter) {
  if (code >= 112 && code <= 135) return "F" + (code - 111);
  if (code >= 96 && code <= 105) return "Num " + (code - 96);
  return VOICE_KEYS[code] || ((letter || "").length === 1 && letter.trim() ? letter.toLocaleUpperCase() : "Key " + code);
}
const voiceKeyShared = (code) => !((code >= 122 && code <= 135) || [5, 6, 19, 33, 34, 35, 36, 45, 46, 93, 145].includes(code));
let bgMove = !matchMedia("(prefers-reduced-motion: reduce)").matches;
try { const v = localStorage.getItem("bg"); if (v) bgMove = v === "move"; } catch (e) { /* no storage */ }

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function t(key, params) {
  const lang = (st && st.lang) || "tr";
  let s = (S[lang] && S[lang][key]) || (S.en && S.en[key]) || key;
  for (const k in params || {}) s = s.split("{" + k + "}").join(params[k]);
  return s;
}
async function api(path, body) {
  const r = await fetch("/api/" + path, { method: "POST", headers: { "Content-Type": "application/json", "X-Coop": "1" }, body: JSON.stringify(body || {}) });
  return r.json();
}

// ---------------------------------------------------------------- modal
let ruleSet = null; // the rules shown in the open window
function drawRules() {
  $("r-size").value = ruleSet.battle_size;
  $("r-size-v").textContent = ruleSet.battle_size;
  $("r-size").style.setProperty("--p", (ruleSet.battle_size - 100) / 4 + "%");
  document.querySelectorAll(".seg").forEach((el) => {
    el.innerHTML = el.dataset.values.split(",").map((v) => `<button type="button" data-v="${v}" aria-pressed="${ruleSet[el.dataset.rule] === +v}">${esc(t(el.dataset.key + "_" + v))}</button>`).join("");
  });
}

function modal({ title, text, input, ok, cancel, password, creation, rules }) {
  return new Promise((resolve) => {
    modalOpen = true;
    $("test-label").hidden = !creation || !st.test_build;
    $("rules-form").hidden = !rules;
    $("rule-world").hidden = !creation; // v56: a world is made once
    $("rule-cheats").hidden = !st.test_build; // v54d: not in the public release
    document.querySelector(".dialog").classList.toggle("wide", !!rules);
    if (rules) { ruleSet = Object.assign({}, rules, { loot: rules.loot || 100, soldier: rules.soldier || 1, bandit_scale: rules.bandit_scale || 100, campaign_ai: rules.campaign_ai || 2, combat_ai: rules.combat_ai || 2, time_speed: rules.time_speed || 100, world_kind: creation ? 0 : rules.world_kind || 0, cheats: rules.cheats || 0 }); drawRules(); }
    $("test-mode").checked = false;
    $("m-title").textContent = title || "";
    $("m-text").textContent = text || "";
    const inp = $("m-input");
    inp.hidden = !input;
    inp.type = password ? "password" : "text";
    inp.value = "";
    $("m-ok").textContent = ok || t("btn_ok");
    $("m-cancel").textContent = cancel || t("btn_cancel");
    $("m-cancel").hidden = cancel === false;
    $("modal").hidden = false;
    (input ? inp : $("m-ok")).focus();
    const done = (v) => {
      $("modal").hidden = true; modalOpen = false;
      $("m-ok").onclick = $("m-cancel").onclick = inp.onkeydown = null;
      resolve(v);
    };
    $("m-ok").onclick = () => done(input ? inp.value : true);
    $("m-cancel").onclick = () => done(null);
    inp.onkeydown = (e) => { if (e.key === "Enter") done(inp.value); if (e.key === "Escape") done(null); };
  });
}
const confirmBox = (text, ok) => modal({ title: t("title"), text, ok });
const alertBox = (text) => modal({ title: t("err_title"), text, cancel: false });

// ---------------------------------------------------------------- cizim
function applyTexts() {
  document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = t(el.dataset.t); });
  document.documentElement.lang = st && st.lang === "cns" ? "zh-Hans" : (st && st.lang) || "tr";
}

function relTime(sec) {
  if (!sec) return t("never");
  const d = new Date(sec * 1000);
  return d.toLocaleDateString() + " " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function renderWorlds() {
  const ws = st.worlds || [];
  if (selSlot === null || !ws.some((w) => w.slot === selSlot)) selSlot = ws.length ? ws[0].slot : null;
  const html = ws.map((w) => `<li data-slot="${w.slot}" class="${w.slot === selSlot ? "sel" : ""}">
      <span class="nm">${esc(w.name)}${w.has_save ? "" : `<span class="tag new">${esc(t("never"))}</span>`}</span>
      <span class="meta">${esc(w.last ? relTime(w.last) : "")}</span></li>`).join("");
  const el = $("worlds");
  if (el.dataset.h !== html) { el.innerHTML = html; el.dataset.h = html; }
  const w = ws.find((x) => x.slot === selSlot);
  const busy = st.busy || !st.steam_ready;
  $("btn-host-go").disabled = busy || !w;
  $("btn-del-world").disabled = busy || !w;
  $("btn-new-world").disabled = ws.length >= st.world_max;
  $("btn-host-go").textContent = w && w.has_save ? t("btn_continue") : t("btn_new_game");
  $("btn-rules").disabled = !w;
  const r = w && w.rules;
  const sum = !w ? esc(t("err_select_world")) : !r ? esc(t("rules_old")) : [
    ["rule_battle_size", r.battle_size], ["rule_combat_speed", t("speed_" + r.combat_speed)], ["rule_player_damage", t("damage_" + r.player_damage)],
    ["rule_friendly_fire", t("fire_" + r.friendly_fire)], ["rule_lord_help", t("help_" + r.lord_help)], ["rule_loot", t("loot_" + (r.loot || 100))],
    ["rule_soldier", t("soldier_" + (r.soldier || 1))], ["rule_bandit_scale", t("bandit_" + (r.bandit_scale || 100))],
    ["rule_campaign_ai", t("ai_" + (r.campaign_ai || 2))], ["rule_combat_ai", t("ai_" + (r.combat_ai || 2))],
    ["rule_world", t("world_kind_" + (r.world_kind || 0))], ["rule_time_speed", t("time_" + (r.time_speed || 100))],
    ["rule_map_speed", t("map_speed_" + (r.map_speed || 1))], ["rule_map_speed_who", t("map_speed_who_" + (r.map_speed_who || 1))],
    ["rule_start", t("start_roles_" + (r.start_roles || 1))], ["rule_more", t("more_players_" + (r.more_players || 1))],
    ["rule_cheats", t("cheats_" + (r.cheats || 0))],
  ].filter(([k]) => k !== "rule_cheats" || st.test_build).map(([k, v]) => `<div><span>${esc(t(k))}</span><b>${esc(v)}</b></div>`).join("");
  const box = $("rules-sum");
  if (box.dataset.h !== sum) { box.innerHTML = sum; box.dataset.h = sum; }
}

function renderFriends() {
  const fr = (st.friends || []);
  const html = fr.length ? fr.map((f) => `<li><span><span class="nm">${esc(f.name)}</span><br><span class="st ${f.state ? "on" : ""}">${esc(f.state ? t("online") : t("offline"))}</span></span>
      <button class="btn small" data-inv="${f.id}">${esc(t("btn_invite"))}</button></li>`).join("")
    : `<li class="empty">${esc(t("no_friends"))}</li>`;
  const el = $("friends");
  if (el.dataset.h !== html) { el.innerHTML = html; el.dataset.h = html; }
}

function renderRooms() {
  const near = st.lan_rooms || [];
  const all = near.concat((st.lobbies || []).filter((l) => !near.some((n) => n.id === l.id)));
  const want = $("room-text").value.trim().toLowerCase();
  const free = $("room-open").checked;
  const ls = all.filter((l) => (!want || (l.name + " " + l.host).toLowerCase().includes(want)) && (!free || (!l.locked && l.members < l.max)))
    .sort((a, b) => !!b.lan - !!a.lan || b.members - a.members || a.name.localeCompare(b.name));
  $("room-text").placeholder = t("room_find");
  const html = ls.map((l) => `<tr><td><b>${esc(l.name)}</b>${l.lan ? ` <span class="tag lan">LAN</span>` : ""}${l.cheats ? ` <span class="tag cheat">${esc(t("badge_cheats"))}</span>` : ""}${l.version && l.version !== "step4" ? ` <span class="tag">${esc(l.version)}</span>` : ""}</td>
      <td>${esc(l.host)}</td><td>${l.members}/${l.max}</td><td>${l.locked ? "🔒 " + esc(t("yes")) : ""}</td>
      <td><button class="btn small primary" data-join="${l.id}" ${st.busy ? "disabled" : ""}>${esc(t("btn_join_go"))}</button></td></tr>`).join("");
  const el = $("rooms");
  if (el.dataset.h !== html) { el.innerHTML = html; el.dataset.h = html; }
  $("no-rooms").hidden = ls.length > 0;
  $("no-rooms").textContent = t(all.length ? "room_none" : st.lan_busy ? "lan_searching" : st.lan_asked ? "lan_none" : "no_rooms");
  $("btn-lan").disabled = st.busy || !st.steam_ready || !!st.lan_busy;
  $("btn-lan").textContent = t(st.lan_busy ? "lan_searching" : "btn_lan");
  $("btn-refresh").disabled = st.busy || !st.steam_ready;
}

function renderVoice() {
  const v = st.voice || {};
  $("voice").checked = !!v.on;
  $("voice-box").hidden = !v.on;
  if (!v.on) return;
  const m = /^vk(\d+):(.*)$/.exec(v.key || "") || [];
  $("voice-key").textContent = voiceWaits ? t("voice_key_press") : m[2] || "";
  $("voice-key-say").textContent = !voiceWaits && m[1] && voiceKeyShared(+m[1]) ? t("voice_key_used") : "";
  $("voice-hold").checked = !!v.hold;
  const vol = $("voice-volume");
  if (document.activeElement !== vol) vol.value = v.volume;
  $("voice-volume-v").textContent = vol.value + "%";
  $("voice-test").disabled = !st.steam_ready || !!v.test;
  $("voice-say").textContent = v.test === "rec" ? t("voice_test_rec") : v.test === "play" ? t("voice_test_play") : v.no_mic ? t("voice_no_mic") : v.no_sound ? t("voice_no_sound")
    : v.scene ? (v.mic ? t("voice_mic_on", { n: v.hearers }) : t("voice_mic_off")) : v.result ? t("voice_test_" + v.result) : st.game ? t("voice_idle") : "";
  const html = (v.people || []).map((p) => `<li><span class="nm${p.talking ? " talking" : ""}">${esc(p.name)}</span><button type="button" class="btn small" data-mute="${p.id}" data-on="${p.muted ? "" : "1"}">${esc(t(p.muted ? "voice_unmute" : "voice_mute"))}</button></li>`).join("");
  const el = $("voice-people");
  if (el.dataset.h !== html) { el.innerHTML = html; el.dataset.h = html; }
}

function render() {
  if (!st) return;
  applyTexts();
  $("lang").value = st.lang;
  $("direct").checked = !!st.direct;
  $("lan").checked = !!st.lan;
  renderVoice();

  const ps = $("pill-steam");
  ps.className = "pill " + (st.steam_ready ? "ok" : st.steam_error ? "err" : "warn");
  $("build").textContent = st.build || "";
  ps.lastChild.textContent = st.steam_ready ? st.persona : st.steam_error ? t("steam_off") : t("steam_wait");
  const pn = $("pill-net");
  pn.hidden = !st.steam_ready;
  const netOk = st.relay >= 100 || st.relay === 1;
  pn.className = "pill " + (netOk ? "ok" : "warn");
  pn.lastChild.textContent = netOk ? t("net_ok") : t("net_wait");

  let v = view;
  if (st.setup_error) v = "setup";
  else if (st.hosting) v = "host";
  else if (st.joined) v = "join";
  document.body.dataset.view = v;
  for (const id of ["home", "host", "join", "setup"]) $("v-" + id).hidden = id !== v;
  $("go-host").disabled = $("go-join").disabled = !st.steam_ready;
  document.querySelectorAll(".back").forEach((b) => (b.hidden = st.hosting || st.joined));

  if (v === "setup") {
    $("setup-msg").textContent = t(st.setup_error, {file: st.setup_file || ""}) + (st.root ? "\n\n" + st.root : "");
    $("setup-root").placeholder = t("setup_root_hint");
  }
  if (v === "host") {
    $("host-setup").hidden = st.hosting;
    $("host-live").hidden = !st.hosting;
    if (st.hosting) {
      const w = (st.worlds || []).slice().sort((a, b) => b.last - a.last)[0];
      $("live-world").textContent = w ? w.name : "";
      $("battle-count").textContent = st.battles + " / " + st.battle_max;
      $("btn-stop").disabled = st.busy;
      $("btn-play").disabled = st.waiting || st.busy;
      $("btn-pause").disabled = st.waiting || st.busy;
      $("btn-pause").textContent = t(st.paused ? "btn_resume_map" : "btn_pause_map");
      $("btn-pause").classList.toggle("primary", !!st.paused);
      renderFriends();
    } else renderWorlds();
  }
  if (v === "join") {
    $("join-list").hidden = st.joined;
    $("join-live").hidden = !st.joined;
    if (!st.joined) renderRooms();
  }

  // durum satiri
  const s = st.status || {};
  const sEl = $("status");
  sEl.className = "status " + (s.tone || "");
  $("status-text").textContent = t(s.key || "st_idle", s.params);
  sEl.querySelector(".spinner").hidden = !(st.busy || st.waiting);

  const log = $("log");
  if (!log.hidden) {
    const txt = (st.log || []).join("\n");
    if (log.textContent !== txt) { const end = log.scrollTop + log.clientHeight >= log.scrollHeight - 8; log.textContent = txt; if (end) log.scrollTop = log.scrollHeight; }
  }

  Bg.set(bgMove, !!st.game);
  $("bg-toggle").setAttribute("aria-pressed", bgMove);
  $("bg-toggle").lastElementChild.textContent = t(bgMove ? "bg_move" : "bg_still");

  // yeni hatalar
  const errs = st.errors || [];
  if (!errInit) { lastErr = errs.length; errInit = true; }
  if (errs.length > lastErr && !modalOpen) {
    const e = errs[lastErr]; lastErr++;
    alertBox(t(e.key, e.params));
  }
}

async function poll() {
  try {
    const r = await fetch("/api/state", { cache: "no-store" });
    st = await r.json();
    render();
    if (st.invite_locked) askRoomPassword(st.invite_locked);
  } catch (e) { /* baslatici kapaniyor */ }
  setTimeout(poll, 500);
}

// ---------------------------------------------------------------- eylemler
async function launchGame() {
  await api("game");
}

$("setup-root-apply").onclick = () => api("setup/root", {root: $("setup-root").value});

async function joinRoom(id, pw) {
  const r = await api("join", { id, password: pw || "" });
  if (r.result === "need_password") await askRoomPassword(id);
}

async function askRoomPassword(id) {
  const p = await modal({ title: t("ask_pass_title"), text: t("ask_pass"), input: true, password: true });
  if (p) joinRoom(id, p);
}

function bind() {
  $("bg-toggle").onclick = () => { bgMove = !bgMove; try { localStorage.setItem("bg", bgMove ? "move" : "still"); } catch (e) { /* no storage */ } render(); };
  $("direct").onchange = (e) => { st.direct = e.target.checked; api("direct", { on: e.target.checked }); };
  $("lan").onchange = (e) => { st.lan = e.target.checked; api("lan", { on: e.target.checked }); };
  const setVoice = (key) => { st.voice = Object.assign({}, st.voice, { on: $("voice").checked, key: typeof key === "string" ? key : st.voice.key, hold: $("voice-hold").checked, volume: +$("voice-volume").value || 100 }); renderVoice(); return api("voice", { on: st.voice.on, key: st.voice.key, hold: st.voice.hold, volume: st.voice.volume }); };
  $("voice").onchange = $("voice-hold").onchange = $("voice-volume").onchange = () => setVoice();
  $("voice-key").onclick = () => { if (!voiceWaits) { voiceWaits = true; $("voice-key").blur(); renderVoice(); } };
  const takeKey = (e, code, letter) => {
    if (!voiceWaits) return;
    e.preventDefault(); e.stopPropagation();
    if ([13, 91, 92, 229, 0].includes(code)) return; // these cannot be used
    voiceWaits = false;
    if (code === 27) renderVoice(); else setVoice("vk" + code + ":" + voiceKeyName(code, letter));
  };
  window.addEventListener("keydown", (e) => takeKey(e, e.keyCode, e.key), true);
  window.addEventListener("mousedown", (e) => { if (e.button === 1 || e.button > 2) takeKey(e, e.button === 1 ? 4 : e.button + 2); else if (voiceWaits && !e.target.closest("#voice-key")) { voiceWaits = false; renderVoice(); } }, true);
  window.addEventListener("mouseup", (e) => { if (e.button > 2) e.preventDefault(); }, true); // not one page back
  $("voice-volume").oninput = (e) => { $("voice-volume-v").textContent = e.target.value + "%"; };
  $("voice-test").onclick = () => { st.voice.test = "rec"; renderVoice(); api("voice/test"); };
  $("voice-people").onclick = (e) => { const b = e.target.closest("[data-mute]"); if (b) api("voice/mute", { id: b.dataset.mute, on: !!b.dataset.on }); };
  $("btn-lan").onclick = () => { st.lan_busy = true; render(); api("lan/search"); };
  $("go-host").onclick = () => { view = "host"; render(); };
  $("go-join").onclick = () => { view = "join"; render(); api("refresh"); };
  document.querySelectorAll(".back").forEach((b) => (b.onclick = () => { view = "home"; render(); }));
  $("lang").onchange = async (e) => { await api("lang", { lang: e.target.value }); st.lang = e.target.value; render(); };
  $("r-size").oninput = (e) => { ruleSet.battle_size = +e.target.value; $("r-size-v").textContent = ruleSet.battle_size; e.target.style.setProperty("--p", (ruleSet.battle_size - 100) / 4 + "%"); };
  $("rules-form").onsubmit = (e) => e.preventDefault();
  $("rules-form").onclick = (e) => {
    const b = e.target.closest(".seg button");
    if (!b) return;
    ruleSet[b.parentNode.dataset.rule] = +b.dataset.v;
    b.parentNode.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b));
  };
  $("btn-rules").onclick = async () => {
    const w = (st.worlds || []).find((x) => x.slot === selSlot);
    if (w && (await modal({ title: t("rules_title") + " · " + w.name, rules: w.rules || st.rules, ok: t("rules_save") }))) api("world/rules", { slot: w.slot, rules: ruleSet });
  };
  document.addEventListener("click", (e) => {
    if (!e.target.closest("#reports summary")) $("reports").open = false;
    if (!e.target.closest("#settings") && e.target.isConnected) $("settings").open = false;
  });
  $("toggle-log").onclick = () => { $("log").hidden = !$("log").hidden; render(); };

  $("worlds").onclick = (e) => { const li = e.target.closest("li[data-slot]"); if (li) { selSlot = +li.dataset.slot; render(); } };
  $("worlds").ondblclick = () => $("btn-host-go").click();
  $("btn-new-world").onclick = async () => {
    const name = await modal({ creation: true, rules: st.rules, title: t("btn_new_world"), text: t("ask_world_name"), input: true, ok: t("btn_create") });
    if (name === null) return;
    const r = await api("world/new", { name, test_mode: $("test-mode").checked, rules: ruleSet });
    if (r.result === "ok") selSlot = r.slot;
  };
  $("btn-host-go").onclick = async () => {
    const w = (st.worlds || []).find((x) => x.slot === selSlot);
    if (!w) return;
    api("host", { slot: w.slot, new: !w.has_save, password: $("host-pass").value });
  };
  $("btn-del-world").onclick = async () => {
    const w = (st.worlds || []).find((x) => x.slot === selSlot);
    if (w && (await confirmBox(t("confirm_delete_world", { name: w.name }), t("btn_delete_world")))) api("world/delete", { slot: w.slot });
  };
  $("btn-play").onclick = $("btn-play2").onclick = launchGame;
  $("btn-pause").onclick = async () => { if (!st) return; const next = !st.paused; const r = await api("pause", { on: next }); if (r && r.result === "ok") { st.paused = next; render(); } };
  $("btn-stop").onclick = async () => { if (await confirmBox(t("confirm_close"), t("btn_stop_world"))) api("stop"); };
  $("btn-leave").onclick = () => api("leave");
  $("btn-refresh").onclick = () => api("refresh");
  $("friends").onclick = (e) => { const b = e.target.closest("[data-inv]"); if (b) api("invite", { id: b.dataset.inv }); };
  $("room-text").oninput = $("room-open").onchange = () => { if (st) renderRooms(); };
  $("rooms").onclick = (e) => { const b = e.target.closest("[data-join]"); if (b) joinRoom(b.dataset.join); };

  window.addEventListener("beforeunload", (e) => { if (st && st.hosting) { e.preventDefault(); e.returnValue = ""; } });
  window.addEventListener("pagehide", () => { fetch("/api/bye", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json", "X-Coop": "1" }, body: "{}" }); });
  document.addEventListener("contextmenu", (e) => { if (!e.target.closest("#log")) e.preventDefault(); });
}

(async function start() {
  S = await (await fetch("/api/strings")).json();
  bind();
  Bg.start($("bg"), new Image());
  poll();
})();
