export type MenuProduct = {
  id: string;
  name: string;
  description: string;
  price: number;
  categoryId: string;
};

export type MenuCategory = {
  id: string;
  name: string;
};

export type RestaurantMenu = {
  slug: string;
  restaurantName: string;
  categories: MenuCategory[];
  products: MenuProduct[];
};

const DEFAULT_MENU: Omit<RestaurantMenu, "slug"> = {
  restaurantName: "Medefence Cafe & Restoran",
  categories: [
    { id: "burger", name: "Burgerler" },
    { id: "pizza", name: "Pizzalar" },
    { id: "atistirmalik", name: "Atıştırmalıklar" },
    { id: "icecek", name: "İçecekler" },
  ],
  products: [
    {
      id: "tavuk-burger",
      name: "Tavuk Burger",
      description: "Çıtır tavuk göğsü, marul, domates, özel sos",
      price: 185,
      categoryId: "burger",
    },
    {
      id: "klasik-burger",
      name: "Klasik Burger",
      description: "Dana köftesi, cheddar peyniri, turşu, hardal sos",
      price: 210,
      categoryId: "burger",
    },
    {
      id: "cheeseburger",
      name: "Double Cheeseburger",
      description: "Duble köfte, duble cheddar, karamelize soğan",
      price: 245,
      categoryId: "burger",
    },
    {
      id: "margherita-pizza",
      name: "Margherita Pizza",
      description: "Domates sosu, mozzarella, fesleğen",
      price: 220,
      categoryId: "pizza",
    },
    {
      id: "karisik-pizza",
      name: "Karışık Pizza",
      description: "Sucuk, salam, mantar, biber, mozzarella",
      price: 260,
      categoryId: "pizza",
    },
    {
      id: "patates",
      name: "Patates Kızartması",
      description: "Çıtır patates, ketçap ve mayonez ile",
      price: 95,
      categoryId: "atistirmalik",
    },
    {
      id: "soganhalka",
      name: "Soğan Halkası",
      description: "Çıtır kaplamalı soğan halkası, barbekü sos ile",
      price: 110,
      categoryId: "atistirmalik",
    },
    {
      id: "cay",
      name: "Çay",
      description: "Taze demlenmiş Türk çayı",
      price: 25,
      categoryId: "icecek",
    },
    {
      id: "turk-kahvesi",
      name: "Türk Kahvesi",
      description: "Geleneksel usül, lokum ile",
      price: 55,
      categoryId: "icecek",
    },
    {
      id: "kola",
      name: "Kola",
      description: "33cl kutu",
      price: 60,
      categoryId: "icecek",
    },
    {
      id: "ayran",
      name: "Ayran",
      description: "300ml şişe",
      price: 40,
      categoryId: "icecek",
    },
  ],
};

/**
 * Basit slug -> restoran adı eşlemesi (demo amaçlı). Gerçek entegrasyonda bu
 * bilgi Supabase'deki `restaurants` tablosundan slug'a göre çekilecektir.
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

export function getMenuForRestaurant(slug: string): RestaurantMenu {
  const titleCasedSlug = slugToTitleCase(slug);
  // Slug zaten "restoran" ile bitiyorsa (örn. "test-restoran") ada tekrar
  // "Restoran" eklemeyip "Test Restoran Restoran" gibi çift kelimeyi önle.
  const alreadyEndsInRestoran = /restoran$/i.test(titleCasedSlug);
  const restaurantName =
    RESTAURANT_NAME_OVERRIDES[slug] ??
    (alreadyEndsInRestoran ? titleCasedSlug : `${titleCasedSlug} Restoran`);

  return {
    slug,
    restaurantName,
    categories: DEFAULT_MENU.categories,
    products: DEFAULT_MENU.products,
  };
}
