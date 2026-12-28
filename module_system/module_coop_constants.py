# -*- coding: utf-8 -*-
# Warband Co-op Campaign — Merkezi sabitler (slotlar, mesaj numaralari, ayarlar)
# Bu dosyadaki ag mesaj numaralari docs/PROTOCOL.md ile birebir ayni tutulur.
# Bir numara asla baska bir is icin yeniden kullanilmaz.

from module_skills import skills as _native_skills

# Surum bilgileri
coop_mod_version      = 1
coop_protocol_version = 65

# Oyuncu havuzu (trp_coop_player_00 .. _15 ve p_coop_player_00 .. _15)
coop_max_players = 16

# Baslangic yerlesimi (Praven)
coop_start_town = "p_town_6"

# WSE2 birlesik mesaj tampon register indeksi (0..127)
coop_msg_reg = 0

# Birlesik mesaj alan bit genislikleri (gonderici ve alicida birebir ayni olmali)
coop_bits_wse2_pad    = 8   # WSE2 1.1.5.8 mbnetBuffer::putUInt16 (word0 bit 24..31 maskesiz OR) korumasi
coop_bits_version     = 16
coop_bits_party_id    = 16
coop_bits_kick_reason = 8

# Oyuncu slotlari (Native max slot_player_* = 56; 100+ cakismasiz)
slot_player_coop_state   = 100  # 0=yok, 1=katildi, 2=HELLO tamam, 3=karakter yuklendi
slot_player_coop_join_ms = 101  # katilma zamani (store_application_time ms)
slot_player_coop_center  = 102  # oyuncunun menusu acik oldugu merkez + 1 (0 = yok)
slot_player_coop_party_hash = 103 # son gonderilen parti+altin ozeti (degisince 204 gider)
slot_player_coop_battle      = 104 # oyuncunun katildigi savas slot + 1 (0 = savasta degil)
slot_player_coop_battle_side = 105 # 0 = saldiran/dost taraf, 1 = savunan/dusman taraf
slot_player_coop_btl_spawned = 106 # savas sunucusunda 1 = ajani doguruldu
slot_player_coop_btl_kills   = 107 # savas sunucusunda oyuncunun oldurme sayisi
slot_player_coop_btl_pidx    = 108 # savas sunucusunda oyuncunun parti indeksi (0..11, -1 = yok)
slot_player_coop_btl_order   = 109 # 0=Hucum, 1=Burada Dur, 2=Beni Takip Et (genel/yedek)
slot_player_coop_btl_hold_x  = 110 # Burada Dur hedef X (cm)
slot_player_coop_btl_hold_y  = 111 # Burada Dur hedef Y (cm)
slot_player_coop_btl_ord_1   = 112 # Piyade (sinif 1) emri: 0=Hucum, 1=Dur, 2=Takip
slot_player_coop_btl_ord_2   = 113 # Okcu (sinif 2) emri
slot_player_coop_btl_ord_3   = 114 # Suvari (sinif 3) emri
slot_player_coop_btl_hx_1    = 115 # Piyade Dur X
slot_player_coop_btl_hy_1    = 116 # Piyade Dur Y
slot_player_coop_btl_hx_2    = 117 # Okcu Dur X
slot_player_coop_btl_hy_2    = 118 # Okcu Dur Y
slot_player_coop_btl_hx_3    = 119 # Suvari Dur X
slot_player_coop_btl_hy_3    = 120 # Suvari Dur Y
slot_player_coop_btl_troop   = 121 # sahne/savas sunucusunda oyuncunun olmasi gereken askeri (kendi karakteri)
slot_player_coop_btl_fixes   = 122 # yanlis/eksik ajan duzeltme sayaci (sonsuz donguye karsi)
slot_player_coop_btl_diag    = 123 # 1 = teshis satiri gonderildi
slot_player_coop_btl_wait    = 124 # listede olmayan oyuncunun bekleme sayaci (sn)
slot_player_coop_btl_retreated = 130 # oyuncu savastan Tab ile geri cekildi
slot_player_coop_wait_slot     = 131 # READY bekleyen ortak sahne slot + 1 (0 = beklemiyor; 2+ oyuncu ayni anda girer)
slot_player_coop_btl_admitted  = 133 # Sahne sunucusunda UID kontrolunden gecti.
# v18: Native 9-boluk (0..8 -> tus 1..9, 0=hepsi) tam F1/F2/F3 taktik emir slotlari
slot_player_coop_btl_div_ord_begin  = 135 # 135..143: hareket emri (0=Hucum, 1=Dur, 2=Takip, 3=Yerinde Dur, 4=Geri Cekil)
slot_player_coop_btl_div_hx_begin   = 144 # 144..152: boluk hedef X (cm)
slot_player_coop_btl_div_hy_begin   = 153 # 153..161: boluk hedef Y (cm)
slot_player_coop_btl_div_sp_begin   = 162 # 162..170: boluk dizilim araligi (cm, varsayilan 140; Yayil/Siklas)
slot_player_coop_btl_div_fire_begin = 171 # 171..179: ates emri (0=Serbest Ates, 1=Atesi Kes)
slot_player_coop_btl_div_weap_begin = 180 # 180..188: silah emri (0=Tum Silahlar, 1=Yalnizca Bayiltici)
slot_player_coop_btl_div_mnt_begin  = 189 # 189..197: binek emri (0=Binili/Serbest, 1=Attan In)

# Market quotes are connection-local. Only the receipts below live in the Campaign save.
slot_player_coop_market_nonce   = 200
slot_player_coop_market_center  = 201
slot_player_coop_market_side    = 202
slot_player_coop_market_slot    = 203
slot_player_coop_market_item    = 204
slot_player_coop_market_amount  = 205
slot_player_coop_market_price   = 206
slot_player_coop_market_expires = 207
slot_player_coop_market_serial  = 208
slot_player_coop_market_ui      = 210
slot_player_coop_market_quote_at = 211
slot_player_coop_market_view    = 212
slot_player_coop_enterprise_state = 213
slot_player_coop_enterprise_profit = 214
slot_player_coop_market_shop = 215

slot_player_coop_trade_from = 220
slot_player_coop_trade_nonce = 221
slot_player_coop_trade_expires = 222
slot_player_coop_trade_slot = 223
slot_player_coop_trade_item = 224
slot_player_coop_trade_qty = 225
slot_player_coop_trade_price = 226
slot_player_coop_trade_target = 227
slot_player_coop_trade_out = 228
slot_player_coop_trade_source_party = 229
slot_player_coop_trade_pick = 230
slot_player_coop_trade_ask = 231
slot_player_coop_trade_view_item = 232
slot_player_coop_trade_view_qty = 233
slot_player_coop_trade_view_nonce = 234
slot_player_coop_trade_view_target = 235
slot_player_coop_trade_out_expires = 236
slot_player_coop_progress_page = 237
slot_player_coop_equip_pick = 238
slot_player_coop_equip_item = 239
slot_player_coop_equip_modifier = 240
slot_player_coop_equip_amount = 241
slot_player_coop_progress_ap = 242
slot_player_coop_progress_sp = 243
slot_player_coop_progress_wp = 244
slot_player_coop_garrison_pick = 245
slot_player_coop_garrison_side = 246
slot_player_coop_garrison_view = 247
slot_player_coop_entry_retry_ms = 248
coop_progress_attribute = 0
coop_progress_skill = 1
coop_progress_weapon = 2
coop_progress_refresh = 3
coop_progress_batch = 4    # tek pakette butun harcanan puanlar, satirlar 131 sonunda
coop_agility_weapon_points = 5
coop_progress_left = 5     # toplu paketin bir satiri: pencere acilirken ve kapanirken kalan ustalik puani
coop_equip_free_slot = 255
coop_ev_c2s_peer_trade = 130
coop_ev_c2s_spend_progress_point = 131
coop_ev_c2s_equip_swap = 132
coop_ev_c2s_battle_claim = 133
coop_ev_c2s_garrison_transfer = 134
slot_party_coop_reward_bid = 487
slot_party_coop_reward_generation = 488
slot_party_coop_reward_scene_slot = 489
slot_party_coop_prisoner_recruit_after = 490
slot_party_coop_encounter_locked = 491
slot_party_coop_encounter_ai_object = 492
slot_party_coop_encounter_ai_x = 493
slot_party_coop_encounter_ai_y = 494
slot_troop_coop_book_progress_begin = 950
slot_party_coop_reward_claim_begin = 600 # 48 loot rows + 12 prisoner rows + 12 rescued rows.
slot_party_coop_xp_rows = 749
slot_party_coop_xp_begin = 750 # Up to 64 rows of troop, stack size and total XP in the same save.
coop_saved_xp_max_stacks = 64
coop_reward_loot_rows = 48
coop_reward_prisoner_rows = 12
coop_reward_claim_rows = 72
coop_ev_s2c_peer_trade = 252
coop_trade_find = 0
coop_trade_offer = 1
coop_trade_accept = 2
coop_trade_cancel = 3
coop_trade_check = 4
coop_trade_clear = 5
coop_trade_open = 6
coop_trade_no_item = 255
coop_trade_balance_limit = 100000
coop_trade_expiry_ms = 30000

coop_ev_c2s_market_quote = 128
coop_ev_c2s_market_commit = 129
coop_ev_s2c_market_quote = 250
coop_ev_s2c_market_result = 251
coop_ev_c2s_market_board = 135
coop_ev_c2s_market_basket = 136
coop_ev_s2c_market_board = 253
coop_ev_s2c_market_basket_result = 254
coop_market_board_view = 8
coop_market_board_rows = 8
coop_market_basket_limit = 6
coop_market_board_ms = 60000
coop_market_buy = 1
coop_market_sell = 2
coop_market_goods = 0
coop_market_weapons = 1
coop_market_armor = 2
coop_market_horses = 3
coop_market_store = 4 # v39: the chest of a town or castle, for its lord only, without prices
coop_market_friend = 5 # v39: a companion, "center" is his troop, without prices
coop_economy_build = 3
coop_economy_check = 4
coop_economy_enterprise = 5
coop_economy_enterprise_sale = 6
coop_enterprise_empty = 0
coop_enterprise_offer = 1
coop_enterprise_building = 2
coop_enterprise_active = 3
coop_enterprise_legacy = 4
coop_enterprise_unavailable = 5
coop_enterprise_sale_offer = 6
coop_enterprise_days = 7
coop_budget_wire_offset = 8388608
coop_budget_wire_limit = 1 << 24
coop_enterprise_products = (
  "itm_bread", "itm_ale", "itm_leatherwork", "itm_wine", "itm_oil",
  "itm_tools", "itm_velvet", "itm_wool_cloth", "itm_linen",
)
coop_market_unavailable = 0
coop_market_saved = 1
coop_market_pending = 2
coop_market_no_receipt = 3
coop_market_busy = 4
coop_bits_market_id = 30
coop_market_id_limit = 1 << coop_bits_market_id
coop_market_gold_limit = 15999999  # Highest balance accepted by the inventory snapshot.
coop_market_quote_ms = 15000
coop_market_save_interval_ms = 1200

# Parti slotlari (p_coop_player_00.._15 ve AI partileri). Native slot_party_* en fazla ~250; 400+ cakismasiz.
slot_party_coop_owner_uid  = 400  # bu partinin sahibi oyuncunun unique id'si (0 = bos). Kayitla saklanir.
slot_party_coop_player     = 401  # su an kullanan player_no + 1 (0 = kimse bagli degil)
slot_party_coop_gold_given = 402  # 1 = baslangic altini verildi
slot_party_coop_battle     = 403  # aktif savas slot + 1 (0 = savasta degil)
slot_party_coop_battle_side = 404 # 0 = saldiran taraf, 1 = savunan taraf
slot_party_coop_battle_id  = 405  # aktif savas kimligi (eski kalintilari ayirmak icin)
slot_party_coop_char_created = 407 # 1 = bu partinin karakteri olusturuldu (kayitla saklanir)
slot_party_coop_prev_ai    = 406  # savas icin dondurulmadan onceki ai_bhvr

# Ajan slotlari (sadece savas sunucusunda; Native max slot_agent_* = 28; 40+ cakismasiz)
slot_agent_coop_party_idx = 40 # savas sozlugundeki parti indeksi (0..N-1)
slot_agent_coop_side      = 41 # 0 veya 1
slot_agent_coop_counted   = 42 # 1 = olumu/yaralanmasi sayildi (cift sayimi onler)
slot_agent_coop_is_player = 43 # 1 = insan oyuncu ajani (parti asker kaybi olarak sayilmaz)
slot_agent_coop_class     = 44 # 1=Piyade, 2=Okcu, 3=Suvari

# slot_player_coop_state degerleri
coop_state_none        = 0
coop_state_joined      = 1
coop_state_hello_ok    = 2
coop_state_char_loaded = 3

# Ag mesaj numaralari (docs/PROTOCOL.md)
# 100-199: Oyuncu -> Kampanya sunucusu (C2S)
coop_ev_c2s_hello = 100
coop_ev_c2s_center_action = 101  # (eski ozel panel, artik kullanilmiyor) action(4), center(16)
coop_ev_c2s_center_leave  = 102  # Native menu bitti: merkez + altin once/sonra + asker farki listesi
coop_ev_c2s_recruit       = 104  # Native gonullu toplama yapildigi an: merkez, asker, adet
coop_ev_c2s_trade         = 103  # ticaret: tuccar, altin, envanterin yeni hali (tum yuvalar)
coop_ev_c2s_attack        = 105  # saldiri istegi: hedef parti (16)
coop_ev_c2s_join_battle   = 108  # acik savasa katilma istegi: savas_id (16), taraf (4)
coop_ev_c2s_char_create   = 106  # karakter: cinsiyet, gecmis secimleri (Native), dogum sehri, isim, yuz
coop_ev_c2s_tavern        = 107  # han islemi: islem (4: 0=bilgi, 1=parali asker, 2=esir sat, 3=yoldas), merkez (16), arg (16)
coop_ev_c2s_enter_scene   = 109  # ortak 3B sahne istegi: merkez (16), sahne_turu (4: 0=koy, 1=sehir, 2=han, 3=kale, 4=arena)

# Ortak 3B ic mekan turleri
coop_scene_village = 0
coop_scene_town    = 1
coop_scene_tavern  = 2
coop_scene_castle  = 3
coop_scene_arena   = 4
coop_bits_skind    = 4

# 200-299: Kampanya sunucusu -> Oyuncu (S2C)
coop_ev_s2c_welcome = 200
coop_ev_s2c_kick    = 201
coop_ev_s2c_center_menu  = 202  # merkez menusu ac/guncelle (alanlar: bkz. script_coop_server_send_center_menu)
coop_ev_s2c_center_close = 203  # merkez menusunu kapat
coop_ev_s2c_party_sync   = 204  # oyuncunun kendi partisi + altini (Native ekranlari icin istemci kopyasini gunceller)
coop_ev_s2c_center_enter = 205  # merkez verisi (fraksiyon, iliski, slotlar) -> istemci Native menuyu acar
coop_ev_s2c_center_poll  = 206  # "hala merkezde misin?" (istemci haritaya dondiyse 102 gonderir)
coop_ev_s2c_tavern_info  = 215  # han bilgisi: merkez, esir sayisi/fiyati, yoldaslar (asker, ucret)
coop_ev_s2c_need_char    = 208  # bu dunyada karakterin yok: Native karakter olusturmayi ac
coop_ev_s2c_battle_available = 207 # savas hazir, baglan: savas_id(16), slot(4), port(16), taraf(4)
coop_ev_s2c_battle_joinable  = 210 # yakinda katilinabilir savas var: savas_id(16), port(16), taraf(4), dusman_adi(str)
coop_ev_s2c_center_update = 211 # merkez slotlari degisti (menu acmaz; ayni merkezdeki herkese)
coop_ev_s2c_notice        = 212 # oyuncuya kisa bildirim metni
coop_ev_s2c_inventory     = 213 # bir askerin (oyuncu ya da tuccar) envanteri + altini
coop_ev_s2c_center_prices = 214 # merkezin ticaret/erzak fiyat carpanlari (slot_town_trade_good_prices_begin..+N)

