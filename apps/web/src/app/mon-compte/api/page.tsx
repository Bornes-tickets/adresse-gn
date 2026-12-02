import type { Metadata } from "next";

import { OwnerApiPage } from "@/features/owner/components/owner-api-page";

export const metadata: Metadata = {
  title: "Accès API",
  description: "Clés personnelles pour lire vos adresses, statistiques et avis depuis vos propres outils.",
  robots: { index: false, follow: false },
};

export default function Page() {
  return <OwnerApiPage />;
}
