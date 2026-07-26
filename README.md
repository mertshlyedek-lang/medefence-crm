# Medefence CRM & MES

Medefence mermi fabrikası için geliştirilen CRM & MES (Manufacturing Execution
System) backend'i. Python **FastAPI** ve **PostgreSQL** üzerine, modüler ve
ölçeklenebilir bir mimari ile inşa edilmektedir.

## Proje Yapısı

```
Medefence-crm/
├── app/
│   ├── main.py                # FastAPI uygulama giriş noktası
│   ├── core/
│   │   ├── config.py          # Ortam değişkenleri / ayarlar (Settings)
│   │   └── security.py        # Şifre hashleme + JWT üretim/doğrulama
│   ├── db/
│   │   ├── base_class.py      # SQLAlchemy Declarative Base
│   │   ├── base.py            # Alembic için tüm modellerin tek import noktası
│   │   ├── mixins.py          # UUID PK ve timestamp mixin'leri
│   │   └── session.py         # Engine, SessionLocal, get_db dependency
│   ├── models/                # SQLAlchemy ORM modelleri (veritabanı şeması)
│   │   ├── user.py            # users tablosu + UserRole enum
│   │   ├── production_lot.py  # production_lots tablosu + Caliber/Shift/LotStatus enum
│   │   ├── lot_sequence.py    # lot_sequences: atomik lot numarası sayacı
│   │   ├── excel_log.py       # excel_logs tablosu + ilgili enum'lar
│   │   └── pallet.py          # pallet_work_orders, pallet_lot_allocations, pallet_box_scans + enum'lar
│   ├── schemas/                # Pydantic request/response şemaları
│   │   ├── auth.py             # Token, TokenPayload
│   │   ├── user.py             # UserBase, UserCreate, UserRead
│   │   ├── lot.py              # LotGenerateRequest, LotRead, LotStatusUpdateRequest, LotTraceabilityRead
│   │   ├── ocr.py              # DocumentExtractionResult, OCRFinalizeRequest, OCRProcessResult
│   │   ├── excel.py            # ExcelImportResult, ExcelImportError
│   │   └── pallet.py           # PalletWorkOrderCreateRequest/Read, PalletBoxScanRequest/Result
│   ├── api/
│   │   ├── deps.py             # get_current_user, RoleChecker (rol yetkilendirme)
│   │   └── v1/
│   │       ├── api.py          # v1 router aggregator
│   │       ├── lots.py         # Lot generate/list/traceability/status endpoint'leri
│   │       ├── ocr.py          # AI destekli evrak okuma (OCR) endpoint'leri (extract/finalize/process-document)
│   │       ├── excel.py        # Excel toplu import/export endpoint'leri
│   │       ├── dashboard.py    # Yönetici dashboard'u (özet/makine analitiği/rapor)
│   │       ├── pallets.py      # Paletleme: KK iş emri tanımlama + saha çalışanı koli okutma
│   │       └── endpoints/      # auth (login), health
│   ├── static/
│   │   └── dashboard/          # Admin paneli (statik HTML/JS/CSS, Tailwind CDN)
│   │       ├── index.html
│   │       ├── app.js
│   │       └── styles.css
│   └── services/                # İş mantığı (business logic) katmanı
│       ├── lot_service.py       # Otomatik/atomik lot üretimi + durum state machine
│       ├── ocr_service.py       # GPT-4o Vision / Gemini tabanlı evrak okuma motoru
│       ├── excel_service.py     # Excel import/export + excel_logs kaydı
│       ├── analytics_service.py # Konsolide dashboard özeti + makine analitiği + rapor üretimi
│       ├── pallet_service.py    # Paletleme: KK iş emri, koli okutma kabul/red mantığı
│       ├── barcode_service.py   # Koli etiketi (Code128/QR) görsel üretimi
│       └── user_service.py      # Kullanıcı oluşturma / kimlik doğrulama
├── alembic/                     # Veritabanı migration'ları
│   └── versions/
├── scripts/
│   └── create_initial_admin.py # İlk Admin kullanıcısını oluşturan bootstrap script
├── tests/                       # Pytest test suite (SQLite in-memory)
├── alembic.ini
├── requirements.txt
├── requirements-dev.txt
├── .env.example
└── .gitignore
```

### Katman Sorumlulukları

- **core**: Uygulama genel ayarları, güvenlik yardımcıları (JWT, hash) gibi
  çapraz kesen (cross-cutting) bileşenler.
- **db**: Veritabanı bağlantı/oturum altyapısı. Domain modelleri içermez.
- **models**: SQLAlchemy ORM tabloları — veritabanı şemasının tek doğruluk
  kaynağı (single source of truth).
