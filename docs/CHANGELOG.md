# Changelog

## Adım 1 — Sunucu Açılır, Host Bağlanır, İki Oyuncu Haritada (2026-12-12)

- `module_coop_constants.py` eklendi ve `module_constants.py` içine tek satırla bağlandı (`coop_max_players=16`, `slot_player_coop_state=100`, `C2S_HELLO=100`, `S2C_WELCOME=200`, `S2C_KICK=201`, bit genişlik sabitleri).
- `module_troops.py` ve `module_parties.py` sonuna 16'lık oyuncu asker ve parti havuzu (`trp_coop_player_00..15`, `p_coop_player_00..15`) eklendi.
- `module_simple_triggers.py` sonuna `ti_server_player_joined` ve `ti_on_player_exit` kampanya sunucusu tetikleri eklendi.
- `module_coop_scripts.py` eklendi ve `module_scripts.py`'ye minimal bağlantılar kuruldu:
  - `coop_on_game_start` (hayalet `p_main_party` koruması ve sayaç ilklendirme)
  - `coop_server_player_joined` / `coop_server_player_left` / `coop_kick`
  - `coop_on_message_received` / `coop_server_on_message` / `coop_client_on_message` (`S2C_WELCOME` ↔ `C2S_HELLO` sürüm el sıkışması)
  - `coop_party_encounter` ve `coop_can_simulate_battle` (Adım 1 geçici karşılaşma ve harita savaşı çökme koruması — Kural 14, 15, 17)
  - `coop_console_command` (`coop_stats` konsol komutu — Kural 16)
