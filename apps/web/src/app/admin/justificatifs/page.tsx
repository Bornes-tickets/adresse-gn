import type {
  Metadata,
} from "next";

import {
  ResourcePage,
} from "@/features/backoffice/components/resource-page";


export const metadata: Metadata = {
  title: "Justificatifs — Adresse GN",
};


export default function Page() {
  return (
    <ResourcePage
      title="Justificatifs"
      subtitle="Photos, reçus et attestations déposés pour les installations, avec leur état de vérification."
      resource="admin_justificatifs"
    />
  );
}