- **api**: HTTP katmanı (FastAPI router/endpoint'ler). İş mantığını
  `services` katmanına devretmelidir.
- **services**: İş kuralları ve veritabanı işlemlerinin uygulandığı katman
  (örn. `UserService`, `ExcelImportService`).

## Veritabanı Şeması (İlk Aşama)

### `users`
Kullanıcılar ve yetki rolleri.

| Kolon | Tip | Açıklama |
|---|---|---|
| id | UUID (PK) | |
| full_name | String | |
| username | String (unique) | |
| email | String (unique, nullable) | |
| hashed_password | String | |
| role | Enum: `admin`, `merkez`, `fabrika`, `depo` | |
| is_active | Boolean | |
| created_at / updated_at | DateTime | |

### `production_lots`
Mermi üretim lotları.

| Kolon | Tip | Açıklama |
|---|---|---|
| id | UUID (PK) | |
| lot_number | String (unique) | Lot numarası (`MAKİNE+VARDİYA+SIRA+YIL+AY+GÜN`, örn. `12Y1260723`) |
| caliber | Enum | Kalibre (9x19mm, 7.62x39mm, 5.56x45mm, ...) — lot numarasına dahil değildir, ayrı bir alan olarak saklanır |
| quantity | Integer (default 0) | Miktar |
| production_date | Date | Üretim tarihi |
| machine_no | String | Makine no (örn. `M-12`) |
| shift | Enum: `X` (Sabah), `Y` (Akşam) | Vardiya (gece vardiyası yoktur) |
| status | Enum | Durum (planlandi, uretimde, kalite_kontrolde, onaylandi, reddedildi, sevk_edildi) |
| source | Enum: `manuel`, `ocr`, `excel_import` | Lotun nasıl oluşturulduğu (izlenebilirlik) |
| gunpowder_lot_no | String (nullable) | Barut lot numarası (OCR ile doldurulabilir) |
| primer_lot_no | String (nullable) | Kapsül lot numarası (OCR ile doldurulabilir) |
| ambient_temperature_c | Float (nullable) | Ortam sıcaklığı (°C) |
| ambient_humidity_percent | Float (nullable) | Ortam bağıl nemi (%) |
| operator_notes | Text (nullable) | Operatör duruş/gözlem notları + durum değişikliği notları |
| defect_quantity | Integer (default 0) | Fire/ıskarta (hatalı) adedi — dashboard hata oranı analizlerinin temeli |
| revision_number | Integer (default 1) | Revizyon No / Revizyon Sayısı (rework); 1'den büyükse lot numarasının sonuna `-R{no}` eklenir |
| operator_id | UUID (FK → users.id, `ON DELETE SET NULL`) | Lotu üreten operatör |
| created_at / updated_at | DateTime | Üretim zamanı |

### `lot_sequences` (dahili)
Lot numarası üretiminde kullanılan atomik sayaç; API'den doğrudan erişilmez.

| Kolon | Tip | Açıklama |
|---|---|---|
| id | UUID (PK) | |
| production_date | Date | |
| machine_code | String | `machine_no` alanından çıkarılan sayısal kod (örn. `M-12` → `12`) |
| shift | Enum: `X`, `Y` | |
| last_value | Integer | (tarih, makine kodu, vardiya) için o güne ait son sıra no |

Benzersizlik: `(production_date, machine_code, shift)` üzerinde `UNIQUE` kısıt.

### `excel_logs`
Excel import/export geçmişi (audit trail).

| Kolon | Tip | Açıklama |
|---|---|---|
| id | UUID (PK) | |
| operation_type | Enum: `import`, `export` | |
| file_name | String | |
| status | Enum: `success`, `failed`, `partial` | |
| row_count | Integer (nullable) | İşlenen satır sayısı |
| error_message | Text (nullable) | |
| user_id | UUID (FK → users.id, `ON DELETE CASCADE`) | İşlemi yapan kullanıcı |
| production_lot_id | UUID (FK → production_lots.id, nullable, `ON DELETE SET NULL`) | İlişkili lot (varsa) |
| created_at / updated_at | DateTime | |

### `pallet_work_orders`
Kalite Kontrol (KK) tarafından tanımlanan Palet İş Emri (reçetesi).

| Kolon | Tip | Açıklama |
|---|---|---|
| id | UUID (PK) | |
| pallet_number | String (unique) | Palet numarası (örn. `PLT-104`) |
| status | Enum: `planlandi`, `diziliyor`, `tamamlandi`, `iptal` | |
| notes | Text (nullable) | |
| created_by_id | UUID (FK → users.id, `ON DELETE RESTRICT`) | İş emrini tanımlayan KK kullanıcısı (KK onay bilgisi) |
| started_by_id | UUID (FK → users.id, nullable, `ON DELETE SET NULL`) | Dizime başlayan (ilk kabul edilen okutmayı yapan) saha çalışanı |
| started_at | DateTime (nullable) | |
| completed_by_id | UUID (FK → users.id, nullable, `ON DELETE SET NULL`) | Reçeteyi tamamlayan saha çalışanı |
| completed_at | DateTime (nullable) | |
| created_at / updated_at | DateTime | |

### `pallet_lot_allocations`
Bir Palet İş Emri içindeki tek bir "Lot + Koli Adedi" satırı (örn. "Lot-A: 20 koli").

| Kolon | Tip | Açıklama |
|---|---|---|
| id | UUID (PK) | |
| pallet_work_order_id | UUID (FK → pallet_work_orders.id, `ON DELETE CASCADE`) | |
| lot_number | String (FK → production_lots.lot_number, `ON DELETE RESTRICT`) | Yalnızca gerçekten üretilmiş lotlar tahsis edilebilir |
| allowed_box_count | Integer | KK'nin izin verdiği koli adedi |
| scanned_box_count | Integer (default 0) | Kabul edilen okutmalarla atomik olarak artan sayaç |

Benzersizlik: `(pallet_work_order_id, lot_number)` üzerinde `UNIQUE` kısıt.

### `pallet_box_scans`
Her koli barkodu okutma denemesinin (kabul VEYA red) denetim (audit) kaydı.

| Kolon | Tip | Açıklama |
|---|---|---|
| id | UUID (PK) | |
| pallet_work_order_id | UUID (FK → pallet_work_orders.id, `ON DELETE CASCADE`) | |
| barcode | String | Okutulan ham barkod değeri |
| resolved_lot_number | String (nullable) | Barkoddan çözümlenen Lot numarası (bulunabildiyse) |
| accepted | Boolean | |
| rejection_reason | Enum (nullable): `lot_not_found`, `lot_not_allowed`, `quota_exceeded`, `work_order_not_active` | Yalnızca reddedilen okutmalarda dolu |
| scanned_by_id | UUID (FK → users.id, `ON DELETE RESTRICT`) | Okutmayı yapan saha çalışanı |
| created_at / updated_at | DateTime | Okutma zamanı |

**İlişkiler (Foreign Key) özeti:**

- `production_lots.operator_id` → `users.id`
- `excel_logs.user_id` → `users.id`
- `excel_logs.production_lot_id` → `production_lots.id`
- `pallet_lot_allocations.lot_number` → `production_lots.lot_number`
- `pallet_work_orders.created_by_id` / `started_by_id` / `completed_by_id` → `users.id`
- `pallet_box_scans.scanned_by_id` → `users.id`

## Kimlik Doğrulama (JWT) ve Yetkilendirme

- `POST /api/v1/auth/login` — kullanıcı adı/şifre ile giriş yapılır (form-data:
  `username`, `password`), `access_token` (JWT, Bearer) döner.
- Korunan endpoint'lere istek atarken `Authorization: Bearer <token>` header'ı
  gönderilmelidir.
- Rol tabanlı yetkilendirme `app/api/deps.py` içindeki `RoleChecker`
  dependency'si ile uygulanır (örn. `require_lot_operator = RoleChecker([ADMIN,
  MERKEZ, FABRIKA])`, `require_pallet_operator = RoleChecker([ADMIN, MERKEZ,
  FABRIKA, DEPO])`). Yeni bir endpoint için rol kısıtı eklemek üzere
  `Depends(RoleChecker([...]))` kullanılabilir.
- Sistemde henüz kullanıcı yokken ilk Admin'i oluşturmak için:

  ```bash
  python scripts/create_initial_admin.py --username admin --password "GucluBirSifre123!" --full-name "Sistem Yöneticisi"
  ```

- **Otomatik varsayılan Admin (auto-seed):** Uygulama her başladığında
  (`app/main.py` içindeki `lifespan`), veritabanında `DEFAULT_ADMIN_EMAIL`
  (varsayılan: `admin@medefence.com`) e-postasına veya `DEFAULT_ADMIN_USERNAME`
  (varsayılan: `admin`) kullanıcı adına sahip bir kullanıcı olup olmadığını
  kontrol eder. Yoksa `DEFAULT_ADMIN_PASSWORD` (varsayılan: `admin123`) şifresiyle
  otomatik bir Admin kullanıcısı oluşturur. Bu sayede Render gibi platformlarda
  sıfırdan oluşturulan bir veritabanıyla yapılan ilk deploy'da giriş yapılamama
  sorunu yaşanmaz. İşlem idempotenttir (uygulama her yeniden başladığında
  tekrar çalışsa da kullanıcıyı ikinci kez oluşturmaz veya var olanı ezmez).
  Bu varsayılan değerler `.env` üzerinden özelleştirilebilir; **üretimde ilk
  girişten hemen sonra şifrenin değiştirilmesi şiddetle önerilir.**

- **Yeniden deneme (retry) ile dayanıklılık:** Render (ve benzeri PaaS'lar)
  yeni oluşturulan bir veritabanını web servisiyle neredeyse aynı anda
  ayağa kaldırabilir; bu durumda veritabanı, uygulama başladığı anda henüz
  bağlantı kabul etmeye hazır olmayabilir. Bu yüzden başlangıç DB işlemleri
  (tablo oluşturma + admin seed), üstel bekleme ile (1s, 2s, 4s, 8s
  aralıklarla, toplam 5 deneme) tekrar denenir; tek seferlik geçici bir
  bağlantı hatası artık kalıcı olarak "admin hiç oluşmadı" durumuna yol
  açmaz. Tüm denemeler başarısız olsa bile uygulama çökmez (yalnızca
  veritabanına bağımlı istekler veritabanı erişilebilir olana kadar hata
  verir); Render loglarında `Veritabanı başlangıç işlemleri başarısız
  (deneme N/5)` uyarıları görülebilir.

  **Sorun giderme — "yeni veritabanında giriş yapılamıyor":** Eğer birkaç
  yeniden deneme sonrasında da admin oluşmuyorsa, en sık nedenler:
  1. `DATABASE_URL` Render'da web servisine hâlâ bağlanmamış/yanlış
     kopyalanmış olabilir (bkz. yukarıdaki "Veritabanı Bağlantısı ve
     Render Dağıtımı" bölümü).
  2. Son commit henüz deploy edilmemiş olabilir — Render'da manuel bir
     "Deploy latest commit" / servis yeniden başlatma deneyin.
  3. Acil durumda `scripts/create_initial_admin.py` script'i (Render'ın
     Shell özelliğiyle veya `DATABASE_URL`'i yerel ortamınıza kopyalayıp)
     çalıştırılarak admin manuel olarak da oluşturulabilir.

## Veritabanı Bağlantısı ve Render Dağıtımı

`app/core/config.py` içindeki `SQLALCHEMY_DATABASE_URI`, aşağıdaki öncelik
sırasına göre etkin bağlantı dizesini belirler (uygulama hiçbir koşulda
başlangıçta çökmez):

1. **`DATABASE_URL`** ortam değişkeni ayarlıysa kullanılır (Render'ın
   yönetilen Postgres eklentisi bağlıysa otomatik enjekte eder). Eski
   `postgres://` şeması, SQLAlchemy/psycopg2 uyumluluğu için otomatik olarak
   `postgresql://` şemasına çevrilir.
