"use client";

import * as React from "react";
import { toast } from "sonner";
import {
  BellRing,
  CheckCircle2,
  ChefHat,
  Clock,
  PackageCheck,
  RefreshCw,
  Soup,
  Volume2,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import {
  fetchOrders,
  subscribeToNewOrders,
  subscribeToOrderUpdates,
  updateOrderStatus,
  type Order,
  type OrderStatus,
} from "@/lib/orders";
import { playNewOrderChime, unlockAudioOnFirstInteraction } from "@/lib/sound";
import { isSupabaseConfigured, supabase } from "@/lib/supabase";
import { cn } from "@/lib/utils";

const currencyFormatter = new Intl.NumberFormat("tr-TR", {
  style: "currency",
  currency: "TRY",
  maximumFractionDigits: 0,
});

function formatPrice(price: number) {
  return currencyFormatter.format(price);
}

function formatTime(isoDate: string) {
  return new Date(isoDate).toLocaleTimeString("tr-TR", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

const STATUS_LABELS: Record<OrderStatus, string> = {
  RECEIVED: "Alındı",
  PREPARING: "Hazırlanıyor",
  READY: "Hazır",
  DELIVERED: "Teslim Edildi",
};

const STATUS_BADGE_CLASSNAMES: Record<OrderStatus, string> = {
  RECEIVED: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
  PREPARING: "bg-amber-500/15 text-amber-700 dark:text-amber-400",
  READY: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400",
  DELIVERED: "bg-muted text-muted-foreground",
};

const NEXT_ACTION: Record<
  OrderStatus,
  { label: string; next: OrderStatus; icon: React.ComponentType<{ className?: string }> } | null
> = {
  RECEIVED: { label: "Hazırlanıyor", next: "PREPARING", icon: Soup },
  PREPARING: { label: "Hazır!", next: "READY", icon: BellRing },
  READY: { label: "Teslim Edildi", next: "DELIVERED", icon: PackageCheck },
  DELIVERED: null,
};

function sortActiveFirst(orders: Order[]) {
  return [...orders].sort(
    (a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
  );
}

function OrderCard({
  order,
  isUpdating,
  onAdvanceStatus,
}: {
  order: Order;
  isUpdating: boolean;
  onAdvanceStatus: (order: Order, nextStatus: OrderStatus) => void;
}) {
  const action = NEXT_ACTION[order.order_status];
  const ActionIcon = action?.icon;

  return (
    <Card className={cn(order.order_status === "DELIVERED" && "opacity-60")}>
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-lg">
            Masa {order.table_no}
          </CardTitle>
          <Badge
            variant="secondary"
            className={cn("h-6 px-2.5", STATUS_BADGE_CLASSNAMES[order.order_status])}
          >
            {STATUS_LABELS[order.order_status]}
          </Badge>
        </div>
        <p className="flex items-center gap-1 text-xs text-muted-foreground">
          <Clock className="size-3.5" />
          {formatTime(order.created_at)}
        </p>
      </CardHeader>

      <CardContent>
        <Separator className="mb-3" />
        <ul className="flex flex-col gap-1.5">
          {order.items.map((item, index) => (
            <li
              key={`${order.id}-${item.product_id}-${index}`}
              className="flex items-center justify-between gap-3 text-sm"
            >
              <span className="text-foreground">
                <span className="font-semibold">{item.quantity}×</span>{" "}
                {item.name}
              </span>
              <span className="shrink-0 text-muted-foreground">
                {formatPrice(item.unit_price * item.quantity)}
              </span>
            </li>
          ))}
        </ul>
        <Separator className="my-3" />
        <div className="flex items-center justify-between text-sm font-semibold">
          <span>Toplam</span>
          <span>{formatPrice(order.total_amount)}</span>
        </div>
      </CardContent>

      {action && ActionIcon && (
        <CardFooter>
          <Button
            className="w-full"
            disabled={isUpdating}
            onClick={() => onAdvanceStatus(order, action.next)}
          >
            <ActionIcon />
            {isUpdating ? "Güncelleniyor..." : action.label}
          </Button>
        </CardFooter>
      )}
    </Card>
  );
}

export default function KitchenPage() {
  const [orders, setOrders] = React.useState<Order[]>([]);
  const [isLoading, setIsLoading] = React.useState(true);
  const [isRefreshing, setIsRefreshing] = React.useState(false);
  const [updatingOrderIds, setUpdatingOrderIds] = React.useState<Set<string>>(
    new Set()
  );

  const loadOrders = React.useCallback(async () => {
    try {
      const data = await fetchOrders();
      setOrders(data);
    } catch (error) {
      console.error("Siparişler yüklenemedi:", error);
      toast.error("Siparişler yüklenemedi", {
        description:
          error instanceof Error
            ? error.message
            : "Supabase bağlantısını kontrol edin.",
      });
    }
  }, []);

  React.useEffect(() => {
    let isMounted = true;

    // İlk sipariş listesi yüklenirken gösterilecek yükleniyor durumu; bu,
    // realtime aboneliklerinden gelen setState çağrılarından farklı olarak
    // sayfa ilk açıldığında bir kerelik veri getirme akışıdır.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadOrders().finally(() => {
      if (isMounted) setIsLoading(false);
    });

    const removeUnlockListeners = unlockAudioOnFirstInteraction();

    // Supabase yapılandırılmamışken (örn. yerel geliştirmede `.env.local`
    // eksikse) realtime kanallarına bağlanmaya çalışmak, konsolu sürekli
    // başarısız WebSocket bağlantı hatalarıyla doldurur. Bu durumda
    // abonelikleri hiç başlatmıyoruz; "Yenile" butonuyla manuel yükleme
    // yine çalışır.
    if (!isSupabaseConfigured) {
      return () => {
        isMounted = false;
        removeUnlockListeners();
      };
    }

    const insertChannel = subscribeToNewOrders((order) => {
      setOrders((prev) => [order, ...prev]);
      playNewOrderChime();
      toast.info(`Yeni sipariş! Masa ${order.table_no}`, {
        description: `${order.items.length} ürün · ${formatPrice(order.total_amount)}`,
      });
    });

    const updateChannel = subscribeToOrderUpdates((updatedOrder) => {
      setOrders((prev) =>
        prev.map((order) => (order.id === updatedOrder.id ? updatedOrder : order))
      );
    });

    return () => {
      isMounted = false;
      supabase.removeChannel(insertChannel);
      supabase.removeChannel(updateChannel);
      removeUnlockListeners();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleRefresh() {
    setIsRefreshing(true);
    await loadOrders();
    setIsRefreshing(false);
  }

  async function handleAdvanceStatus(order: Order, nextStatus: OrderStatus) {
    setUpdatingOrderIds((prev) => new Set(prev).add(order.id));
    setOrders((prev) =>
      prev.map((current) =>
        current.id === order.id ? { ...current, order_status: nextStatus } : current
      )
    );

    try {
      await updateOrderStatus(order.id, nextStatus);
    } catch (error) {
      console.error("Sipariş durumu güncellenemedi:", error);
      toast.error("Durum güncellenemedi", {
        description:
          error instanceof Error
            ? error.message
            : "Lütfen tekrar deneyin.",
      });
      // Başarısız güncellemeyi geri al
      setOrders((prev) =>
        prev.map((current) =>
          current.id === order.id ? { ...current, order_status: order.order_status } : current
        )
      );
    } finally {
      setUpdatingOrderIds((prev) => {
        const next = new Set(prev);
        next.delete(order.id);
        return next;
      });
    }
  }

  const activeOrders = sortActiveFirst(
    orders.filter((order) => order.order_status !== "DELIVERED")
  );
  const deliveredOrders = orders
    .filter((order) => order.order_status === "DELIVERED")
    .slice(0, 12);

  return (
    <div className="min-h-screen bg-muted/30">
      <header className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur-sm supports-backdrop-filter:bg-background/80">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
              <ChefHat className="size-5" />
            </span>
            <div>
              <h1 className="text-base font-semibold leading-tight">
                Mutfak / Garson Ekranı
              </h1>
              <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <span className="relative flex size-2">
                  <span className="absolute inline-flex size-full animate-ping rounded-full bg-emerald-500 opacity-75" />
                  <span className="relative inline-flex size-2 rounded-full bg-emerald-500" />
                </span>
                Canlı · yeni siparişler otomatik gelir
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => playNewOrderChime()}
            >
              <Volume2 />
              Sesi Test Et
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={isRefreshing}
              onClick={handleRefresh}
            >
              <RefreshCw className={cn(isRefreshing && "animate-spin")} />
              Yenile
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl px-4 py-6">
        {isLoading ? (
          <p className="py-16 text-center text-sm text-muted-foreground">
            Siparişler yükleniyor...
          </p>
        ) : activeOrders.length === 0 ? (
          <div className="flex flex-col items-center gap-2 py-16 text-center text-muted-foreground">
            <CheckCircle2 className="size-8" />
            <p className="text-sm">Bekleyen sipariş yok. Yeni siparişler burada anında görünecek.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {activeOrders.map((order) => (
              <OrderCard
                key={order.id}
                order={order}
                isUpdating={updatingOrderIds.has(order.id)}
                onAdvanceStatus={handleAdvanceStatus}
              />
            ))}
          </div>
        )}

        {deliveredOrders.length > 0 && (
          <section className="mt-10">
            <h2 className="mb-3 text-sm font-semibold text-muted-foreground">
              Son Teslim Edilenler
            </h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {deliveredOrders.map((order) => (
                <OrderCard
                  key={order.id}
                  order={order}
                  isUpdating={updatingOrderIds.has(order.id)}
                  onAdvanceStatus={handleAdvanceStatus}
                />
              ))}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