# 230-249: Savas sunucusu <-> Oyuncu (WSE2 composite event_no 8-bit 0..255 siniri icinde!)
coop_ev_btl_s2c_return    = 230 # savas bitti, kampanyaya don: kazanan_taraf(4), oldurme(16), xp(24), ganimet(24)
coop_ev_btl_s2c_hud       = 231 # canli/yedek sayilari: dost_canli(16), dost_yedek(16), dusman_canli(16), dusman_yedek(16)
coop_ev_btl_c2s_retreat   = 232 # oyuncu savastan cekilmek/kampanyaya donmek istiyor (Tab)
coop_ev_btl_c2s_order     = 233 # oyuncu birlik emri (4 bit: 0=Hucum, 1=Burada Dur, 2=Beni Takip Et)

# Savas birlik emri kodlari (v18 Tam Native F1/F2/F3 alt menuleri)
coop_btl_order_charge       = 0
coop_btl_order_hold         = 1
coop_btl_order_follow       = 2
coop_btl_order_stand_ground = 3
coop_btl_order_retreat      = 4

# Ag uzerinden gonderilen taktik emir eylem kodlari (5-bit: 1..15)
coop_tord_hold         = 1   # F1 -> F1: Hold this position
coop_tord_follow       = 2   # F1 -> F2: Follow me
coop_tord_charge       = 3   # F1 -> F3: Charge
coop_tord_stand_ground = 4   # F1 -> F4: Stand ground
coop_tord_retreat      = 5   # F1 -> F5: Retreat
coop_tord_advance      = 6   # F2 -> F1: Advance ten paces
coop_tord_fallback     = 7   # F2 -> F2: Fall back ten paces
coop_tord_spread       = 8   # F2 -> F3: Spread out
coop_tord_closer       = 9   # F2 -> F4: Stand closer
coop_tord_mount        = 10  # F2 -> F5: Mount horses
coop_tord_dismount     = 11  # F2 -> F6: Dismount
coop_tord_hold_fire    = 12  # F3 -> F1: Hold your fire
coop_tord_fire_at_will = 13  # F3 -> F2: Fire at will
coop_tord_blunt_only   = 14  # F3 -> F3: Use blunt weapons
coop_tord_any_weapon   = 15  # F3 -> F4: Use weapons at will
coop_bits_tact_ord     = 5
coop_bits_tact_grp     = 4
coop_bits_order        = 4
coop_bits_price        = 12

# Adim 2: Native menu senkronu
coop_bits_slotval     = 24       # merkez slot degeri (+ofset ile, negatifler icin)
coop_slotval_offset   = 4194304  # 1 << 22
coop_bits_center_gold = 24
# Istemcide menu oncesi anlik goruntu (trp_player slotlari; istemci kaydetmez, Native kullanmaz)
coop_snap_gold   = 600  # menu oncesi trp_player altini
coop_snap_count  = 601  # yigin sayisi
coop_snap_begin  = 602  # (asker, adet) ciftleri
coop_diff_count  = 800  # cikista hesaplanan fark sayisi
coop_diff_begin  = 801  # (asker, once, sonra) uclusu
coop_snap_max    = 63
coop_center_poll_ms = 250  # menu acik oyunculara 206 araligi (gercek ms)

# Ticaret
coop_bits_inv_n    = 8   # dolu yuva sayisi
coop_bits_inv_slot = 8   # yuva no (0..255)
coop_bits_item     = 16
coop_bits_imod     = 8
coop_bits_iamount  = 8
coop_inv_max_slots = 96  # guvenlik siniri (56 + 96*40 = 3896 bit < 4080 bit mbnetEvent siniri)
coop_market_board_pages = (coop_inv_max_slots - 10 + coop_market_board_rows - 1) // coop_market_board_rows
# Istemci imzalari (trp_player slotlari)
coop_sig_player       = 900  # trp_player envanter+altin imzasi (son bilinen/gonderilen)
coop_sig_merch_begin  = 901  # merkez tuccarlarinin imzalari (coop_merchant_slots sirasiyla)
# Eski envanter listesi. Canli kod artik kullanmiyor: 66. esyadan sonra
# oyuncunun 1260+ kisisel slotlarinin uzerine yaziyordu.
coop_trade_list_begin = 1000 # 4'lu: yuva, esya, nitelik, miktar
# Yerlesim hesabi icin gecici alan. Native turnuva menusu (mnu_town_tournament) ayni askerin
# 0-7 arasi yuvalarini kullanir. Iki kullanim da tek cagrida yazip okudugu icin bugun cakismiyor.
# Turnuva menusu sunucuda calistirilacaksa (6. paket) yuvalar ayrilmali.
coop_layout_scratch = "trp_temp_array_c"
coop_layout_rows    = 0    # 4'lu: istenen yuva, esya, nitelik, miktar
coop_layout_source  = 400  # hedef yuva -> kaynak yuva + 1
coop_layout_target  = 500  # kaynak yuva -> hedef yuva + 1
coop_layout_unmet   = 600  # istegi karsilanamayan hedef yuvalar
coop_market_layout_chunk = 255 # 136 son parcasi yerlesim de tasiyor (eski istemci 0 yollar)

# Merkez menusu eylemleri (C2S_CENTER_ACTION)
coop_center_act_leave       = 1
coop_center_act_recruit     = 2  # koy gonulluleri
coop_center_act_hire_merc   = 3  # sehir meyhanesi parali askerleri

# Merkez menusu alan bit genislikleri
coop_bits_action = 4
coop_bits_troop  = 16
coop_bits_amount = 10
coop_bits_gold   = 24
coop_bits_ptype  = 4
coop_bits_stacks = 7   # en fazla 63 yigin
coop_bits_count  = 10  # yigin basi en fazla 1023

# Adim 2a ekonomi
coop_start_gold      = 1000  # her oyuncuya bir kez

# S2C_KICK sebep kodlari
coop_kick_server_full      = 1
coop_kick_version_mismatch = 2
coop_kick_invalid_player   = 3
coop_kick_duplicate_uid    = 4
coop_kick_entry_timeout    = 5

# Gunluk ozetleme araligi (Bolum 5, Kural 17: tekrarlayan uyarilar en fazla 10 sn'de bir)
coop_log_summary_interval_ms = 10000

# Cokme ve Tab kilidi izi (yalniz gozlem)
slot_player_coop_trace_lock = 198     # yalniz iz: son yazilan kilit sebebi (bit), +64 = 60 sn uyarisi yazildi
slot_player_coop_trace_lock_ms = 199  # yalniz iz: sebebin basladigi an
coop_trace_stale_ms = 60000           # bundan eski acik iz, cikisi yazilmamis sayilir
coop_trace_slow_ms = 500
coop_trace_summary_ms = 300000

# Aktif oyuncu telemetri (ping/konum/sure) periyodik kayit araligi (15 gercek saniye)
coop_telemetry_interval_ms = 15000

# Sunucu otomatik kayit araligi (kampanya saati). ~4 kampanya saati = 16 gercek sn -> 24 saat ~ 1.5 dk
# (kayit ~0.3 sn suruyor; launcher sunucuyu kapatinca en fazla bu kadar ilerleme kaybolur)
coop_autosave_interval_hours = 24
# Konsol wtick bu sure gelmezse bekleyen kayit yine de yapilir.
coop_autosave_max_wait_ms    = 10000

# ===================== ADIM 4: SAVAS SUNUCUSU =====================
coop_battle_max_slots         = 12   # 12 sahne/savas sunucusu (7241, 7243, ... 7263). Baslatici 6 tane acar, gerisini gerekince (coop_scene_pool.txt)
coop_battle_base_port         = 7241 # slot N -> 7241 + 2*N
coop_campaign_port            = 7240 # savastan donus portu
coop_battle_join_window_sec   = 90   # acik savasa sonradan katilma penceresi (gercek saniye)
coop_battle_max_reinforcements = 2   # taraf basina sonradan katilabilecek en fazla destek partisi
coop_battle_nearby_dist       = 0    # Faz A: savas baslangicinda otomatik AI cekme KAPALI (sadece carparak katilim!)
coop_battle_total_cap         = 250  # Toplam aktif asker tavani (Native max; Steam SDR + LAN sifir lag dengesi)
coop_battle_base_cap          = coop_battle_total_cap * 4 // 5  # Ilk iki tarafin taban butcesi (60v60) — kalan 30 yuva sonradan katilanlara ayrilir
coop_battle_reinf_reserve     = 30   # Sonradan carparak katilan oyuncu/destek icin ayrilan garanti asker boslugu
coop_battle_side_cap          = coop_battle_total_cap // 2   # Taraf basina ust sinir (toplam 150 icinde)
coop_battle_max_parties       = 24   # bir savas dosyasinda en fazla parti (baslangic + destek)

# Savas mesaj bit genislikleri
coop_bits_battle_id   = 16
coop_bits_battle_slot = 4
coop_bits_port        = 16
coop_bits_side        = 4

# Lua IPC komut kodlari (battle_ipc.lua <-> module system)
coop_ipc_cmd_none      = 0
coop_ipc_cmd_start     = 1  # Kampanya -> Savas: START <slot> <battle_id>
coop_ipc_cmd_reinforce = 2  # Kampanya -> Savas: REINFORCE <slot> <battle_id> <party_id> <side>
coop_ipc_cmd_end       = 3  # Savas -> Kampanya: END <slot> <battle_id> <winner_side>
coop_ipc_cmd_crash     = 4  # Kampanya ic: savas sunucusu koptu/coktu -> partileri kayipsiz serbest birak
coop_ipc_cmd_ready     = 5  # Savas -> Kampanya: READY <slot> <battle_id> (hedef harita yuklendi, istemci baglanabilir!)
coop_ipc_cmd_social    = 6  # Sahne -> Kampanya: NPC islemi (a=uid, b=islem*65536+arg, c=merkez)
coop_ipc_cmd_social_res = 7 # Kampanya -> Sahne: sonuc (a=uid, b=islem*10+basari, c=deger)

# Kampanya sunucusunda aktif savas slot takibi (p_coop_player_00..03 uzerinde 420+ slotlari)
slot_battle_meta_active     = 420 # 0=bos, 1=aktif
slot_battle_meta_id         = 421 # battle_id
slot_battle_meta_start_ms   = 422 # store_application_time (katilma penceresi hesabi)
slot_battle_meta_reinf_0    = 423 # taraf 0 destek parti sayisi
slot_battle_meta_reinf_1    = 424 # taraf 1 destek parti sayisi
slot_battle_meta_num_p      = 425 # savas dosyasindaki toplam parti sayisi
slot_battle_meta_lead_0     = 426 # taraf 0 lider partisi
slot_battle_meta_lead_1     = 427 # taraf 1 lider partisi
slot_battle_meta_parties_begin = 1900 # 1900..1923: savastaki parti id'leri (en fazla 24). v29'da 430..441 idi
slot_battle_meta_mode          = 442 # 0 = savas, 1 = ortak 3B ic mekan (koy/sehir/han/kale/arena)
slot_battle_meta_center        = 443 # mode=1 ise merkez parti id'si
slot_battle_meta_skind         = 444 # mode=1 ise sahne turu (0..4)
slot_battle_meta_wait_pl       = 445 # READY bekleyen baslatici player_no + 1 (0 = gonderildi)
slot_battle_meta_generation   = 480
slot_battle_meta_saved_bid    = 481
slot_party_coop_perf_slot     = 482
slot_party_coop_perf_bid      = 483
slot_party_coop_perf_generation = 484
slot_party_coop_market_applied = 485
slot_party_coop_market_confirmed = 486
coop_battle_ready_timeout_ms  = 15000 # Time out the request. This never substitutes for READY.
coop_battle_field_scene        = "scn_multi_scene_7" # acik meydan savasi haritasi (Field by the River); savas sunuculari bosta bu haritada bekler

# Karakter olusturma (Native start_phase_2'deki 6 krallik sehri)
coop_start_towns = ["p_town_6", "p_town_8", "p_town_10", "p_town_1", "p_town_5", "p_town_19"]
coop_bits_char_choice = 8
# Savasa tasinan savas becerileri (beceri numaralari)
coop_btl_skills = ["skl_ironflesh", "skl_power_strike", "skl_power_throw", "skl_power_draw", "skl_weapon_master", "skl_shield", "skl_athletics", "skl_riding", "skl_horse_archery"]

# Han
slot_troop_coop_owner_uid = 460  # yoldas: sahibi oyuncunun unique id'si (0 = kimsenin degil). Her yoldas tek.
coop_tavern_max_companions = 3

# Ortak 3B sahnede NPC islemleri (8-bit guvenli olay numaralari)
coop_ev_btl_c2s_npc_use    = 234  # oyuncu F'ye basti: ajan (16)
coop_ev_btl_s2c_npc_panel  = 235  # panel: rol (4), npc asker (16), asker2 (16), adet (16), ucret (24)
coop_ev_btl_c2s_npc_action = 236  # panelde islem: islem (4), arg (16)
coop_ev_btl_s2c_notice     = 237  # sahnede bildirim metni
coop_npc_role_none = 0
coop_npc_role_merc = 1
coop_npc_role_broker = 2
coop_npc_role_companion = 3
coop_npc_role_elder = 4
coop_npc_role_lord = 5
coop_center_act_merc = 1
coop_center_act_prisoners = 2
coop_center_act_companion = 3
coop_center_act_volunteers = 4
coop_npc_use_dist = 400  # cm
coop_ev_btl_s2c_player_look = 238  # oyuncu karakterinin gorunusu: asker (16), cinsiyet (4), isim (str), yuz anahtari (str)

