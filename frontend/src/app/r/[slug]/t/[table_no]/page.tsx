import type { Metadata } from "next";

import { getRestaurantDisplayName } from "@/lib/menu-data";
import { QrMenuClient } from "./qr-menu-client";

type RouteParams = {
  slug: string;
  table_no: string;
};

export async function generateMetadata({
  params,
}: {
  params: Promise<RouteParams>;
}): Promise<Metadata> {
  const { slug, table_no } = await params;
  const restaurantName = getRestaurantDisplayName(slug);

  return {
    title: `${restaurantName} · Masa ${table_no} | QR Menü`,
    description: `${restaurantName} dijital QR menüsü üzerinden masanıza sipariş verin.`,
  };
}

export default async function TableMenuPage({
  params,
}: {
  params: Promise<RouteParams>;
}) {
  const { slug, table_no } = await params;

  return <QrMenuClient slug={slug} tableNo={table_no} />;
}
