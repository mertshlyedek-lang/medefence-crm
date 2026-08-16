import type { Metadata } from "next";

import { AdminClient } from "./admin-client";

export const metadata: Metadata = {
  title: "Menü Yönetimi | Admin",
  description: "Kategori ve ürün ekleyip düzenleyebileceğiniz restoran menü yönetim paneli.",
};

export default function AdminPage() {
  return <AdminClient />;
}