# ---------- v14: Native diyalog koprusu (module_coop_dialogs.py) ----------
coop_ipc_cmd_dlg        = 8   # Kampanya -> Sahne: diyalog paketi (a=uid, b=kapat*256+secenek_sayisi, c=konusulan asker, metin)
coop_ipc_cmd_dlg_start  = 9   # Sahne -> Kampanya: diyalog baslat (a=uid, b=konusulan asker, c=merkez*8+sahne_turu)
coop_ipc_cmd_dlg_choose = 10  # Sahne -> Kampanya: secenek secildi (a=uid, b=secenek no, -1 = kapat)
coop_ev_btl_s2c_dlg_line  = 239  # diyalog: konusulan asker (16), secenek sayisi (8), kapat (4), NPC metni (str)
coop_ev_btl_s2c_dlg_opt   = 240  # diyalog secenegi: no (8), metin (str)
coop_ev_btl_c2s_dlg_pick  = 241  # oyuncu secti: no (8) (255 = kapat)
coop_ev_btl_s2c_dlg_close = 242  # diyalog bitti, pencereyi kapat
coop_bits_dlg_n = 8
coop_dlg_wait_ms = 2500          # F'den sonra bu surede diyalog gelmezse hizli islem paneli acilir
# Konusan oyuncunun askeri (trp_coop_player_NN) uzerinde diyalog durumu (Native troop slotlari 460'a kadar)
slot_troop_coop_dlg_active   = 600
slot_troop_coop_dlg_troop    = 601
slot_troop_coop_dlg_center   = 602
slot_troop_coop_dlg_pparty   = 603
slot_troop_coop_dlg_tparty   = 604
slot_troop_coop_dlg_ctx      = 605
slot_troop_coop_dlg_nopts    = 606
slot_troop_coop_dlg_battle_id = 607 # 0 = harita diyalogu; pozitif deger = sahne oturumu.
slot_troop_coop_dlg_page       = 1480   # which part of a long list he sees
slot_troop_coop_dlg_page_last  = 1481   # 1 = it is the last one
coop_dlg_more_state            = 100000
slot_troop_coop_dlg_opt_e_begin = 610  # 20 secenek: satir no
slot_troop_coop_dlg_opt_r_begin = 630  # 20 secenek: tekrar nesnesi
slot_troop_coop_dlg_opt_n_begin = 650  # 20 secenek: sonraki durum
slot_troop_coop_dlg_pg_begin    = 670  # oyuncuya ozel Native globalleri (20)
slot_troop_coop_dlg_srv_begin   = 690  # adim sirasinda sunucunun kendi degerleri (30)
slot_troop_coop_dlg_scratch_begin = 720 # konusma kazima globalleri
coop_dlg_scratch_max = 270
slot_troop_coop_dlg_scratch_saved_begin = slot_troop_coop_dlg_scratch_begin + coop_dlg_scratch_max
slot_quest_coop_owner_troop = 60     # gorevi alan oyuncunun askeri

# ---------- v15: Arena antrenmani ve turnuva (ortak arena sahnesi) ----------
coop_center_act_arena   = 5   # Sahne -> Kampanya (SOCIAL): arena odulu, arg = altin
coop_center_act_tourney = 6   # Sahne -> Kampanya (SOCIAL): turnuva sampiyonu, arg = altin (+ un, turnuva biter)
coop_arena_act_practice  = 7   # panel: antrenman dovusu baslat (sahne sunucusunda)
coop_arena_act_tourney   = 8   # panel: turnuvayi baslat (sahne sunucusunda)
coop_arena_act_pvp       = 9   # v18: Arena Mod 1 — Yalnizca oyuncular arasi FFA (en az 2 oyuncu)
coop_arena_act_mixed_ffa = 10  # v18: Arena Mod 2 — 16 kisilik Herkes Tek (N oyuncu + 16-N NPC)
coop_arena_mixed_slots   = 16  # toplam arena FFA katilimci sayisi (ornegin 3 oyuncu + 13 NPC)
coop_npc_role_arena = 6
slot_player_coop_ar_in    = 125  # 1 = arena dovusune katiliyor (arena kiyafetiyle dogar)
slot_player_coop_ar_out   = 126  # 1 = turnuvada elendi / antrenmanda dustu (tur bitene kadar dogmaz)
slot_player_coop_ar_kills = 127
slot_player_coop_ar_team  = 128
slot_player_coop_ar_kit   = 129
slot_agent_coop_arena     = 45   # 1 = arena dovuscusu (NPC)
coop_arena_practice_total = 12   # antrenmanda toplam rakip
coop_arena_practice_live  = 3    # ayni anda en fazla rakip
coop_arena_kill_gold      = 5
coop_arena_practice_bonus = 30
coop_arena_tourney_rounds = 4
coop_arena_tourney_prize  = 200  # v41: Native town_tournament_won
coop_arena_tourney_renown = 20
coop_arena_break_ms       = 6000 # turlar arasi bekleme

# ---------- v15 Paket 1: Puruzsuz gecis ve sahne bekleme ----------
coop_btl_expected_wait_sec = 8      # listede gorunmeyen oyuncu icin bekleme (sn)
coop_load_timeout_ms       = 12000 # v18: yukleme ekrani karakter dogana kadar acik kalir (emniyet tavani 12 sn)
coop_entry_timeout_ms      = 120000 # Server: a slow computer may need this long to load the map before HELLO.
coop_client_entry_timeout_ms = 60000 # Client: counted after loading; WELCOME is repeated every 4 s.
coop_battle_init_spawn_cap = 16     # Bolum 5 Kural 3: tek karede en fazla 16 bot (150'ye 1-2 sn'de lag olmadan ulasir)
# ---------- v19: Ortak savas taktik, paralı asker kontrat ve lordluk/dirlik sabitleri ----------
coop_ipc_cmd_order_sync   = 11  # Savas -> Kampanya: taktik emir bildirimi (a=battle_id, b=side*16+grp, c=ord)
coop_ipc_cmd_world_sync   = 12  # Kampanya -> Savas: dunya/dirlik/taraf durumu (a=uid, b=code, c=val)
coop_ipc_cmd_kingdom_req  = 13  # Sahne/Kampanya: paralı asker kontrat / vasallik / dirlik istegi
coop_ipc_cmd_withdraw     = 14  # Iki yon: a=savas_id, b=parti sirasi, c=generation. Oyuncu savastan ayrildi

# Parti ve asker slotlari (mevcut 400..407 ve 460+ slotlarla cakismaz)
slot_party_coop_merc_days     = 408 # paralı asker kontrat suresi (kampanya gunu, 0 = kontratsiz)
slot_party_coop_merc_faction  = 409 # paralı asker bagli oldugu krallik (0 = yok)
slot_party_coop_vassal_fac    = 410 # oyuncunun bagli oldugu krallik / vasallik fraksiyonu (0 = bagimsiz)
slot_party_coop_fief_count    = 411 # oyuncuya ait/atanmis dirlik sayisi

# Krallik / paralı asker / dirlik istek kodlari (cmd = 13)
coop_kreq_merc_hire           = 1   # paralı asker kontrati baslat / yenile (arg1=merkez, arg2=gun)
coop_kreq_vassal_oath         = 2   # kralliga baglilik yemini / vasallik (arg1=fraksiyon, arg2=merkez)
coop_kreq_fief_grant          = 3   # dirlik / merkez atama veya kabul (arg1=merkez, arg2=hedef_uid)
coop_kreq_oath_renounce       = 4   # yemini bozma / kralliktan ayrilma (arg1=fraksiyon, arg2=dirlik_iade_0_1)
# ---------- v20.1: Tam icerik, yagma/kusatma/kitap tick, yoldas sahiplik & rapor slotlari ----------
slot_party_coop_interact_with = 412 # haritada etkilesimde olunan hedef parti (0 = yok)
slot_party_coop_interact_ms   = 413 # etkilesim baslangic zamani (ms)
slot_party_coop_interact_cd   = 414 # etkilesim bitisi sonrasi carpismama korumasi (ms)
slot_party_coop_raid_center   = 415 # gercek zamanli yagmalanan koy (0 = yok)
slot_party_coop_raid_end_h    = 416 # yagma bitis kampanya saati
slot_party_coop_siege_center  = 417 # gercek zamanli kusatilan kale/sehir (0 = yok)
slot_party_coop_siege_ready_h = 418 # kusatma merdiveni hazir olma saati
slot_party_coop_book_item     = 419 # aktif okunan kitap item_id (0 = yok)
slot_party_coop_book_prog     = 446 # kitap okuma ilerlemesi (0..100)
slot_party_coop_last_delta_ms = 447 # son SQLite fark (delta) kayit zamani

coop_map_interact_timeout_ms  = 120000
coop_map_interact_cd_ms       = 3000
coop_zone_max_dist            = 3

coop_ev_c2s_map_dlg_pick      = 110
coop_ev_c2s_camp_action       = 111
coop_ev_c2s_raid_village      = 112
coop_ev_c2s_siege_center      = 113

coop_ev_s2c_map_dlg_line      = 216
coop_ev_s2c_map_dlg_opt       = 217
coop_ev_s2c_map_dlg_close     = 218
coop_ev_s2c_camp_info         = 219
coop_ev_s2c_battle_collide    = 220 # haritada devam eden savasa carpilinca taraf secim menusu (bid, slot, port, can_att, can_def, att_str, def_str)

# ---------- Faz A: Native sureye bagli ortak turnuva kaydi ----------
slot_party_coop_tourn_reg_town = 448 # oyuncunun kayit oldugu turnuva sehri (0 = yok)
slot_party_coop_tourn_ready    = 449 # 1 = kayitli oyuncu sehirde/erken baslatmaya hazir
coop_tourn_wait_ms             = 60000 # ilk yazilandan sonra en fazla bu kadar beklenir
coop_tourn_draw_ms             = 5000
coop_tourn_first_ms            = 90000 # arenaya henuz gelmeyen icin
coop_tourn_round_ms            = 45000 # turlar arasi
coop_tourn_say_ms              = 15000
coop_tourn_after_ms            = 4000  # Native: dovus bitince
coop_tourn_fight_ms            = 480000
coop_tourn_menu                = 1006  # module_coop_v41.py, _OWN_MENU["coop_tourn"]
coop_center_act_tn_bet         = 12    # Sahne -> Kampanya (SOCIAL), 11 = sandik
coop_center_act_tn_lost        = 13
coop_center_act_tn_lord        = 14
slot_agent_coop_tn_k           = 64
slot_player_coop_tn_state      = 7600  # 1 = dovusuyor, 2 = elendi
slot_player_coop_tn_ready      = 7601
slot_player_coop_tn_bet        = 7602  # son bahis yaptigi tur + 1
slot_player_coop_tn_bets       = 7603
slot_player_coop_tn_wins       = 7604
slot_player_coop_tn_won        = 7605  # son turda takimi: 1 kazandi, 0 kaybetti, -1 henuz yok
slot_player_coop_tn_page       = 7606
slot_player_coop_tn_k          = 7607
slot_player_coop_tn_opt        = 7610  # 8 secenek
coop_ev_c2s_tourn_reg          = 114 # action(4: 1=kayit, 2=iptal, 3=hazir/erken baslat), center(16)

# ---------- Faz B & C: Karakter/Parti/Nam/Onur/Esir & Katki Payli Savas Sonu ----------
coop_ev_c2s_char_sync          = 115 # istemci C ekraninda harcanan nitelik/beceri/ustalik esitleme
coop_ev_c2s_party_upgrade      = 116 # troop(16), branch(4), count(8) -> sunucu onayli terfi
coop_ev_s2c_char_sync          = 221 # sunucudan XP, seviye, nitelik, beceri, ustalik, nam, onur, hak iddia
slot_troop_coop_renown_migrated = 473
slot_troop_coop_renown         = 461 # oyuncunun kalici Nam degeri
slot_troop_coop_honor          = 462 # oyuncunun kalici Onur degeri
slot_troop_coop_rtr            = 463 # oyuncunun kalici Hak Iddia Etme (Right to Rule) degeri
slot_troop_coop_init_attr      = 464 # karakter olusturma sonrasindaki baslangic 4 nitelik toplami (C ekrani tavan kontrolu)

# ---------- Alt Faz A: Oyuncu Baglam Izolasyonu (Context Swap) & Sayisal Delta ----------
slot_troop_coop_kingdom         = 465 # oyuncunun bagli oldugu faction ID (bagimsizsa 0)
slot_troop_coop_has_homage      = 466 # derebeylik yemini (0 veya 1)
slot_troop_coop_merc_end_day    = 467 # parali askerlik bitis gunu
slot_troop_coop_own_kingdom_fac = 468 # oyuncuya atanan bagimsiz krallik faction ID (fac_coop_kingdom_1..16)
slot_troop_coop_love_interest   = 469 # aktif kur yapilan leydi troop ID
slot_troop_coop_poems_mask      = 470 # bilinen 5 siir icin bitmask (0..31)

# Faction slotlari (Native max ~180; 200+ cakismasiz)
slot_faction_coop_court_center   = 200 # $g_player_court karsiligi
slot_faction_coop_minister_troop = 201 # $g_player_minister karsiligi
slot_faction_coop_name_set       = 202 # $players_kingdom_name_set karsiligi
slot_faction_coop_owner_troop    = 203 # kralligin sahibi oyuncu troop ID
slot_faction_coop_color = 208
coop_kingdom_colors = (0xFF5544, 0x44AAFF, 0xFFAA22, 0xAA44FF, 0x44FF88, 0xFF66BB,
                      0x66FFEE, 0xEEDD66, 0xEE8844, 0x66BBFF, 0xCCFF44, 0xDD66FF,
                      0x44DDAA, 0xFF8899, 0x88CCEE, 0xDDCC88, 0xCC2266, 0x3355DD,
                      0xBB7733, 0x9944AA, 0x22AA66, 0xFFCCEE, 0x99AAFF, 0x99CC22)

# Gorev sahipligi (60 zaten slot_quest_coop_owner_troop olarak ayrilmis)
slot_quest_coop_owner            = slot_quest_coop_owner_troop

# Alt Faz B: Oyuncu bagimsiz krallik havuzu (kingdoms_begin..kingdoms_end icinde, npc_kingdoms_end disinda)
coop_kingdoms_begin              = "fac_coop_kingdom_1"
coop_kingdoms_end                = "fac_kingdoms_end"

# Sayisal delta paketi (223 S2C_CTX_DELTA: change_mask(10) + yalnizca degisen alanlar)
coop_ev_s2c_ctx_delta            = 223
coop_ctx_bit_kingdom             = 1
coop_ctx_bit_homage              = 2
coop_ctx_bit_merc_day            = 4
coop_ctx_bit_honor               = 8
coop_ctx_bit_rtr                 = 16
coop_ctx_bit_own_fac             = 32
coop_ctx_bit_love                = 64
coop_ctx_bit_court               = 128
coop_ctx_bit_minister            = 256
coop_ctx_bit_name_set            = 512
coop_ctx_mask_all                = (coop_ctx_bit_name_set << 1) - 1

# Ayni Native degerler hem context swap hem de diyalog koprusu tarafindan kullanilir.
coop_ctx_troop_fields = (
    ("$players_kingdom", slot_troop_coop_kingdom),
    ("$player_has_homage", slot_troop_coop_has_homage),
    ("$mercenary_service_next_renew_day", slot_troop_coop_merc_end_day),
    ("$player_honor", slot_troop_coop_honor),
    ("$player_right_to_rule", slot_troop_coop_rtr),
    ("$love_interest_in_town", slot_troop_coop_love_interest),
)
coop_ctx_faction_fields = (
    ("$g_player_court", slot_faction_coop_court_center),
    ("$g_player_minister", slot_faction_coop_minister_troop),
    ("$players_kingdom_name_set", slot_faction_coop_name_set),
)
coop_ctx_native_globals = tuple(g for g, _ in coop_ctx_troop_fields + coop_ctx_faction_fields) + ("$g_coop_cur_player_fac",)