2. `DATABASE_URL` yoksa ama `POSTGRES_SERVER` açıkça ayarlanmışsa (yerel
   geliştirme / docker-compose), `POSTGRES_*` parçalarından bir bağlantı
   dizesi kurulur.
3. Hiçbiri ayarlanmamışsa, uygulama otomatik olarak yerel bir SQLite
   veritabanına (`sqlite:///./sql_app.db`) düşer. Bu, örn. Render'da
   `DATABASE_URL` yanlışlıkla ayarlanmamışsa uygulamanın "relation does not
   exist" / bağlantı hatasıyla çökmesini önler; ancak SQLite modu **kalıcı
   veri saklama için önerilmez** (Render'ın dosya sistemi ephemeral'dır).

Ayrıca `app/main.py` içindeki `lifespan`, her başlangıçta
`Base.metadata.create_all(...)` çağırarak eksik tabloları otomatik oluşturur
(idempotenttir, var olan tabloları etkilemez) — bu sayede Alembic
migrasyonları ayrıca çalıştırılmamış bir ortamda da uygulama
"relation/table does not exist" hatası vermeden ayağa kalkar. Üretimde asıl
şema değişiklik yönetimi için yine `alembic upgrade head` kullanılması
önerilir; `create_all` sadece bir güvenlik ağıdır.

## Otomatik Lot Üretim Motoru

`POST /api/v1/lots/generate` (yalnızca Admin/Merkez/Fabrika rolleri) çağrıldığında:

