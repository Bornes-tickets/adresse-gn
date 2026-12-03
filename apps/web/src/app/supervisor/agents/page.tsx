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
      subtitle="Charge de travail, production et qualité de chaque agent : interventions en cours, retards, poses des 7 et 30 derniers jours, précision GPS moyenne et poses hors commune."
      resource="supervisor_agents"
    />
  );
}
