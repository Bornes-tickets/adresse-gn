import type {
  Metadata,
} from "next";

import {
  ResourcePage,
} from "@/features/backoffice/components/resource-page";


export const metadata: Metadata = {
  title: "Utilisateurs — Adresse GN",
};


export default function Page() {
  return (
    <ResourcePage
      title="Utilisateurs"
      subtitle="Comptes de l’équipe et des clients : rôle, état d’accès, création et désactivation."
      resource="admin_users"
    />
  );
}