1. Operatör kalibre, makine no ve vardiya bilgisini gönderir (miktar
   opsiyoneldir, bilinmiyorsa `0`).
2. `app/services/lot_service.py`, makine numarasından sayısal kodu çıkarır
   (örn. `M-12` → `12`) ve `(üretim tarihi, makine kodu, vardiya)` anahtarına
   ait `lot_sequences` satırını `SELECT ... FOR UPDATE` ile kilitleyip bir
   sonraki günlük sıra numarasını atomik olarak üretir — eşzamanlı iki istek
   asla aynı numarayı almaz, ikinci istek birincinin transaction'ı bitene
   kadar veritabanı seviyesinde bekletilir.
3. `[MAKİNE_KODU][VARDİYA][GÜNLÜK_SIRA][YILIN_SON_HANESİ][AY][GÜN]` formatında
   lot numarası üretilir (örn. `12Y1260723` → Makine 12, Akşam (Y), 1. lot,
   2026-07-23) ve onay beklemeden `uretimde` durumunda `production_lots`
   tablosuna, operatör (`operator_id`), makine (`machine_no`) ve zaman
   (`created_at`) bilgisiyle birlikte kaydedilir. İstekte `revision_number`
   (varsayılan `1`) 1'den büyük gönderilirse (aynı fiziksel evrağın/lotun
   tekrar işlenmesi — rework), lot numarasının sonuna `-R{no:02d}` eklenir
   (örn. `12Y1260723-R02`) ve `revision_number` alanı kayda işlenir. Kalibre, lot numarasına
   dahil edilmez; ayrı bir alan olarak saklanır.

> Not: Yıl bilgisi tek haneye (son rakam) indirgendiği için 10 yıllık bir
> döngüde (örn. 2026 ve 2036) aynı rakam tekrar kullanılır. Bu, talep edilen
> formatın bilinen bir sınırlamasıdır.

Diğer endpoint'ler:

- `GET /api/v1/lots/` — `caliber`, `status`, `machine_no`, `shift`,
  `date_from`, `date_to` query parametreleriyle filtrelenebilir liste
  (tüm roller görebilir).
- `GET /api/v1/lots/{lot_number}/traceability` — bir lotun operatör
  adı/soyadı dahil tam künyesini döner.

## Lot Durumu ve Kalite Kontrol (Durum Makinesi)

`PATCH /api/v1/lots/{lot_number}/status` ile bir lotun durumu, aşağıdaki
izin verilen geçişlere göre güncellenir (`app/services/lot_service.py` içindeki
`_FORWARD_TRANSITIONS`):

```
PLANLANDI → URETIMDE → KALITE_KONTROLDE → ONAYLANDI → SEVK_EDILDI
                                        ↘ REDDEDILDI → URETIMDE (yeniden işleme)
```

- Kurallara aykırı bir geçiş denenirse `409 Conflict` döner.
- `ONAYLANDI` / `REDDEDILDI` kararı yalnızca **Admin** veya **Merkez**
  rolündeki kullanıcılar tarafından verilebilir (Fabrika denerse `403`).
- `PLANLANDI → URETIMDE → KALITE_KONTROLDE` ve `REDDEDILDI → URETIMDE`
  geçişleri Admin/Merkez/Fabrika rolleri tarafından yapılabilir.
- Opsiyonel `note` alanı, durum bilgisiyle birlikte `operator_notes`
  alanına eklenir (örn. red gerekçesi).

## AI Destekli Evrak Okuma (OCR) — Fotoğraftan Excel'e

Mobil/tablet kullanımı (fabrika sahası) için üç adımlı bir akış sunulur;
her adımın kendi API endpoint'i vardır:

1. **`POST /api/v1/ocr/extract`** (Adım 1 — Fotoğrafı Tara): Operatörün
   kameradan çektiği/galeriden seçtiği "dolum/duruş kağıdı" fotoğrafını
   (JPG/PNG) veya PDF'ini alır; GPT-4o Vision ya da Google Gemini ile okuyup
   yapılandırılmış veriyi (`DocumentExtractionResult`) döner. **Bu adımda
   henüz hiçbir veritabanı kaydı oluşturulmaz** — kullanıcı sonucu önce
   gözden geçirir.
   - `app/services/ocr_service.py`, `.env` içindeki `OCR_PROVIDER` ayarına
     (`openai` veya `gemini`) göre ilgili sağlayıcıyı seçer ve görseli
     base64/inline olarak modele gönderir.
   - **Gemini entegrasyonu, resmi `google-generativeai` SDK'sı yerine
     Gemini REST API'sine (`generativelanguage.googleapis.com`) doğrudan
     `requests` ile HTTP POST isteği atarak çalışır** (bkz.
     `GeminiVisionProvider`). Bunun nedeni: SDK'nın gRPC istemcisi bazı
     barındırma bölgelerinden (örn. Render) `google.api_core.exceptions.
     FailedPrecondition: 400 User location is not supported for the API
     use` hatası veriyordu; REST API standart HTTPS istekleri kullandığı
     için bu SDK/gRPC kaynaklı bölge kısıtlamasına hiç takılmaz. Görsel,
     istek gövdesinde `contents[].parts[].inline_data.data` alanına
     base64 olarak; prompt ise aynı `parts` listesindeki bir `text`
     alanına yerleştirilir. Gelen JSON yanıtı (`candidates[0].content.
     parts[].text`) güvenli biçimde ayrıştırılır; HTTP hatası, ağ hatası,
     boş `candidates` (örn. güvenlik filtresine takılma) veya geçersiz
     JSON gibi tüm durumlar anlaşılır bir `OCRExtractionError`'a
     çevrilir (uçtan uca `502 Bad Gateway` olarak döner, kod çökmez).
   - Türkçe bir prompt ile modelden **sadece JSON** yanıt istenir: makine
     no, vardiya, tarih, kalibre, miktar, fire/ıskarta adedi, **revizyon
     no**, barut/kapsül lot no'ları, ortam sıcaklık/nem değerleri, operatör
     duruş notları ve tüm tablo satırları.
   - Yanıt, savunmacı (defensive) biçimde ayrıştırılır: sorunlu/okunaksız
     bir alan tüm isteği başarısız kılmaz, `None` bırakılıp
     `confidence_warnings` listesine not düşülür; vardiya ve kalibre serbest
     metinleri (`"Akşam"`, `"9mm"` gibi) sistemdeki enum değerlerine
     eşlenir; revizyon no hem sayısal hem "Rev-02" gibi metinsel biçimlerde
     okunabilir.
