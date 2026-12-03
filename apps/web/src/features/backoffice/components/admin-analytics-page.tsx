"use client";

import { useEffect, useState } from "react";
import {
  BarChart3,
  Building2,
  CreditCard,
  Hash,
  MapPin,
  Navigation,
  Search,
  ShoppingCart,
  Wrench,
} from "lucide-react";

import { getAccessToken } from "@/lib/supabase/browser";

import { listBackofficeResource } from "../api";
import { MetricCard, PageHeader } from "./professional-ui";

const fr = new Intl.NumberFormat("fr-FR");

type Row = { metric: string; valeur: number; valeur_30j: number | null };

const ICONS: Record<string, typeof Hash> = {
  "Adresses enregistrées": MapPin,
  "Balises créées": Hash,
  "Installations réalisées": Wrench,
  "Recherches effectuées": Search,
  "Itinéraires lancés": Navigation,
  "Commandes": ShoppingCart,
  "Paiements réussis": CreditCard,
};

const ACCENTS = ["brand", "teal", "amber", "violet", "rose"] as const;

export function AdminAnalyticsPage() {
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const token = await getAccessToken();
        if (!token) {
          throw new Error("Votre session a expiré. Reconnectez-vous pour continuer.");
        }
        const result = await listBackofficeResource(
          token,
          "admin_analytics",
          { page: 1, pageSize: 50 },
          controller.signal,
        );
        if (!controller.signal.aborted) {
          setRows(result.items as unknown as Row[]);
        }
      } catch (loadError) {
        if (!controller.signal.aborted) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : "Impossible de charger les statistiques pour le moment.",
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void load();
    return () => controller.abort();
  }, []);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Pilotage"
        title="Statistiques"
        description="Ce que fait la plateforme : adresses, balises, recherches, itinéraires, commandes et paiements — au total et sur les 30 derniers jours."
        icon={BarChart3}
      />

      {error ? (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          {error}
        </div>
      ) : null}

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {loading
          ? Array.from({ length: 6 }).map((_, index) => (
              <div key={index} className="h-32 animate-pulse rounded-2xl bg-slate-100" />
            ))
          : rows.map((row, index) => (
              <MetricCard
                key={row.metric}
                label={row.metric}
                value={fr.format(Number(row.valeur) || 0)}
                detail={
                  row.valeur_30j === null || row.valeur_30j === undefined
                    ? undefined
                    : `+ ${fr.format(Number(row.valeur_30j) || 0)} sur 30 jours`
                }
                icon={ICONS[row.metric] ?? Building2}
                accent={ACCENTS[index % ACCENTS.length]}
              />
            ))}
      </section>
    </div>
  );
}
