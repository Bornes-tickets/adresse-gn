import type { Metadata } from "next";

import { OwnerTeamPage } from "@/features/owner/components/owner-team-page";

export const metadata: Metadata = {
  title: "Équipe",
  description: "Donnez à vos collaborateurs la gestion de la fiche de vos lieux.",
  robots: { index: false, follow: false },
};

export default function Page() {
  return <OwnerTeamPage />;
}
