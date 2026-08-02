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

-- Müşteri tarafındaki QR menü sayfası, anon (public) Supabase anahtarıyla
-- doğrudan bu tabloya sipariş ekleyebilmelidir. Row Level Security açıksa,
-- en azından INSERT için aşağıdaki gibi bir politika tanımlanmalıdır.
alter table public.orders enable row level security;

create policy "Anyone can create an order"
  on public.orders
  for insert
  to anon
  with check (true);
