import type { Metadata } from "next";

import { OwnerFichePage } from "@/features/owner/components/owner-fiche-page";

export const metadata: Metadata = {
  title: "Ma fiche",
  description: "Gérez la fiche de votre lieu : informations, tarifs et photos.",
  robots: { index: false, follow: false },
};

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <OwnerFichePage addressId={id} />;
}
