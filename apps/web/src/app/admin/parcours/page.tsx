import type {
  Metadata,
} from "next";

import {
  AdminBeaconPipelinePage,
} from "@/features/backoffice/components/admin-beacon-pipeline-page";


export const metadata: Metadata = {
  title:
    "Parcours des balises — Administration — Adresse GN",
};


export default function Page() {
  return (
    <AdminBeaconPipelinePage />
  );
}
