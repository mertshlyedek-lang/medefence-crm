import type {
  RealtimeChannel,
  RealtimePostgresInsertPayload,
  RealtimePostgresUpdatePayload,
} from "@supabase/supabase-js";

import { supabase } from "@/lib/supabase";

export type OrderLineItem = {
  product_id: string;
  name: string;
  unit_price: number;
  quantity: number;
};

/** Mutfak/garson iş akışındaki sipariş durumları (bu sırayla ilerler). */
export const ORDER_STATUSES = [
  "RECEIVED",
  "PREPARING",
  "READY",
  "DELIVERED",
] as const;

export type OrderStatus = (typeof ORDER_STATUSES)[number];

export type Order = {
  id: string;
  restaurant_slug: string;
  table_no: string;
  items: OrderLineItem[];
  total_amount: number;
  payment_status: string;
  payment_method: string;
  order_status: OrderStatus;
  created_at: string;
  updated_at: string;
};

export type CreateOpenTabOrderInput = {
  restaurantSlug: string;
  tableNo: string;
  items: OrderLineItem[];
  totalAmount: number;
};

/**
 * "Masaya Yaz (Açık Adisyon)" akışı: siparişi Supabase `orders` tablosuna,
 * henüz ödenmemiş açık bir adisyon olarak kaydeder. Ödeme, sipariş masadan
 * kalkarken veya kasada kapatılırken ayrıca işlenir; bu yüzden sipariş
 * oluşturulduğunda ödeme durumu her zaman `PENDING` / `UNPAID` olur.
 */
export async function createOpenTabOrder(input: CreateOpenTabOrderInput) {
  const { restaurantSlug, tableNo, items, totalAmount } = input;

  const { data, error } = await supabase
    .from("orders")
    .insert({
      restaurant_slug: restaurantSlug,
      table_no: tableNo,
      items,
      total_amount: totalAmount,
      payment_status: "PENDING",
      payment_method: "UNPAID",
      order_status: "RECEIVED",
    })
    .select()
    .single();

  if (error) {
    throw error;
  }

  return data as Order;
}

/**
 * Mutfak/garson ekranı için tüm siparişleri en yeniden eskiye doğru getirir.
 */
export async function fetchOrders(): Promise<Order[]> {
  const { data, error } = await supabase
    .from("orders")
    .select("*")
    .order("created_at", { ascending: false });

  if (error) {
    throw error;
  }

  return (data ?? []) as Order[];
}

/**
 * Mutfak/garson ekranındaki durum butonları bu fonksiyonu çağırarak
 * `order_status` alanını günceller (RECEIVED -> PREPARING -> READY -> DELIVERED).
 */
export async function updateOrderStatus(
  orderId: string,
  status: OrderStatus
): Promise<Order> {
  const { data, error } = await supabase
    .from("orders")
    .update({ order_status: status, updated_at: new Date().toISOString() })
    .eq("id", orderId)
    .select()
    .single();

  if (error) {
    throw error;
  }

  return data as Order;
}

/**
 * Mutfak/garson ekranı: `orders` tablosuna yeni bir sipariş (INSERT)
 * eklendiğinde tetiklenir. Dönen kanalın, kullanan bileşen unmount
 * olduğunda `supabase.removeChannel(channel)` ile kapatılması gerekir.
 */
export function subscribeToNewOrders(
  onInsert: (order: Order) => void
): RealtimeChannel {
  return supabase
    .channel("orders-inserts")
    .on(
      "postgres_changes",
      { event: "INSERT", schema: "public", table: "orders" },
      (payload: RealtimePostgresInsertPayload<Order>) => {
        onInsert(payload.new);
      }
    )
    .subscribe();
}

/**
 * `orders` tablosunda bir satır güncellendiğinde (ör. durum değişikliği)
 * tetiklenir. Dönen kanalın, kullanan bileşen unmount olduğunda
 * `supabase.removeChannel(channel)` ile kapatılması gerekir.
 */
export function subscribeToOrderUpdates(
  onUpdate: (order: Order) => void,
  options?: { restaurantSlug?: string }
): RealtimeChannel {
  const channel = supabase.channel(
    options?.restaurantSlug
      ? `orders-updates-${options.restaurantSlug}`
      : "orders-updates"
  );

  channel.on(
    "postgres_changes",
    {
      event: "UPDATE",
      schema: "public",
      table: "orders",
      ...(options?.restaurantSlug
        ? { filter: `restaurant_slug=eq.${options.restaurantSlug}` }
        : {}),
    },
    (payload: RealtimePostgresUpdatePayload<Order>) => {
      onUpdate(payload.new);
    }
  );

  return channel.subscribe();
}
