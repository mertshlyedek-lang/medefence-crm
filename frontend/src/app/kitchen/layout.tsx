import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Mutfak / Garson Ekranı",
  description:
    "Gelen siparişleri gerçek zamanlı takip edin ve durumlarını güncelleyin.",
};

export default function KitchenLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
