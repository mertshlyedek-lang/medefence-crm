"use client";

import * as React from "react";
import confetti from "canvas-confetti";
import { toast } from "sonner";
import {
  BellRing,
  ChefHat,
  Coffee,
  Loader2,
  Minus,
  Pizza,
  Plus,
  Sandwich,
  ShoppingCart,
  Trash2,
  UtensilsCrossed,
  X,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getMenuForRestaurant, type MenuProduct } from "@/lib/menu-data";
import {
  createOpenTabOrder,
  subscribeToOrderUpdates,
  type OrderLineItem,
} from "@/lib/orders";
import {
  playOrderReadyChime,
  unlockAudioOnFirstInteraction,
} from "@/lib/sound";
import { isSupabaseConfigured, supabase } from "@/lib/supabase";
import { cn } from "@/lib/utils";

const CATEGORY_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  burger: Sandwich,
  pizza: Pizza,
  atistirmalik: UtensilsCrossed,
  icecek: Coffee,
};

const currencyFormatter = new Intl.NumberFormat("tr-TR", {
  style: "currency",
  currency: "TRY",
  maximumFractionDigits: 0,
});

function formatPrice(price: number) {
  return currencyFormatter.format(price);
}

function launchConfetti() {
  const defaults = {
    origin: { y: 0.7 },
    zIndex: 100,
  };

  confetti({
    ...defaults,
    particleCount: 80,
    spread: 70,
    startVelocity: 45,
  });
  confetti({
    ...defaults,
    particleCount: 60,
    spread: 100,
    scalar: 0.8,
    startVelocity: 35,
  });
}

type QrMenuClientProps = {
  slug: string;
  tableNo: string;
};

