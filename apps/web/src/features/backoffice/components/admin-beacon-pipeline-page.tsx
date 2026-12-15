"use client";

import {
  useCallback,
  useEffect,
  useState,
} from "react";

import Link from "next/link";

import {
  ArrowRight,
  CheckCircle2,
  PackageCheck,
  PackagePlus,
  RefreshCw,
  ShieldCheck,
  UserRoundCheck,
} from "lucide-react";

import {
  getAccessToken,
} from "@/lib/supabase/browser";

import {
  listBackofficeResource,
} from "../api";

import {
  ErrorState,
  LoadingState,
  PageHeader,
} from "./professional-ui";


type Stage = {
  status: string;
  step: number;
  title: string;
  who: string;
  help: string;
  action: string;
  href: string;
  icon: typeof PackagePlus;
  tone: string;
};


const STATUS_LABELS: Record<string, string> = {
  retired: "retirées",
  lost: "perdues",
  damaged: "endommagées",
  cancelled: "annulées",
  returned: "retournées",
  suspended: "suspendues",
};


const STAGES: Stage[] = [
  {
    status: "generated",
    step: 1,
    title: "Générées",
    who: "Admin",
    help: "Numéros créés, en attente de livraison par le fournisseur.",
    action: "Réceptionner un lot",
    href: "/ops/stock",
    icon: PackagePlus,
    tone: "border-slate-200 bg-slate-50 text-slate-700",
  },
  {
    status: "available",
    step: 2,
    title: "En stock",
    who: "Ops",
    help: "Reçues et contrôlées, prêtes à être confiées à un agent.",
    action: "Confier à un agent",
    href: "/supervisor/balises-disponibles",
    icon: PackageCheck,
    tone: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  {
    status: "assigned",
    step: 3,
    title: "Chez les agents",
    who: "Superviseur",
    help: "Confiées à un agent, à poser sur le terrain.",
    action: "Suivre les agents",
    href: "/supervisor/agents",
    icon: UserRoundCheck,
    tone: "border-violet-200 bg-violet-50 text-violet-800",
  },
  {
    status: "installed",
    step: 4,
    title: "Posées, à valider",
    who: "Agent",
    help: "Posées par l’agent : photo et position GPS à contrôler.",
    action: "Valider les poses",
    href: "/supervisor/installations",
    icon: ShieldCheck,
    tone: "border-amber-200 bg-amber-50 text-amber-800",
  },
  {
    status: "active",
    step: 5,
    title: "Actives",
    who: "Superviseur",
    help: "Validées : l’adresse est cherchable et navigable dans Viago.",
    action: "Voir le registre",
    href: "/admin/balises",
    icon: CheckCircle2,
    tone: "border-sky-200 bg-sky-50 text-sky-800",
  },
];


export function AdminBeaconPipelinePage() {
  const [counts, setCounts] =
    useState<Record<string, number>>({});
  const [loading, setLoading] =
    useState(true);
  const [error, setError] =
    useState("");

  const load = useCallback(
    async () => {
      setLoading(true);
      setError("");

      try {
        const token =
          await getAccessToken();

        if (!token) {
          throw new Error(
            "Session expirée.",
          );
        }

        const result =
          await listBackofficeResource(
            token,
            "admin_beacons",
            { pageSize: 1 },
          );

        const next: Record<string, number> = {};

        for (
          const facet
          of result.status_facets ?? []
        ) {
          next[facet.value] =
            Number(facet.count) || 0;
        }

        setCounts(next);
      } catch (loadError) {
        setError(
          loadError instanceof Error
            ? loadError.message
            : "Chargement impossible.",
        );
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Parc de balises"
        title="Parcours des balises"
        description="De la génération à la mise en service : chaque étape, qui la fait, et où cliquer pour la traiter."
        icon={PackageCheck}
        actions={
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex h-10 items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
          >
            <RefreshCw className="h-4 w-4" />
            Actualiser
          </button>
        }
      />

      {loading ? (
        <LoadingState label="Chargement du parcours…" />
      ) : error ? (
        <ErrorState
          title="Parcours indisponible"
          description={error}
          onRetry={() => void load()}
        />
      ) : (
        <ol className="grid gap-3 lg:grid-cols-5">
          {STAGES.map((stage) => {
            const Icon = stage.icon;
            const value =
              counts[stage.status] ?? 0;

            return (
              <li
                key={stage.status}
                className={[
                  "flex flex-col rounded-2xl border p-4 shadow-sm",
                  stage.tone,
                ].join(" ")}
              >
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-bold uppercase tracking-[0.14em] opacity-70">
                    Étape {stage.step} · {stage.who}
                  </span>
                  <Icon className="h-5 w-5 opacity-70" />
                </div>

                <p className="mt-3 text-3xl font-semibold tracking-tight">
                  {value}
                </p>
                <p className="text-sm font-semibold">
                  {stage.title}
                </p>
                <p className="mt-2 flex-1 text-xs leading-5 opacity-80">
                  {stage.help}
                </p>

                <Link
                  href={stage.href}
                  className="mt-4 inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-white/80 px-3 text-sm font-semibold shadow-sm transition hover:bg-white"
                >
                  {stage.action}
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </li>
            );
          })}
        </ol>
      )}

      {!loading && !error && (() => {
        const known = new Set(STAGES.map((stage) => stage.status));
        const others = Object.entries(counts).filter(([status, n]) => !known.has(status) && n > 0);
        const total = Object.values(counts).reduce((sum, n) => sum + n, 0);
        return (
          <p className="text-xs text-slate-500">
            {total} balise{total > 1 ? "s" : ""} au total
            {others.length > 0
              ? ` · hors parcours : ${others.map(([status, n]) => `${n} ${STATUS_LABELS[status] ?? status}`).join(", ")}`
              : ""}
            .
          </p>
        );
      })()}
    </div>
  );
}