2. **(İstemci tarafı — Adım 2, Kontrol Et/Düzenle)**: Web arayüzü, Adım
   1'in sonucunu tamamen düzenlenebilir bir form olarak gösterir (makine
   no, vardiya, kalibre, miktar, fire adedi, **Revizyon No**, barut/kapsül
   lot no, sıcaklık/nem, operatör notu + salt okunur tablo satırları
   önizlemesi). Böylece AI'ın yanlış/eksik okuduğu her alan lot
   oluşturulmadan önce düzeltilebilir.
3. **`POST /api/v1/ocr/finalize`** (Adım 3 — Lot Oluştur / Excel İndir):
   Adım 2'de onaylanan/düzenlenen veriyi (`OCRFinalizeRequest`; `machine_no`,
   `shift`, `caliber`, `quantity` artık zorunludur) alır,
   `lot_service.create_production_lot(..., source=OCR)` ile bir
   `production_lots` kaydı oluşturur, `excel_service.build_extraction_excel(...)`
   ile orijinal şablona benzer bir `.xlsx` üretir (base64 olarak yanıt
   gövdesinde döner) ve işlemi `excel_logs` tablosuna kaydeder.

> Geriye dönük uyumluluk için **`POST /api/v1/ocr/process-document`**
> (tara + doğrudan lot/Excel oluştur, tek adımda; `*_override` form
> alanlarıyla — `revision_number_override` dahil — eksik alanlar
> tamamlanabilir) da korunur; iç mantığı `/finalize` ile paylaşılır.
>
> API anahtarı tanımlı değilse (`OPENAI_API_KEY` / `GEMINI_API_KEY`)
> tüm OCR endpoint'leri anlaşılır bir `503` döner; kod çökmez.

## Excel Import & Export Servisi

`app/services/excel_service.py`, `pandas` + `openpyxl` kullanır:

- `GET /api/v1/excel/export` — `caliber`, `status`, `machine_no`, `shift`,
  `date_from`, `date_to` filtreleriyle lot listesini `.xlsx` olarak indirir
  (tüm roller erişebilir, salt okunur). İşlem `excel_logs`'a `export`
  olarak kaydedilir.
- `POST /api/v1/excel/import` — toplu üretim/test Excel dosyasını
  `production_lots` tablosuna aktarır (yalnızca Admin/Merkez/Fabrika).
  Zorunlu sütunlar: `caliber`, `machine_no`, `shift`, `quantity`,
  `production_date`. Opsiyonel: `lot_number` (boşsa `lot_service` ile
  otomatik üretilir), `status` (boşsa `uretimde`), `defect_quantity`
  (boşsa `0`), `revision_number` (boşsa `1`).
  - Her satır bağımsız bir **SAVEPOINT** (`db.begin_nested()`) içinde
    işlenir: hatalı bir satır yalnızca kendisini etkiler, önceki başarılı
    satırları geri almaz (**kısmi başarı / partial success** desteklenir).
  - Yanıt (`ExcelImportResult`) toplam/başarılı/başarısız satır sayılarını,
    oluşturulan lot numaralarını ve satır bazlı hata mesajlarını içerir.
  - İşlem `excel_logs`'a `import` olarak, genel durumu (`success` /
    `partial` / `failed`) ile birlikte kaydedilir.

## Yönetici Dashboard'u ve Konsolide Analiz Servisi

`app/services/analytics_service.py`, yüzlerce evrak/lotu tek tek incelemek
yerine tüm veriyi tek ekranda özetler. Basit toplam/ortalama/gruplama
sorguları doğrudan veritabanı seviyesinde (`SUM`, `AVG`, `COUNT`, `GROUP BY`)
çalıştırılır; yalnızca günlük/haftalık/aylık dönem etiketleme Python
tarafında yapılır (veritabanları arası taşınabilirlik için). Tüm dashboard
endpoint'leri yalnızca **Admin** ve **Merkez** rolüne açıktır
(`require_merkez_or_admin`).

- `GET /api/v1/dashboard/summary` — `date_from`, `date_to`, `machine_no`,
  `caliber` filtreleriyle KPI kartlarını döner:
  - **Ortalama & Toplam Üretim**: toplam miktar, lot sayısı, aktif makine
    sayısı, makine başına ortalama üretim.
  - **Fire/Iskarta Analizi**: toplam fire adedi, ağırlıklı toplam fire oranı
    (%), lot başına ortalama fire oranı (%), hata oranı en yüksek ilk 3
    makine.
  - **Çevresel Koşul Ortalamaları**: OCR ile okunan evraklardan derlenen
    ortalama sıcaklık (°C) / nem (%) ve örnek sayıları.
  - **Duruş/Operatör Notu Özeti**: en sık tekrar eden notlar (frekans
    sayımı) ve en son eklenen operatör notları (operatör adıyla birlikte).
- `GET /api/v1/dashboard/machine-stats?granularity=daily|weekly|monthly` —
  makine bazlı, seçilen dönem granülerliğinde üretim/fire kıyaslaması.
- `GET /api/v1/dashboard/export-consolidated-report?format=xlsx|pdf` —
  yukarıdaki tüm özetleri ve makine kıyaslamasını tek dosyada indirir:
  - `.xlsx`: çok sayfalı workbook (KPI özeti, en çok hata veren makineler,
    sık duruş nedenleri, son notlar, makine istatistikleri) + gömülü bir
    çubuk grafik (openpyxl native chart).
  - `.pdf`: `reportlab` ile üretilen, tablo tabanlı özet rapor.

## Paletleme Modülü (Kalite Kontrol + Saha Çalışanı Dizim Modu)