# ---------- Adim 2: Garnizon Yonetimi (119/120/224) & Kervan Harita Ticareti (225) ----------
coop_ev_c2s_garrison_req         = 119 # center(16) -> garnizon degisim ekrani acma istegi
coop_ev_c2s_garrison_sync        = 120 # center(16), n(6), [troop(16), count(10)]*n -> korunumlu garnizon esitleme
coop_ev_s2c_garrison_open        = 224 # center(16), n(6), [troop(16), count(10)]*n -> p_temp_party + change_screen_exchange_with_party
coop_ev_s2c_caravan_trade        = 225 # caravan(16) -> trp_temp_troop uzerinden guvenli kervan ticaret ekrani

# ---------- v17 Tam Surum: Idempotency, 7-FSM, Ekonomi, Bina, 16-Dukkan, Sancak, PvP ----------
slot_player_coop_last_req_id     = 132 # oyuncu bazli son islenen istek kimligi (tekrar/replay korumasi)
slot_party_coop_resting          = 452 # 1 = merkezde konaklama/hizli iyilesme modunda
slot_party_coop_banner_prop      = 453 # oyuncunun sectigi sancak sahne/ikon indeksi
slot_party_coop_pvp_target       = 454 # haritada karsilasilan diger oyuncu partisi

# 7 durumlu savas/sahne sunucusu oturum FSM sabitleri
coop_slot_free                   = 0
coop_slot_reserved               = 1
coop_slot_loading                = 2
coop_slot_active                 = 3
coop_slot_completing             = 4
coop_slot_cleanup                = 5
coop_slot_offline                = 6

# Sehir basina 16 oyunculu bagimsiz isletme (dukkan) slot bloklari (Native center slotlari < 450)
slot_center_coop_ent_begin       = 500 # 500..515: oyuncu_indeksi -> isletme item/tur ID (0 = yok)
slot_center_coop_ent_const_begin = 516 # 516..531: negative Native deadline hour or legacy remaining days.

# Yeni C2S / S2C paketleri (cakismasiz 121..126 ve 226..228)
coop_ev_c2s_center_improve       = 121 # req_id(16), center(16), imp_slot(16) -> timar bina insaati
coop_ev_c2s_set_banner           = 122 # banner_idx(16) -> sancak secimi & harita bayragi senkronu
coop_ev_c2s_rename_kingdom       = 123 # name(str) -> oyuncunun kendi kralligina (fac_coop_kingdom_N) isim verme
coop_ev_c2s_enterprise_buy       = 124 # Retired raw purchase request. Native enterprise uses 128 and 129.
coop_ev_c2s_pvp_action           = 125 # option(4), target_party(16), dialogue token(24)
coop_ev_c2s_camp_rest            = 126 # mode(4: 1=konakla, 0=bitir), center(16) -> hizli iyilesme
coop_ev_s2c_budget_report        = 226 # tax, enterprise result + offset, wages, net + offset (24 bits each)
coop_ev_s2c_kingdom_name         = 227 # fac_id(16), name(str) -> tum oyunculara krallik adi yayini
coop_ev_s2c_pvp_menu             = 228 # target, dialogue token, portrait troop, gender, name, face

# ---------- Native Savas Sonu Ekranlari (Esir Alma + Ganimet Yagmalama, Katki Payli) ----------
coop_ev_c2s_post_battle_pris   = 117 # change_screen_exchange_with_party cikisi: alinan esir yiginlari
coop_ev_c2s_post_battle_loot   = 118 # change_screen_loot cikisi: alinan ganimet esyalari (envanter dogrulamali)
coop_ev_s2c_post_battle        = 222 # zafer ozeti + gercek esir havuzu + trp_temp_troop ganimeti -> mnu_coop_post_battle
slot_party_coop_post_btl_ready = 450 # 1 = haritaya donuste acilacak bekleyen Native savas sonu ekrani var
slot_party_coop_collide_cd     = 451 # 220 S2C_BATTLE_COLLIDE spam koruma zamani (ms)
slot_party_coop_in_post_btl    = 455 # 1 = oyuncu savas sonu menusunde (sunucu partiyi haritada sabit tutar)
slot_party_coop_lock_x         = 456 # menu/diyalog/savas sonu acikken sabitlenen harita X konumu (1/100)
slot_party_coop_lock_y         = 457 # menu/diyalog/savas sonu acikken sabitlenen harita Y konumu (1/100)
slot_party_coop_morale         = 458 # Hardening Phase 3: oyuncu bazli parti morali (0..100, tekil Native globali kullanilmaz)
slot_troop_coop_synced_xp      = 471 # istemcide sunucudan son uygulanan XP (tekrarli seviye atlamayi onler)
slot_troop_coop_btl_banner     = 472 # savas istemcisinde askere/oyuncuya ozel sancak mesh ID
slot_center_coop_force_food_cd = 532 # koyden zorla erzak alma bekleme suresi (kampanya saati)
coop_ev_c2s_post_battle_done   = 127 # savas sonu menusu kapandi -> harita hareket kilidini ac
coop_ev_s2c_world_fiefs        = 229 # Notlar (Q) ekrani icin merkez lord/fraksiyon ve aktif oyuncu listesi senkronu
coop_ev_btl_s2c_party_banner   = 243 # savas sunucusundan parti/krallik/oyuncu bayrak eslesmesi

# v18: Tum 24 Native Warband becerisinin tam senkronu (C ekraninda harcanan hicbir puan kaybolmaz)
coop_sync_skills = [
  "skl_ironflesh", "skl_power_strike", "skl_power_throw", "skl_power_draw",
  "skl_weapon_master", "skl_shield", "skl_athletics", "skl_riding",
  "skl_horse_archery", "skl_looting", "skl_trainer", "skl_tracking",
  "skl_tactics", "skl_pathfinding", "skl_spotting", "skl_inventory_management",
  "skl_wound_treatment", "skl_surgery", "skl_first_aid", "skl_engineer",
  "skl_persuasion", "skl_prisoner_management", "skl_leadership", "skl_trade",
]

_native_skill_rules = {"skl_" + name: (flags & 0xf, maximum) for name, _, flags, maximum, _ in _native_skills}
coop_sync_skill_rules = [(_skill,) + _native_skill_rules[_skill] for _skill in coop_sync_skills]

# Native singleton teklifinin son yazimi ve acik konusmanin bekledigi surum.
slot_quest_coop_revision = 61
slot_quest_coop_last_owner = 62
slot_troop_coop_offer_plus_one = 608
slot_troop_coop_offer_revision = 609
# Native NPC iliski dizisinin ve diyalog kazima alaninin ustunde, alan basina 16 yuva.
slot_troop_coop_speaker = 1260
slot_troop_coop_personal_begin = 1280
slot_party_coop_personal_relation = 556

# ---------- v25: test ekibi raporu ----------
slot_party_coop_volunteers_used = 540 # 1300..1315: oyuncunun bu gonullu teklifinden aldigi asker
slot_party_coop_rescue_center   = 473 # haydut partisi: kurtarilan koy + 1
slot_party_coop_shown_state     = 1321 # istemci: haritada gosterilen koy durumu
slot_player_coop_world_state_ms = 249
slot_player_coop_menu_due_ms = 250  # earliest time a lost settlement menu may be sent again
coop_menu_resend_ms = 2000
coop_interact_lost_ms = 5000  # a map talk that never opened is released after this
slot_troop_coop_starter_bounty  = 474
slot_troop_coop_dlg_lines       = 475  # son diyalog adiminda soylenen satir sayisi
slot_troop_coop_banner_sent     = 476  # istemci: sunucuya bildirilen sancak
coop_starter_bounty_count = 3
coop_starter_bounty_gold  = 150
coop_ev_s2c_world_state = 244 # kendi fraksiyon(8), tum iliskiler(8), koy durumlari(4)

# ---------- Paket 2: savas donusu ----------
# Parti slotlari kampanya kaydindadir. Eski kayitlarda 0 okunur.
slot_party_coop_battle_outcome = 459  # bekleyen savas sonucu ekrani (coop_outcome_*)
slot_party_coop_battle_dead    = 460  # o savasta olen asker
slot_party_coop_battle_wounded = 461  # o savasta yaralanan asker
slot_party_coop_post_btl_ms    = 462  # ganimet ekraninin kilidi ne zaman basladi (ms)
slot_troop_coop_dlg_leave      = 477  # bu konusmada $g_leave_encounter (baska oyuncununkiyle karismasin)
coop_outcome_none    = 0
coop_outcome_victory = 1
coop_outcome_defeat  = 2
coop_outcome_retreat = 3
coop_bits_outcome    = 4
coop_post_battle_lock_ms = 120000  # ganimet ekrani partiyi en fazla bu kadar sabit tutar
coop_battle_escape_ms    = 15000   # yenilgi ve cekilmeden sonra haritada yeni karsilasma acilmaz
coop_collide_lock_ms     = 3500    # taraf secim penceresi icin en uzun kilit
coop_collide_escape_ms   = 8000    # pencere acildiktan sonra ayni savas bu sure yeniden sormaz (uzaklasma payi)
coop_return_left = 3               # 230 kazanan alani: oyuncu savastan kendi ayrildi

# ---------- Paket 3A: oyuncu basina gorev ----------
# Kayit gorev nesnesinin slotlarindadir (Warband kaydina girer): bas + oyuncu sirasi * boy + Native slot no.
slot_quest_coop_rec_begin    = 100
coop_quest_rec_size          = 32
slot_quest_coop_rec_revision = 0   # metin her degistiginde artar
slot_quest_coop_rec_state    = 28  # coop_quest_*, gorev motorda bu oyuncununsa 0
slot_quest_coop_rec_done     = 29  # 1 = bu oyuncu gorevi bitirdi
slot_quest_coop_rec_hours    = 30  # gorevin alindigi saat
slot_quest_coop_rec_value    = 31  # basliktaki sayi
slot_quest_coop_text_begin   = 640 # baslik adlari 3 x 32, gorev metni 160, konum notu 64
coop_quest_text_size         = 320
coop_quest_title_args = 3
coop_quest_text_body  = 3
coop_quest_text_extra = 4
coop_quest_none      = 0
coop_quest_active    = 1
coop_quest_succeeded = 2
coop_quest_failed    = 3
coop_quest_concluded = 4
slot_player_coop_quest_ready     = 251 # 0 = istemcinin gorev listesi bastan gonderilecek
slot_player_coop_quest_sig_begin = 300 # gorev basina son gonderilen ozet
coop_ev_s2c_quest = 246 # tur(4), gorev(8), ture gore alanlar (docs/PROTOCOL.md v27)
coop_quest_msg_clear = 0
coop_quest_msg_state = 1
coop_quest_msg_text  = 2
coop_quest_msg_drop  = 3

