"use client";

import * as React from "react";
import { toast } from "sonner";
import { ChefHat, Loader2, Plus, Trash2, UtensilsCrossed } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  createCategory,
  createMenuItem,
  deleteCategory,
  deleteMenuItem,
  fetchCategoriesWithItems,
  updateMenuItemAvailability,
  type CategoryWithItems,
  type MenuItem,
} from "@/lib/menu";

const currencyFormatter = new Intl.NumberFormat("tr-TR", {
  style: "currency",
  currency: "TRY",
  maximumFractionDigits: 0,
});

function formatPrice(price: number) {
  return currencyFormatter.format(price);
}

/**
 * `/admin` — restoran sahibi için basit menü yönetim paneli (Aşama 1).
 *
 * Diğer client bileşenlerdeki (`QrMenuClient`, `KitchenPage`) mimariyle
 * tutarlı olacak şekilde, doğrudan tarayıcıdan Supabase'e (anon anahtarla)
 * okuma/yazma yapar. Henüz bir kimlik doğrulama katmanı yoktur — bkz.
 * `supabase/schema.sql` içindeki ilgili not.
 */
export function AdminClient() {
  const [categories, setCategories] = React.useState<CategoryWithItems[]>([]);
  const [isLoading, setIsLoading] = React.useState(true);
  const [loadError, setLoadError] = React.useState<string | null>(null);

  const [newCategoryName, setNewCategoryName] = React.useState("");
  const [isAddingCategory, setIsAddingCategory] = React.useState(false);

  const loadMenu = React.useCallback(async () => {
    try {
      const data = await fetchCategoriesWithItems();
      setCategories(data);
      setLoadError(null);
    } catch (error) {
      console.error("Menü yüklenemedi:", error);
      setLoadError(
        error instanceof Error
          ? error.message
          : "Menü yüklenemedi. Supabase bağlantısını kontrol edin."
      );
    }
  }, []);

  React.useEffect(() => {
    let isMounted = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadMenu().finally(() => {
      if (isMounted) setIsLoading(false);
    });
    return () => {
      isMounted = false;
    };
  }, [loadMenu]);

  async function handleAddCategory(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = newCategoryName.trim();
    if (!name) {
      toast.error("Kategori adı boş olamaz");
      return;
    }

    setIsAddingCategory(true);
    try {
      const category = await createCategory({ name, order: categories.length });
      setCategories((prev) => [...prev, { ...category, items: [] }]);
      setNewCategoryName("");
      toast.success(`"${category.name}" kategorisi eklendi`);
    } catch (error) {
      console.error("Kategori eklenemedi:", error);
      toast.error("Kategori eklenemedi", {
        description: error instanceof Error ? error.message : "Lütfen tekrar deneyin.",
      });
    } finally {
      setIsAddingCategory(false);
    }
  }

  async function handleDeleteCategory(category: CategoryWithItems) {
    const confirmed = window.confirm(
      `"${category.name}" kategorisini ve altındaki ${category.items.length} ürünü silmek istediğinize emin misiniz?`
    );
    if (!confirmed) return;

    try {
      await deleteCategory(category.id);
      setCategories((prev) => prev.filter((c) => c.id !== category.id));
      toast.success(`"${category.name}" kategorisi silindi`);
    } catch (error) {
      console.error("Kategori silinemedi:", error);
      toast.error("Kategori silinemedi", {
        description: error instanceof Error ? error.message : "Lütfen tekrar deneyin.",
      });
    }
  }

  function handleItemCreated(categoryId: string, item: MenuItem) {
    setCategories((prev) =>
      prev.map((category) =>
        category.id === categoryId
          ? { ...category, items: [...category.items, item] }
          : category
      )
    );
  }

  async function handleDeleteItem(categoryId: string, item: MenuItem) {
    const confirmed = window.confirm(`"${item.name}" ürününü silmek istediğinize emin misiniz?`);
    if (!confirmed) return;

    try {
      await deleteMenuItem(item.id);
      setCategories((prev) =>
        prev.map((category) =>
          category.id === categoryId
            ? { ...category, items: category.items.filter((i) => i.id !== item.id) }
            : category
        )
      );
      toast.success(`"${item.name}" ürünü silindi`);
    } catch (error) {
      console.error("Ürün silinemedi:", error);
      toast.error("Ürün silinemedi", {
        description: error instanceof Error ? error.message : "Lütfen tekrar deneyin.",
      });
    }
  }

  async function handleToggleAvailability(categoryId: string, item: MenuItem) {
    const nextAvailability = !item.is_available;
    setCategories((prev) =>
      prev.map((category) =>
        category.id === categoryId
          ? {
              ...category,
              items: category.items.map((i) =>
                i.id === item.id ? { ...i, is_available: nextAvailability } : i
              ),
            }
          : category
      )
    );

    try {
      await updateMenuItemAvailability(item.id, nextAvailability);
    } catch (error) {
      console.error("Ürün durumu güncellenemedi:", error);
      toast.error("Ürün durumu güncellenemedi", {
        description: error instanceof Error ? error.message : "Lütfen tekrar deneyin.",
      });
      // Başarısız güncellemeyi geri al
      setCategories((prev) =>
        prev.map((category) =>
          category.id === categoryId
            ? {
                ...category,
                items: category.items.map((i) =>
                  i.id === item.id ? { ...i, is_available: item.is_available } : i
                ),
              }
            : category
        )
      );
    }
  }

  return (
    <div className="min-h-screen bg-muted/30">
      <header className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur-sm supports-backdrop-filter:bg-background/80">
        <div className="mx-auto flex w-full max-w-3xl items-center gap-2.5 px-4 py-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
            <ChefHat className="size-5" />
          </span>
          <div>
            <h1 className="text-base font-semibold leading-tight">Menü Yönetimi</h1>
            <p className="text-xs text-muted-foreground">
              Kategori ve ürün ekleyin, düzenleyin, kaldırın.
            </p>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-3xl px-4 py-6">
        <Card className="mb-6">
          <CardHeader>
            <CardTitle>Yeni Kategori Ekle</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleAddCategory} className="flex items-end gap-2">
              <div className="flex-1">
                <Label htmlFor="new-category-name" className="mb-1.5">
                  Kategori adı
                </Label>
                <Input
                  id="new-category-name"
                  placeholder="örn. Tatlılar"
                  value={newCategoryName}
                  onChange={(event) => setNewCategoryName(event.target.value)}
                  disabled={isAddingCategory}
                />
              </div>
              <Button type="submit" disabled={isAddingCategory}>
                {isAddingCategory ? <Loader2 className="animate-spin" /> : <Plus />}
                Ekle
              </Button>
            </form>
          </CardContent>
        </Card>

        {isLoading ? (
          <div className="flex flex-col items-center gap-3 py-16 text-center text-muted-foreground">
            <Loader2 className="size-6 animate-spin" />
            <p className="text-sm">Menü yükleniyor...</p>
          </div>
        ) : loadError ? (
          <div className="flex flex-col items-center gap-2 rounded-xl border border-destructive/30 bg-destructive/5 py-12 text-center">
            <p className="text-sm font-medium text-destructive">Menü yüklenemedi</p>
            <p className="max-w-sm text-xs text-muted-foreground">{loadError}</p>
          </div>
        ) : categories.length === 0 ? (
          <div className="flex flex-col items-center gap-2 py-16 text-center text-muted-foreground">
            <UtensilsCrossed className="size-8" />
            <p className="text-sm">Henüz kategori yok. Yukarıdan ilk kategorinizi ekleyin.</p>
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            {categories.map((category) => (
              <CategoryCard
                key={category.id}
                category={category}
                onDeleteCategory={() => handleDeleteCategory(category)}
                onItemCreated={(item) => handleItemCreated(category.id, item)}
                onDeleteItem={(item) => handleDeleteItem(category.id, item)}
                onToggleAvailability={(item) => handleToggleAvailability(category.id, item)}
              />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}

function CategoryCard({
  category,
  onDeleteCategory,
  onItemCreated,
  onDeleteItem,
  onToggleAvailability,
}: {
  category: CategoryWithItems;
  onDeleteCategory: () => void;
  onItemCreated: (item: MenuItem) => void;
  onDeleteItem: (item: MenuItem) => void;
  onToggleAvailability: (item: MenuItem) => void;
}) {
  const [name, setName] = React.useState("");
  const [price, setPrice] = React.useState("");
  const [description, setDescription] = React.useState("");
  const [imageUrl, setImageUrl] = React.useState("");
  const [isSubmitting, setIsSubmitting] = React.useState(false);

  async function handleAddItem(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const trimmedName = name.trim();
    const parsedPrice = Number.parseFloat(price.replace(",", "."));

    if (!trimmedName) {
      toast.error("Ürün adı boş olamaz");
      return;
    }
    if (!Number.isFinite(parsedPrice) || parsedPrice < 0) {
      toast.error("Geçerli bir fiyat girin");
      return;
    }

    setIsSubmitting(true);
    try {
      const item = await createMenuItem({
        categoryId: category.id,
        name: trimmedName,
        description: description.trim(),
        price: parsedPrice,
        imageUrl: imageUrl.trim() || null,
      });
      onItemCreated(item);
      setName("");
      setPrice("");
      setDescription("");
      setImageUrl("");
      toast.success(`"${item.name}" ürünü eklendi`);
    } catch (error) {
      console.error("Ürün eklenemedi:", error);
      toast.error("Ürün eklenemedi", {
        description: error instanceof Error ? error.message : "Lütfen tekrar deneyin.",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {category.name}
          <Badge variant="secondary" className="h-5 px-2 text-xs">
            {category.items.length} ürün
          </Badge>
        </CardTitle>
        <CardAction>
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label={`${category.name} kategorisini sil`}
            onClick={onDeleteCategory}
          >
            <Trash2 />
          </Button>
        </CardAction>
      </CardHeader>

      <CardContent className="flex flex-col gap-3">
        {category.items.length === 0 ? (
          <p className="text-sm text-muted-foreground">Bu kategoride henüz ürün yok.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {category.items.map((item) => (
              <li
                key={item.id}
                className="flex items-start justify-between gap-3 rounded-lg border border-border p-2.5"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-medium">{item.name}</p>
                    {!item.is_available && (
                      <Badge variant="secondary" className="h-5 px-1.5 text-[0.65rem]">
                        Tükendi
                      </Badge>
                    )}
                  </div>
                  {item.description && (
                    <p className="text-xs text-muted-foreground">{item.description}</p>
                  )}
                  <p className="mt-0.5 text-sm font-semibold">{formatPrice(item.price)}</p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <div className="flex flex-col items-center gap-1">
                    <Switch
                      size="sm"
                      checked={item.is_available}
                      onCheckedChange={() => onToggleAvailability(item)}
                      aria-label={`${item.name} stok durumunu değiştir`}
                    />
                    <span className="text-[0.6rem] text-muted-foreground">Stokta</span>
                  </div>
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    aria-label={`${item.name} ürününü sil`}
                    onClick={() => onDeleteItem(item)}
                  >
                    <Trash2 />
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>

      <Separator />

      <CardFooter>
        <form onSubmit={handleAddItem} className="grid w-full gap-2.5 sm:grid-cols-2">
          <div className="sm:col-span-1">
            <Label htmlFor={`item-name-${category.id}`} className="mb-1.5">
              Ürün adı
            </Label>
            <Input
              id={`item-name-${category.id}`}
              placeholder="örn. Tavuk Burger"
              value={name}
              onChange={(event) => setName(event.target.value)}
              disabled={isSubmitting}
            />
          </div>
          <div className="sm:col-span-1">
            <Label htmlFor={`item-price-${category.id}`} className="mb-1.5">
              Fiyat (₺)
            </Label>
            <Input
              id={`item-price-${category.id}`}
              type="number"
              min="0"
              step="0.01"
              inputMode="decimal"
              placeholder="örn. 185"
              value={price}
              onChange={(event) => setPrice(event.target.value)}
              disabled={isSubmitting}
            />
          </div>
          <div className="sm:col-span-2">
            <Label htmlFor={`item-description-${category.id}`} className="mb-1.5">
              Açıklama
            </Label>
            <Textarea
              id={`item-description-${category.id}`}
              placeholder="örn. Çıtır tavuk göğsü, marul, domates, özel sos"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              disabled={isSubmitting}
            />
          </div>
          <div className="sm:col-span-2">
            <Label htmlFor={`item-image-${category.id}`} className="mb-1.5">
              Görsel URL (opsiyonel)
            </Label>
            <Input
              id={`item-image-${category.id}`}
              type="url"
              placeholder="https://..."
              value={imageUrl}
              onChange={(event) => setImageUrl(event.target.value)}
              disabled={isSubmitting}
            />
          </div>
          <Button type="submit" className="sm:col-span-2" disabled={isSubmitting}>
            {isSubmitting ? <Loader2 className="animate-spin" /> : <Plus />}
            Ürün Ekle
          </Button>
        </form>
      </CardFooter>
    </Card>
  );
}