`app/services/pallet_service.py`, iki aşamalı bir palet dizim/kabul sürecini
yönetir: **Kalite Kontrol (KK)** önceden bir reçete tanımlar, **saha
çalışanı** ise bu reçeteye göre koli okutur; reçeteye uymayan koliler
otomatik reddedilir.

### 1. KK Palet İş Emri Tanımlama

`POST /api/v1/pallets/work-orders` (yalnızca **Admin/Merkez** —
`require_merkez_or_admin`, yani Kalite Kontrol yetkisi) ile KK, bir palete
girmesine izin verilen Lot Numaralarını ve Koli Adetlerini tanımlar:

```json
{
  "pallet_number": "PLT-104",
  "allocations": [
    {"lot_number": "12Y1260723", "allowed_box_count": 20},
    {"lot_number": "13Y1260723", "allowed_box_count": 10}
  ],
  "notes": "Sevkiyat sırası: önce Lot-A"
}
```

- Her `lot_number`'ın gerçekten `production_lots` içinde var olduğu
  doğrulanır (yoksa `422`); `pallet_lot_allocations.lot_number` ayrıca
  veritabanı seviyesinde de `production_lots.lot_number`'a FK'dır.
- Aynı `pallet_number` ile ikinci bir iş emri oluşturulamaz (`409`).
- İş emrinin **bu KK kullanıcısı tarafından oluşturulmuş olması**, sistemde
  "KK onayı" bilgisini temsil eder (`created_by_id`); ayrıca onay için ayrı
  bir adım gerekmez.

### 2. Saha Çalışanı Dizim Modu — Koli Okutma

`POST /api/v1/pallets/work-orders/{pallet_number}/scan` (Admin/Merkez/
Fabrika/Depo — `require_pallet_operator`) ile saha çalışanı koli barkodu
okutur (`{"barcode": "..."}`):

1. Barkod, önce doğrudan bir `production_lots.lot_number` ile birebir
   eşleştirilmeye çalışılır; eşleşmezse koli bazında eklenmiş olabilecek bir
   sonek (`-`, `_`, `#` ile ayrılmış, örn. `"12Y1260723-B003"`) sondan
   ayrılıp geri kalan önek tekrar bir Lot ile eşleştirilir (Lot numaraları
   kendi içinde `-R02` gibi ekler barındırabildiğinden yalnızca SON
   ayırıcıdan bölünür).
2. Çözümlenen Lot, bu palet için tanımlı **değilse** (`lot_not_allowed`)
   veya o Lot için belirlenen koli adedi zaten **dolmuşsa**
   (`quota_exceeded`) veya barkod hiçbir Lot'la eşleşmiyorsa
   (`lot_not_found`) veya iş emri zaten tamamlanmış/iptal edilmişse
   (`work_order_not_active`) — okutma **reddedilir**; ilgili
   `scanned_box_count` **artırılmaz**. Yanıt `accepted: false` ve anlaşılır
   bir `rejection_reason` + `message` içerir (mobil arayüz bu durumda
   kırmızı yanıp sesli uyarı verir).
3. Yalnızca KK'nin izin verdiği Lot ve miktarlardaki koliler kabul edilip
   `PalletLotAllocation.scanned_box_count`'u artırır. İlk kabul edilen
   okutmada iş emri `planlandi` → `diziliyor` durumuna geçer; başlangıç
   zamanı ve saha çalışanı (`started_at`/`started_by_id`) kaydedilir.
4. Her okutma denemesi (kabul VEYA red) `pallet_box_scans` tablosuna
   denetim (audit) kaydı olarak işlenir — izlenebilirlik için reddedilen
   denemeler de saklanır.
5. Reçetedeki **tüm** Lot'ların koli adetleri tam eşleşmeyle
   karşılandığında iş emri otomatik olarak `tamamlandi` durumuna geçer;
   bitiş zamanı ve tamamlayan saha çalışanı (`completed_at`/
   `completed_by_id`) kaydedilir. Bu andan sonra aynı iş emrine yeni okutma
   denemeleri `work_order_not_active` ile reddedilir.

Eşzamanlılık: `scan_box`, aynı palete birden fazla terminalden gelebilecek
okutmalarda çakışma olmaması için hem `PalletWorkOrder` hem de ilgili
`PalletLotAllocation` satırını `SELECT ... FOR UPDATE` ile kilitler (lot
üretimindeki atomik sayaç deseniyle aynı yaklaşım).

`GET /api/v1/pallets/work-orders` (opsiyonel `status` filtresiyle) ve
`GET /api/v1/pallets/work-orders/{pallet_number}` tüm roller tarafından
görüntülenebilir (saha çalışanının hangi paletlerin hazır olduğunu görmesi
gerekir); yanıt her Lot için `scanned_box_count`/`allowed_box_count`/
`remaining_box_count`/`is_complete` ile birlikte, iş emri geneli için
`total_required_boxes`/`total_scanned_boxes`/`progress_percent` alanlarını
içerir.

### Koli Barkodu Tasarımı ve Etiket Yazdırma

**Önemli tasarım kararı:** Sistemde ayrı, benzersiz bir "koli kimliği" /
koli barkodu kaydı **yoktur**. Saha çalışanının okuttuğu koli barkodu
**doğrudan Lot Numarası** olarak yorumlanır (bkz.
`pallet_service._resolve_lot_number_from_barcode`):

1. Önce barkodun tamamı bilinen bir `production_lots.lot_number` ile
   birebir eşleşiyor mu diye bakılır (koli etiketine doğrudan Lot Numarası
   basıldıysa — beklenen/önerilen kullanım budur).
2. Eşleşmezse, barkodun koli bazında eklenmiş benzersiz bir sonek
   içerdiği varsayılır (örn. `"12Y1260723-B003"`); yaygın ayırıcılarla
   (`-`, `_`, `#`) **sondan** bölünüp geri kalan önek tekrar bir Lot ile
   eşleştirilir (Lot numaraları kendi içinde `-R02` gibi revizyon soneki
   barındırabildiğinden yalnızca son ayırıcıdan bölünür). Bu, ileride
   koli bazında ek bir sıra numarası eklemek isterseniz de sistemin
   çalışmaya devam etmesini sağlar.

