import { supabase } from "@/lib/supabase";

/**
 * `categories` / `menu_items` tabloları için Supabase erişim katmanı
 * (Aşama 1: dinamik menü). Şema için bkz. `supabase/schema.sql`.
 */

export type Category = {
  id: string;
  name: string;
  order: number;
  created_at: string;
  updated_at: string;
};

export type MenuItem = {
  id: string;
  category_id: string;
  name: string;
  description: string;
  price: number;
  image_url: string | null;
  is_available: boolean;
  created_at: string;
  updated_at: string;
};

export type CategoryWithItems = Category & { items: MenuItem[] };

function toNumber(value: unknown): number {
  const num = typeof value === "string" ? Number.parseFloat(value) : Number(value);
  return Number.isFinite(num) ? num : 0;
}

function normalizeMenuItem(raw: MenuItem): MenuItem {
  return { ...raw, price: toNumber(raw.price) };
}

/**
 * Tüm kategorileri, altlarındaki ürünlerle birlikte getirir (sıraya göre).
 *
 * @param options.onlyAvailable `true` ise sadece `is_available = true` olan
 * ürünler döner (müşteri QR menüsü için). Admin panelinde `false`/`undefined`
 * bırakılarak stokta olmayan ürünler de yönetilebilir.
 */
export async function fetchCategoriesWithItems(options?: {
  onlyAvailable?: boolean;
}): Promise<CategoryWithItems[]> {
  const { onlyAvailable = false } = options ?? {};

  const [categoriesResult, itemsResult] = await Promise.all([
    supabase.from("categories").select("*").order("order", { ascending: true }),
    (() => {
      let query = supabase
        .from("menu_items")
        .select("*")
        .order("created_at", { ascending: true });
      if (onlyAvailable) {
        query = query.eq("is_available", true);
      }
      return query;
    })(),
  ]);

  if (categoriesResult.error) throw categoriesResult.error;
  if (itemsResult.error) throw itemsResult.error;

  const itemsByCategory = new Map<string, MenuItem[]>();
  for (const rawItem of (itemsResult.data ?? []) as MenuItem[]) {
    const item = normalizeMenuItem(rawItem);
    const list = itemsByCategory.get(item.category_id) ?? [];
    list.push(item);
    itemsByCategory.set(item.category_id, list);
  }

  return ((categoriesResult.data ?? []) as Category[]).map((category) => ({
    ...category,
    items: itemsByCategory.get(category.id) ?? [],
  }));
}

export async function createCategory(input: {
  name: string;
  order?: number;
}): Promise<Category> {
  const { data, error } = await supabase
    .from("categories")
    .insert({ name: input.name, order: input.order ?? 0 })
    .select()
    .single();

  if (error) throw error;
  return data as Category;
}

/**
 * Bir kategoriyi siler. `menu_items.category_id` FK'si `on delete cascade`
 * olduğundan bu kategoriye bağlı tüm ürünler de otomatik olarak silinir.
 */
export async function deleteCategory(id: string): Promise<void> {
  const { error } = await supabase.from("categories").delete().eq("id", id);
  if (error) throw error;
}

export async function createMenuItem(input: {
  categoryId: string;
  name: string;
  description: string;
  price: number;
  imageUrl?: string | null;
  isAvailable?: boolean;
}): Promise<MenuItem> {
  const { data, error } = await supabase
    .from("menu_items")
    .insert({
      category_id: input.categoryId,
      name: input.name,
      description: input.description,
      price: input.price,
      image_url: input.imageUrl || null,
      is_available: input.isAvailable ?? true,
    })
    .select()
    .single();

  if (error) throw error;
  return normalizeMenuItem(data as MenuItem);
}

export async function deleteMenuItem(id: string): Promise<void> {
  const { error } = await supabase.from("menu_items").delete().eq("id", id);
  if (error) throw error;
}

export async function updateMenuItemAvailability(
  id: string,
  isAvailable: boolean
): Promise<MenuItem> {
  const { data, error } = await supabase
    .from("menu_items")
    .update({ is_available: isAvailable, updated_at: new Date().toISOString() })
    .eq("id", id)
    .select()
    .single();

  if (error) throw error;
  return normalizeMenuItem(data as MenuItem);
}
