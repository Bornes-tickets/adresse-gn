import type { Metadata } from "next";

import { AdminAnalyticsPage } from "@/features/backoffice/components/admin-analytics-page";

export const metadata: Metadata = {
  title: "Statistiques — Adresse GN",
};

export default function Page() {
  return <AdminAnalyticsPage />;
}
