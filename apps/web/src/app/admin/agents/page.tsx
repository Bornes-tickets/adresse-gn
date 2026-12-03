import type {
  Metadata,
} from "next";

import {
  ResourcePage,
} from "@/features/backoffice/components/resource-page";


export const metadata: Metadata = {
  title: "Agents — Adresse GN",
};


export default function Page() {
  return (
    <ResourcePage
      title="Agents"
      subtitle="Agents terrain : badge, commune d’affectation et nombre de poses réalisées."
      resource="admin_agents"
    />
  );
}