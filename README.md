# Mentalist

[![CI](https://github.com/KadirKayacan/Mentalist/actions/workflows/ci.yml/badge.svg)](https://github.com/KadirKayacan/Mentalist/actions/workflows/ci.yml)
[![Docs](https://github.com/KadirKayacan/Mentalist/actions/workflows/docs.yml/badge.svg)](https://kadirkayacan.github.io/Mentalist/)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://github.com/KadirKayacan/Mentalist)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Mentalist** — terminal tabanlı, **doğrulanmış** kullanıcı adı araması. Sherlock/maigret tarzında çalışır ama
tek bir HTTP durum koduna bakıp tahmin yürütmez: her site için gerçek davranış ölçülerek
yazılmış bir tespit kuralı taşır. Emin olamadığında **UNKNOWN** der — asla yanlış
"bulundu/bulunamadı" üretmez.

**227 platform.** Varsayılan olarak yalnızca **hesap bulunan** platformları gösterir; tüm
sonuçları görmek için `--all` kullanın.

Siber güvenlik, LinkedIn, TikTok, Threads, Facebook, Spotify, Behance, Vimeo, geliştirici
toplulukları, sosyal ağlar, tasarım, müzik, oyun, blog, freelancer ve daha fazlası.

Tek dosya, sıfır zorunlu bağımlılık (Python standart kütüphanesi). `curl` varsa otomatik olarak
yedek HTTP motoru olarak kullanılır.

```
$ ./mentalist.py torvalds

  mentalist 2.10.1  ·  227 sites  ·  2026-12-13 15:40

  torvalds  ·  58 found  ·  227 sites checked

  ┌──────────────┬──────────┬──────────────────────────────────────────────────┐
  │ SITE         │ CATEGORY │ URL                                              │
  ├──────────────┼──────────┼──────────────────────────────────────────────────┤
  │ GitHub       │ coding   │ https://github.com/torvalds                      │
  │ Keybase      │ coding   │ https://keybase.io/torvalds                      │
  │ TikTok       │ social   │ https://www.tiktok.com/@torvalds                 │
  │ Spotify      │ music    │ https://open.spotify.com/user/torvalds           │
  │ Letterboxd   │ other    │ https://letterboxd.com/torvalds/                 │
  └──────────────┴──────────┴──────────────────────────────────────────────────┘

  + 157 not found · 12 unknown hidden   (--all to show every site)

  ┌─ Summary ─────────────────────────────────────────────────┐
  │  ✔ 58 found   ✘ 157 not found   ? 12 unknown              │
  │  227 sites · 227 checks · 28.7s · 10 threads · 7.9 req/s  │
  └───────────────────────────────────────────────────────────┘
```

## Neden bu araç?

Sherlock/maigret gibi araçların bilinen sorunları:

* **Soft-404**: Site 200 döner ama sayfa "böyle bir kullanıcı yok" der → yanlış **FOUND**.
* **Cloudflare / bot duvarı**: 403 döner → yanlış **NOT_FOUND** veya sessizce atlanır.
* **Login/JS duvarı**: Her kullanıcı için aynı 200 sayfası döner → anlamsız sonuç.
* **Yönlendirme**: Kullanıcı yoksa ana sayfaya/login'e atar, 200 olduğu için "var" sanılır.

Mentalist bunları ayırt etmek için site başına şu sinyalleri birlikte kullanır:

| Sinyal | Örnek |
|---|---|
| HTTP durum kodu | GitHub: 404 = yok, 200 = var; LinkedIn: 999 = gizli/engelli → UNKNOWN |
| Yönlendirme hedefi | HackerRank: `/profile/x` → `/x` = yok; TryHackMe: `/not-found` |
| Başlık (`<title>`) | Telegram: `Telegram: View @x` var, `Telegram: Contact @x` yok |
| Sayfa metni | Steam: `Steam Community :: Error`; Hashnode: `User not found` |
| Gövde uzunluğu | Hacker News: 13 baytlık "No such user." = yok |
| JSON alanı | Duolingo: `"users":[]`; AniList: `"User":null`; Kitsu: `"data":[]` |
| Profil URL deseni | osu!: `/users/12345`, Goodreads: `/user/show/12345` |
| Login duvarı | StoryGraph: `/users/sign_in` = profil gizli → `UNKNOWN` |

Her kural, **gerçekten var olan bir kullanıcı** ile **rastgele olmayan bir kullanıcı**
karşılaştırılarak yazıldı. Discourse topluluklarında yerleşik `system` hesabı referans alındı.
`--selftest` bu kuralları istediğin zaman canlı olarak yeniden sınar.

## Özellikler

* 227 doğrulanmış platform
* Varsayılan olarak **sadece FOUND** sonuçları; `--all` ile tümü
* `FOUND` / `NOT_FOUND` / `UNKNOWN` / `ERROR` / `SKIPPED` durumları
* Kutulu tablo, renkler, tıklanabilir URL'ler (OSC-8), canlı ilerleme göstergesi
* API/reader üzerinden sorgulanan sitelerde **gerçek profil URL'si** gösterimi
* Çoklu kullanıcı adı, kategori ve site filtreleri
* JSON / CSV çıktı, temiz URL listesi (`--urls`)
* `--verify` ve `--control` ile sonuç doğrulama / soft-404 kontrolü
* `--explain` ile her sonucun kuralını ve kanıtını görme
* `--doctor` ile ortam, ağ ve reader tanılaması
* `--selftest` ile canlı kural doğrulama
* TOML yapılandırma (`--init-config`, `--config`)
* SQLite tabanlı sonuç önbelleği (`--cache-ttl`, `--no-cache`, `--clear-cache`)
* `Retry-After` desteği ve host bazlı devre kesici
* `--proxy-file` ile proxy rotasyonu
* Yapılandırılabilir log (`--log-level`, `--log-file`)
* Eşzamanlı istekler, host başına nazik gecikme, 429/5xx için geri çekilmeli retry
* Cloudflare/anti-bot tespiti → `UNKNOWN`
* Gerektiğinde otomatik `curl` yedeği (farklı TLS/HTTP2 parmak izi)
* API tabanlı siteler: Wikipedia/Wikimedia, AniList, Kitsu, Minecraft, DMOJ, Letterboxd RSS…
* Paketlenebilir: `pipx install <repo>`, `python -m mentalist`, Docker
* Yerel tarama geçmişi (SQLite) ve `--diff` ile değişiklik takibi
* Kendi kendine yeten **HTML rapor** (`--html`)
* `--watch` modu + Slack / Discord / Telegram / generic webhook bildirimleri
* Yerel **web arayüzü + JSON API** (`mentalist serve`)
* **MCP server** (`mentalist mcp`) — AI ajanları için
* `sites.d/*.toml` ile **site eklenti paketleri**
* **Terminal TUI** (`mentalist tui`) — sonuçlar, geçmiş ve diff tek ekranda
* MkDocs tabanlı **dokümantasyon sitesi** ve GitHub Pages iş akışı
* PyPI sdist'inden **Homebrew formülü** üretimi ve tap otomasyonu
* `--deadline`, iptal, ETA'lı ilerleme ve **streaming JSONL**
* `--doctor --deep` ile canlı kural sağlığı kontrolü
* Host-bazlı zamanlayıcı ve adaptif hız sınırı
* Opsiyonel **httpx / HTTP2** backend (`pip install 'httpx[http2]'`)
* **Site kural paketleri**: export, SHA-256 doğrulamalı update, info/remove
* **Çok işlemli tarama** (`--processes N`)

## Kurulum

### GitHub'dan kurulum (önerilen)

```bash
pipx install git+https://github.com/KadirKayacan/Mentalist.git
# veya sürüm sabitleyerek:
pipx install "git+https://github.com/KadirKayacan/Mentalist.git@v2.10.1"
mentalist --version
```

Her sürümde wheel ve sdist GitHub Releases'e eklenir:

```bash
python3 -m pip install \
  https://github.com/KadirKayacan/Mentalist/releases/download/v2.10.1/mentalist-2.10.1-py3-none-any.whl
```

### Kaynaktan

```bash
git clone https://github.com/KadirKayacan/Mentalist.git
cd Mentalist
python3 -m mentalist --version
./mentalist.py --version      # uyumluluk başlatıcısı
```

Python **3.11+** gerekir. Çalışma zamanı bağımlılığı yoktur; `curl` varsa bazı Cloudflare
sitelerinde otomatik yedek motor olarak kullanılır (`--backend urllib` ile kapatılabilir).

### Docker

```bash
docker build -t mentalist .
docker run --rm mentalist torvalds
TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
docker run --rm -p 8765:8765 mentalist serve --host 0.0.0.0 --token "$TOKEN"
echo "$TOKEN"   # web UI'ye yapıştırın
docker run --rm -i mentalist mcp
```

### Homebrew

İlk PyPI sürümünden sonra tap üzerinden:

```bash
brew install <tap>/mentalist
```

Yerel formül üretimi:

```bash
python -m mentalist.homebrew 2.7.0 --output mentalist.rb
brew install --build-from-source ./mentalist.rb
```

## Kullanım

```bash
# tek kullanıcı adı, tüm siteler (sadece bulunanlar gösterilir)
./mentalist.py torvalds

# bulunamayanları / bilinmeyenleri de göster
./mentalist.py torvalds --all

# ayrıntılı çıktı (HTTP kodu, süre, güven)
./mentalist.py torvalds -v

# birden fazla kullanıcı adı
./mentalist.py torvalds linus john

# sadece belirli siteler / kategoriler
./mentalist.py torvalds -s github,gitlab,keybase
./mentalist.py torvalds -s "TryHackMe,HackerOne,LinkedIn"
./mentalist.py torvalds -c security
./mentalist.py torvalds -c coding,social
./mentalist.py torvalds -x medium,twitch

# dosyadan okuma (her satır bir kullanıcı adı)
./mentalist.py --file users.txt

# çıktı kaydetme
./mentalist.py torvalds --json sonuc.json --csv sonuc.csv

# tarama kontrolü
./mentalist.py torvalds --deadline 60      # her kullanıcı için üst sınır
./mentalist.py torvalds --jsonl akis.jsonl # tamamlanan her sonuç anında yazılır
./mentalist.py torvalds --backend httpx     # opsiyonel HTTP/2 + pooling
./mentalist.py torvalds --no-adaptive       # otomatik gecikme artışını kapat
./mentalist.py torvalds --per-host-limit 1  # host başına tek istek
./mentalist.py torvalds --processes 4       # host gruplarını 4 sürece dağıt

# temiz URL listesi / sessiz mod
./mentalist.py torvalds --urls
./mentalist.py torvalds -q          # kullanıcı<TAB>site<TAB>URL

# FOUND sonuçlarını ikinci istekle doğrula
./mentalist.py torvalds --verify

# görünüm seçenekleri
./mentalist.py torvalds --compact   # çerçevesiz hizalı satırlar
./mentalist.py torvalds --wide      # URL'leri kısaltma
./mentalist.py torvalds --no-hyperlinks --no-color

# site listesi ve canlı test
./mentalist.py --list-sites
./mentalist.py --list-sites -c security
./mentalist.py --selftest

# proxy / zaman aşımı / eşzamanlılık
./mentalist.py torvalds --proxy http://127.0.0.1:8080 -t 20 --timeout 20

# yapılandırma
./mentalist.py --init-config
./mentalist.py --config mentalist.toml torvalds

# tanılama ve kural açıklaması
./mentalist.py --doctor
./mentalist.py torvalds --explain
./mentalist.py torvalds --control all

# önbellek
./mentalist.py torvalds --no-cache
./mentalist.py torvalds --cache-ttl 600
./mentalist.py --clear-cache

# proxy dosyası / log
./mentalist.py torvalds --proxy-file proxies.txt
./mentalist.py torvalds --log-level INFO --log-file mentalist.log

# geçmiş / değişiklik takibi / rapor
./mentalist.py torvalds --diff              # önceki taramayla karşılaştır
./mentalist.py --diff-only torvalds         # son iki taramayı karşılaştır
./mentalist.py --history                    # kayıtlı taramaları listele
./mentalist.py --clear-history
./mentalist.py torvalds --html rapor.html

# izleme + bildirim
./mentalist.py torvalds --watch --interval 3600 \
  --slack-webhook https://hooks.slack.com/services/...
./mentalist.py torvalds --watch --notify-on found \
  --discord-webhook https://discord.com/api/webhooks/...
./mentalist.py --test-notify --slack-webhook https://hooks.slack.com/services/...

# web arayüzü + API
./mentalist.py serve
./mentalist.py serve --port 9000 --token gizli

# terminal TUI
./mentalist.py tui

# MCP server (stdio)
./mentalist.py mcp

# site eklentileri
./mentalist.py --sites-dir ./sites.d --list-sites

# site kural paketleri
./mentalist.py export-sites pack.json
./mentalist.py update-sites https://ornek.com/pack.json --sha256 <hex>
./mentalist.py --pack-info
./mentalist.py --remove-sites-pack
```

## Yapılandırma

Varsayılanları TOML ile değiştirin. Arama sırası: `--config` → `$MENTALIST_CONFIG` →
`./mentalist.toml` → `~/.config/mentalist/config.toml`.

```bash
./mentalist.py --init-config          # mentalist.toml oluşturur
./mentalist.py --config mentalist.toml torvalds
```

```toml
threads = 12
timeout = 15
retries = 2
delay = 0.5
backend = "auto"          # auto | urllib | curl
control = "auto"          # auto | all | off
cache = true
cache_ttl = 3600
circuit_breaker = true
color = true
hyperlinks = true

# proxy = "http://127.0.0.1:8080"
# proxy_file = "proxies.txt"
# sites = "github,linkedin,security"
# exclude = "medium,twitch"
# log_level = "INFO"
# all = true
# json = "results.json"
# deadline = 60            # saniye (0 = kapalı)
# adaptive = true          # engellerde host gecikmesini artır
# per_host_limit = 2       # host başına en fazla eşzamanlı istek
# processes = 1            # çok işlemli tarama (1 = kapalı)
# jsonl = "results.jsonl"  # streaming
# history = true
# history_path = "~/.local/share/mentalist/history.db"
# html = "report.html"

# watch = true
# interval = 3600
# max_runs = 0
# notify_on = "changes"
# slack_webhook = "https://hooks.slack.com/services/..."
# discord_webhook = "https://discord.com/api/webhooks/..."
# webhook = "https://example.com/hook"
# telegram_token = "123456:ABC..."
# telegram_chat = "-1001234567890"

# web UI / API
# serve_host = "127.0.0.1"
# serve_port = 8765
# serve_token = "<random-token>"
```

CLI bayrakları her zaman config dosyasından önceliklidir. Bilinmeyen anahtarlar ve geçersiz
değerler başlangıçta hata verir.

## Tanılama ve güvenilirlik

* **`--doctor`** — Python, `curl`, config, önbellek, DNS, TLS, HTTP ve `r.jina.ai` erişimini
  kontrol eder. `--doctor --deep` her kategoriden bir siteyi canlı olarak sınar.
* **`--explain`** — her sonuç için HTTP durumu, kanıt ve hangi kuralın tetiklendiğini yazar
  (çıktı otomatik olarak `--all` olur).
* **`--control auto|all|off`** — FOUND sonuçlarını rastgele bir kontrol kullanıcısıyla
  karşılaştırır. Kontrol de "bulundu" derse sonuç `UNKNOWN`'a çekilir (soft-404 koruması).
* **Önbellek** — `~/.cache/mentalist/cache.db`, varsayılan 6 saat. `--no-cache`,
  `--cache-ttl`, `--clear-cache`, `--cache-path`. `UNKNOWN` ve `ERROR` sonuçları önbelleğe
  yazılmaz; böylece geçici engeller kalıcılaşmaz.
* **Devre kesici** — aynı host üst üste engellenirse istekler durdurulur
  (`--circuit-breaker/--no-circuit-breaker`).
* **Retry-After** — 429/503 yanıtlarındaki bekleme süresi dikkate alınır.
* **Log** — `--log-level DEBUG|INFO|WARNING|ERROR` ve `--log-file`.

### Geçmiş, `--diff` ve HTML rapor

Her tarama yerel SQLite veritabanına yazılır (`~/.local/share/mentalist/history.db`).
Bu tamamen lokaldir; `--no-history` ile kapatabilir, `--history-path` ile taşıyabilirsiniz.

```bash
mentalist torvalds                 # yeni tarama + geçmişe kayıt
mentalist torvalds --diff          # önceki taramayla farkı göster
mentalist --diff-only torvalds     # son iki kaydı internete çıkmadan karşılaştır
mentalist --history torvalds       # kayıtlı taramaları listele
mentalist --clear-history
mentalist torvalds --html rapor.html
```

`--diff` üç grup gösterir:

* **NEW** — yeni bulunan hesaplar,
* **LOST** — artık bulunamayan hesaplar,
* **CHANGE** — durum değişiklikleri (örn. `UNKNOWN → FOUND`).

HTML raporu tek dosyadır (harici CSS/JS yok): özet kartları, kategori dağılımı,
tüm sonuç tablosu ve varsa değişiklik bölümü. Çoklu kullanıcıda dosya adı
`rapor-<kullanici>.html` olur.

### İzleme ve bildirimler

`--watch` her turda tarama yapar, geçmişe kaydeder ve değişiklikleri bildirir.
Geçmiş varsayılan olarak açıktır; `--no-history` ile birlikte kullanılamaz.

```bash
# saatte bir tara, değişiklikleri Slack'e gönder
mentalist torvalds --watch --interval 3600 \
  --slack-webhook https://hooks.slack.com/services/...

# 10 dakikada bir, sadece YENİ hesaplarda bildir
mentalist torvalds --watch --interval 600 --notify-on found \
  --discord-webhook https://discord.com/api/webhooks/...

# Telegram
mentalist torvalds --watch \
  --telegram-token 123456:ABC... --telegram-chat -1001234567890

# tek seferlik tarama + değişiklik bildirimi
mentalist torvalds --diff --slack-webhook https://hooks.slack.com/services/...

# kanalları test et
mentalist --test-notify --slack-webhook https://hooks.slack.com/services/...
```

| Seçenek | Anlamı |
|---|---|
| `--notify-on changes` | Yalnızca yeni/kaybolan/değişen hesap varsa (varsayılan) |
| `--notify-on found` | Yeni bulunan hesaplarda |
| `--notify-on all` | Her turda özet gönderir |
| `--max-runs N` | N turdan sonra durur (test için) |
| `--no-notify` | Config'de tanımlı kanalları yok sayar |
| `--test-notify` | Test mesajı gönderir |

Bildirim metni yeni/kaybolan/değişen hesapları ve URL'leri içerir. Webhook URL'leri ve
bot token'ları **gizli** kabul edilir; araç bunları loglamaz. `mentalist.toml` dosyasını
uygun izinlerle saklayın.

Sırları komut satırına yazmamak için ortam değişkenleri kullanılabilir (CLI > env > config):

```bash
export MENTALIST_SLACK_WEBHOOK="https://hooks.slack.com/services/..."
export MENTALIST_DISCORD_WEBHOOK="https://discord.com/api/webhooks/..."
export MENTALIST_WEBHOOK="https://example.com/hook"
export MENTALIST_TELEGRAM_TOKEN="123456:ABC..."
export MENTALIST_TELEGRAM_CHAT="-1001234567890"
```

### Web arayüzü ve JSON API

```bash
mentalist serve                         # http://127.0.0.1:8765/
mentalist serve --port 9000
mentalist serve --token gizli           # /api/* için Bearer / X-API-Key
mentalist serve --host 0.0.0.0 --token gizli   # ağa açarken token kullanın
mentalist serve --open                  # tarayıcıyı aç
```

Arayüz: kullanıcı adı formu, kategori filtresi, `verify` / `control` seçenekleri, özet
kartları, tüm sonuç tablosu, geçmiş listesi ve değişiklik (diff) görünümü. Tek sayfa,
harici JS/CSS yok; `127.0.0.1` varsayılanı dışında `--token` kullanın.

API uçları:

| Metot | Yol | Açıklama |
|---|---|---|
| `GET` | `/api/health` | sürüm, site sayısı, kategori sayısı |
| `GET` | `/api/sites` | tüm siteler (kategori, güven, third_party) |
| `GET` | `/api/categories` | kategori dağılımı |
| `POST` | `/api/scan` | `{"username": "...", "sites": [...], "category": "...", "verify": false, "control": "auto"}` |
| `GET` | `/api/history?username=...&limit=20` | kayıtlı taramalar |
| `GET` | `/api/history/{id}` | tarama + sonuçlar |
| `GET` | `/api/diff?username=...` | son iki taramanın farkı |
| `GET` | `/api/diff?from=1&to=2` | belirli iki tarama |
| `GET` | `/api/report/{id}` | kayıtlı tarama için HTML rapor |

```bash
curl -H "X-API-Key: gizli" http://127.0.0.1:8765/api/health
curl -H "X-API-Key: gizli" -H "Content-Type: application/json" \
  -d '{"username":"torvalds","sites":["github","linkedin"]}' \
  http://127.0.0.1:8765/api/scan
```

Sunucu varsayılan olarak yalnızca loopback'e bağlanır; CSP, `X-Frame-Options`,
`nosniff` ve 64 KB istek gövdesi sınırı uygular. Token'lar loglanmaz.

Docker ile:

```bash
docker run --rm -p 8765:8765 mentalist serve --host 0.0.0.0 --token gizli
```

### Durumlar

| Durum | Anlamı |
|---|---|
| `FOUND` | Profil gerçekten var |
| `NOT_FOUND` | Profil yok (veya herkese açık değil) |
| `UNKNOWN` | Site engelledi / karar verilemedi — **tahmin yok** |
| `ERROR` | Ağ hatası, zaman aşımı, TLS hatası |
| `SKIPPED` | Kullanıcı adı o site için geçersiz (örn. alt alan adı sitelerinde nokta) |

`--verify` kullanıldığında FOUND sonuçları ikinci kez sorulur; tutarsızsa `UNKNOWN` olur.

### Çıkış kodu

* `0` — en az bir `FOUND`
* `1` — hiç `FOUND` yok
* `2` — kullanım hatası

Betiklerde `-q` ile birlikte kullanmak uygundur.

### Terminal TUI

```bash
mentalist tui
```

Tek ekranda kullanıcı adı girişi, kategori seçimi, sonuç listesi, geçmiş ve seçili sonucun
detayları. Tarama arka planda çalışır; arayüz donmaz.

| Tuş | İşlev |
|---|---|
| `Tab` | giriş / sonuçlar / geçmiş panelleri arasında geçiş |
| `Enter` | tara (giriş) · URL aç (sonuç) · taramayı yükle (geçmiş) |
| `↑ ↓` / `j k` | seçim |
| `[` `]` | kategori değiştir |
| `a` | sadece bulunanlar / tüm sonuçlar |
| `d` | son iki taramanın farkı |
| `r` | yeniden tara |
| `R` | geçmişi yenile |
| `o` | seçili URL'yi aç |
| `?` | yardım |
| `Esc` | çık (`q` da giriş paneli dışında çıkar) |

Ek bağımlılık yoktur (`curses`). Windows'ta `pip install windows-curses` gerekir. TUI,
etkileşimli bir terminal gerektirir; boru/CI ortamında `mentalist serve` veya normal CLI kullanın.

## Site eklentileri (`sites.d`)

Kod değiştirmeden yeni platform ekleyin. `Site` alanları TOML olarak yazılır:

```toml
# sites.d/example.toml
[[site]]
name = "Örnek"
url = "https://ornek.com/{u}"
category = "other"
nf_status = [404]
nf_body = ["User not found"]
# display_url = "https://ornek.com/@{u}"
test_found = "gercek_kullanici"
test_missing = "zzq9nope7t2"
```

Arama sırası: `--sites-dir` → `$MENTALIST_SITES_DIR` → `./sites.d` →
`~/.config/mentalist/sites.d`. `--no-plugins` ile kapatılır.

- Regex alanları yüklenirken derlenir; hatalı eklenti açık bir mesajla durur.
- Aynı isimde yerleşik site varsa eklenti atlanır.
- Eklentiler `--list-sites`, `--selftest`, `serve` ve `mcp` tarafından da görülür.

### Uzak site kuralı paketleri

Mevcut kuralları JSON paketi olarak dışa aktarın veya checksum doğrulamalı bir paket kurun:

```bash
mentalist export-sites pack.json
sha256sum pack.json
mentalist update-sites https://ornek.com/pack.json --sha256 <hex>
mentalist --pack-info
mentalist --remove-sites-pack
```

- Uzak paketler için **SHA-256 zorunludur**; `--allow-unsigned` yalnızca güvendiğiniz
  kaynaklarda kullanılmalı.
- Paket yazılmadan önce tüm siteler doğrulanır; yazma atomiktir, eski paket
  `remote.json.bak` olarak yedeklenir.
- `--dry-run` yalnızca doğrular, dosya yazmaz.
- `--plugins-only` sadece eklenti sitelerini dışa aktarır.
- Varsayılan hedef `~/.config/mentalist/sites.d`; `--sites-dest` ile değiştirilir.

## MCP server (AI ajanları)

`mentalist mcp`, stdio üzerinden yeni satır ayrımlı JSON-RPC 2.0 konuşur; stdout yalnızca
protokole ayrılmıştır, loglar stderr'e gider.

Claude Desktop yapılandırması:

```json
{
  "mcpServers": {
    "mentalist": {"command": "mentalist", "args": ["mcp"]}
  }
}
```

| Tool | Açıklama |
|---|---|
| `scan_username` | kullanıcı adını tara (`sites`, `category`, `verify`, `control`, `all`) |
| `list_sites` | platformları listele (kategori filtresi) |
| `get_history` | kayıtlı taramalar |
| `diff_scans` | iki taramayı veya son iki kaydı karşılaştır |
| `health` | sürüm, site ve kategori sayısı |

`scan_username` hem okunabilir metin hem de `structuredContent` olarak JSON döndürür.

## Nasıl çalışır?

1. **Seçim**: kullanıcı adı site şablonuna yerleştirilir; alt alan adı kullanan siteler
   (Tumblr, WordPress, Blogspot, Gumroad, Teachable, Cargo…) için geçersiz karakterler o site
   atlanarak filtrelenir.
2. **İstek**: urllib ile gerçekçi başlıklar, çerez desteği, en fazla 6 yönlendirme,
   gzip/deflate çözme, 1.5 MB gövde sınırı. POST/JSON gerektiren siteler (AniList) desteklenir.
3. **Anti-bot kontrolü**: 202/401/403/429/451/503/999 ve Cloudflare/DDoS-Guard/Anubis imzaları
   → `UNKNOWN`.
4. **Kural motoru**: siteye özel "yok" sinyalleri → "var" sinyalleri → genel 2xx.
5. **curl yedeği**: Python'un TLS/HTTP2 parmak izi bazı sitelerde engellenir; bu durumda
   istek `curl` ile tekrarlanır ve sonuç daha iyiyse o kullanılır.
6. **Okuyucu yedeği**: TikTok, Threads, Facebook, Spotify, Behance ve Weibo, login/JS duvarı
   nedeniyle `r.jina.ai` okuyucusu üzerinden sorgulanır. Okuyucu da engellenirse sonuç
   `UNKNOWN` olur.
7. **Doğrulama** (`--verify`): FOUND sonuçları ikinci istekle teyit edilir.
8. **Önbellek**: FOUND/NOT_FOUND/SKIPPED sonuçları TTL boyunca SQLite'tan döner; UNKNOWN ve
   ERROR yazılmaz, böylece geçici engeller kalıcılaşmaz.
9. **Kontrol** (`--control`): orta güvenli sitelerde FOUND sonuçları rastgele bir kullanıcıyla
   karşılaştırılır; kontrol de bulunursa sonuç `UNKNOWN`'a çekilir.

İstekler **host bazında gruplanır**: aynı hosttaki siteler en fazla `--per-host-limit`
(varsayılan 2) eşzamanlı istekle taranır, böylece thread starvation ve aynı sunucuya
kontrolsüz paralel yüklenme önlenir. `--per-host-limit 1` tamamen sıralı tarama yapar. Host başına
gecikme `--delay` ile başlar; 429/403/5xx görüldüğünde **adaptif** olarak artar (30 sn'ye kadar)
ve başarılı yanıtlarda yavaşça düşer (`--no-adaptive` ile kapatılır). 429/5xx için `Retry-After`
destekli yeniden deneme vardır (`--retries`, varsayılan 1). 227 site tipik olarak 20-35 saniyede
taranır.

`--processes N` ile host grupları N işçi sürece dağıtılır; her host tek bir süreç
tarafından taranır, böylece aynı sunucuya çoklu süreç yükü binmez. Geçmiş, kontrol
probing ve doğrulama ana süreçte kalır. `--processes` varsayılan olarak kapalıdır
(network-bound taramalarda thread modu genellikle yeterlidir).

İsteğe bağlı `httpx` backend'i HTTP/2 ve bağlantı havuzu kullanır:

```bash
pip install "httpx[http2]"
mentalist torvalds --backend httpx
```

## Kapsanan siteler (227)

Tam liste ve kategoriler için: `./mentalist.py --list-sites`.

### 🔐 Siber güvenlik (10)
**TryHackMe**, **HackerOne**, **Bugcrowd**, **HackThisSite**, **CyberDefenders**,
**Infosec Exchange** (Mastodon), **Privacy Guides**, **Bitwarden Community**,
**Signal Community**, **Let's Encrypt Community**

### 💻 Kodlama ve geliştirici toplulukları (57)
GitHub, GitLab, Bitbucket, Codeberg, Sourcehut, Gitea, Gitdab, Docker Hub, Hugging Face,
Keybase, Packagist, RubyGems, NuGet, Codeforces, CodeChef, AtCoder, CodeWars, Exercism,
HackerRank, Hacker News, Dev.to, Hashnode, Scratch, StackBlitz, Lobsters, Kattis, Hex.pm,
HackerEarth, Scrimba, DMOJ, Devpost, Devfolio; ayrıca Python, Rust, Julia, freeCodeCamp,
PyTorch, Kotlin, Gradle, Arduino, PlatformIO, n8n, Netlify, Auth0, Posit, Elastic, HashiCorp,
Grafana, Traefik, GitLab, Docker, Grok, Discourse Meta forumları; V2EX, Cnblogs,
Ruby China, Habr.

### 👥 Sosyal (31)
Telegram, Bluesky, Mastodon, Tumblr, VK, X (Twitter), Reddit, Pinterest, 9GAG, Disqus, Vero,
Pixelfed, Misskey, Clapper, Couchsurfing, **TikTok**, **Threads**, **Facebook**,
**Ekşi Sözlük**, **DonanımHaber**, **Pikabu**, **Weibo**;
Hachyderm, mstdn.social, mas.to, mstdn.jp, Pawoo, Universeodon, mstdn.party,
Vivaldi Social, ohai.social.

### ✍️ Yazma / blog / yayıncılık (29)
Medium, Substack, WordPress, Blogspot, Weebly, LiveJournal, HackerNoon, Goodreads, StoryGraph,
Hardcover, Open Library, Scribd, SlideShare, Tapas, Inkitt, Overblog, Canalblog, Eklablog,
GitBook, Buttondown, ConvertKit (Kit), Paragraph, Speaker Deck, Ameba, FC2 Blog,
Seesaa Blog, Naver Blog, Tistory, Hatena Blog.

### 🎨 Tasarım / fotoğraf (15)
DeviantArt, Dribbble, Flickr, Pexels, Gravatar, VSCO, Figma, Sketchfab, Society6,
MyMiniFactory, Cargo, Carbonmade, YouPic, ImageShack, **Behance**.

### 🎮 Oyun (11)
Steam, Chess.com, Lichess, osu!, Speedrun.com, Kick, itch.io, Kongregate, Xbox Gamertag,
Minecraft, GOG.

### 🎵 Müzik / podcast (10)
SoundCloud, Bandcamp, Last.fm, Genius, Hearthis, Podbean, Audiomack, Mixcloud, Podomatic,
**Spotify**.

### 🎬 Video (7)
YouTube, Twitch, Rumble, Dailymotion, Tenor, PeerTube, **Vimeo**.

### 📚 Diğer (57)
**LinkedIn**, Patreon, Gumroad, About.me, Linktree, Lnk.bio, Bio.link, Stan, Calendly, Cal.com,
Duolingo, Strava, Runkeeper, Udemy, MyAnimeList, AniList, Kitsu, Letterboxd, TMDB, Wikipedia,
Wiktionary, Wikibooks, Wikinews, Wikiquote, Wikisource, Wikiversity, Wikivoyage,
Wikimedia Commons, OpenStreetMap, Fandom, MyDramaList, Kickstarter, Indie Hackers,
Open Collective, Freelancer, Guru, Workana, Contra, Twine, Arc.dev, Wellfound, Redbubble,
Poshmark, Depop, Big Cartel, Academia.edu, Teachable, WebStarts, Obsidian, Fedora, KDE,
ArduPilot, openHAB, iNaturalist, Instructables, Hackster, Circle.

## Bilinçli olarak kapsam dışı

Aşağıdaki siteler popüler olsa da güvenilir bir kural çıkarılamadığı için **listeye alınmadı**.
Yanlış sonuç üretmektense hiç sonuç üretmemek tercih edildi:

| Site                                         | Neden                                                     |
| -------------------------------------------- | --------------------------------------------------------- |
| Instagram                                    | Login duvarı; okuyucu üzerinden de profil verisi gelmiyor |
| Quora                                        | Cloudflare + login duvarı                                 |
| Snapchat                                     | Var olan/olmayan kullanıcı için aynı 404 sayfası          |
| Imgur, 500px, Photobucket                    | JS ile doldurulan kabuk sayfa                             |
| LeetCode, npm, Product Hunt, Trakt, Unsplash | Cloudflare 403 (curl ile de aşılamadı)                    |
| Kaggle                                       | reCAPTCHA                                                 |
| Hack The Box, Root-Me, Intigriti             | Kullanıcı adı yerine ID / Anubis bot duvarı               |
| HackForums, Null Byte                        | Challenge / 500                                           |
| AO3, Wattpad                                 | Agresif rate limit / TLS sorunu                           |
| ArtStation, Khan Academy, Codecademy         | Sunucu tarafında ayrım yok                                |

Bir siteyi eklemek isterseniz aşağıdaki rehberi izleyin; `--selftest` ile doğrulayın.

## Yeni site ekleme

`SITES` listesine bir `S(...)` kaydı ekleyin. Tüm alanlar `Site` dataclass'ında:

```python
S("Örnek", "https://ornek.com/{u}", "coding",
  nf_status=(404,),                       # yoksa dönen durum kodu
  nf_url=(r"/login",),                    # yoksa yönlendirdiği URL deseni
  nf_body=(r"User not found",),           # yoksa sayfadaki metin
  nf_title=(r"^Not Found$",),             # yoksa <title>
  nf_max_len=50,                          # yoksa çok kısa gövde
  found_status=(200,),                    # varsa dönen durum kodu
  found_url=(r"/user/\d+",),              # varsa profil URL deseni
  found_body=(r"Joined",),                # varsa sayfadaki metin
  found_title=(r"^Profil",),              # varsa <title>
  method="GET", headers=(("Accept", "application/json"),),
  confidence="high", generic_found=True,
  test_found="gercek_kullanici", test_missing="zzq9nope7t2")
```

POST gerektiren API'ler için `method="POST"` ve `data='{"...":"{u}"}'` kullanın; `{u}`
otomatik olarak kullanıcı adıyla değiştirilir (bkz. AniList).

API/reader üzerinden sorgulanan sitelerde tabloda gerçek profil URL'sini göstermek için
`DISPLAY_URLS` sözlüğüne bir kayıt ekleyin.

Doğrulama iş akışı:

```bash
./mentalist.py --selftest -s ornek     # var olan + olmayan kullanıcıyı sınar
./mentalist.py gercek_kullanici -s ornek -v
./mentalist.py zzq9nope7t2   -s ornek -v
```

Kural yanlışsa `--selftest` **FAIL** verir. Yeni bir kural eklediğinizde
`tests/test_detection.py` içine sentetik bir test de ekleyin.

### Kural yazma ipuçları

* Önce **olmayan** kullanıcının davranışını ölçün (iki farklı rastgele adla aynı mı?).
* 200 dönen "yok" sayfası varsa mutlaka `nf_body`/`nf_title` ekleyin.
* Yönlendirme varsa `nf_url` (veya `found_url`) kullanın; durum koduna güvenmeyin.
* Emin değilseniz `generic_found=False` yapın: tanıdık bir "var" işareti yoksa `UNKNOWN` dönsün.
* Discourse forumlarında yerleşik `system` hesabı güvenilir bir "var" referansıdır.
* Cloudflare arkasındaki siteler için `headers=(("User-Agent", "curl/8.5.0"), ("Accept", "*/*"))`
  deneyin; bazıları yalnızca bu kombinasyonla içerik verir.
* Mümkünse HTML yerine genel API/RSS kullanın (Wikipedia, AniList, Kitsu, Letterboxd RSS).
* Login/JS duvarı olan sitelerde `r.jina.ai` okuyucusu denenebilir; okuyucu yanıtının ilk
  satırı `Title: ...` biçimindedir, `nf_body` desenlerini buna göre yazın.

## Doğruluk ve sınırlamalar

* Yalnızca **herkese açık** profiller tespit edilir. Gizli/private profiller `NOT_FOUND`
  (bazı sitelerde `UNKNOWN`) görünebilir; bu bir yanlışlık değil, sitenin dışarıya verdiği
  bilginin sınırıdır.
* Siteler davranışlarını değiştirebilir. `--selftest` bunu yakalamak için vardır; bir site
  FAIL verirse kuralı güncelleyin. Cloudflare/IP engeli nedeniyle o an test edilemeyen
  siteler FAIL değil **SKIP** olarak raporlanır.
* MediaWiki tabanlı sitelerde (Wikipedia, Wiktionary, Wikivoyage…) boşluklu kullanıcı adları
  için alt çizgi kullanın: `Jimbo_Wales`.
* TikTok, Threads, Facebook, Spotify, Behance ve Weibo `r.jina.ai` adlı üçüncü taraf okuyucu üzerinden
  sorgulanır; bu sitelerin sonuçları `third_party` olarak işaretlenir. Okuyucu rate-limit
  verirse sonuç `UNKNOWN` olur.
* X (Twitter) sonuçları üçüncü taraf `api.vxtwitter.com` üzerinden gelir; X'in kendi API'si
  değildir.
* LinkedIn'de 999 yanıtı "herkese açık profil yok **veya** geçici throttle" anlamına gelir;
  bu yüzden `UNKNOWN` olarak raporlanır.
* Aşırı hızda kullanım rate limit / geçici engel üretir. Varsayılan gecikme ve `-t` değerleri
  makul tutulmuştur; daha nazik olmak için `--delay 1 -t 8` kullanın.
* Bu araç yalnızca herkese açık bilgiyi sorgular. Kullanım sorumluluğu size aittir; hedef
  sitelerin kullanım koşullarına ve yerel mevzuata uyun.

## Geliştirme

```bash
python3 -m unittest discover -s tests -v   # 116 çevrimdışı test
python3 -m mentalist --selftest              # canlı kural testi (ağ gerekir)
python3 -m mentalist --doctor
python3 -m ruff check .
python3 -m mypy mentalist
python3 -m mkdocs build --strict
```

Paket yapısı:

* `mentalist/core.py` — site tanımları, HTTP katmanı, tespit motoru, tablo/özet çıktısı
* `mentalist/cli.py` — komut satırı, config, cache, control probe, explain
* `mentalist/config.py` — TOML yapılandırma
* `mentalist/cache.py` — SQLite önbellek
* `mentalist/doctor.py` — ortam/ağ tanılaması
* `mentalist/history.py` — SQLite tarama geçmişi ve diff
* `mentalist/report.py` — HTML rapor
* `mentalist/notify.py` — Slack/Discord/Telegram/webhook bildirimleri
* `mentalist/server.py` — web arayüzü ve JSON API
* `mentalist/plugins.py` — `sites.d` eklenti yükleyici
* `mentalist/mcp.py` — MCP (stdio) server
* `mentalist/tui.py` — curses tabanlı terminal arayüzü
* `mentalist.py` — `./mentalist.py` uyumluluğu için ince başlatıcı

CI: GitHub Actions ile lint + test + paket derleme; günlük `--selftest` iş akışı.
Etiketli sürümlerde `release.yml` sdist/wheel üretir, GitHub release oluşturur ve PyPI'ye
trusted publishing ile yayınlar. `docs.yml` MkDocs sitesini GitHub Pages'e yayınlar.
`homebrew.yml`, PyPI sdist'inden formülü üretip `HOMEBREW_TAP_REPO` /
`HOMEBREW_TAP_TOKEN` tanımlıysa tap deposuna gönderir.

Dokümantasyon kaynağı `docs/` altındadır:

```bash
python3 -m mkdocs serve
python3 -m mkdocs build --strict
```

Docker imajı `Dockerfile` içindedir. Katkı rehberi: `CONTRIBUTING.md`.