Aynı lota ait tüm koliler için basılacak etiket **birebir aynı** görseldir
(Lot Numarasını kodlar); N adet koli için aynı etiketten N kopya basılır.

**Koli etiketi yazdırma/indirme:** `app/services/barcode_service.py` +
`GET /api/v1/lots/{lot_number}/barcode?format=code128|qr` endpoint'i, bir
Lot Numarasını kodlayan basılabilir bir etiket görseli (`.png`) üretir:

- `format=code128` (varsayılan): fiziksel USB/Bluetooth el tipi barkod
  okuyucularla (klavye emülasyonu) uyumlu, alfasayısal Code128 çizgisel
  barkodu; barkodun altında okunur metin olarak Lot Numarası da basılır.
- `format=qr`: tablet/telefon kamerasıyla okutmak için QR kod.
- Salt okunur bir işlem olduğu için tüm roller erişebilir; olmayan bir Lot
  için `404`, desteklenmeyen bir `format` için `422` döner.

Web arayüzünde Lot Üretim tablosundaki her satırda ve yeni lot
üretildikten hemen sonra bir **"🏷️ Koli Etiketi Yazdır"** butonu bulunur;
bu, Code128 ve QR görsellerini önceden getirip yeni bir yazdırma
penceresinde gösterir — kullanıcı türü (barkod/QR) ve kopya sayısını
(örn. o lota ait koli adedi kadar) seçip tarayıcının yazdırma diyaloğuyla
(`window.print()`) doğrudan etiket sayfası basabilir.

## Web Arayüzü (Yönetici Admin Paneli)

`app/static/dashboard/` altında, build adımı gerektirmeyen (Tailwind CDN +
vanilla JS), lacivert-turkuaz temalı **mobil/tablet öncelikli (mobile-first)
responsive** bir admin paneli bulunur — fabrika sahasında operatörler
tarafından tablet/telefon üzerinden kullanılmak üzere tasarlanmıştır.
Uygulama ayağa kalktığında **`http://localhost:8000/dashboard/`** adresinden
erişilebilir (kök `/` bu adrese yönlendirir).

- **Giriş ekranı**: kullanıcı adı/şifre ile `/api/v1/auth/login`'e bağlanır,
  JWT `localStorage`'da saklanır ve tüm API isteklerine otomatik eklenir.
- **Mobil navigasyon**: Küçük ekranlarda sol menü varsayılan olarak
  ekran dışındadır (off-canvas); üst çubuktaki ☰ butonuyla açılıp
  karartılmış arka plana veya ✕ butonuna dokunularak kapatılır. `lg`
  (≥1024px) ve üzeri ekranlarda menü her zaman sabit görünür (masaüstü
  davranışı değişmez).
- **Sol menü**: Genel Bakış, Lot Üretim, Evrak Yükle (OCR), Excel İşlemleri,
  Makine Analitiği, Kalite Kontrol, Paletleme.
- **Üst kısım**: canlı KPI kartları (Toplam Üretim, Ortalama Fire Oranı %,
  Ortalama Nem/Sıcaklık, Aktif Makineler) + tarih/makine filtreleri; küçük
  ekranlarda kartlar 2 sütuna, filtreler alt alta/sarmalı (wrap) düzene
  geçer.
- **Lot Üretim formu**: kalibre/makine/vardiya/miktarın yanı sıra
  **Revizyon No** alanı içerir (varsayılan 1; aynı fiziksel lotun tekrar
  işlenmesi — rework — durumunda artırılır). 1'den büyük bir revizyon
  girilirse, üretilen lot numarasının sonuna otomatik olarak
  `-R{no}` eklenir (örn. `1Y260723-R02`) ve lot listesinde ayrı bir "Rev"
  sütununda gösterilir.
- **Evrak Yükle (OCR) — 3 adımlı mobil akış**:
  1. *Fotoğrafı Tara*: Dosya seçim alanı `accept="image/*" capture="environment"`
     özniteliğiyle işaretlidir; mobil tarayıcıda dokunulduğunda kullanıcıya
     "Kamera ile çek" veya "Galeriden seç" seçeneği sunulur (masaüstünde
     sürükle-bırak da desteklenir). PDF yüklemek isteyenler için ayrı bir
     "veya bilgisayardan PDF yükle" bağlantısı bulunur.
  2. *Çıkarılan Verileri Kontrol Et/Düzenle*: AI'dan dönen tüm alanlar
     (Revizyon No dahil) düzenlenebilir bir form olarak gösterilir; emin
     olunamayan alanlar için uyarı metni ve belgedeki tablo satırlarının
     salt okunur önizlemesi sunulur.
  3. *Excel İndir / Lot Oluştur*: Onaylanan veriden tek tıkla hem kalıcı bir
     üretim lotu oluşturulur hem de indirilebilir bir Excel dosyası üretilir;
     adım rozetleri (①②③) tamamlandıkça yeşile döner, akış kesintiye
     uğramadan "Yeni Evrak Tara" ile baştan başlatılabilir.
- **Orta kısım**: makine performans tablosu + Chart.js ile makine bazlı
  üretim karşılaştırma grafiği, lot üretim/listeleme formu, toplu Excel
  içe/dışa aktarma ve kalite kontrol onay/red kuyruğu. Tüm tablolar geniş
  içerikte yatay kaydırma (`overflow-x-auto`) ile mobilde de okunabilir
  kalır.
- **Paletleme**: KK'nin (yalnızca Admin/Merkez'e görünen) dinamik satır
  ekleyip/çıkarabildiği "Lot + Koli Adedi" reçete formu; saha çalışanının
  bir palet iş emri seçip barkod alanına (fiziksel okuyucu veya elle +
  Enter) koli okuttuğu Dizim Modu. Kabul edilen koliler yeşil, reddedilenler
  **kırmızı yanıp sesli uyarıyla** (Web Audio API ile üretilen beep — dosya
  gerektirmez) anında geri bildirim verir; her Lot için canlı ilerleme
  çubukları ve genel palet durumu (planlandı/diziliyor/tamamlandı) sürekli
  güncellenir.
