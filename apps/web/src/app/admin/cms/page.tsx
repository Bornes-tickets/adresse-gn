import type {
  Metadata,
} from "next";

import {
  ResourcePage,
} from "@/features/backoffice/components/resource-page";


export const metadata: Metadata = {
  title: "Contenu du site — Adresse GN",
};


export default function Page() {
  return (
    <ResourcePage
      title="Contenu du site"
      subtitle="Articles, FAQ, pages, tarifs et traductions affichés sur le site public."
      resource="cms_overview"
    />
  );
}