# ---------- Paket A: Native menu koprusu (module_coop_menus.py) ----------
# Sunucuda [Coop] native_menus=0 (server/server_config.ini) eski ozel menulere dondurur.
coop_ev_s2c_native_menu = 247 # tur(4), ture gore alanlar (docs/PROTOCOL.md v28)
coop_ev_c2s_menu_pick   = 137 # seri(16), secenek(8): 253 = kamp menusunu ac, 254 = istemci yerel menuye gecti
coop_menu_msg_close = 0
coop_menu_msg_begin = 1
coop_menu_msg_text  = 2
coop_menu_msg_show  = 3
coop_menu_msg_rest  = 4        # serbest bekleme (4 bit): 1 = tiklama, Esc ve bosluk beklemeyi bitirir
coop_menu_pick_reports = 251   # v41
coop_menu_pick_wake  = 252     # beklerken haritaya tiklandi
coop_menu_pick_camp  = 253
coop_menu_pick_local = 254
coop_menu_body = 255         # metin parcasinda secenek no yerine: menu yazisi
coop_menu_max_opts = 20
coop_menu_arg_offset = 1
coop_menu_capture_grace_ms = 45000 # esaretten sonra haritada yeni karsilasma acilmaz
coop_menu_herd_cd_ms = 8000
coop_menu_lost_polls = 4     # menu bu kadar yoklama boyunca gorunmezse istemci yeniden acar
# Oyuncu partisinin (p_coop_player_NN) slotlari. Kayda girer.
slot_party_coop_mnu_active    = 1400 # acik menu + 1
slot_party_coop_mnu_serial    = 1401
slot_party_coop_mnu_nopts     = 1402
slot_party_coop_mnu_target    = 1403 # menunun acildigi merkez veya parti
slot_party_coop_mnu_pending   = 1404 # haritaya donunce acilacak menu + 1
slot_party_coop_mnu_pend_tgt  = 1405
slot_party_coop_mnu_rest_until = 1406 # bekleme bitisi (kampanya saati)
slot_party_coop_mnu_rest_menu = 1407 # bekleme bitince acilacak menu + 1
slot_party_coop_mnu_rest_tgt  = 1408
slot_party_coop_mnu_rest_free = 1409 # 1 = oyuncu yuruyerek beklemeyi kesebilir
slot_party_coop_mnu_rest_hour = 1410 # saatlik isin son calistigi saat
slot_party_coop_mnu_rest_on   = 1411
slot_party_coop_captive       = 1412 # 0 = ozgur, 1 = esir (tutan birlik yok), parti + 1 = esir eden birlik
slot_party_coop_captive_menu  = 1413 # baglanti koparsa devam edilecek esaret menusu + 1
slot_party_coop_mnu_fight     = 1414 # coop_menu_act_*: suren menu savasi
slot_party_coop_mnu_fight_win = 1415
slot_party_coop_mnu_fight_lose = 1416
slot_party_coop_mnu_gang      = 472 # menu icin dogan dusman birligi (kendi uzerinde 1 = isaret)
slot_party_coop_mnu_ally      = 1418
slot_party_coop_mnu_raid      = 1419 # 1 = yagma Native menuden basladi
slot_party_coop_mnu_seeded    = 1420
slot_party_coop_mnu_force     = 1421
slot_party_coop_mnu_mesh      = 1422
slot_party_coop_mnu_rest_len  = 1423
slot_party_coop_mnu_fight_tgt = 1424
slot_party_coop_mnu_opt_e     = 1430 # 20: secenek no
slot_party_coop_mnu_opt_c     = 1450 # 20: istemci islemi
slot_party_coop_mnu_opt_a     = 1470 # 20: istemci islemi bilgisi
slot_party_coop_mnu_regs      = 1490 # reg0..reg65
slot_party_coop_mnu_glob      = 1560 # oyuncunun Native menu degiskenleri
slot_party_coop_mnu_world     = 1700 # adim sirasinda dunyanin kendi degerleri
coop_menu_glob_max = 140
# Istemcide yapilan secenekler (bugunku Native pencere ve ortak sahne yolu)
coop_menu_do_market     = 1
coop_menu_do_scene      = 2
coop_menu_do_rest       = 3
coop_menu_do_garrison   = 4
coop_menu_do_talk       = 5
coop_menu_do_tournament = 6
coop_menu_do_enterprise = 7
coop_menu_do_books      = 8
coop_menu_do_banner     = 9
coop_menu_do_cheat      = 10
coop_menu_do_rename     = 11
coop_menu_do_friends    = 12
# Adim bitince sunucunun yaptigi isler
coop_menu_act_fight  = 1
coop_menu_act_train  = 2
coop_menu_act_revolt = 3
coop_menu_act_siege  = 4
coop_menu_act_walk_in = 5  # bos kale savassiz alinir
coop_menu_act_sortie  = 6  # kusatilan dost sehirden cikis
coop_menu_do_server   = 100 # _EXTRA: sunucudaki coop_menu_act_* isi
# Native menu degiskenleri: her oyuncunun degeri kendi partisinde durur. SIRA DEGISMEZ, yeni ad sona eklenir.
COOP_MENU_GLOBALS = [
  "$g_player_is_captive", "$capturer_party", "$auto_menu", "$auto_enter_town", "$auto_besiege_town",
  "$auto_enter_menu_in_center", "$quest_auto_menu", "$g_town_visit_after_rest", "$g_town_assess_trade_goods_after_rest",
  "$g_player_raiding_village", "$g_player_raid_complete", "$g_village_raid_evil", "$g_leave_town", "$g_leave_town_outside",
  "$g_leave_encounter", "$new_encounter", "$g_encountered_party_2", "$g_enemy_party", "$g_ally_party", "$g_battle_result",
  "$g_next_menu", "$g_improvement_type", "$entry_to_town_forbidden", "$sneaked_into_town", "$cant_sneak_into_town",
  "$town_entered", "$town_nighttime", "$all_doors_locked", "$castle_undefended", "$g_permitted_to_center",
  "$encountered_party_hostile", "$encountered_party_friendly", "$g_defending_against_siege", "$g_siege_first_encounter",
  "$g_player_besiege_town", "$g_siege_method", "$g_siege_method_finish_hours", "$g_siege_force_wait",
  "$g_siege_sallied_out_once", "$g_siege_battle_state", "$g_siege_final_menu", "$g_castle_left_to_player",
  "$g_enemy_surrenders", "$cant_talk_to_enemy", "$g_friend_fit_for_battle", "$g_enemy_fit_for_battle", "$g_mt_mode",
  "$g_last_rest_center", "$g_last_rest_payment_until", "$g_camp_mode", "$g_infinite_camping", "$g_player_icon_state",
  "$g_prisoner_recruit_last_time", "$g_prisoner_recruit_troop_id", "$g_prisoner_recruit_size", "$player_ransom_amount",
  "$qst_collect_taxes_currently_collecting", "$qst_collect_taxes_halve_taxes", "$qst_collect_taxes_hourly_income",
  "$qst_collect_taxes_menu_counter", "$qst_collect_taxes_total_hours", "$qst_collect_taxes_unrest_counter",
  "$qst_train_peasants_against_bandits_currently_training", "$qst_train_peasants_against_bandits_num_hours_trained",
  "$g_train_peasants_against_bandits_num_peasants", "$g_train_peasants_against_bandits_training_succeeded",
  "$qst_eliminate_bandits_infesting_village_num_bandits", "$qst_eliminate_bandits_infesting_village_num_villagers",
  "$g_strength_contribution_of_player", "$g_last_defeated_bandits_town", "$last_sneak_attempt_town", "$last_sneak_attempt_time",
  "$g_total_defeats", "$g_engaged_enemy", "$g_battle_simulation_cancel_for_party",
  # Paket B2: savas menuleri ve fidye
  "$g_encounter_type", "$g_encounter_is_in_village", "$cant_leave_encounter", "$g_joined_battle_to_help",
  "$g_ransom_offer_troop", "$g_ransom_offer_party", "$g_ransom_offer_rejected",
  # v41: oyuncunun kendi olaylari (module_coop_life.py)
  "$g_notification_menu_var1", "$g_notification_menu_var2", "$caravan_escort_state",
  "$g_relation_boost", "$npc_with_personality_clash_2", "$npc_with_personality_match",
  "$g_castle_requested_by_player", "$g_castle_requested_for_troop", "$g_dont_give_fief_to_player_days", "$g_dont_give_marshalship_to_player_days",
  "$g_include_diplo_explanation", "$g_invite_faction", "$g_invite_faction_lord", "$g_invite_offered_center",
  "$g_player_days_as_marshal", "$g_player_follow_army_warnings", "$g_random_army_quest", "$npc_is_quitting",
  "$npc_map_talk_context", "$npc_to_rejoin_party", "$npc_with_grievance", "$npc_with_personality_clash",
  "$npc_with_political_grievance", "$npc_with_sisterly_advice", "$personality_clash_after_24_hrs", "$qst_bring_back_runaway_serfs_num_parties_fleed",
  "$qst_bring_back_runaway_serfs_num_parties_returned", "$qst_follow_spy_meeting_counter", "$qst_follow_spy_meeting_state", "$qst_follow_spy_no_active_parties",
  "$qst_follow_spy_partner_back_in_town", "$qst_follow_spy_run_away", "$qst_follow_spy_spy_back_in_town", "$qst_scout_waypoints_wp_1",
  "$qst_scout_waypoints_wp_1_visited", "$qst_scout_waypoints_wp_2", "$qst_scout_waypoints_wp_2_visited", "$qst_scout_waypoints_wp_3",
  "$qst_scout_waypoints_wp_3_visited", "$supported_pretender", "$supported_pretender_old_faction",
  "$g_player_reading_book", "$nurse_assists_entry",
] + ["$love_interest_in_town_%d" % n for n in range(2, 9)] + ["$num_center_bandits", "$g_last_defeated_bandits_town"]
def coop_menu_glob_slot(name):
  return slot_party_coop_mnu_glob + COOP_MENU_GLOBALS.index(name)

# ---------- Paket B1: dusmanlik, iliskiler, kusatma, fetih (module_coop_conquest.py) ----------
coop_hostile_relation = -40          # Native kusatma baslangicindaki iliski
coop_friend_relation  = 0            # oyuncu kralliklari birbirine tarafsiz baslar
slot_faction_coop_neutral_moved = 207 # fac_kingdom_1: eski +20 iliskileri tasindi
slot_faction_coop_arrays_moved = 205 # fac_kingdom_1: eski kayittaki diplomasi dizileri tasindi
coop_siege_total_cap  = 150          # kusatma sahnesinde ayni anda canli asker (acik alan: 250)
coop_siege_max_start_parties = 16    # garnizon + icerideki lordlar, son 8 yer oyunculara kalir (v31: 18)
coop_siege_first_wave = 40           # ilk savunucular surda, sonrakiler iceriden gelir
coop_siege_breach_cm  = 1200         # bu kadar yakinda iki saldiran varsa sur asildi
coop_siege_stall_ms   = 300000       # Native: 5 dakikadan sonra savunma hucuma kalkar

# ---------- Paket B2: savunma, savas menusu, esir lord (module_coop_defense.py) ----------
coop_battle_auto_slot = 12           # sahne sunucusu istemeyen savas (askerleri gonder): yalniz kampanyadaki kayit
coop_battle_slot_end  = 13
coop_menu_act_charge       = 7       # karsilasilan birlige saldir
coop_menu_act_charge_auto  = 8
coop_menu_act_join         = 9       # haritadaki savasa $g_ally_party yaninda katil
coop_menu_act_join_auto    = 10
coop_menu_act_defend       = 11      # kusatilan kaleyi surda savun
coop_menu_act_defend_auto  = 12
coop_menu_act_raiders      = 13      # koyu yagmalayanlara saldir
coop_menu_act_raiders_auto = 14
coop_menu_act_surrender    = 15
coop_menu_act_help_second  = 16      # arkadasin savasi, iliski ne olursa olsun
coop_menu_act_help_first   = 17
# Oyuncu partisi. Savas baslarken okunur ve silinir.
slot_party_coop_start_ally   = 1850  # ayni tarafta baslayan birlik
slot_party_coop_start_center = 1851  # surunda savunulan yer
slot_party_coop_start_auto   = 1852  # 1 = oyuncu girmez, sonuc hesaplanir
slot_party_coop_open_second  = 1853  # menude $g_encountered_party_2
# Oyuncuyu kovalayan lord birligi
slot_party_coop_hunt_target  = 463
slot_party_coop_hunt_ai      = 464
slot_party_coop_hunt_object  = 465
slot_party_coop_hunt_x       = 466
slot_party_coop_hunt_y       = 467
slot_party_coop_hunt_ms      = 468
# Yenilen lordlar: once konusma, sonra esir ya da serbest
slot_party_coop_beaten_begin = 1860  # 1860..1867 asker no
slot_party_coop_beaten_end   = 1868
slot_party_coop_beaten_party = 470  # konusma icin dogan birlik (o birlikte: 1)
slot_party_coop_hunt_back    = 469  # 1 = karsilasma bitince eski isine doner
slot_party_coop_saved_village = 1871 # yagmacidan kurtarilan koy
slot_party_coop_assault_told = 471  # merkez: hucum haberi verildi
coop_hunt_tick_ms      = 500
coop_hunt_see_dist     = 5
coop_hunt_lose_dist    = 8
coop_hunt_max_ms       = 120000
coop_join_tick_ms      = 3000        # surerken savasin cevresine bu siklikla bakilir (v31: 6000)
coop_join_first_ms     = 15000
coop_siege_attackers_max = 13        # baslangictaki kusatan birlik siniri, kalan yerler savunanlara ve oyunculara
coop_siege_camp_dist   = 6

# ---------- v31: sahne bayraklari, kusatma sonucu, takili birlikler (module_coop_world.py, module_coop_field.py) ----------
slot_troop_coop_btl_side   = 478      # savas istemcisi: bu askerin tarafi + 1 (bayraktan once bildirilir)
slot_agent_coop_sent       = 46       # 1 = taraf, bolum ve bayrak istemcilere gitti
coop_btl_banner_none       = 1        # bayraksiz birlik (0 = bilinmiyor, digerleri mesh no)
coop_btl_agent_table       = "trp_temp_array_b" # istemci: dogmadan once bildirilen ajanlar
coop_btl_agent_table_begin = 10000
coop_btl_agent_table_size  = 4096
coop_btl_agents_per_msg    = 16
# Merkez slotlari
slot_party_coop_storm        = 474   # 1 = hucum suruyor
slot_party_coop_storm_ms     = 475   # hucumun basladigi an (ms), oyunculara katilma payi
slot_party_coop_siege_quiet  = 476   # bu saate kadar yeni kusatma baslamaz
slot_party_coop_siege_told   = 477   # kusatma sahibine bildirildi (kusatan birlik + 1)
# Oyuncu partisi: cevrimdisiyken biriken haberler. tur * 10000 + merkez, fraksiyon
slot_party_coop_mail_begin   = 1880
coop_mail_rows               = 8
coop_mail_besieged = 1
coop_mail_storm    = 2
coop_mail_fallen   = 3
coop_mail_held     = 4
coop_siege_prepare_hours = 24         # Native: initial preparation
coop_siege_decide_hours  = 96         # bu kadar beklenince ya hucum ya geri cekilme
coop_siege_quiet_hours   = 48
coop_siege_lord_dist     = 6
coop_siege_hunt_dist     = 12         # kampindan cikip oyuncu kovalayan lord hala kusatandir
coop_siege_rounds_hour   = 3          # hucum sirasinda saat basina Native tur
coop_siege_grace_ms      = 60000      # yakindaki oyuncuya surlara kosmasi icin sure
coop_siege_aid_dist      = 60
coop_siege_aid_lords     = 4
# Garnizon isteginin reddi (gunlukte neden=)
coop_gar_ok = 0
coop_gar_visit = 1
coop_gar_right = 2
coop_gar_battle = 3
coop_gar_far = 4
coop_gar_stale = 5
# Savas sahnesi turu
coop_field_open    = 0
coop_field_village = 1
coop_field_lair    = 2
coop_battle_size_default = 200
coop_battle_size_max     = 500
coop_battle_size_min     = 40
coop_lair_total_cap      = 60
coop_field_engage_cm     = 3000       # bu kadar yakinda dusman varsa asker kendi basina dovusur
coop_field_engage_archer_cm = 7000
coop_gar_idle_polls = 240            # degisim penceresi menusuz kapandiysa bu kadar yoklama sonra menu doner

# Bir birligin slot dizisi en yuksek yazilan slota kadar uzar ve kayda tam boy girer. Oyuncu partisi olmayan birlikte
# 600 ve ustune YAZMA: 650 birlik x 1870 slot her kaydi megabaytlarca buyutuyordu (v30'a kadar 1280-1871 arasi).
slot_faction_coop_slots_moved = 206   # fac_kingdom_1: eski yuksek slotlar alcaga tasindi
slot_party_old_personal = 1280
slot_party_old_volunteers = 1300
slot_party_old_rescue = 1320
slot_party_old_gang = 1417
slot_party_old_beaten = 1868
coop_save_interval_ms = 300000        # v54c: iki kayit arasi en az sure (60 saniyeydi, her kayit haritayi 0,3 sn durduruyor)
coop_save_result_ms = 60000           # v54c: biten savasin sonucu kaydi bekliyorsa. O zamana kadar sahne yuvasi dolu kalir
coop_save_latest_ms = 420000          # v47: biri haritada gidiyorsa kayit en cok bu kadar bekler
coop_stall_ms = 150                   # v47: oyun dongusunun bu kadar durmasi kayda yazilir
# p_main_party: kayit bekleyen savas sonuclarinin dosyalari (sahne yuvasi + 1, generation). Kayda girer.
slot_party_coop_done_begin = 1940
coop_done_rows = 32

# ---------- v32, Paket S1: savas (module_coop_war.py) ----------
# AI lord birligi. 600'un altinda kalir (yukaridaki nota bak).
slot_party_coop_help       = 478      # katilmaya gittigi savasin yuvasi + 1, -1 = savasta, sonra kendi isine doner
slot_party_coop_help_bid   = 479
# Oyuncu partisi: sehir, kale ya da koyun icinde duruyor
slot_party_coop_inside     = 1872     # merkez + 1
slot_party_coop_gate_x     = 1873
slot_party_coop_gate_y     = 1874
slot_agent_coop_label      = 47       # istemci: ustunde gorunecek bayrak
slot_agent_coop_overlay    = 48       # istemci: isaretin ekran nesnesi + 1
slot_agent_coop_run_ms     = 49       # sunucu: kacmaya basladigi an
coop_war_near_day    = 5              # Native let_nearby_parties_join_current_battle
coop_war_near_night  = 3
coop_war_see_dist    = 12             # surmekte olan savasi gorebilen lord
coop_war_lose_dist   = 20
coop_war_arrive_dist = 3
coop_war_min_men     = 10
coop_wound_tick_ms   = 2000
coop_wound_see_dist  = 15
coop_wound_rows      = 24
coop_wound_stacks    = 12
coop_ev_s2c_wounded  = 248            # gorunen birliklerin yaralilari ve baglilik durumu
# Savas sunucusu
coop_wave_batch      = 16             # bir karede en fazla
coop_wave_first_ms   = 10000          # Native: ilk 10 sn dalga yok
coop_wave_gap_ms     = 5000
coop_wave_gap_wall_ms = 3000
coop_wave_player_ms  = 20000          # askerler sahnesi yuklenen oyuncuyu bu kadar bekler
coop_war_row         = 9000           # _T: dizilis sayaclari ve taktik (savas sunucusu)
coop_war_tac         = 9200           # taraf * 10 + 0 secildi, 1 taktik, 2 x, 3 y
coop_label_dist_cm   = 10000
coop_label_settle_ms = 700
coop_skill_count     = 42             # header_skills.py: butun yetenekler, kullanilmayanlar dahil
coop_battle_ai_parties = coop_battle_max_parties - 8 # son 8 yer oyunculara ayrilir
coop_hunt_news_ms    = 60000