- Dashboard KPI'ları ve makine analitiği yalnızca Admin/Merkez rolüne
  açıktır; diğer roller giriş yapabilir ancak bu veriler için "yetkiniz
  yok" durumunu görür (backend zaten 403 döner, arayüz bunu zarifçe ele
  alır).

> Not: Bu panel, ayrı bir build sistemi (npm/webpack) gerektirmeyen, tek
> sayfalık statik bir istemcidir. Kurumsal ölçekte bir SPA framework'üne
> (React/Vue) geçiş yapılmak istenirse, mevcut API sözleşmesi (OpenAPI şeması
> `/api/v1/docs`) değişmeden kullanılabilir.

## Kurulum

1. Sanal ortam oluşturup bağımlılıkları kurun:

   ```bash
   python -m venv venv
   venv\Scripts\activate        # Windows
   pip install -r requirements.txt
   ```

2. `.env.example` dosyasını `.env` olarak kopyalayıp PostgreSQL bağlantı
   bilgilerinizi girin. AI destekli evrak okuma (OCR) özelliğini
   kullanacaksanız `OCR_PROVIDER` (`openai` veya `gemini`) ile birlikte
   `OPENAI_API_KEY` veya `GEMINI_API_KEY` değerini de doldurun:

   ```bash
   copy .env.example .env
   ```

3. PostgreSQL üzerinde veritabanını oluşturun (örn. `medefence_crm`) ve
   migration'ları uygulayın:

   ```bash
   alembic upgrade head
   ```

4. Uygulamayı geliştirme modunda başlatın:

   ```bash
   uvicorn app.main:app --reload
   ```

5. API dokümantasyonuna göz atın: `http://localhost:8000/api/v1/docs`

6. İlk Admin kullanıcısını oluşturun (bkz. yukarıdaki "Kimlik Doğrulama"
   bölümü) ve `/api/v1/auth/login` ile giriş yaparak token alın.

7. Yönetici admin paneline göz atın: `http://localhost:8000/dashboard/`
   (oluşturduğunuz kullanıcıyla doğrudan panel üzerinden giriş yapabilirsiniz).

## Testleri Çalıştırma

Test bağımlılıkları (`pytest`, `httpx`) `requirements-dev.txt` içindedir ve
gerçek bir veritabanı gerektirmeden SQLite in-memory üzerinde çalışır:

```bash
pip install -r requirements-dev.txt
pytest -v
```

> Not: `lot_service` içindeki `SELECT ... FOR UPDATE` satır kilidi
> PostgreSQL'e özgü gerçek eşzamanlılık garantisi sağlar. Testler iş
> mantığının doğruluğunu tek-thread senaryolarında doğrular; üretime almadan
> önce gerçek eşzamanlılık davranışının PostgreSQL üzerinde bir yük testiyle
> de doğrulanması önerilir.

> Not: OCR testleri gerçek bir GPT-4o/Gemini API çağrısı yapmaz.
> `app/services/ocr_service.get_ocr_provider` FastAPI dependency'si,
> `app.dependency_overrides` ile sahte (fake) bir sağlayıcıya değiştirilerek
> ağ erişimi olmadan uçtan uca test edilir (bkz. `tests/test_ocr.py`).

Test dosyaları:

- `tests/test_auth.py` — JWT giriş akışı.
- `tests/test_lots.py` — otomatik lot üretimi, filtreleme, izlenebilirlik.
- `tests/test_lot_status.py` — durum state machine'i, rol bazlı kalite kararı kısıtı.
- `tests/test_ocr.py` — AI evrak okuma, alan normalizasyonu, 3 adımlı `/extract` + `/finalize` akışı, override akışı, hata senaryoları.
- `tests/test_gemini_rest_provider.py` — `GeminiVisionProvider`'ın SDK kullanmadan doğrudan Gemini REST API'sine (`requests` ile) doğru payload'la istek attığını, başarılı yanıtı ayrıştırdığını ve HTTP hatası/ağ hatası/boş `candidates`/geçersiz JSON durumlarında anlaşılır bir `OCRExtractionError` fırlattığını doğrular (ağ çağrısı mock'lanır).
- `tests/test_excel.py` — toplu import (kısmi başarı dahil) ve filtreli export.
- `tests/test_dashboard.py` — KPI hesaplamaları (üretim/fire/ortam/duruş notları), makine analitiği gruplama, konsolide rapor (xlsx/pdf) üretimi, rol bazlı erişim (yalnızca Admin/Merkez).
- `tests/test_revision_number.py` — Revizyon No / Revizyon Sayısı alanının lot numarasına yansıması, veritabanına kaydı ve izlenebilirlik/liste yanıtlarında görünmesi.
- `tests/test_pallets.py` — Paletleme modülü: KK iş emri tanımlama (rol kısıtı, yinelenen palet/lot, bilinmeyen lot doğrulaması), koli okutma (kabul, lot izinsiz, kota aşımı, bilinmeyen barkod, sonek çözümleme), reçete tamamlanınca otomatik bitiş, rol bazlı erişim.
- `tests/test_barcode.py` — Koli etiketi üretimi: Code128/QR PNG çıktısı, revizyon soneki içeren lot numaraları, bilinmeyen lot (404), desteklenmeyen format (422), rol erişimi.
- `tests/test_enum_types.py`, `tests/test_config.py`, `tests/test_startup_seed.py` — PostgreSQL enum uyumluluğu, `DATABASE_URL`/SQLite fallback çözümlemesi ve otomatik admin oluşturma regresyon testleri.
- `tests/test_startup_retry.py` — başlangıç veritabanı işlemlerinin (tablo oluşturma + admin seed) geçici bağlantı hatalarından üstel bekleme ile toparlandığını ve tüm denemeler tükense bile uygulamanın çökmediğini doğrular (Render'da yeni oluşturulan veritabanının henüz hazır olmama senaryosu).

## Yeni Migration Oluşturma

Modellerde değişiklik yaptıktan sonra:

```bash
alembic revision --autogenerate -m "değişiklik açıklaması"
alembic upgrade head
```