- `tools/start_server.bat` ve `tools/test_lan5.bat` kampanya sunucusu / doğrudan `UDP 7240` test betikleri eklendi.
- `server_config.ini` ve `client/rgl_config.ini` ağ bit genişliği parametreleri (`iNumPlayersLimit=250`, `bBreakWarbandCompatibility=true`, `bLoopbackServer=true`) eşitlenerek 3 saniye sonraki bağlantı kopması giderildi.
- `module_simple_triggers.py` ve `module_triggers.py` sonuna Bölüm 5 Kural 9 koruması eklendi (Native dünya simülasyon zamanlayıcıları istemcide çalıştırılmaz; `rgl_log.txt` sıfır `SCRIPT ERROR` doğrulandı).
- `coop_console_command` (`coop_stats`) içinde `bAutoSplitModuleConsoleCommands=false` iken `-1` gelen `:num_parts` kontrolü ve boşluk kırpma (`str_store_trim`) düzeltildi.
- `module_coop_constants.py`, `module_coop_scripts.py` ve `module_simple_triggers.py` içine detaylı telemetri günlükleri eklendi (katılma/ayrılma/HELLO el sıkışma süresi ms, oyuncu IP, WSE2 sürümü, anlık ping ms, harita `(X,Y)` konumu, oturum süresi sn ve oyuncu bağlıyken 15 sn'de bir otomatik `TELEMETRI` satırı).
- `tools/pack_step1_client.py` eklendi ve ikinci oyuncu testi (T1.4) için `dist/CoopCampaign_Adim1_Client.zip` (4.53 MB, Portekizce `LEIA-ME_PT.txt`, `play_coop_client.bat` ve `connect_direct_ip.bat` dahil) üretildi.
- `docs/PROTOCOL.md` ve `docs/TESTS.md` (Adım 0 GEÇTİ + Adım 1 T1.1/T1.2/T1.3/T1.5/T1.6 GEÇTİ) güncellendi.

## Adım 0 — Geliştirme Ortamı ve Derleme (2026-12-12)

- `CoopCampaign` Git deposu ve klasör yapısı (`module_system/`, `module_files/`, `launcher/`, `tools/`, `docs/`) oluşturuldu.
- Resmi TaleWorlds Warband Native Module System 1.171 taban alındı.
- Resmi WSE2 1.1.5.8 SDK eklentileri ve yamaları `module_system/` içine birleştirildi.
- `Modules\CoopCampaign`, `module_files/`, geliştirici ayarları (`rgl_config.ini`, `server_config.ini`, `campaign.txt`), `tools/install_dev.bat` ve `tools/build_and_install.bat` kuruldu ve tüm Adım 0 kabul testleri geçti.

## v41 (2026-12-22, oyunda denenmedi)

- Ortak masa: oyuncular arası takas (eşya, dinar, asker, esir, iki onay), savaş alanından seçme, lorda asker verme, zindana esir koyma.
- Oyuncuya özel bildirimler: davet, barış teklifi, mareşal çağrısı, toprak kararı, yoldaş dönüşü, sözleşme bitişi, savaş ilanı.
- Krallık: saray ve bakan, vasal fethinde krala sorma, toprak dağıtma, krallıkların birleşmesi, yıkılan krallıkta yeminin bitmesi.
- Zindan sahnesi, kaçırma dövüşü, arkadaş fidyesi. Lordla düello. Kuşatmada teslim görüşmesi, "askerler saldırsın", müttefik kuşatmasına katılma.
- Düşman şehrine kılık değiştirerek girme, casus görevi, gece pususu, handa sarhoş kavgası, eğitim alanında kendi askerlerinle alıştırma.
- Turnuva ve arena ödülleri Native, turnuvada kendine bahis. Raporlar sunucudaki doğru sayılarla.
- Güçlü düşmandan çekilen asker kaybeder. Savaşılan krallığın askerleri küser. Orduya katılan esirlerin bir kısmı gece kaçar.
- Bütün Native görevleri yeniden teklif ediliyor.
- Mareşallik: NPC krallığında lordlar oyuncu vasalı mareşal seçebilir, oyuncuya sorulur. Kral olan oyuncu kendi ordusunun mareşalidir, bakan yoluyla bir lordu ya da vasalı olan arkadaşını atayabilir.
- Taht iddiacıları: salonda bulunur, davası üstlenilir, krallık düşünce tahta çıkar ve oyuncunun krallığı ona katılır.
- Lordun oyuncu hakkındaki düşüncesi artık Native betiklerinde de okunuyor. Lonca ustasından işletme alırken yerin sahibiyle ilişki kontrolü eskiden boş bir değere bakıyordu.
- Başlatıcıda oda arama ve filtre.

## v41e (2026-12-22, oyunda denenmedi)

- Turnuva baştan yazıldı: şehirde liste, herkes hazır olunca ya da 60 saniyede başlama, 64 katılımcı, 2-4 takım, şehrin kendi silahları, turlar arasında hazır olma, bahis, katılımcı listesi, çekilme. Elenen izler.
- Haritada bir birliğe çarpınca konuşma açılır. Yerden çıkan oyuncu yerin dibinde durur.
- Kuşatmada saldıranların desteği kendi kamplarında, savunanlarınki kampın çok gerisinde doğar.
- 19 satırdan uzun konuşma listeleri sayfalanır.
- Ziyafet: davetsiz oyuncu salona giremez, oyuncunun ziyafeti kurulur, kiler o yerin sandığıdır.
- Kale avlusu ve kapıda lordla görüşme.
- Deneme menüsüne "Burada turnuva düzenle" ve "Burada ziyafet ver" eklendi.
- Native denetimi: `NATIVE_DENETIMI_V41.md`.

## v42 (2026-12-22, oyunda denenmedi)

- Garnizon penceresi Native gibi: birlik dolunca "al" düğmesi kapanır, esirler de görünür ve taşınır, pencerede yapılan terfi kalır.
- Esir sınırı pencerede oyuncunun kendi esir yönetimi becerisinden okunur.
- Reddedilen terfi nedenini söyler ve kayda geçer (`TERFI RED`).
- Elindeki esir lordu satın almak isteyen lord artık onu gerçekten alıyor. Eskiden parayı veriyor, esir sende kalıyordu.
- Konuşurken birini esir almak için boş yer artık doğru hesaplanıyor. Eskiden hep dolu sayılıyordu.
- Lordu olmayan kaleye, onu alan vasal asker koyabilir. Kral, vasalının garnizonunu boşaltamaz. İkisi de Native kuralı.
- Protokol 42. v41 ile birlikte oynanamaz, v41c ve v41f dünyaları açılır.
- v41f'teki bütün düzeltmeler bunun içindedir.

## v41f (2026-12-22, oyunda denenmedi)

- Savaş hazır olduğu hâlde haritada kalan oyuncu 4 saniyede bir yeniden çağrılır, önünde duran pencere kapatılır.
- İki oyuncu bir savaşa, düelloya ya da arenaya aynı anda girince ikisi de dışarıda kalıyordu. Oyunun her açılışta aynı "rastgele" bağlantı numarasını seçmesindendi (oyun exe yaması).
- Kral, bakanına söyleyerek kendi yerlerini de derebeylerine verebilir. Eskiden yalnız sahipsiz yerler listeleniyordu.
- Pazar penceresi açıkken askerlerin yediği yiyecek artık alışverişin tamamını bozmaz.
- Garnizondan asker alırken birlik dolunca bunu söyler. Eskiden "liste değişti" yazıyordu.
- Düello ya da savaştan sonra haritada kilitlenen oyuncu artık ayrılabiliyor. Eskiden bu, başkalarının savaşını bitiriyordu (sunucu exe yaması).
- Steam oda isteğine cevap vermezse başlatıcı Steam bağlantısını yeniler ve yeniden dener. Olmazsa ne yapılacağını söyler.
- Başlatıcı paketin adını gösterir (v41f) ve kaydına yazar. Aynı protokolün paketleri dışarıdan ayırt edilemiyordu.
- Başlatıcı 30 saniyede bir harita hattının durumunu yazar (`[TUNEL-OYUN]`), olay raporuna da girer.
- v41c dünyaları açılır. v41e onları bozuyordu: yeni genel değişkenler eskilerin arasına girmişti. v41e kullanılmamalı.

## v43 (2026-12-23, oyunda denenmedi)

22 Aralık akşamı bildirilen 11 hata ve bağlantı.

- Envanterden atılan eşya gerçekten gidiyor. Sunucu eskiden listede olmayan her şeyi geri koyuyordu.
- Gece tuzağında, kılık değiştirip yakalanınca ve zindan baskınında tek başınasın, vergi isyanında yanında üç adam var. Köylerde de gece tuzağı olabilir.
- Fidyeciye, Ramun'a ve Galeas'a esir satılıyor. Motorun sayma işlemi verilen birliğe bakmıyor, hep boş ana birliği sayıyordu.
- Silah ustalığı puanları motorun fiyatıyla hesaplanıyor. Eskiden sunucu iki üç kat fazla puan alıyor, kalanı geri dönüyordu. Çeviklik puanı artık 5 ustalık puanı veriyor.
- Ganimet: küçük birliğin payı artık kesilmiyor (üçte bire kadar düşüyordu), kervandan mal, köylüden ve haydut ininden yiyecek çıkıyor. Dünya kuralı: Native, 2 kat, 3 kat.
- Sahnede karakteri görünmeyen oyuncu 6 saniye sonra yeniden doğar.
- Birlik ekranından yoldaşla konuşma açılıyor. C, P ve I pencerelerinin kapandığı artık görülüyor. Kaybolan menü 1 saniyede geri geliyor, haritada Enter ile yazışma pencere açtıktan sonra da çalışıyor.
- Handaki şehirliler kendi sözlerini söylüyor, kaledeki leydiler oyuncuyu gardiyan sanmıyor.
- Köylü eğitiminde iki taraf da sopa ve çizmeyle, eğitim alanında yalnız sopayla dövüşüyor.
- Bağlantı: sahne sunucusu da yamalandı, savaşta uzaktaki oyuncuya saniyede 10 yerine 30 paket gidiyor. Başlatıcının ana ekranında "Doğrudan bağlantı" seçeneği var (kapalı gelir, herkes açmalı).
- Protokol 43. v42 ile birlikte oynanamaz, v41c, v41f ve v42 dünyaları açılır.

## v44 (2026-12-23, oyunda denenmedi)

- Düğün: evlenen oyuncu için kilise sahnesi. Haritadaki herkese haber gider. Evlenen kale salonuna girince kilise açılır, ötekiler arkasından girer. 60 saniye sonra Native töreni başlar: gelin babasıyla merdivenden iner, sunağa yürür, söz verilir. Evlenen kişi Native filminin çekimlerini görür, ötekiler salonda serbesttir.
- Törenden sonra kale salonunda iki gün ziyafet. Gelin gelinliğiyle orada.
- Hanlarda, salonlarda, kilisede, sokakta: F1 otur ya da kalk, F2 ye, F3 iç, F4 dans et, F5 alkışla, F6 selam ver. Yakında bank ya da sandalye varsa oraya, masaya dönük oturulur. Yoksa yere oturulur.
- Yemek handa 5, içki 2 dinar. Salonda parasız. Günde bir kez +3 moral, +10 can.
- Ziyafette lordlar ve leydiler de dans eder, içer, alkışlar.
- Kale salonunda herkes sivil kıyafetle durur (Native `af_castle_lord`). Önceden zırh ve miğferle duruyorlardı.
- Müzik: han, şehir, ziyafet, arena, savaş, düğün ve harita kendi müziğini çalar.
- Eğitim alanları haritadan kalktı. `$g_coop_training_grounds` 1 yapılırsa geri gelir.
- Native karşılaştırmasından düzeltilenler: `docs/NATIVE_DENETIMI_V43.md`.
- Test dünyası: hile menüsünde "Bu krallıktan bir leydiyle burada evlen".

## v45 (2026-12-23, oyunda denenmedi)

- Birlikte kadeh kaldırma (F7), bilek güreşi (F8), içki yarışı (F9). Yanındaki oyuncuya teklif gider, o da aynı tuşa basınca başlar. Lordlar ve handaki kişiler hemen kabul eder. Leydiler yalnız kadeh kaldırır.
- Bilek güreşi en fazla 12 saniye. J tuşuna basılır, güç az da olsa etki eder (güç 10: 35, güç 30: 45 birim). Saniyede en fazla 12 basış sayılır.
- İçki yarışı: beş kupayı ilk bitiren kazanır. Kupa dolarken basan geriler. Kaybeden yere çöker.
- Kazanan günde bir kez +3 moral alır. Yendiği lordun gözünde +1.
- Savaştan sonra Native zafer ve esaret müziği çalar.
- Oyunun dili başlatıcıdan seçilir: Türkçe, İngilizce, Çince (basit), Rusça, Almanca, Lehçe, Fransızca, İspanyolca. Başlatıcıda ayrıca Portekizce var. Rusçada yalnız modun kendi yazıları çevrili, Native Rusça içermez.
- İngilizce oynayanlara giden Türkçe görev satırları düzeltildi.
- Art arda işlem testleri: takas, zindan ve yarım bırakılan teklifler 1200 adım; sahnede oturma, yemek, dans, yarışma 1500 adım. Eşya, asker, esir ve para sayısı değişmiyor, kimse yerinde kilitli kalmıyor.
- Yoldaşı garnizona bırakma isteği kaldırıldı.

## v48 (2026-12-23, oyunda denenmedi)

- Konuşma penceresinde Native'deki ilişki çubuğu: sayı, çubuk ve sözcük. Yoldaşta moral.
- İşletme: ustanın sahnesi (`coop_scene_business`), her oyuncuya ayrı depo, üretim emri ve haftalık hesap. Satış ve alış pazarın fiyatını etkiler.
- Handa suikastçı, her oyuncuya ayrı. Kuşatılınca teslim olma seçeneği.
- Düğün ve oturma: oyuncu yerine kayarak geçer, oturma uzaklığı 260'tan 180 cm'ye indi, oturanın dönmesi animasyonda kilitlendi.
- Savaşta yaralı düşen oyuncu 3 saniye sonra kendi askerlerinden rastgele biriyle sürdürür, savaş sonuna kadar her düşüşte. Yoldaş seçilmez. Yalnız savaş sahnesinde.
- Sokaklar: 8 yürüyen kişi bölgenin kıyafetiyle, gece yok, 4 muhafız, sokak sesleri, gündüz açık şehir kapısı, para isteyen muhtaç kişi.
- Kale avlusunda ziyarette kuşatma eşyası yok (`remove_siege_objects`). Aynı sahnede kuşatma olursa sahne yeniden kurulur.
- Meydan savaşında eşya yığını (F): önce dolu sadak, sonra çantadaki silahlar.
- Kendi askerini öldürmenin moral cezası. Köy yakılınca ve garnizon çıkış yapınca haber. Zafer müziği sahnede başlar.
- Başlatıcı: LAN (UDP 7238, yalnız kutu işaretliyken yayın yapar, katılma yine Steam üzerinden), yeni resim, sade ana ekran, "Ayarlar" menüsü.
- Native karşılaştırması koddan yeniden çıkarıldı: `NATIVE_DENETIMI_V48.md`.
- Çince: her karakterden sonra boşluk (Çinli bir oyuncu bildirdi). Oyun satırı yalnız boşlukta böler, Native'in Çince dosyaları da böyle. `tools/make_languages.py` kendisi ekler, `texts.json` boşluksuz kalır.

## v47 (2026-12-23, oyunda denenmedi)

- Birlik penceresi: kapanırken "listemi yolla" isteği yanlışlıkla 1 asker geliştirme isteği olarak gidiyordu, sunucu her seferinde reddediyordu (`TERFI RED: asker=0 sayi=1`). Artık sayı 0.
- Deneme dünyasında pencere içi Ctrl+X: sunucunun bilmediği tecrübeyle yapılan geliştirme çözülemezse istemci birliğin son hâlini yollar (111, eylem 8). Sunucu yalnız deneme dünyasında kabul eder.
- Garnizon: `p_temp_party` sunucuda lord savaşlarının hesabında da kullanılıyor ve motor her değişikliği oyunculara kopyalıyordu. Açık penceredeki garnizon siliniyor, yerine o savaşın esirleri geliyordu. Yalnız hesapta kullanılan 18 parti artık `pf_dont_send_to_clients` taşır (`module_parties.py`, eski dünyalarda `coop_server_private_parties`).
- Garnizon penceresi `change_screen_exchange_members`, lorda verme `change_screen_give_members` ile açılır (Native). Eski işlem savaş sonu penceresiydi: başlığı yanlıştı, kapanınca menüden çıkarıyordu.
- Garnizonu boşalmış görünen ama kimsenin alınmadığı pencere sunucuya yollanmaz (`coop_client_garrison_lost`). Garnizonun ve birliğin sırası da kaydedilir (111, eylem 7 ve 9).
- Kayıt: biri haritada at sürüyorsa bekler, en çok 180 saniye (`coop_save_quiet`). Savaş sonucu bekliyorsa beklemez.
- Çok asker geliştirince her istek için değil, sonda bir kez birlik listesi gider. SQLite `synchronous=NORMAL`.
- Ölçüm: sunucuda 150 ms'yi geçen her duraklama `DURAKLAMA` satırı, istemcide bağlantı kaydında `stage=140`.
- Rapor: docs/PERFORMANS_V47.md

## v46 (2026-12-23, oyunda denenmedi)

- Dil: başlatıcı, sunucuları ve oyunu açmadan önce her seferinde kendi dilini `language.txt` dosyasına yazar. Oyunun içinden değiştirilen dil bir sonraki açılışta başlatıcınınkine döner.
- Herkes kendi dilinde: sunucu S2C_WELCOME ile dilini söyler. Dili farklı olan istemci gelen satırın hangi metinden yapıldığını bulur (`lua/coop/text.lua`) ve kendi metniyle söyler. Listeleri başlatıcı `WSE\CoopCampaign\coop_text_<dil>.txt` olarak yazar (`golauncher/texts.go`). Çevrilen yerler: konuşma, menü, bildirim, görev yazısı, yer ve savaş adı, haritadaki birlik adı. Aynı dildeyken hiçbir şey yapılmaz.
- Ayar dosyası olmayan yeni kullanıcıda başlatıcı Windows'un dilinde açılır.
- Mac (Wine): Go'nun UDP soketi Wine'da `wsaioctl 10045` ile açılmıyordu, başlatıcı bunu "port dolu" sanıyordu. Bu durumda doğrudan Winsock soketi kullanılır (`golauncher/udp*.go`). Wine 9 altında tünel testleri geçti, Mac'te denenmedi.
- H ile alkış: ayakta, bankta ve yerde. Kendi animasyonları ve kendi sesi (`tools/make_clap_sound.py`). Bunun için `module.ini` içinde `scan_module_sounds = 1`. Yarışmayı kazananı yakındaki konuklar alkışlar.
- "Birlikte yol al": iki arkadaş birbirine değdikçe konuşma penceresi açılıyordu (23 Aralık 05.09 kaydı). Artık yalnız tıklayınca açılır.
- Unvan: `troop_set_title_according_to_faction` krallık sırasıyla unvan seçiyor, oyuncu krallıkları listeden taşıp kadın unvanı alıyordu. Oyuncu krallığında artık Lord/Leydi. Dünya açılınca eski adlar düzeltilir (`coop_titles_repair`), istemcide de ad değişir (`coop_lord_title`). Aynı taşma günlükteki krallık resminde de vardı.
- Mareşal olan oyuncu kendi seferberlik çağrısını almıyor (`_not_himself`, module_coop_life.py).
- Oyuncu adı: motor emir satırına çok oyunculu profil adını yazıyordu. Kampanya ve sahne sunucusu karakter adlarını `add_anonymous_player` ile önceden bildirir, bağlanan herkes öyle görünür.
- Yüzler: `spawn_agent` her ajana rastgele bir tohum veriyor, yüz iki anahtarın karışımı oluyor. Kahramanların ikinci anahtarı boştu, kel leydilerin nedeni bu. `module_troops.py` sonunda (`_coop_faces`) ve oyuncu yüzü yazılırken ikinci anahtar birincinin aynısı yapılır. Yüzler Native ile aynı.
- Kuşatma: merdiven başına 20 yer (8'di), yer en çok 12 saniye tutulur (`coop_queue_turn_ms`), oyuncunun beklettiği asker yer tutmaz, merdiven yoksa sıra yok, bekleme 35 metrede.
- Kazıklar (`spr_spike_group_a`, `spr_spike_a`) bütün sahnelerde `spr_empty` olur.
- Turnuva: arena ustasındaki eski seçenek 16 kişilik dövüşü açıyordu, artık yol gösterir (`str_coop_v46_tourney_how`). Tur başında henüz doğmamış oyuncu 20 saniye ayakta sayılır.
- Lorda asker ve esir verme (`coop_give_roster`, `mnu_coop_give`) ve zindan, garnizonun Native birlik penceresini kullanır. Yeni mesaj yok: 224 ve 120, `center` yerine lordun birliği. Sunucu yalnız konuştuğu lorda ve yalnız verme yönünde kabul eder.
- Sosyal sahneden çıkan oyuncunun ajanı `agent_fade_out` ile silinir (`coop_btl_visitor_gone`), motorun bıraktığı cesetler saniyede bir temizlenir (`coop_btl_no_corpses`, yalnız barış sahneleri, arena dövüşü sürerken değil).
- Vekil: `coop_own_minister` her oyuncu krallığına ayrı kişi verir (hızlı savaş kahramanları, 11 kişi). Eski dünyalar açılışta düzelir. Başkasının vekili konuşmaz. Yer verme ve yeri kendine alma artık her vekille olur (Native'den bilerek farklı).
- Salondaki kıyafetler kampanyadan gelir (`coop_scene_people`). Eskiden sahne sunucusu yalnız modülün başlangıç eşyalarını biliyordu, 38 leydinin elbisesi yoktu.

## v49 (2026-12-23, oyunda denenmedi)

- Turnuva ve arena: dövüşçülere `agent_set_no_death_knock_down_only` veriliyordu. Native bunu yalnız eğitim alanında kullanır, düşen kalkar. v18'den beri arenada, v41'den beri turnuvada kimse gerçekten yenilemiyordu (23 Aralık 21.42 kaydı: üç oyuncu da ilk turda elendi). Kaldırıldı.
- Dövüşmeyen herkes tribünde: ziyaretçi 50, usta 52 numaralı giriş (Native; 22 arenanın hepsinde var). `slot_player_coop_ar_out` 2 = tribünde. `coop_ar_stand_tick` düşeni 3 saniye sonra oraya koyar ve takım 7 yapar, yoksa NPC'ler ona saldırır.
- `coop_ar_blow`: dövüş sırasında yalnız dövüşenlerin vuruşu sayılır, turnuvada takım arkadaşına zarar yok.
- Turun atları tur bitince gider (`coop_ar_gone`, `coop_ar_strays`). Turnuvada giydirilen sıradan askerin kendi eşyası geri konur, aynı sunucuda sonra savaş oynanıyor.
- Arenada düello: oyuncuya F, kendi ya da arena silahları, 30 saniye içinde cevap. `$g_coop_ar_state` 5, yerler 56 ve 58 (Native mt_arena_challenge_fight). En çok 5 dakika. Bahis yok.
- Huruç seçeneği kaldırıldı (istek). Satır duruyor, koşulu hiç tutmaz. Süren kuşatmaya sonradan giren savunucu zaten surların dışında, kuşatanın arkasında başlar.
- Dünya kuralı: "Düşünce askerle devam": kapalı, rastgele, zayıf, orta, güçlü (`$g_coop_btl_as_soldier`, seçim o an sahadaki askerlerin seviyesine göre). Eski dünyalarda rastgele sayılır.
- Tab kaçış değil. Meydan savaşından Tab ile çıkan karşılaşma ekranına düşer: saldır, askerleri gönder ya da teslim ol. "Ayrıl" ve "geri çekil" satırları o turda yoktur (`slot_party_coop_fled_hard`). Arkadaşları hâlâ dövüşüyorsa `coop_fled` menüsü açılır: geri dön ya da teslim ol (`coop_fled_set`, `coop_fled_tick`). Savaş onsuz kazanılırsa serbest kalır. Kuşatmada saldıran kampına döner, düello, talim, haydut ini ve oyuncuya karşı savaş dışarıda.
- Lord kuralı 3 "Çağırdıkların", yeni dünyalarda varsayılan: oyuncunun yanına yalnız ona eşlik eden lord katılır. Eski dünyalar kayıtlı kuralını korur.
- Oyuncu kralın krallığına kendiliğinden geçen lord `slto_inactive` olur, kralın salonunda bekler (`coop_lord_hall`), Native konuşmasıyla kabul ya da reddedilir. Native bunu `trp_player` ile karşılaştırdığı için oyuncu krallıklarında hiç çalışmıyordu.
- Kuşatılan yerin kapısı kapalı (`coop_gate_shut`): şehir, kale, gizli giriş. NPC lordlar da kuşatılan yere girip savunana eklenmez. Süren kuşatmada savunmaya katılan dışarıda, kuşatanın 90 m gerisinde doğar. Kuşatmadan önce içeride olan surlarda (`@p{n}_in`).
- Dil: Portekizce seçilince oyunun dili "en" yazılır, eskiden önceki dil kalıyordu.
- Dil: `coop_world_names` dünya açılırken ilk kalenin adından kaydın dilini bulur. Ev sahibinin dilinden farklıysa birlik, yer, lord ve leydi adlarını çevirir.

## v50 (2026-12-23, oyunda denenmedi)

- Haritada iki oyuncunun takası hiç açılmıyordu (23 Aralık 23.38 kaydı, v41'den beri). Pencereyi istemcide `coop_client_table_tick` açar, o da yalnız `S2C_CENTER_POLL` gelince çalışır. Sunucu bu iletiyi masada oturan oyuncuya yollamıyordu. Şehirde, savaş ganimetinde ve zindanda bu yüzden fark edilmedi.
- Masa açıkken aynı iki birlik yeniden konuşma açmaz.
- README'lere ilk açılış ve eski sürümden geçiş adımları eklendi.
- Herkesin saati sunucununkiyle aynı: her istemci zamanı kendi sayıyordu, pencere ve savaş arkasında duruyordu. Kampanya sunucusu saniyede bir `get_campaign_time` değerini yollar (`coop_clock_send`), istemci 3 kampanya dakikasından fazla farkı `set_campaign_time` ile düzeltir. Takas penceresi gibi oyunda denenmedi.
- Takas masasında üstte takılı zırh, silah ve at da verilir, adının yanında "(üstünde)" yazar. Alan çantasına alır.
- Dükkânda geri çevrilen alışverişte (başkası aynı malı önce aldıysa) aynı pencerede giyilenler artık üstte kalır.

## v51 (2026-12-24, oyunda denenmedi)

- Savaş başı: motor her oyuncu numarasının son emrini saklıyor. Oyuncu o savaşta bir şey söylemeden önce sınıfların bir kısmı "dur", bir kısmı "hücum" olabiliyordu. `coop_btl_first_order` söylenmemiş her sınıfa hücum verir (doğuşta ve ilk 6 saniye, `coop_first_order_ms`). Oyuncunun askerleri lordların 2 saniyelik taktik beklemesine katılmaz.
- Terfinin geri gitmesi (24 Aralık kaydı: sunucuda hiç `TERFI_RED` yok, istek gelmemiş). (1) Harita, P penceresi bildirildikten sonra 3 kareden fazla çizerse pencereyi kapanmış sayıyordu, terfiler yollanmıyordu. `coop_client_party_late` bunları sonradan yakalar, yalnız terfi yollar, eksilen adamı asla kovmaz. (2) Yolda olan eski `S2C_PARTY_SYNC` yeni terfiyi geri alıyordu. Gönderimden sonra 1,2 saniye (`coop_party_quiet_ms`) gelen eski liste kullanılmaz, sonra birlik yeniden istenir. Hangisinin yaşandığı kayıttan belli değil. Artık yapılan terfi de `TERFI` satırıyla yazılır.
- Tab ile kaçış: haritayı yavaş yükleyen (12 saniye) oyuncu kurtuluyordu. Bağlanırken birliği birkaç birim kayıyor, birlik onarımı da bekleyen düşmanı serbest bırakıyordu. `coop_back_near` onu düşmanın yanında tutar, `coop_party_sweep` bekleyen düşmana dokunmaz (`coop_back_awaits`). Ekran yine açılmazsa nedeni `SAVASTAN_DONUS yok` satırındadır.
- Her savaşın sonunda sahne sunucusu bir satır yazar: `SAVAS_SONU` (kalan askerler, oyuncu sayısı, süre).

## v52 (2026-12-24, oyunda denenmedi)

Yalnız asker yükseltme. v51 düzeltmesi eksikti (ChatGPT incelemesi buldu, simülasyonla doğrulandı).

- Eski liste terfiyi geri alıyordu: v51 koruması yalnız P penceresi açıkken çalışıyordu. Artık istemcinin her birlik isteği numaralıdır, sunucu listesinde son yanıtladığı numarayı taşır. İstemci, beklediği numara gelene kadar öteki listeleri kullanmaz: pencere açıkken, kapandıktan sonra ve geç algılanan pencerede. 5 saniye yanıt gelmezse yeniden ister (`coop_party_reply_ms`).
- Geç algılanan pencerede terfiyle birlikte asker gönderilince hiçbiri yollanmıyordu. Artık ikisi de gider. Terfi yoksa eksilen asker yine yollanmaz.
- Aynı üst askere dönüşen iki türden biri terfi edip öteki gönderilince yanlış asker seçilebiliyordu. Harcanan para hangisinin terfi ettiğini söyler (`coop_roster_fit`). Fiyatları eşitse ayırt edilemez.

## v53 (2026-12-24, oyunda denenmedi)

İkinci ChatGPT incelemesi: birlik, garnizon ve envanter. Her madde kodda arandı.

- Lorda asker verme penceresi kapanınca sunucudaki masa açık kalıyordu (tür 3). Artık istemci kapanışı her zaman bildirir (120, `done`), hiç asker verilmese de.
- Kale salonunda lorda asker verme hiçbir şey yapmıyordu. Konuşma sahneden çıkarır, pencere oyuncu haritaya dönünce açılır (`slot_party_coop_give_to`, `coop_give_tick`).
- Garnizon değişiminde 63 asker türünden ve 40 esir türünden sonrası yollanmadan "söylendi" sayılıyordu. Artık birkaç iletiye bölünür.
- 120 numaralıdır, aynı ileti ikinci kez işlenmez.
- Aynı pencerede iki ve daha çok basamak terfi (acemi → milis → piyade) artık kabul edilir: `coop_roster_solve` ikinci, gevşek geçişte yukarı gelenleri de sayar. Son kararı yine sunucu verir.
- Garnizon penceresindeki terfiden sonra da numaralı birlik isteği gider.
- Pencere kapanışı: harita art arda 3 kare çizince değil, durup yeniden çalışınca kapanmış sayılır (`coop_window_gap_ms`, `coop_window_back_ms`, `coop_window_none_ms`). I ve C de bundan yararlanır.
- Yine de erken kapanmış sayılan I penceresinde giyilenler sonradan yollanır (`coop_client_inv_late`). Eksilen eşya bu yolla atılmaz.
- Menüden sahneye girerken açık pencere önce sonuçlanır (`coop_client_window_flush`): giydiğin sahnede üstünde.
- Eşya atarken yığın büyükse dokunulmaz: eskiden 9 birim atan, 40 birimlik öteki yığını kaybedebiliyordu.
- 103 numaralıdır, 213 yanıtladığı numarayı taşır. Yolda olan eski envanter yeni giyileni geri almaz.
- Birlik listesi 64 yığın taşır (eskiden 63).

Doğru çıkmayanlar: (a) çıkış iletisinin envanterin önüne geçmesi. İletiler sıralıdır, istemci önce envanteri yollar. (b) Aynı seviyedeki iki kaynakta terfi ve gönderme karışması: sonuç ve para aynıdır.

## v54 (2026-12-26)

Native uyumluluk, harita/krallık/diyalog/savaş/sohbet stabilizasyonu ve yeni başlatıcı dünya kuralları.

- **Native tetikleyici düzeltmeleri:** `ST[76]` co-op'ta etkinleştirildi (yıkılan krallıklar elenir, `coop_realm_lost`, `cf_coop_rebel_won`, `coop_oaths_end` çalışır). `ST[65]`/`ST[21]`/`ST[26]` oyuncu zindan/garnizonlarına dokunmaz. AI lordların dost zindanlara güvenli esir bırakması ve 72 saatlik turnuva bahis oranı yumuşaması etkinleştirildi. `ST[77]` nişan süresi ve `ST[94]` lord taraf değiştirme bildirimleri tüm oyunculara göre düzenlendi. Köy yağmasında yoldaşın Yağma (`Looting`) becerisi sayılır.
- **Krallıklar ve vasal devri:** Kullanılmayan/kurulmamış `fac_coop_kingdom_1..16` artık başlangıçta ve her yüklemede `sfs_inactive` ve lidersiz (`-1`) tutulur (`Player Kingdom 4..16` ve bağımsız oyuncunun hükümdar görünmesi düzeltildi). Kral olan oyuncu başka bir krallığa (NPC veya oyuncu krala) katıldığında: elinde kale/şehir bulunan vasal arkadaşı varsa krallık yıkılmaz ve taht o vasala devredilir; toprağı olmayan vasal ve paralı asker oyuncular ise zorla yeni krallığa çekilmez, otomatik bağımsız maceracı olur ve bildirim alır (taht iddiacısı zaferinde isyan ekibi birlikte tahta geçer).
- **Harita hayalet lordları, kasma ve temas mesafesi:** `248 S2C_WOUNDED` artık dönen imleçle tüm Kalradya'daki uzak lordları da eşler; istemci her saniye imkânsız yapışmaları (oyuncu/köylü/kervan/düşman merkez içindeki AI birlikleri) ayırır. `coop_party_sweep` 3+ saat kayıpsız kilitlenen `IZ-SAVAS` hayalet savaşlarını kırar, `coop_war_loosen` ayrılan lordu uzağa alır; `join_battle` `Invalid Party ID` koruması eklendi. Harita temas yarıçapı sıkılaştırıldı (`coop_touch_cm=65`, `coop_center_touch_cm=200`, `coop_bump_cm=55`, `coop_zone_max_dist=3`).
- **Pencere, envanter, diyalog, köy yağması, savaş ve sohbet:** `I ↔ P ↔ C` doğrudan geçişinde önceki pencere önce gönderilir; dükkândan zırh aldıktan hemen sonra han/salona girilirken bekleyen envanter onayı tamamlanana kadar sahne isteği ertelenir (çıplak doğma biter); Envanter Yönetimi 10 (96–99. yuvalar) 2 parçalı gönderilir. Krallığa katılmayı bekleyen lordların boş diyalogu (`cf_coop_scene_speaker` + `coop_lord_arrives`) ve yoldaş konuşmasında eski noktaya TP (`coop_dlg_map_start` + `nr_encounter_unlock`) düzeltildi. Köy yağması `mnu_village_loot_complete` sıfıra bölme koruması ve yedek ganimet eklendi; `qst_destroy_bandit_lair` ortak görev olarak tüm ilgili oyunculara yazılır. Savaş başı ön-doğan botların scripted modu temizlenir, `mordr_hold` oyuncu konumuna sabitlenir ve `F1` basılı tutarak zemin bayrağıyla konumlandırma eklendi. Oturma animasyonu titremesi (`coop_pose_keep`) giderildi. `battle_ipc.lua` yeni sahne başlarken `M.chat_cursor`'u ileri alır (han/arena eski sohbet tekrarı biter).
- **Başlatıcı ve ev sahibi kontrolleri:** Yeni dünya kuralları: Haydut Gelişimi (`bandit_scale`), Harita YZ (`campaign_ai`), Dövüş YZ (`combat_ai`), Harita Zaman Hızı (`time_speed`), Hile Menüsü (`cheats`: Kapalı / Sadece Ev Sahibi / Herkes + oda listesinde `Hileler Açık` rozeti). Ev sahibi (`p_coop_player_00`) için **oyun içi harita zaman kontrolü** (`Ctrl+P` duraklat/devam, `Ctrl+-` yavaşlat, `Ctrl++` hızlandır, `Ctrl+0` normal %100 + Kamp menüsü seçenekleri) ve Launcher canlı duraklat/devam (`wpause`/`wresume`). Geçersiz Warband klasörü hatasında eksik dosya adı gösterilir; Workshop dosya bütünlüğü kontrolü geçici Steam güncellemelerinde yeniden denenir. Steam SDR rölesi korunur (IP gösterilmez).

## v54b (2026-12-26, oyunda denenmedi)

v54'ün baştan okunması. v54 yayınlanmadığı için protokol 54 kaldı. v54 ile v54b birbirine bağlanamaz (uyum kimliği farklı).

- Envanter Yönetimi 10: envanter penceresi açıkken gelen 213'ün ikinci parçası çantayı boşaltıp altını 16.777.215 gösteriyordu. Artık birinci parçanın arkasına eklenir.
- 96-99. yuvaya konan eşya atılmış sayılıp siliniyordu, sunucu da bu yuvaları düzenlemiyordu. `coop_inv_full_slots = 100` ile ikisi de tanır.
- Uzak lordların eşlenmesi (248) bütün oyuncular için tek imleç kullanıyordu, bir oyuncu ötekinin turunu başa alabiliyordu. Artık oyuncu başına (yuva 793).
- Duraklatma, başka bir birliğe ya da yere bağlı birlikleri yerinden oynatmaz.
- v54'ün 10 yeni yazısı yalnız İngilizceydi: Türkçe ve altı dil eklendi.
- Başlatıcı: eksik Atölye indirmesinde eksik dosyanın adını ve ne yapılacağını söyler (`err_download`).
- v53 sonrası terfi testleri (10-30 tür, iki basamak, iki oyuncu aynı anda) pakete girdi.

## v54c (2026-12-26, oyunda denenmedi)

- Haritadaki dakikalık donma: 24-25 Aralık kayıtlarında 150 ms'yi geçen 515 duraklamanın 500'ü otomatik kayıttı (ortanca 0,3 saniye, 60 saniyede bir). Kayıt aralığı 5 dakika oldu (`coop_save_interval_ms`), haritada giden varsa en çok 7 dakika (`coop_save_latest_ms`). Biten savaşın sonucu sahne yuvasını tuttuğu için onu bekleyen kayıt yine 1 dakikada bir yapılır (`coop_save_result_ms`). Son oyuncu çıkarken ve oda kapanırken hemen kaydedilir. Sunucu çökerse birkaç dakika gidebilir.
- Ev sahibi, dünyaya ilk giren karakter sayılıyordu: duraklatma, hız ve "Sadece Ev Sahibi" hilesi başkasına geçebiliyordu. Başlatıcı artık sunucuya ve ev sahibinin oyununa aynı sayıyı verir (`host_key`), 100 onu taşır. Sayı gelmezse eskisi gibi ilk karakter.
- Başlatıcının duraklat düğmesi oyundaki Ctrl+P'yi ve kamp seçeneğini izler (`PAUSE_STATE` satırı).
- Kaçak katil görevi (gergin adam): dövüş yalnız köy menüsünde açılıyor, adam sahnede öyle duruyordu. Artık konuşma bitince oyuncu sahneden çıkarılır, menüde "Fight the murderer you have found" vardır. Görevi olmayan oyuncu bu dövüşü başlatamaz.

## v54d (2026-12-26, oyunda denenmedi)

- Her savaşa tam canla başlanıyordu: `player_spawn_new_agent` yalnız işaret koyar, gövdeyi motor sonra yapar. `coop_btl_spawn_player` gövdeyi hemen sorduğu için can, eşya kalitesi, sur dışına yerleştirme ve savaş çantası hiç uygulanmıyordu. Artık gövde doğunca bir kez `coop_btl_player_born` çalışır (ajan yuvası 111). Savaş sonundaki canın haritaya dönmesi değişmedi.
- Savaş sunucusu her oyuncunun doğduğu canı ve zırhı yazar (`DOGUS`). Haritada giydiği zırh gövdeyle gelmediyse giydirir (`EKSIK_ZIRH`). Savaşta çıplak görünmenin nedeni kanıtlanmadı, bu satırlar onu gösterecek.
- Savaşın başında emir verilememesi: oyuncunun gövdesi doğduktan sonra üç saniye boyunca hangi askerlerin onun olduğu yeniden söylenir. Verilen her emir kayda geçer (`EMIR`). Neden kanıtlanmadı.
- Esir düşen oyuncu, onu esir alanın yanında ayrı birlik gibi değil esirler listesinde görünür. Yalnız öteki oyuncuların ekranında: sunucudaki birliği ve kendi ekranı değişmez.
- "Hile Menüsü" kuralı yalnız test sürümünde görünür. Yayın sürümünde her dünyada 0 sayılır, eskiden hileyle açılmış dünyalarda da.

## v55 (2026-12-26, oyunda denenmedi)

- Toprak takası: oyuncular arası takas masasında dördüncü sayfa, "Topraklar" (`FIEF`, 141'de ne = 3). Aynı krallığa yeminli iki oyuncu (ya da kral ile vasalı) şehir, kale ve köy verip alabilir, eşya ve dinarla birlikte de olur. Kale köyüyle gider. Garnizon, zindan, yapılar ve birikmiş vergi yerinde kalır. Kuşatma, yağma, haydut, süren savaş ve bekleyen toprak isteği varken olmaz; kralın sarayı verilmez. Onaydan sonra her şey yeniden sayılır. O krallığın oyuncularına bildirilir, kayda `TOPRAK_TAKASI` yazılır.
- Satranç: ortak sahnede (arena ve zindan dışında) başka oyuncunun yanında F10. Bahis 0, 100, 500 ya da 1000 dinar. İkisi oturur, tahta ekranı kaplar. Kuralların hepsi sahne sunucusunda (`lua/main.lua`, `coop.chess`): rok, geçerken alma, terfi, şah, mat, pat, üç tekrar, elli hamle, yetersiz taş. Hamle süresi 3 dakika. Çıkan, kopan ya da pes eden kaybeder. Yanlarında F10'a basan izler. Bahsi kampanya öder, kaybedenin kesesindekinden fazlasını almaz (`SATRANC_BAHSI`).
- Taşlar `mesh_white_plane` parçalarından çizilir, yeni dosya yok. Kareler 16:9 ekranda kare görünür.
- Protokol 55. Yeni betikler, yazılar ve sunum listelerin sonunda, kayıt düzeni değişmedi.

## v56 (2026-12-26, oyunda denenmedi)

- Kaos dünyası: dünya kurarken "Dünya" kuralı (`world_kind`, 0 normal, 1 kaos). 22 şehrin her biri şehrin adıyla ayrı krallık. Kralı olan 6 şehir Native krallığında kalır, 16 şehre yeni krallık verilir (`fac_town_realm_1..16`). Şehrin lordu kral olur. Kale eski krallığının en yakın şehrine, köy bağlı olduğu yere gider. Lordlar yerine göre, topraksızlar lordu en az olana dağılır. Hepsi birbirine düşman başlar, yapay zekâ kralları aralarında barış yapmaz, oyuncu krallarla barış yapılabilir.
- Yeni krallıklar grup listesinin SONUNDA. WSE2 1.1.5.8 `mbGame::loadFactions` incelendi: kayıttaki grup sayısı modülünkinden azsa yüklenir, fazlaysa hata verir. Yani eski kayıt v56'da açılır, v56 kaydı v55'te açılmaz.
- Native'in "bütün krallıklar" aralıkları derlenirken iki aralığa genişletilir (`module_coop_v56.widen`). Kaos olmayan dünyada yeni krallıklara hiç dokunulmaz.
- Krallık başına diplomasi dizileri 220/245/270 yerine 300/360/420'de, eski kayıtta bir kez taşınır (`coop_faction_rows_move`). Merkezlerdeki son keşif saatleri 350 yerine 2300'de, eski dünyada sıfırdan başlar.
- 229 siyaset iletisi (bayrak 8) artık krallık başına bir ileti ve kaos biti taşır. Protokol 56.
- Kral ya da lord olarak başlama ve "Arkadaşının yanında başla" bu sürümde yok.

## v56b (2026-12-26, oyunda denenmedi)

- Dil: çeviri listeleri oyun klasöründe duruyordu, WSE2'nin istemcisi ise `%storage%` olarak Belgeler klasörünü okur. Listeler hiçbir oyuncuda açılmadı, yabancı dildeki sunucudan gelen yazılar boş kaldı. `text.lua` artık önce `../../../WSE/CoopCampaign/` altına bakar. Gerçek istemcide denendi.
- Yazı tipi: launcher (`fonts.go`) oyunun batı ve Çin yazı resimlerini oyuncunun bilgisayarında birleştirir, `Modules/CoopCampaign/Data/languages/<dil>` ve `Textures/languages/<dil>` altına yazar. 3755 yaygın Çince işaret batı dillerinde, ğ/ş/Kiril de Çince oyunda görünür. Gerçek istemcide denendi.
- Satranç: tahta sahnede gerçek bir masada durur (`module_coop_v56b.py`, `Resource/coop_chess.brf`, `tools/make_chess_brf.py`). Taşları sunucu oynatır, handa herkes görür. Oyuncu tahtaya kendi gözünden bakar. Eski pencerede taşlar yüzlerce parçaydı, oyunun çizim sınırı dolunca alt sıralar kayboluyordu.
- Arena ve turnuva: motor, takımı 2 veya 3 olan oyuncuya asker vermez (izleyici). Turnuva dört renkten birini kurayla veriyordu. Oyuncunun takımı artık 0 veya 1 kalır, renk askerine verilir (`coop_ar_colours`). Dövüş başlarken eski askerin gitmesi "bayıldı" sayılmaz.
- Meyhane, salon ve sokakta F1-F10 artık askerlere emir vermez.
- Terfi: istemci, çantasını bilmediği sürece kendi pencerelerini saymıyordu. Artık çantayı gelene kadar ister, bildirilmeyen pencerenin terfilerini de gönderir. Sunucu reddettiği her terfiyi yazar (`neden=5`: savaşta veya esir).
- Dükkân doluysa satış geri alınmaz: para ödenir, mal tüccarın deposuna gider. Sandık ve depolarda kural aynı kaldı.
- "Harita hızı" adı "Takvim hızı" oldu. Birliklerin hızı değişmez: istemci motoru parti hızı çarpanını kendi başına hesaplar, yalnız sunucuda değiştirmek haritayı takıltır.
- Rapor: karakter adları da gizlenir. Sahneden çıkan oyuncu ve oyunun kapanış kodu yazılır.
- WSE2 1.1.5.9: test paketleri iki sürümü de tanır. İki sürüm aynı odada buluşamaz, launcher bunu söyler. Varsayılan 1.1.5.8.

## v56c (2026-12-26, yerel aday)

- Co-op katmanında hızlı P ve I geçişleri, atlı harita simgesi, handaki sarhoşun seçimleri ve kuşatma bitiş bildirimi düzeltildi.
- Dolu dükkânda önceki sürümün bahsettiği ek depo yazımı yoktu. Artık sığmayan satış satırları oyuncuda kalıyor ve para yalnız teslim edilen mallar için aktarılıyor. Karışık sepetler tek işlem olarak kalıyor.
- Python 2.7 Kaos koşulları, satrançta birden fazla piyon terfisi, ilk açılışta Logs dizini ve Portekizce başlatıcıdaki yazı tipi seçimi düzeltildi. Kayıt, menü ve garnizon tanı bilgileri güncellendi.
- WSE2 1.1.5.8 ile izole v53 kayıt yükseltmesi, sahne ve kurtarma testleri geçti. Gerçek çok oyunculu kabul açık. Ayrıntılar [v56c kontrol raporunda](V56C_KONTROL_20261226.md).

## v57 (2026-12-26, v61 paketiyle çıktı, oyunda denenmedi)

- Birliklerin aniden katılması: motor, savaşa yakın lordu oyuncunun partisine bağlayabiliyordu. Oyuncunun partisine bağlanan yabancı birlik en geç bir saniyede çıkarılır, savaş bitene kadar kenarda bekler (`coop_guests_out`).
- F1: motorun kendi emir tuşları sahnede kapatılır, bayrak ışını ve F1-F6 emri yeniden çalışır. Handa F1 ile oturma da bu yüzden çalışmıyordu.
- Handa çıplak kalma: sahne sunucusu her kahramanın giydiğini üç kez bildirir (olay 146).
- Lonca başkanı ve köy muhtarıyla sahneye girmeden, şehir ve köy menüsünden konuşma.
- Haritadan sahneye geçerken sunucu listesi yerine resim (`Resource/coop_ui.brf`, `game_variables.txt`).
- Haritada akıcılık: istemci, öteki oyuncuların birlik hızını motorla aynı sayılardan hesaplar (olay 147).

## v58 (2026-12-26, v61 paketiyle çıktı, oyunda denenmedi)

- Yeni karakter bir kralın tahtını ya da bir lordun yerini toprakları, garnizonu ve ordusuyla alabilir, ya da haritadaki bir arkadaşının yanında başlar (`module_coop_v58.py`). Ev sahibi `start_roles` kuralıyla kapatabilir.
- Dünya kuralı "Dünya" üçüncü değeri: altı krallık savaşta başlar.

## v59 (2026-12-26, v61 paketiyle çıktı, oyunda denenmedi)

- Kuşatan oyuncu düşerse kuşatma iki dakika bekler. Kamptaki arkadaşı hemen, aynı krallığın lordu süre bitince devralır (`module_coop_v59.py`).
- Haritada kimin kiminle yol aldığı birliğin adının altında yazar.
- Kervanla ticaret: malı ve parası kervana ait ve kalıcı, fiyatlar geldiği şehrin fiyatlarıdır.

## v60 (2026-12-27, v61 paketiyle çıktı, oyunda denenmedi)

- 16'dan fazla kayıtlı oyuncu: yerler dolunca en uzun süredir girmeyen, toprağı olmayan karakter kaydın içindeki arşive yazılır (`trp_coop_archive_00..48`), sahibi dönünce geri okunur. En çok 48 karakter bekleyebilir. Aynı anda oynayan yine en çok 16 kişidir.
- Yeri başkasına verilmeyenler: ev sahibi, son 10 dakikada çıkan, savaşta, esir, kuşatmada, evli ya da nişanlı, toprak ya da krallık sahibi, mareşal, taht davası güden, elinde esir lord olan, yanında yabancı kahraman taşıyan.
- Arşiv dünyayla aynı kayıt dosyasındadır, ikisi hiçbir zaman farklı saate ait olamaz. Ev sahibi `more_players` kuralıyla kapatabilir.
- Kampanya sunucusu yaması: `add_xp_to_troop` tek bir özel sayıyla tecrübeyi siler (`serverPatches`). Yama yoksa kimsenin yeri verilmez.
- Native: yeni karakterin 5 nitelik ve 4 beceri puanını motor rastgele dağıtıyordu, çünkü yalnız `trp_player` ayrıcalıklıdır. Artık Native'deki gibi 4 nitelik, 4 beceri ve 10 silah puanını oyuncu kendisi verir.
- Motor tek seferde en çok 29.999 tecrübe alır. Yeniden bağlanan yüksek seviyeli oyuncu ekranında düşük seviye görüyordu, savaş sahnesindeki kahramanların seviyesi de eksik kalıyordu. Tecrübe artık parça parça verilir (`coop_add_xp`).

## v61 (2026-12-27, oyunda denenmedi)

- Harita hızı: numpad 0 durdurur, 1 normal, 2 ve 3 iki ve üç kat. Birlikler, günler ve ücretler birlikte hızlanır. Launcher'da başlangıç hızı (`map_speed`) ve kimin değiştirebileceği (`map_speed_who`). "Takvim hızı" ayrı kural olarak duruyor.
- Bir oyuncu savaşta, handa, kalede ya da başka bir sahnedeyken hız 1x'in üstüne çıkmaz, çıkmışsa 1x'e döner ve herkese yazılır.
- Sunucu ve istemci motoru haritanın zamanını yazmaç 127 ile çarpar. İkisi birlikte yamalandığı için harita takılmaz.
- v57–v61'in bütün yazıları tr, en, cns, ru, de, pl, fr, es dillerinde, launcher ayrıca pt.
- Native denetimi: kurulu Native dosyalarıyla derlenmiş hâlde karşılaştırma, `docs/NATIVE_DENETIMI_V61.md`.
- Protokol 61. Kayıt sürümü 1601 kaldı: v53–v56c kayıtları açılır, v61 kaydı eski sürümde açılmaz.

## v61b (2026-12-27, oyunda denenmedi)

- Kral, lord ya da arkadaşının yanında başlama: seçim penceresinden açılan isim ekranı görünüyor ama tıklama almıyordu, "Maceraya Başla" sunucuya hiç gitmiyordu. İsim ekranını artık alttaki menü (`mnu_start_phase_2`) açar.
- Türkçede "Geri" ve "Bir saniye..." ile birkaç menü satırı, Rusçada menü düğmeleri İngilizce kalıyordu.
- Harita hızı tuşları harflerin üstündeki 0-3. v61'de tetik yalnız beklerken ya da Ctrl basılıyken çalışıyordu, at sürerken tuşlar okunmuyordu (`module_triggers.py`).
- Oturan oyuncunun duruşu 3 saniyede bir yeniden yollanıyor, istemci onu her seferinde kaldırıp oturtuyordu. Aynı duruş artık yeniden başlatılmaz (`coop_pose_set`).
- Oturma duruşu 8 saniyede bitiyordu, artık son karede kalır (`amf_keep`).
- Sunucunun diliyle görünen yazılar: birkaç cümlelik metinler (şehir ve köy tanımı) cümle cümle eşleşmediği için çevrilmiyordu (`text.lua`). Sancak ve gece satırlarının bazı dillerde çevirisi yoktu (`make_languages.py`).
- Çince yazı tipine eklenen ğ, ş, ı, ü ve Kiril harfleri küçük, yukarıda ve yanındaki harfin parçasıyla çıkıyordu (`fonts.go`).
- Değişken sırası v61 ile aynı, yeni değişken sona eklendi: v61 dünyaları açılır.
- Protokol 61 aynı. Paketler farklı olduğu için herkes v61b kurmalı.

## v61c (2026-12-27, oyunda denenmedi)

- Harita hızı istemcide yalnız tuşa basınca işleniyordu: misafirler 1x'te kalıp takılıyor, savaştan sonra 3x'te kalınabiliyordu. Artık olay 151 gelince ve haritanın her karesinde yazılır (`pace_now`).
- Karakter ya da krallık adı yazarken 0-3 tuşları harita hızını değiştirmez.

## v61d (2026-12-27)

- Yoldaş hikâyeleri (`WTstorya/b/c`): sunucu uzun paragraflar yerine hikâye bölümü ve şehir kodu yollar; istemci 16 yoldaşın tüm paragraflarını ve şehir adını kendi Native dilinde açar. Lua çevirisi CRLF/LF satır sonlarını da tanır.
- Kaos barış teklifi kuyruğu: kendi partisine açılan bildirim menüsü kapanınca genel etkileşim beklemesi yerine yalnız sonraki mektup için 15 sn beklenir; oyuncular arada birbirine tıklayıp konuşabilir ve ticaret yapabilir.

## v62 (2026-12-27, Steam Atölye yayını)

- v60 karakter arşivi güvenliği: arşiv okunmadan önce yapı ve sürüm ön doğrulaması (`_archive_layout`) yapılır; okuma başarısız olursa arşivdeki kopya asla silinmez ve yuva temizlenerek geri alınır.
- Arşiv iç işletme doğrulayıcısındaki (`_archive_list`) bozuk kayıt başa sarma ve 60.000 turluk kısır döngü hatası giderildi.
- Arşivlenen oyuncunun yalnızca NPC krallıklarıyla değil diğer oyuncu krallıklarıyla da savaş/barış ilişkisi korunur (`kingdoms_end` + `(neq, ":fac", ":own")`).
- Savaş sonu hızlı esir/ganimet alma (`coop_server_battle_claim`, `coop_table_take_spoils`): art arda tıklamada veya iki oyuncunun aynı anda almasında 1,2 sn küresel bekleme reddi kaldırıldı; Envanter Yönetimi 10 yuvaları (`96–99`) ganimet alımına açıldı.
- Başlatıcı Dünya Kur özet kutusuna harita hızı, hızı değiştiren, başlangıç rolü ve 16+ oyuncu kuralları eklendi.
- Protokol 62 (`testBuild=""`, hilesiz kamu Atölye sürümü). v53–v61d kayıt düzeniyle uyumludur (`variables.txt` sırası korundu).

## v63 (2026-12-27, Steam Atölye yayını)

- Köy büyüğü ve lonca ustasıyla menüden konuşma yeniden çalışır (kapanma, donma ve haritaya atılma yok), görev oradan alınabilir.
- Sığır ve gece haydutu görevleri her oyuncu için ayrı sayılır.
- Sarhoş ve gergin adam dövüşleri konuşma biter bitmez başlar.
- Birlik penceresi erken kapanınca askerler artık kaybolmaz. Haftalık bütçe ve takılı kalan haydut birlikleri düzeltildi.
- Misafirlerde daha az kısa donma: krallık haberleri tek seferde değil, satır satır gider (`coop_politics_tick`).
- Protokol 63. Herkes güncellemeli.

## v64 (2026-12-28, Steam Atölye yayını)

- Odaya katılırken ve savaştan dönerken veri küçük parçalar hâlinde gelir: önce birlik, envanter ve karakter, sonra harita, ardından görevler.
- Durdurulmuş oyuna katılan da görevleri ve dünya haberlerini alır.
- 16'dan fazla oyunculu dünyalarda arşivden dönüş: görevler, krallık ilişkileri ve sancak düzeltmeleri.
- 16 milyonun üstündeki tecrübe korunur (olay 152).
- Protokol 64. Herkes güncellemeli.

## v65 (2026-12-28, Steam Atölye yayını)

- Sahnelerde sesli konuşma (deneme, varsayılan kapalı: başlatıcı > Ayarlar): savaş, han, kale, köy ve şehirde yakındakiler duyar, uzaklaştıkça ses kısılır. Mikrofon seçilen tuşla (varsayılan F11) açılıp kapanır. Haritada yoktur. Ses, Steam bağlantısı üzerinden başlatıcıdan başlatıcıya gider (`golauncher/voice.go`, `module_files/lua/main.lua`).
- Köydeki haydutlara saldıran iki oyuncu artık tek savaşta dövüşür; köylüler düşman tarafta durmaz.
- Yanında bilgisayarın yönettiği müttefikler varken oyuncu kendi adamlarına yeniden emir verebilir.
- Misafirlere daha az harita verisi: yer el değiştirince yalnız değişen yerler gider.
- Katılırken çalan tecrübe sesleri susturuldu.
- Protokol 65. Herkes güncellemeli.