# ---------- v33, Paket YAYIN Kisim 1 (module_coop_release.py) ----------
coop_ev_c2s_window_alive = 138        # 4 bit: 1 menu, 2 konusma, 4 savas sonu. Pencere acikken 2 sn'de bir
coop_alive_send_ms   = 2000
coop_alive_silent_ticks = 12          # 250 ms'lik yoklama: bu kadar sure haber yoksa pencere kapanmis sayilmaya baslar
coop_alive_miss_limit = 24            # 250 ms'lik yoklama: kilit bu sayida acilir
coop_stale_tick_ms   = 5000
coop_move_log_ms     = 1000
coop_move_stuck_ms   = 5000
coop_gate_near       = 30             # 0,30 birim: merkezin tam ustu sayilir
slot_player_coop_alive_mask = 252
slot_player_coop_alive_age  = 253
slot_player_coop_alive_miss = 254     # 254 menu, 255 konusma, 256 savas sonu
slot_player_coop_move_bhvr  = 257
slot_player_coop_move_obj   = 258
slot_player_coop_move_x     = 259
slot_player_coop_move_y     = 260
slot_player_coop_move_ms    = 261     # izlenen istegin ani, 0 = izlenmiyor
slot_player_coop_move_px    = 262
slot_player_coop_move_py    = 263
slot_player_coop_move_log_ms = 264
slot_player_coop_center_ticks = 265
# Haritadaki birlik (600'un altinda)
slot_party_coop_attacker    = 495     # karsilasmada saldiran bu: saldirdigi oyuncu partisi, yoksa 0
slot_party_coop_ignore_mask = 496     # hangi oyunculara dokunmayacak (sira biti)
slot_party_coop_ignore_until = 497    # kampanya saati
slot_party_coop_woken_h     = 498     # son uyandirildigi saat + 1
coop_wake_rows = 12                   # gunluge ayrintisi yazilan duran birlik
coop_gar_rows = 2400                  # sunucu, trp_temp_array_a: gelen garnizon satirlari (kayda girer, dusuk kalsin)
coop_gar_base = 12000                 # istemci, trp_temp_array_a: degisim penceresi acilirken garnizon
coop_gar_ready = 12300                # v42 istemci: garnizonda terfi bekleyen
coop_gar_in = 12600                   # v42 istemci: garnizona, ondan, terfiden sonra garnizona
coop_gar_out = 12900
coop_gar_later = 13200
coop_gar_cells = 13500                # v42 istemci: zindandaki esirler (asker numarasina gore)
coop_gar_cell_rows = 2600             # v42 sunucu: gelen esir satirlari
coop_gar_wanted = 2800                # v47 sunucu: hile dunyasinda istenen birlik (kayda girer, dusuk kalsin)
coop_gar_order = 14500                # v47 istemci: pencere acilirken garnizonun sirasi

# ---------- v34, Paket YAYIN Kisim 2 (module_coop_battle.py) ----------
coop_ev_btl_s2c_fallen  = 245         # dusen ajan (16), dusuren + 1 (16), 1 = baygin (4)
coop_ev_btl_c2s_engine_order = 249    # motorun F tuslariyla verilen emir (5), emir verilen siniflar (10 bit)
slot_agent_coop_blunt    = 50         # sunucu: son darbe kunt
slot_agent_coop_outside  = 51         # sunucu: kusatma sahnesine disaridan geldi
slot_agent_coop_was_x    = 52
slot_agent_coop_was_y    = 53
slot_agent_coop_was_ms   = 54
slot_agent_coop_queue    = 55         # sunucu: 1 = merdivene cikma sirasi onda
slot_agent_coop_rush     = 56         # sunucu: 1 = iki taraf birbirini bulamadi, en yakin dusmana yuruyor
slot_agent_coop_friend   = 59         # istemci: 1 = bizim taraf, 2 = dusman
coop_dot_aim = 60                      # nisana bu kadar yakin dusman isaretlenir
slot_agent_coop_dot      = 57         # istemci: renkli isaretin ekran nesnesi + 1
slot_agent_coop_fell     = 58         # istemci: 1 oldu, 2 bayildi
slot_player_coop_rest_told = 279      # istemciye bildirilen serbest bekleme
slot_player_coop_rest_ms   = 280
slot_player_coop_bound_ms  = 281      # haritadaki bir savasta bagli kaldigi ilk an
slot_player_coop_peer_token = 282
slot_player_coop_peer_mode = 283
slot_player_coop_peer_expiry = 284
coop_peer_main = 1
coop_peer_wait = 2
coop_peer_trade_request = 3
coop_peer_peace_request = 4
coop_peer_war_confirm = 5
coop_peer_ally_request = 6
coop_peer_duel_request = 7
coop_peer_attack_confirm = 8
coop_peer_captor = 9
coop_peer_prisoner = 10
coop_peer_ransom_request = 11
coop_peer_duel_wager_request = 12
coop_peer_pledge_request = 13
coop_peer_leave_service_request = 14
coop_peer_release_service_request = 15
coop_peer_invite_vassal_request = 16
coop_peer_mercenary_request = 17
coop_peer_hire_mercenary_request = 18
coop_peer_duel_wager = 100
slot_player_coop_peer_wager = 289
slot_battle_meta_peer_wager = 2007
slot_player_coop_peer_ally = 285
slot_player_coop_peer_ally_until = 286
slot_player_coop_peer_duel_order = 287
slot_player_coop_peer_ransom = 288
slot_battle_meta_peer_kind = 2004 # 0 normal, 1 player battle, 2 duel
slot_party_coop_peer_captured = 2005 # game hour + 1; prisoner stays in his own party
slot_party_coop_peer_escape_check = 2006
slot_party_coop_peer_return_until = 2008 # bounded scene return grace
slot_party_coop_peer_notice = 2009
slot_party_coop_peer_notice_uid = 2010
slot_battle_meta_peer_pending = 2011 # all scene results: 1 awaiting save, 2 confirmed save
slot_battle_meta_world_id = 2012 # persisted with the session, 0 for legacy saves
slot_party_coop_world_id = 2013 # persistent world identity on p_main_party
slot_party_coop_peer_scene_check_ms = 2014 # throttle presence queries
slot_party_coop_history_known = 2015
slot_party_coop_history_bg = 2016
slot_party_coop_history_child = 2017
slot_party_coop_history_youth = 2018
slot_party_coop_history_reason = 2019
slot_party_coop_history_town = 2020
slot_party_coop_banner_selected = 2021
slot_party_coop_world_test_mode = 2022 # set only during a new test campaign
slot_party_coop_merc_last_pay_week = 2023
coop_history_slots = (slot_party_coop_history_known, slot_party_coop_history_bg,
                      slot_party_coop_history_child, slot_party_coop_history_youth,
                      slot_party_coop_history_reason, slot_party_coop_history_town)
coop_field_duel = 3

# Transient recovery state per connection. Never use saved party slots for wall time.
slot_player_coop_bound_x = 290
slot_player_coop_bound_y = 291
slot_player_coop_bound_attempt = 292
slot_player_coop_unstuck_ms = 293
slot_player_coop_link_pending = 294 # measurement only; reset on each admitted connection
slot_player_coop_link_x = 295
slot_player_coop_link_y = 296
slot_player_coop_peer_mercenary_quote = 297
coop_unstuck_cooldown_ms = 10000
coop_bound_ms       = 1000
coop_frozen_tick_ms = 1000
coop_frozen_ms      = 10000
coop_rest_resend_ms = 2000
slot_player_coop_btl_said = 270        # 270..278 sunucu: sinifa F tuslariyla verilen hareket emri (mordr + 1, 0 = hucum)
coop_color_own   = 0x40E040           # kendi askeri
coop_color_ally  = 0xB266FF           # arkadasin ve dost lordun askeri
coop_color_enemy = 0xFF4040
coop_apart_cm        = 6000           # iki taraf birbirine bu kadar yaklasmadiysa savas durmus sayilir
coop_apart_rush_ms   = 30000
coop_apart_bring_ms  = 60000
coop_apart_wall_ms   = 120000         # surdaki savunma bu kadar daha bekler
coop_unborn_ms       = 30000          # motor bu sure dogurmadigi askeri savastan duser
coop_outer_cm        = 12000          # kusatmaya disaridan gelen en az bu kadar uzakta dogar
coop_rescue_behind_cm = 9000          # savunana gelen destek kusatanlarin kampindan bu kadar geride dogar
coop_rescue_gap_cm   = 4000
coop_queue_per_ladder = 20           # v46: 8 idi, birlikler geride bekliyordu
coop_queue_turn_ms    = 12000        # bu surede yukari cikamayan sirayi tutmaz, denemeye devam eder
slot_agent_coop_queue_ms = 110       # sirasi ne zaman geldi
coop_queue_near_cm   = 3500           # surun dibine ayni anda sirasi gelenler girer
coop_queue_wait_cm   = 3500
coop_queue_dismount_cm = 4500
coop_enemy_near_cm   = 1500           # Native cf_check_enemies_nearby
coop_panel           = 9400           # _T istemci: emir ekrani. 9400 hareket, 9410 binek, 9420 silah, 9430 ates, 9440 secili, 9450 x, 9460 y
coop_outer_row       = 9300           # _T sunucu: 9300.. yan yana dogma sayaci, 9320.. taraf basina hazir, x, y, yon
# Lordun savasa varisi (AI birligi, 600'un altinda)
slot_party_coop_help_eta = 499        # vardigi an (ms)
coop_war_ride_min_ms = 20000
coop_war_ride_max_ms = 120000
coop_war_ride_unit_ms = 6000          # harita birimi basina
# Oyuncu partisi: savastan cekildikten sonra karsilasma menusune donus
slot_party_coop_back_enemy = 1875     # dusman birlik + 1
slot_party_coop_back_ms    = 1876     # beklemeye basladigi an
slot_party_coop_back_own   = 1877     # o savasta kendi kaybi
slot_party_coop_back_foe   = 1878     # o savasta dusmanin kaybi
slot_party_coop_back_from  = 1879     # bu birlikle savasa karsilasma menusunden girdi (birlik + 1)
coop_back_wait_ms = 60000             # haritaya donmeyen oyuncu icin dusman en fazla bu kadar bekletilir
coop_back_quiet_ms = 3000

# ---------- v38 (module_coop_v38.py) ----------
coop_ipc_cmd_warm         = 15       # Kampanya -> bos sahne sunucusu: a=sahne, onceden yukle
coop_lord_help_nobody     = 0        # [Coop] lord_help: suren savasa kimse katilmaz
coop_lord_help_friends    = 1        # oyuncuyla arasi iyi olanlar
coop_lord_help_called     = 3        # v49: only who follows one of the players, asked in a talk as in Native
coop_lord_help_all        = 2        # v37'deki gibi herkes
coop_battle_join_window_all = 900
coop_battle_max_reinf_all = 4
coop_lord_help_relation   = 5        # baska krallikta en az bu iliski, kendi kralliginda 0
coop_menu_act_prisoner    = 18       # kamp: esir oyuncuyla konus
coop_menu_act_oath        = 19       # kamp: kral oyuncuya yemin et
coop_dlg_reply_ms         = 1500     # secimden sonra konusma penceresi yanit icin bu kadar acik kalir
coop_wound_far_dist       = 10000    # 248: v54 tum haritadaki lordlarin baglilik durumu sirayla senkronlanir
slot_agent_coop_stuck_x   = 60       # sunucu: kusatmada yuruyen askerin son yeri
slot_agent_coop_stuck_y   = 61
slot_agent_coop_stuck_n   = 62       # kac saniyedir ayni yerde
slot_agent_coop_detour    = 63       # dolasmasina kalan saniye
coop_stuck_far_cm         = 1800
coop_stuck_step_cm        = 80
coop_stuck_sec            = 5
coop_stuck_detour_sec     = 3

# ---------- v39 (module_coop_v39.py) ----------
coop_center_act_chest     = 11       # 7-10 arena panelinin islemleri, Sahne -> Kampanya (SOCIAL): gizli sandik
coop_mail_raided          = 5        # coop_siege_tell: koyu yagmalaniyor
coop_rent_limit           = 6000     # bir odeme gununde bir yerden en cok, sehirde iki kati
coop_chest_reach_cm       = 250
slot_party_coop_follow    = 2030     # haritada takip ettigi arkadasin birligi + 1
slot_party_coop_chests    = 2031     # alinan gizli sandiklar (bit), kayda girer
coop_ev_c2s_chat          = 139      # tur(4): 0 yazi (str), 1 "yanima gel"
coop_ev_s2c_chat          = 255      # tur(4): 0 yazi, 1 "yanima gel"; ad(str), yazi ya da yer(str)
coop_chat_max             = 160      # bayt
coop_chat_gap_ms          = 700
slot_player_coop_chat_ms  = 298
slot_player_coop_go_ms       = 299 # savasa "baglan" mesaji ne zaman gitti (0 = beklemiyor). Haritada kalirsa yeniden gider
coop_go_again_ms             = 4000
slot_party_coop_wp_new    = 2032     # 2032..2037: savasta artan silah ustaligi, oyuncuya haritada soylenecek yeni deger
slot_party_coop_wp_tell   = 2038     # 1: soylenecek ustalik var
slot_party_coop_rest_days = 2046     # bu hafta sehir ya da kalede gecen tam gun
slot_party_coop_rest_day  = 2047     # son bakilan gun
slot_party_coop_rest_all  = 2048     # 1: o gun her bakista dinleniyordu
coop_talk_trade_base      = 20000    # konusma icinde satis: Native satiri olmayan secenekler
coop_talk_trade_prisoners = 0
coop_talk_trade_books     = 1
coop_wp_cost              = 25       # bir puan icin gereken hasar: bu + simdiki ustalik
coop_wp_max               = 700
coop_ev_c2s_friend        = 140      # tur(4), yoldas(16), sonra ture gore (module_coop_friends.py)
coop_friend_ask           = 0        # esyasini ve becerilerini gonder
coop_friend_wear          = 1        # n(8), n x [yuva, esya, nitelik, miktar]: ustundekilerin yeri
coop_friend_leave         = 4        # yoldas ayrilir
coop_friend_trade_why     = 3        # istemcide ticaret penceresi neden acilmadi (sunucu gunlugune), 7 x 16 bit
coop_friend_point         = 2        # tur(4), secim(8), gorulen deger(10): puan harca

# v39c. Persistent weekly balance and a per-party, server-side ransom quote.
slot_party_coop_wage_debt = 2039
slot_party_coop_week_wages = 2040
slot_party_coop_sale_troop = 2043

