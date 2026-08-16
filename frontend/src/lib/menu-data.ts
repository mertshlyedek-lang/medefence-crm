/**
 * Restoran adı, slug'dan sadece görüntüleme amaçlı türetilir (demo amaçlı,
 * ayrı bir `restaurants` tablosu henüz yok). Menü içeriği (kategoriler/
 * ürünler) artık burada değil, Supabase'deki `categories` ve `menu_items`
 * tablolarında tutuluyor — bkz. `src/lib/menu.ts`.
 */
const RESTAURANT_NAME_OVERRIDES: Record<string, string> = {
  medefence: "Medefence Cafe & Restoran",
};

function slugToTitleCase(slug: string): string {
  return slug
    .split("-")
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export function getRestaurantDisplayName(slug: string): string {
  const titleCasedSlug = slugToTitleCase(slug);
  // Slug zaten "restoran" ile bitiyorsa (örn. "test-restoran") ada tekrar
  // "Restoran" eklemeyip "Test Restoran Restoran" gibi çift kelimeyi önle.
  const alreadyEndsInRestoran = /restoran$/i.test(titleCasedSlug);

  return (
    RESTAURANT_NAME_OVERRIDES[slug] ??
    (alreadyEndsInRestoran ? titleCasedSlug : `${titleCasedSlug} Restoran`)
  );
}
