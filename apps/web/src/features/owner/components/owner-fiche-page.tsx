"use client";
// Fiche du lieu gérée par son propriétaire : informations, tarifs et photos, dans la limite de son forfait.
import Link from "next/link";
import { ArrowLeft } from "lucide-react";

import { EstablishmentEditor } from "@/features/backoffice/components/establishment-editor";
import { ownerScope } from "@/features/backoffice/establishment-api";
import { OwnerReviewsReply } from "./owner-reviews-reply";

export function OwnerFichePage({ addressId }: { addressId: string }) {
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Link href="/mon-compte/adresses" className="inline-flex items-center gap-2 text-sm font-medium text-slate-600 hover:text-slate-900">
        <ArrowLeft className="size-4" />
        Mes adresses
      </Link>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-950">Ma fiche</h1>
        <p className="mt-1 text-sm text-slate-500">
          Ce que vos visiteurs voient : nom, horaires, tarifs et photos. Les options disponibles dépendent de votre forfait.
        </p>
      </div>
      <EstablishmentEditor addressId={ownerScope(addressId)} category="other" agentMode onSaved={() => undefined} />
      <OwnerReviewsReply addressId={addressId} />
    </div>
  );
}
