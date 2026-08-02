import { supabase } from "@/lib/supabase";

export type OrderLineItem = {
  product_id: string;
  name: string;
  unit_price: number;
  quantity: number;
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

  return data;
}
