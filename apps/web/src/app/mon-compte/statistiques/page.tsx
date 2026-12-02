import type { Metadata } from "next";

import { OwnerStatsPage } from "@/features/owner/components/owner-stats-page";

export const metadata: Metadata = {
  title: "Statistiques",
  description: "Consultations de vos adresses : recherches et itinéraires.",
  robots: { index: false, follow: false },
};

export default function Page() {
  return <OwnerStatsPage />;
}