# v41. The player's own events (module_coop_life.py).
slot_party_coop_note_begin = 2060     # 16 x (menu + 1 or coop_note_talk + troop, value, value)
coop_note_max             = 16
slot_player_coop_next_note_ms = 799  # session time, separate from encounter protection
coop_note_interval_ms = 15000
coop_note_talk            = 100000
slot_party_coop_life_hour = 2110      # last hour of the campaign that ran for him
slot_party_coop_life_ms   = 2111
slot_party_coop_life_half = 2112      # ms of half an hour, 0 = the half is done
slot_troop_coop_dlg_free  = 479       # 1 = talk with somebody who does not stand in front of the party
coop_talk_win_gear        = 1         # the client opens the companion's equipment, his skills, or the soldiers for a lord
coop_talk_win_sheet       = 2
coop_talk_win_give        = 3
coop_friend_talk          = 5         # c2s 140: speak with him, the server runs the Native talk
slot_party_coop_escort_goal = 480      # on a caravan: the town it promised to a player + 1
slot_party_coop_beaten_looters = 2120  # parties of looters this player has beaten; on p_main_party: all players together
slot_party_coop_beaten_trouble = 2121
slot_party_coop_won_renown = 2122      # renown for the battle that is being settled
coop_ev_btl_c2s_no_body   = 143       # oyuncu sahnede ama kendi karakterini gormuyor (seyirci kaldi)
slot_player_coop_btl_body    = 266     # bu yuzden kac kez yeniden doguruldu
slot_player_coop_btl_body_ms = 267
coop_body_miss_sec = 6
coop_body_max = 4
coop_ev_c2s_discard       = 142       # merkez(16), n(8), n x [esya, nitelik, miktar]: envanter penceresinde atilanlar
coop_ev_c2s_table         = 141       # op(4), side(1), what(2), key(16), id(16), less(1), amount(20): module_coop_table.py
slot_player_coop_table    = 7100      # 7100..7306: the shared table, 0 = closed
coop_menu_do_dungeon      = 15        # client: prisoners into the dungeon of his own place and out of it
coop_peer_realm_request = 19          # v41: a king joins the kingdom of his friend, his own one ends
coop_peer_friend_ransom_request = 20  # v41: somebody pays for a friend of his
slot_player_coop_peer_rows = 7400     # 7400..7415: what the lines of the talk with a player mean
slot_party_coop_duel_lord = 2125      # v41: a duel with this lord is agreed, it starts when the player is free on the map
slot_party_coop_duel_hour = 2126
slot_party_coop_duel_ms   = 2127
slot_party_coop_duel_try  = 2128
coop_menu_act_yield       = 20       # v41: the enemy gave up in the talk, his men become prisoners without a blow
slot_party_coop_beacon_ms  = 2129      # v41: "come to me": until then everybody sees him on the map, 0 = off
coop_beacon_ms             = 90000
slot_center_coop_claim     = 590       # v41: a player asks his king for this place (troop), 0 = nobody
slot_center_coop_claim_h   = 591       # hour of the question
slot_center_coop_claim_as  = 592       # 1 = the king of the game thinks about it, 2 = a king who is a player was asked
coop_scene_dungeon         = 5
coop_field_street          = 4         # a fight between the houses of a town or in the yard of a castle
slot_party_coop_dungeon_pass = 2130    # v41: the guard of this place lets him in (center + 1)
slot_party_coop_break      = 2131      # he called the guards of this place to arms, the cells are behind them (center + 1)
slot_party_coop_talk_back  = 2132      # after the talk he stands before this place again (center + 1)
slot_party_coop_ambush_day = 2133      # one trap in a night
coop_menu_act_parley       = 21        # speak with the commander of the walls
coop_menu_act_siege_auto   = 22        # the soldiers storm, he stays behind
coop_menu_act_break        = 23        # fight the guards of the prison
coop_menu_act_lady         = 24        # meet the lady behind the menu "garden"
slot_party_coop_bet        = 2134      # v41: denars he put on himself, in the tournament of slot_party_coop_bet_town (center + 1)
slot_party_coop_bet_town   = 2135
coop_menu_act_tourn        = 25        # the lists of the tournament
slot_party_coop_sneak      = 2136      # v41: he slipped into this town in disguise (center + 1), until slot_party_coop_sneak_h
slot_party_coop_sneak_h    = 2137
coop_sneak_hours           = 12
coop_menu_act_sneak        = 26        # fight the guards who saw through the disguise
coop_menu_act_spar         = 27        # training field: blows with his own soldiers
slot_party_coop_tourn_due  = 2162      # turnuva: en gec bu anda baslar (ms)
slot_party_coop_tourn_in   = 2163      # dovustugu turnuvanin sehri + 1
slot_party_coop_bet_win    = 2164
slot_party_coop_bet_tier   = 2165
slot_party_coop_tourn_draw = 2166      # menusu yeniden cizilsin
slot_party_coop_tourn_drawn_ms = 2167
slot_party_coop_feast_ok   = 2168      # turnuvada ileri gitti: bu sehrin ziyafetine girebilir
slot_party_coop_feast_at   = 2169      # burada ziyafet vermek istiyor (merkez + 1), qst_organize_feast
slot_party_coop_wed_with   = 2170      # nisanli oldugu lord, qst_wed_betrothed_female
slot_party_coop_mnu_kit    = 2172      # v43: what is worn in the fight of the menu (coop_kit_*), read once when it is packed
slot_party_coop_mnu_men    = 2173      # v43: how many men come with him + 1, 0 = the whole party
coop_kit_none              = 0
coop_kit_village           = 1         # Native village_training: a staff and boots, nothing else, on both sides
coop_kit_spar              = 2         # Native training_ground_training: a staff, on both sides
coop_kit_pilgrim           = 3         # Native sneak_caught_fight: he wears the disguise
coop_kit_staves            = 4         # Native back_alley_revolt: he and three men with quarter staves
slot_party_coop_gate_troop = 2171      # kale kapisina cagirdigi
coop_menu_act_gate_meet    = 33
coop_menu_act_gate_talk    = 34
slot_party_coop_bumped = 2161          # v41: who touched him last on the map + 1, asks again only after they parted
coop_gate_out        = 50             # 0,50 birim: yerden cikan bu kadar yaninda durur
coop_bump_cm         = 55             # haritada bu kadar yaklasan carpmis sayilir
coop_bump_part_cm    = 250
coop_bump_ms         = 200
coop_bump_leave_ms   = 2500           # yerden ciktiktan sonra
slot_party_coop_marshal_seen = 2160    # v41: hour in which the marshal was last in the game
slot_party_coop_manhunt    = 2158      # v41: the fugitive of qst_hunt_down_fugitive drew his sword in this village (center + 1)
coop_menu_act_manhunt      = 29
coop_menu_act_alley        = 30        # the merchant of qst_kill_local_merchant
slot_party_coop_brawl      = 2159      # v41: the drunk in the tavern of this town wants a fight (center + 1)
coop_menu_act_brawl        = 31
coop_menu_act_claimant     = 32        # speak with the claimant whose cause he took up
slot_party_coop_fac_mood   = 2150      # 2150..2155 v41: what his soldiers from each kingdom think of his wars, x100
slot_party_coop_taken_troop = 2156     # prisoners who joined him today: some of them run away in the night
slot_party_coop_taken_size = 2157
coop_menu_act_storm_with   = 28        # storm a place together with the lords who besiege it
slot_party_coop_storm_with = 2144      # their leader + 1 while that battle lasts
slot_party_coop_spar_n     = 2138      # v41: how many of them, 0 = no practice of this kind
slot_party_coop_spar_troop = 2139
slot_party_coop_spar_ratio = 2140      # 0..100
slot_party_coop_spar_count = 2141      # after three fights they rest for an hour, as in Native
slot_party_coop_spar_rest  = 2142
slot_party_coop_spar_hp    = 2143

# ---- v44: weddings, feasts, sitting, eating, dancing (module_coop_v44.py)
coop_ev_btl_c2s_act      = 144        # ne yapiyor (4): coop_act_*
coop_ev_btl_s2c_act      = 145        # tur(4): 0 sahne bilgisi, 1 ajanin durusu, 2 tura ait yazi (docs/PROTOCOL.md v44)
coop_scene_wedding       = 6          # the church: opens instead of the castle hall while a ceremony waits there
coop_act_none            = 0
coop_act_sit             = 1
coop_act_eat             = 2
coop_act_drink           = 3
coop_act_dance           = 4
coop_act_cheer           = 5
coop_act_bow             = 6
coop_act_role            = 7          # guests, bride and the others of the ceremony
coop_center_act_meal     = 15         # Sahne -> Kampanya (SOCIAL): arg = ne (1 yemek, 2 icki)
coop_center_act_wed_done = 16         # Sahne -> Kampanya (SOCIAL): the ceremony is over, he was there
coop_center_act_wed_told = 17         # Kampanya -> sahne: the church is ready
coop_feast_none          = 0
coop_feast_lord          = 1          # a feast of Native
coop_feast_wedding       = 2          # the feast after a wedding of a player
slot_party_coop_wed_center = 2174     # where he marries (center + 1), 0 = no wedding
slot_party_coop_wed_until  = 2175     # hour in which the ceremony or the feast ends
slot_party_coop_wed_state  = 2176     # 1 the church waits, 2 the feast in the hall
slot_party_coop_wed_spouse = 2177
slot_party_coop_meal_hour  = 2178     # last meal that did him good
coop_wed_wait_hours      = 24
coop_wed_feast_hours     = 48
coop_meal_hours          = 24
coop_meal_morale         = 3
coop_meal_health         = 10
coop_price_food          = 5
coop_price_drink         = 2
slot_agent_coop_act      = 70
slot_agent_coop_act_anim = 71
slot_agent_coop_act_chan = 72
slot_agent_coop_act_end  = 73         # ms, 0 = until he gets up
slot_agent_coop_act_hold = 74         # 1 = held in his place (no dynamics)
slot_agent_coop_act_prop = 75         # what he has in his hand + 1
slot_agent_coop_act_seat = 76         # 0 stands, 1 on a bench, 2 on the ground
slot_agent_coop_act_ms   = 77         # last request
slot_agent_coop_act_x    = 78         # place while he is held
slot_agent_coop_act_y    = 79
slot_agent_coop_act_z    = 80
slot_agent_coop_act_rot  = 81
slot_agent_coop_back_x   = 82         # where he stood before
slot_agent_coop_back_y   = 83
slot_agent_coop_back_z   = 84
slot_agent_coop_back_rot = 85
slot_agent_coop_act_once = 86         # 1 = plays once, never sent again
slot_prop_coop_held      = 60         # sahne esyasi: birinin elinde
coop_seat_reach          = 180        # cm. v48: 260 threw him across the room
coop_wed_count           = 60         # saniye: cift geldikten sonra toren bu kadar bekler
slot_player_coop_btl_feast_told = 268 # generation of the scene he was told about

# ---- v45: raising a cup together, arm wrestling, drinking contest (module_coop_v45.py)
coop_act_toast           = 8          # 144: F7
coop_act_wrestle         = 9          # F8
coop_act_contest         = 10         # F9, icki yarisi
coop_act_press           = 11         # J, kac kez (4)
coop_act_clap            = 12         # H: alkis (v46)
coop_center_act_contest  = 18         # Sahne -> Kampanya (SOCIAL): kazandi, arg = yendigi kisi (0 = oyuncu)
slot_party_coop_contest_day = 2179    # gunde bir kez moral ve saygi
slot_agent_coop_con_kind = 87         # 0 yok, coop_act_wrestle / coop_act_contest
slot_agent_coop_con_with = 88
slot_agent_coop_con_lead = 89         # 1 = the one who asked: the state is kept with him
slot_agent_coop_con_bar  = 90         # -1000..1000, plus: the one who asked is winning
slot_agent_coop_con_cups = 91
slot_agent_coop_con_gulp = 92         # 0..100 of the cup in his hand
slot_agent_coop_con_wait = 93         # ms: his cup is being filled
slot_agent_coop_con_from = 94         # ms: beginning of the contest
slot_agent_coop_con_last = 95         # ms of his last report
slot_agent_coop_con_pose = 96
slot_agent_coop_ask_kind = 97
slot_agent_coop_ask_who  = 98
slot_agent_coop_ask_till = 99
coop_ask_ms              = 15000
coop_con_ready_ms        = 3500
coop_con_wrestle_ms      = 12000
coop_con_drink_ms        = 40000
coop_con_cups            = 5
coop_con_fill_ms         = 1200
coop_con_far             = 90         # cm between two who wrestle

# ---- v48: the bar beside the speaker, the inside of an enterprise, the assassin in the tavern, surrender (module_coop_v48.py)
coop_bits_talk_bar       = 9          # 0 = none, 1..201 = relation -100..100, 202..302 = morale 0..100
coop_talk_bar_zero       = 101
coop_talk_bar_morale     = 202
coop_talk_bar_step       = 65536      # sahne paketinde askerin ustunde yolculuk eder
slot_troop_coop_dlg_bar  = 1482
coop_scene_business      = 7          # his own enterprise, never shared
coop_market_no_shelf     = -2         # v56b: a row of a trade that finds no room in a full shop
coop_market_works        = 6          # the warehouse of his enterprise, without prices
coop_talk_win_works      = 4
coop_talk_win_leave      = 5          # Native finish_mission
coop_talk_win_dismiss_drunk = 6       # only the NPC leaves the scene
coop_dlg_dismiss_drunk = 768          # campaign to scene, close code 3
slot_player_coop_btl_bye = 269        # sahne sunucusu: konusma bitince haritaya doner
slot_troop_coop_works_holder = 1990   # usta: heybesi kimin deposu, oyuncu sirasi + 1
slot_troop_coop_works_order  = 1970   # +0..15: 1 = goods stay in the warehouse
slot_troop_coop_works_begin  = 2000   # +100 * player + place: item * 65536 + modifier * 256 + amount
coop_works_step          = 100
slot_party_coop_assassin_hour = 2180
slot_party_coop_mnu_indoor    = 2181  # the fight of the menu is in the tavern
coop_field_tavern        = 5
coop_menu_act_give_up_ask = 35
coop_menu_act_give_up     = 36
slot_agent_coop_glide_x  = 101        # v48: he slides to his seat and back instead of jumping there
slot_agent_coop_glide_y  = 102
slot_agent_coop_glide_z  = 103
slot_agent_coop_glide_ms = 104        # when it began, 0 = he does not move
slot_agent_coop_glide_len = 105
slot_agent_coop_placed   = 106        # 1 = act_x, y, z, rot hold his place
coop_glide_max           = 320        # cm, farther is a new picture of the church
slot_player_coop_btl_fell_ms = 218    # v48, savas sunucusu: ne zaman dustu, 0 = ayakta
slot_player_coop_btl_soldier = 219    # yonettigi kendi askeri (ajan + 1), 0 = kendi karakteri
coop_soldier_wait_ms     = 3000
slot_agent_coop_walker    = 107       # townsman: his number in the town + 1
slot_agent_coop_walk_to   = 108       # entry point he goes to
slot_agent_coop_walk_hold = 109       # he stands and talks until then (ms)
slot_troop_coop_dlg_walker = 1483     # campaign: the townsman he talks with, number + 1
coop_walker_talk_ms       = 12000
slot_player_coop_btl_bag_x    = 700   # scene server: his baggage on the field
slot_player_coop_btl_bag_y    = 701
slot_player_coop_btl_bag_n    = 702   # 0 = none
slot_player_coop_btl_bag_next = 703
coop_bag_max              = 16
coop_bag_reach_cm         = 300
coop_mail_looted          = 6         # coop_siege_tell: his village was burnt
coop_air_village, coop_air_village_night, coop_air_town, coop_air_town_night = 1, 2, 3, 4 # what he hears in the streets

