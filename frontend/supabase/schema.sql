-- QR menü / açık adisyon siparişleri için "orders" tablosu.
-- Supabase projenizin SQL Editor'ünde çalıştırarak oluşturabilirsiniz.
--
-- Bu proje şu an sadece bu tabloya INSERT yapıyor (bkz. src/lib/orders.ts).
-- Mutfak/kasa ekranları veya raporlama eklendiğinde tablo genişletilebilir.

create extension if not exists "pgcrypto";

create table if not exists public.orders (
  id uuid primary key default gen_random_uuid(),
  restaurant_slug text not null,
  table_no text not null,
  items jsonb not null default '[]'::jsonb,
  total_amount numeric(10, 2) not null default 0,
  payment_status text not null default 'PENDING',
  payment_method text not null default 'UNPAID',
  order_status text not null default 'RECEIVED',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists orders_restaurant_slug_table_no_idx
  on public.orders (restaurant_slug, table_no);

create index if not exists orders_order_status_idx
  on public.orders (order_status);

-- Realtime (postgres_changes) UPDATE olaylarında satırın önceki halinin de
-- (`payload.old`) tüm kolonlarıyla gelmesi için gereklidir. Varsayılanda
-- (`DEFAULT`) sadece primary key gönderilir.
alter table public.orders replica identity full;

-- Bu tabloyu "supabase_realtime" publication'ına ekleyin ki INSERT/UPDATE
-- olayları anlık olarak dinlenebilsin (mutfak ekranı + müşteri QR sayfası).
-- Supabase Dashboard'da "Database > Replication" ekranından da yapılabilir.
-- Tablo zaten publication'a eklenmişse bu komut hata verir; tekrar
-- çalıştırmadan önce görmezden gelebilir ya da satırı kaldırabilirsiniz.
alter publication supabase_realtime add table public.orders;

-- NOT: Bu proje henüz kimlik doğrulama (auth) katmanı içermiyor; hem müşteri
-- QR sayfası hem de mutfak/garson ekranı aynı public "anon" anahtarını
-- kullanıyor. Aşağıdaki politikalar bu nedenle geniş tutulmuştur. Gerçek bir
-- üretim ortamında mutfak ekranını bir personel girişinin arkasına alıp
-- UPDATE/SELECT politikalarını `authenticated` rolüne ve ilgili restorana
-- göre daraltmanız önerilir.
alter table public.orders enable row level security;

-- Müşteri tarafındaki QR menü sayfası, anon (public) Supabase anahtarıyla
-- doğrudan bu tabloya sipariş ekleyebilmelidir.
create policy "Anyone can create an order"
  on public.orders
  for insert
  to anon
  with check (true);

-- Mutfak/garson ekranı (ve müşteri QR sayfasının "Hazır" bildirimi için
-- gereken realtime aboneliği) siparişleri okuyabilmelidir.
create policy "Anyone can view orders"
  on public.orders
  for select
  to anon
  using (true);

-- Mutfak/garson ekranındaki durum butonları (Hazırlanıyor / Hazır! /
-- Teslim Edildi) `order_status` alanını güncelleyebilmelidir.
create policy "Anyone can update orders"
  on public.orders
  for update
  to anon
  using (true)
  with check (true);

-- ============================================================================
-- AŞAMA 1: Dinamik menü (categories + menu_items)
-- ============================================================================
-- NOT: Yukarıdaki "orders" tablosuna, politikalarına ve Realtime
-- (`supabase_realtime` publication) ayarlarına HİÇ DOKUNULMAMIŞTIR. Bu bölüm
-- mevcut şemanın SONUNA eklenmiştir (mevcut yapı korunarak "merge" edilmiştir).
--
-- Admin panelinden (`/admin`) yönetilen restoran menüsü artık sabit
-- `src/lib/menu-data.ts` yerine bu iki tablodan okunur (bkz. `src/lib/menu.ts`):
--   - categories: menü kategorileri (örn. "Burgerler", "Pizzalar")
--   - menu_items: her kategoriye bağlı ürünler (isim, açıklama, fiyat, görsel,
--     stok/görünürlük durumu)

create table if not exists public.categories (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  -- "order" bir SQL anahtar kelimesi olduğundan çift tırnakla tanımlanmıştır;
  -- kategori listesindeki gösterim sırasını belirler (küçük değer önce gelir).
  "order" integer not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists categories_order_idx
  on public.categories ("order");

create table if not exists public.menu_items (
  id uuid primary key default gen_random_uuid(),
  category_id uuid not null references public.categories (id) on delete cascade,
  name text not null,
  description text not null default '',
  price numeric(10, 2) not null default 0,
  image_url text,
  is_available boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists menu_items_category_id_idx
  on public.menu_items (category_id);

alter table public.categories enable row level security;
alter table public.menu_items enable row level security;

-- NOT: Bu proje henüz kimlik doğrulama (auth) katmanı içermiyor (yukarıdaki
-- "orders" politikaları için de aynı not geçerlidir); bu nedenle hem müşteri
-- QR menü sayfası (okuma) hem de `/admin` paneli (okuma + yazma) aynı public
-- "anon" anahtarını kullanıyor. Gerçek üretimde `/admin` bir personel
-- girişinin arkasına alınmalı ve yazma politikaları `authenticated` rolüne
-- daraltılmalıdır.
create policy "Anyone can manage categories"
  on public.categories
  for all
  to anon
  using (true)
  with check (true);

create policy "Anyone can manage menu items"
  on public.menu_items
  for all
  to anon
  using (true)
  with check (true);
