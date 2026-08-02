import type { Metadata } from "next";

import { getMenuForRestaurant } from "@/lib/menu-data";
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
  const menu = getMenuForRestaurant(slug);

  return {
    title: `${menu.restaurantName} · Masa ${table_no} | QR Menü`,
    description: `${menu.restaurantName} dijital QR menüsü üzerinden masanıza sipariş verin.`,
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