export function QrMenuClient({ slug, tableNo }: QrMenuClientProps) {
  const menu = React.useMemo(() => getMenuForRestaurant(slug), [slug]);
  const [selectedCategory, setSelectedCategory] = React.useState(
    menu.categories[0]?.id ?? ""
  );
  const [cart, setCart] = React.useState<Record<string, number>>({});
  const [isCartOpen, setIsCartOpen] = React.useState(false);
  const [isSubmitting, setIsSubmitting] = React.useState(false);
  const [isOrderReady, setIsOrderReady] = React.useState(false);
  const notifiedOrderIdsRef = React.useRef<Set<string>>(new Set());

  // Masadaki herhangi bir sipariş mutfak tarafından "Hazır" (READY) olarak
  // işaretlendiğinde, müşteri ekranında anında bildirim + ses çal.
  React.useEffect(() => {
    const removeUnlockListeners = unlockAudioOnFirstInteraction();

    // Supabase yapılandırılmamışken (örn. yerel geliştirmede `.env.local`
    // eksikse) realtime kanalına bağlanmaya çalışmak, konsolu sürekli
    // başarısız WebSocket bağlantı hatalarıyla doldurur. Bu durumda
    // aboneliği hiç başlatmıyoruz; sipariş oluşturma akışı bundan etkilenmez.
    if (!isSupabaseConfigured) {
      return removeUnlockListeners;
    }

    const channel = subscribeToOrderUpdates(
      (order) => {
        if (
          order.table_no !== tableNo ||
          order.order_status !== "READY" ||
          notifiedOrderIdsRef.current.has(order.id)
        ) {
          return;
        }

        notifiedOrderIdsRef.current.add(order.id);
        setIsOrderReady(true);
        playOrderReadyChime();
        toast.success("Siparişiniz Hazır! 🔔", {
          description: `Masa ${tableNo} için siparişiniz hazırlandı, afiyet olsun!`,
          duration: 8000,
        });
      },
      { restaurantSlug: slug }
    );

    return () => {
      removeUnlockListeners();
      supabase.removeChannel(channel);
    };
  }, [slug, tableNo]);

  const productsById = React.useMemo(() => {
    const map = new Map<string, MenuProduct>();
    for (const product of menu.products) {
      map.set(product.id, product);
    }
    return map;
  }, [menu.products]);

  const cartLines = React.useMemo(() => {
    return Object.entries(cart)
      .map(([productId, quantity]) => ({
        product: productsById.get(productId),
        quantity,
      }))
      .filter(
        (line): line is { product: MenuProduct; quantity: number } =>
          !!line.product && line.quantity > 0
      );
  }, [cart, productsById]);

  const totalItemCount = cartLines.reduce((sum, line) => sum + line.quantity, 0);
  const totalPrice = cartLines.reduce(
    (sum, line) => sum + line.product.price * line.quantity,
    0
  );

  const visibleProducts = menu.products.filter(
    (product) => product.categoryId === selectedCategory
  );

  function updateQuantity(productId: string, delta: number) {
    setCart((prev) => {
      const nextQuantity = Math.max(0, (prev[productId] ?? 0) + delta);
      const next = { ...prev };
      if (nextQuantity === 0) {
        delete next[productId];
      } else {
        next[productId] = nextQuantity;
      }
      return next;
    });
  }

  function getQuantity(productId: string) {
    return cart[productId] ?? 0;
  }

  async function handleSubmitOrder() {
    if (cartLines.length === 0) {
      toast.error("Sepetiniz boş", {
        description: "Siparişi göndermeden önce sepetinize ürün ekleyin.",
      });
      return;
    }

    setIsSubmitting(true);
    try {
      const items: OrderLineItem[] = cartLines.map((line) => ({
        product_id: line.product.id,
        name: line.product.name,
        unit_price: line.product.price,
        quantity: line.quantity,
      }));

      await createOpenTabOrder({
        restaurantSlug: slug,
        tableNo,
        items,
        totalAmount: totalPrice,
      });

      launchConfetti();
      toast.success("Siparişiniz masaya yazıldı! 🎉", {
        description: `Masa ${tableNo} için açık adisyona eklendi. Afiyet olsun!`,
      });
      setCart({});
      setIsCartOpen(false);
    } catch (error) {
      console.error("Sipariş oluşturulamadı:", error);
      toast.error("Sipariş gönderilemedi", {
        description:
          error instanceof Error
            ? error.message
            : "Lütfen daha sonra tekrar deneyin veya personelden yardım isteyin.",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-muted/30">
      <header className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur-sm supports-backdrop-filter:bg-background/80">
        <div className="mx-auto flex w-full max-w-2xl items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
              <ChefHat className="size-5" />
            </span>
            <div className="min-w-0">
              <h1 className="truncate text-base font-semibold leading-tight">
                {menu.restaurantName}
              </h1>
              <p className="text-xs text-muted-foreground">Dijital QR Menü</p>
            </div>
          </div>
          <Badge variant="secondary" className="h-7 shrink-0 px-3 text-sm">
            Masa {tableNo}
          </Badge>
        </div>
      </header>

      <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-4">
        {isOrderReady && (
          <div className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
            <div className="flex items-center gap-3">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-emerald-500 text-white">
                <BellRing className="size-5" />
              </span>
              <div>
                <p className="text-sm font-semibold text-emerald-700 dark:text-emerald-400">
                  Siparişiniz Hazır!
                </p>
                <p className="text-xs text-emerald-700/80 dark:text-emerald-400/80">
                  Personelimiz siparişinizi masanıza getiriyor.
                </p>
              </div>
            </div>
            <Button
              size="icon-sm"
              variant="ghost"
              aria-label="Bildirimi kapat"
              onClick={() => setIsOrderReady(false)}
            >
              <X />
            </Button>
          </div>
        )}

        <Tabs
          value={selectedCategory}
          onValueChange={(value) => setSelectedCategory(String(value))}
        >
          <div className="-mx-4 mb-4 overflow-x-auto px-4">
            <TabsList className="h-auto w-fit min-w-full justify-start gap-1 bg-transparent p-0">
              {menu.categories.map((category) => {
                const Icon = CATEGORY_ICONS[category.id] ?? UtensilsCrossed;
                return (
                  <TabsTrigger
                    key={category.id}
                    value={category.id}
                    className="h-9 shrink-0 gap-1.5 rounded-full border border-border bg-background px-3.5 data-active:border-primary data-active:bg-primary data-active:text-primary-foreground"
                  >
                    <Icon className="size-4" />
                    {category.name}
                  </TabsTrigger>
                );
              })}
            </TabsList>
          </div>
        </Tabs>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {visibleProducts.map((product) => {
            const quantity = getQuantity(product.id);
            return (
              <Card key={product.id} className="justify-between">
                <CardHeader>
                  <CardTitle>{product.name}</CardTitle>
                  <CardDescription>{product.description}</CardDescription>
                </CardHeader>
                <CardContent className="flex items-center justify-between gap-3">
                  <span className="text-base font-semibold">
                    {formatPrice(product.price)}
                  </span>
                  {quantity === 0 ? (
                    <Button
                      size="sm"
                      onClick={() => updateQuantity(product.id, 1)}
                    >
                      <Plus />
                      Sepete Ekle
                    </Button>
                  ) : (
                    <div className="flex items-center gap-2">
                      <Button
                        size="icon-sm"
                        variant="outline"
                        aria-label={`${product.name} adedini azalt`}
                        onClick={() => updateQuantity(product.id, -1)}
                      >
                        <Minus />
                      </Button>
                      <span className="w-5 text-center text-sm font-semibold tabular-nums">
                        {quantity}
                      </span>
                      <Button
                        size="icon-sm"
                        aria-label={`${product.name} adedini artır`}
                        onClick={() => updateQuantity(product.id, 1)}
                      >
                        <Plus />
                      </Button>
                    </div>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>

        {/* Sabit alt sepet çubuğunun içerik üzerine binmemesi için boşluk */}
        <div className="h-24" />
      </main>

      <div
        className={cn(
          "fixed inset-x-0 bottom-0 z-40 border-t bg-background/95 p-3 backdrop-blur-sm transition-transform duration-200 supports-backdrop-filter:bg-background/80",
          totalItemCount === 0 && "translate-y-full"
        )}
      >
        <div className="mx-auto w-full max-w-2xl">
          <Button
            size="lg"
            className="h-14 w-full justify-between rounded-xl px-4 text-base"
            onClick={() => setIsCartOpen(true)}
          >
            <span className="flex items-center gap-2">
              <ShoppingCart className="size-5" />
              {totalItemCount} ürün
            </span>
            <span className="font-semibold">{formatPrice(totalPrice)}</span>
          </Button>
        </div>
      </div>

      <Sheet open={isCartOpen} onOpenChange={setIsCartOpen}>
        <SheetContent side="bottom" className="max-h-[85vh] rounded-t-2xl">
          <SheetHeader>
            <SheetTitle>Sepetiniz</SheetTitle>
            <SheetDescription>
              Masa {tableNo} · {menu.restaurantName}
            </SheetDescription>
          </SheetHeader>

          <ScrollArea className="max-h-[45vh] px-4">
            {cartLines.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">
                Sepetiniz boş. Menüden ürün ekleyerek başlayın.
              </p>
            ) : (
              <ul className="flex flex-col gap-3 pb-2">
                {cartLines.map(({ product, quantity }) => (
                  <li
                    key={product.id}
                    className="flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">
                        {product.name}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {formatPrice(product.price)} × {quantity}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Button
                        size="icon-sm"
                        variant="outline"
                        aria-label={`${product.name} adedini azalt`}
                        onClick={() => updateQuantity(product.id, -1)}
                      >
                        <Minus />
                      </Button>
                      <span className="w-5 text-center text-sm font-semibold tabular-nums">
                        {quantity}
                      </span>
                      <Button
                        size="icon-sm"
                        aria-label={`${product.name} adedini artır`}
                        onClick={() => updateQuantity(product.id, 1)}
                      >
                        <Plus />
                      </Button>
                      <Button
                        size="icon-sm"
                        variant="ghost"
                        aria-label={`${product.name} ürününü sepetten kaldır`}
                        onClick={() =>
                          setCart((prev) => {
                            const next = { ...prev };
                            delete next[product.id];
                            return next;
                          })
                        }
                      >
                        <Trash2 />
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </ScrollArea>

          <Separator />

          <SheetFooter>
            <div className="mb-1 flex items-center justify-between text-base font-semibold">
              <span>Toplam</span>
              <span>{formatPrice(totalPrice)}</span>
            </div>
            <Button
              size="lg"
              className="h-12 w-full text-base"
              disabled={cartLines.length === 0 || isSubmitting}
              onClick={handleSubmitOrder}
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="animate-spin" />
                  Gönderiliyor...
                </>
              ) : (
                "Masaya Yaz (Açık Adisyon)"
              )}
            </Button>
            <p className="text-center text-xs text-muted-foreground">
              Ödeme masadan kalkarken kasada alınacaktır.
            </p>
          </SheetFooter>
        </SheetContent>
      </Sheet>
    </div>
  );
}