# v49: a duel between two players in the arena
coop_ar_state_duel        = 5         # $g_coop_ar_state: 0 nobody fights, 1 sixteen fighters, 2 tournament, 3 between two rounds, 4 players only
coop_ar_on_stand          = 2         # slot_player_coop_ar_out: 0 he fights, 1 he has fallen, 2 he looks on from the stand
coop_ar_lies_ms           = 3000
coop_ad_kit_own           = 9         # slot_player_coop_ar_kit: his own weapons
coop_ad_ready_ms          = 3000
coop_ad_open_ms           = 30000     # a challenge can be answered this long
coop_ad_most_ms           = 300000
slot_player_coop_ad_page  = 7620      # scene server: 0 none, 1 he may challenge, 2 he is challenged
slot_player_coop_ad_with  = 7621
slot_player_coop_ad_uid   = 7622
slot_player_coop_ad_kit   = 7623
slot_player_coop_ad_ms    = 7624
# the other lords come as with coop_lord_help_friends: ninety seconds, two on each side

# v49: whoever leaves a battle with Tab does not get away, he attacks again or surrenders
slot_party_coop_fled      = 2182      # the enemy he ran from + 1, while his friends still fight that battle
slot_party_coop_fled_hard = 2183      # 1 = the encounter menu that waits for him offers no way out
slot_party_coop_fled_ms   = 2184      # since when he is not on the map
coop_menu_act_fled_back   = 37
coop_menu_act_fled_yield  = 38

coop_clock_slack = 5000 # v50: three minutes of the campaign, a fifth of a second here
coop_order_whose     = 31   # v65: in place of a mordr_* in 249, "tell me again whose men they are"
coop_order_whose_ms  = 4000 # so often he may ask
coop_order_voice     = 30   # v65: 249 as well, the number of his launcher follows (31): the voice of a scene, golauncher/voice.go
coop_voice_key_end   = 1 << 30
slot_player_coop_voice_key = 824 # v65: scene server, 0 = his launcher has no voice
coop_first_order_ms = 6000 # v51: so long after the start of a battle the first order is looked after
coop_party_reply_ms = 5000 # v52: so long the client waits for the party with the number of his last request
slot_player_coop_party_ack = 790 # v52: number of the last request for the party that was answered
# v53
slot_player_coop_inv_ack    = 791   # number of the last layout (103) that was answered
slot_player_coop_gar_serial = 792   # number of the last garrison exchange (120) that was carried out
slot_party_coop_give_to     = 2190  # the lord he promised men in a hall + 1, the window opens when he is back on the campaign server
slot_party_coop_give_ticks  = 2191
coop_window_gap_ms  = 200           # the map stood still so long: a window was open
coop_window_back_ms = 250           # and so long it has to run again before the window counts as closed
coop_window_none_ms = 3000          # the map never stood still: no window came
# v54
coop_touch_cm                = 65   # haritada tiklanan birlige gercek temas mesafesi (0.65 birim)
coop_center_touch_cm         = 200  # yerlesim kapisina gercek temas mesafesi (2.00 birim)
slot_party_coop_phantom_sig  = 2192 # hayalet savas kilitlenme imzasi (asker sayisi)
slot_party_coop_phantom_foe  = 2197 # actual local target, not the stale engine opponent
slot_party_coop_phantom_hour = 2198 # same campaign hour must not advance the counter
slot_party_coop_phantom_cnt  = 2193 # ust uste degismeyen saat sayaci
# v65: 2194 and 2195 before. A pause writes them to every party of the map, and the engine then keeps and saves all
# slots below them as well: from the first pause on, each save took twice as long. 72 and 73 were never used.
slot_party_coop_pause_x      = 72 # host duraklatma x (cm)
slot_party_coop_pause_y      = 73 # host duraklatma y (cm)
# v54b
coop_inv_full_slots          = 100  # inventory management 10: 10 worn + 90 in the bag. coop_inv_max_slots stays the most rows of one message
coop_inv_append_gold         = 16777215 # 213: only the slots behind the first message, the gold does not count
slot_player_coop_wound_cursor = 793 # how far the far lords were told to him (248)
# v54c
slot_agent_coop_born         = 111  # v54d: the body of a player got his health, his place and his baggage. The engine makes it after player_spawn_new_agent
slot_party_coop_shown_with   = 2196 # v54d client: this captured player is shown among the prisoners of that party (+ 1), his own party is hidden. -1 = free, but not in the game
coop_wound_captive           = 32768 # 248, on top of the host: he is a prisoner there
coop_wound_away              = 16384 # 248: he is not in the game, his party stays off the map
slot_player_coop_btl_retell  = 794   # v54d: so many times more he is told whose men they all are
coop_btl_retell_times        = 3
# v56: every town a kingdom (module_coop_v56.py)
coop_town_realms_begin       = "fac_town_realm_1"
coop_town_realms_end         = "fac_town_realms_end"
slot_faction_coop_rows_wide  = 204   # fac_kingdom_1: the rows of diplomacy were moved to 300, 360, 420
coop_town_realm_colors = (0xC23B22, 0x2E86C1, 0xD4AC0D, 0x7D3C98, 0x1E8449, 0xE67E22, 0x5DADE2, 0xAF601A,
                          0x9B59B6, 0x45B39D, 0xEC7063, 0xA9CC3D, 0x5F6A9A, 0xE59FC8, 0x8E6B4E, 0x76D7C4)
# v55: chess in a shared scene (module_coop_v55.py)
coop_act_chess               = 13   # 144: F10. what (4): 0 the key, 1 invites (stake), 2 a move, 3 he gives up or closes; from (6), to (6), becomes (3)
coop_center_act_chess        = 19   # Scene -> campaign (SOCIAL): the winner, arg = stake, instead of the place the unique id of the loser
slot_player_coop_ch_table    = 7640 # number of the white player + 1, 0 = plays no chess
slot_player_coop_ch_side     = 7641 # 0 white, 1 black, 2 looks on
slot_player_coop_ch_with     = 7642 # number of the other one
slot_player_coop_ch_uid      = 7643 # his unique id: the number may belong to somebody else later
slot_player_coop_ch_stake    = 7644
slot_player_coop_ch_until    = 7645 # ms, the move has to be made before
slot_player_coop_ch_ask      = 7646 # who asks him + 1
slot_player_coop_ch_ask_uid  = 7647
slot_player_coop_ch_ask_stake = 7648
slot_player_coop_ch_ask_till = 7649
coop_ch_move_ms              = 180000
coop_ch_near_cm              = 350
coop_ch_stakes               = (0, 100, 500, 1000)
# v56b: a real board in the scene (module_coop_v56b.py)
slot_player_coop_ch_board    = 7650 # server: his board + 1
coop_ch_board_ms             = 20000 # the last position stays that long
coop_ch_cells                = 30000 # client, trp_temp_array_a: what stands on a square
coop_ch_eye                  = (11, -38, 127, -54) # cm from the middle of the board, degrees
coop_bits_host_key           = 24   # 100: the number that the launcher gave to the server and to the game of the host, 0 = a guest
# v57 (module_coop_v57.py)
coop_ev_btl_s2c_dress        = 146  # agent (16), head, body, foot, gloves + 1 (16 each): what a hero wears on the scene server
slot_agent_coop_told_wear    = 112  # client, 112-115: what he wears on the scene server + 1, 0 = nobody told, 1 = nothing
slot_agent_coop_dress_sig    = 116  # scene server: what was told of his clothes
slot_agent_coop_dress_left   = 117  # so many times more
slot_player_coop_btl_dress   = 795  # so many times more he is told what everybody wears
coop_btl_dress_times         = 3
coop_flag_hold_ms            = 300  # the engine shows its flag after the same time
slot_party_coop_aside        = 2199 # he waits beside the battle of this party (+ 1), without it he goes on
slot_party_coop_aside_bid    = 2200 # the battle for which he was sent in once already
coop_menu_act_elder          = 39   # speak with the guild master or the village elder without the walk through the scene
coop_ev_s2c_travel           = 147  # player party (5), morale (7), goods in kg (14), horses in the bags (8), heroes (5): troop (16), riding, athletics, path-finding (4 each), rides (1)
slot_party_coop_travel_sig   = 2201 # what was told of the speed of this player party
slot_player_coop_travel_left = 796  # so many player parties he still has to hear about
coop_travel_step_ms          = 400  # one player party after the other
coop_travel_rows             = 32000 # trp_temp_array_b, only within one script

# ---------- v58: begin as a king, as a lord or beside a friend (module_coop_v58.py) ----------
coop_ev_c2s_start            = 148  # kind (4), of which kingdom (16): who can be chosen?
coop_ev_s2c_start            = 149  # one line: kind (4), number (8, 255 = that is all), whom (16), state (4), troop (16), numbers (8, 8, 12, 12), name (str)
coop_start_adventurer, coop_start_friend, coop_start_king, coop_start_realm, coop_start_lord = 0, 1, 2, 3, 4
coop_start_free, coop_start_gone, coop_start_captive, coop_start_landless, coop_start_fights, coop_start_claimed, coop_start_off = 0, 1, 2, 3, 4, 5, 6
coop_start_may_friend, coop_start_may_office = 1, 2 # S2C_NEED_CHAR
coop_start_king_right, coop_start_lord_right = 50, 5 # right to rule
slto_coop_gone               = 15   # slot_troop_occupation: a player has his place

# ---------- v59: sieges that go on, who rides with whom, caravans (module_coop_v59.py) ----------
coop_ev_s2c_ride             = 150  # 16 times 5 bits: whom this player follows, 0 = nobody
slot_party_coop_siege_wait_ms = 2202 # center: its besieger has lost the connection since
slot_party_coop_ride_told    = 2203 # client: something of this stands under the name of the party
coop_siege_wait_ms           = 120000
coop_market_caravan          = 7    # "center" is the party of the caravan
coop_talk_pick_caravan       = 32   # coop_talk_trade_base + this
coop_talk_win_caravan        = 7
slot_troop_coop_shop_of      = 300  # trp_coop_caravan_NN: the caravan + 1
slot_troop_coop_shop_home    = 301  # where it comes from, its prices
slot_troop_coop_shop_hours   = 302  # its goods are from then
slot_player_coop_caravan     = 797  # the caravan he trades with + 1
slot_player_coop_caravan_ms  = 798  # until then
coop_caravan_ms              = 180000
coop_caravan_hours           = 72

# ---------- v60: more than sixteen players (module_coop_v60.py) ----------
coop_archive_count           = 48   # trp_coop_archive_00..47: so many characters can wait for a place, one sheet more for the exchange
coop_archive_format          = 1    # how the numbers stand in the archive
coop_archive_end             = 606060 # the last number of a character
coop_archive_most            = 60000 # rows of one kind
coop_archive_slots           = 3000 # slots of a player's troop and party that are looked at
coop_archive_quiet_ms        = 600000 # so long nobody takes the place of one who has just left
slot_troop_coop_ar_uid       = 400  # trp_coop_archive_NN: whose character, 0 = nobody
slot_troop_coop_ar_format    = 401
slot_troop_coop_ar_count     = 402
slot_troop_coop_ar_hours     = 403  # when he was put here
slot_troop_coop_ar_level     = 404
slot_troop_coop_ar_men       = 405
# outside the record, so that sheets of v60 to v63 stay as they are (there they are 0)
slot_troop_coop_ar_target    = 371  # 371..377: party generation for each marked quest
slot_troop_coop_ar_quarry    = 378  # 1 + one bit for every quest whose quarry was on the map then, 0 = written before v64
slot_troop_coop_ar_banner    = 379  # the banner he chose himself
slot_troop_coop_ar_foes      = 380  # 380..395: whose was coop kingdom 1..16 then (uid, 0 = nobody)
slot_troop_coop_ar_begin     = 420
slot_party_coop_left_ms      = 2204 # when he left, 0 = before this start of the server
slot_party_coop_left_no      = 2205 # the smaller, the longer he has been away
slot_party_coop_ar_quarry    = 2206 # of a party on the map: a character in the archive has a quest about it
slot_party_coop_ar_generation = 2208 # p_main_party: last generation assigned to a quest target
slot_party_coop_paused_news_ms = 2207 # p_main_party: when the news last went while the map was paused
# more experience than the 24 bits of message 221 hold: the whole number goes before it, older clients ignore this
coop_ev_s2c_big_xp           = 152  # experience / 65536 (16), the rest (16)
coop_ar_ok, coop_ar_here, coop_ar_just_left, coop_ar_busy, coop_ar_family, coop_ar_king, coop_ar_land, coop_ar_office, coop_ar_captor, coop_ar_guest = range(10)
coop_kick_waiting            = 6    # his character waits, all places are taken
coop_xp_wipe                 = -15081508 # add_xp_to_troop with this amount: no experience, level 1 (server patch, golauncher/files.go)
coop_skill_count             = 42
coop_personal_fields         = 6    # slot_troop_coop_personal_begin: _PERSONAL in module_coop_dialogs.py
coop_begin_attribute         = 4    # Native, trp_player
coop_begin_weapon            = 15
coop_begin_points            = (4, 4, 10) # attributes, skills, weapons: the player gives them himself

# ---------- v61: how fast the map runs (module_coop_v61.py) ----------
coop_ev_s2c_pace             = 151  # 0 it stands, 1 Native, 2, 3 (4 bits)
coop_pace_register           = 127  # the patched programs multiply the time of the map with it, nothing else may use it
coop_pace_most               = 3
coop_pace_first              = 994  # C2S_CAMP_ACTION 6: this + 0..3
coop_pace_host, coop_pace_all = 1, 2 # who may change it

# v63: the kingdoms are told one after the other. All of them at once did not fit into one packet, and a guest saw nothing
# new until every piece was confirmed (several round trips each time).
slot_player_coop_politics    = 801  # the next row for him + 1, 0 = nothing told yet
slot_player_coop_quest_more_ms = 819 # next batch of complete quest records, 0 = caught up
slot_player_coop_map_seen = 820      # last complete map sent on this connection
slot_player_coop_map_politics = 823  # v65: coop_politics_signature of that map
slot_player_coop_map_told    = 8000 # v65: 8000 + center - centers_begin: faction * 65536 + lord + 2, as he knows it
coop_map_changes_most        = 40   # more changed places than this: the whole map again (then one message has 1649 bits)
slot_player_coop_world_sent_ms = 821 # avoid sending 244 twice in the same news tick
slot_player_coop_quest_cursor = 822   # first unsent quest, only when a batch is pending
slot_player_coop_quest_revision = 8600 # 8600..8855, keyed by the 8-bit quest id. v65: 1000..2092 is the basket of the market
slot_player_coop_quest_hours = 8300   # 8300..8555
coop_quest_batch_size = 2
coop_quest_batch_ms = 300
slot_player_coop_profile_seen = 803 # 803..818: profile signatures sent to this connection
slot_player_coop_map_due_ms  = 802  # after HELLO: when the whole map goes to him, 0 = nothing waits
slot_faction_coop_told       = 541  # of a kingdom: what was told last (state, leader, marshal, relations), + 1 days and damage, + 2 when (ms)
slot_faction_coop_told_npc   = 544  # the same for a block of 128 lords
slot_faction_coop_told_player = 560 # fac_kingdom_1, + index: profile that was told last
slot_faction_coop_told_at    = 547  # fac_kingdom_1: the row that is looked at next
coop_politics_soft_ms        = 60000 # truce days and war damage change all the time and are told so often
