import type {
  Metadata,
} from "next";

import {
  ResourcePage,
} from "@/features/backoffice/components/resource-page";


export const metadata: Metadata = {
  title: "Journal d’activité — Adresse GN",
};


export default function Page() {
  return (
    <ResourcePage
      title="Journal d’activité"
      subtitle="Qui a fait quoi, et quand, sur l’ensemble de la plateforme."
      resource="admin_audit"
    />
  );
}