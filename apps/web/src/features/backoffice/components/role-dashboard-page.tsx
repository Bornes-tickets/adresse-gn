"use client";

import {
  useEffect,
  useState,
} from "react";

import {
  Activity,
  ArrowRight,
  CircleAlert,
  Gauge,
} from "lucide-react";

import Link from "next/link";

import {
  StatusBadge,
} from "./professional-ui";

import {
  getAccessToken,
} from "@/lib/supabase/browser";

import {
  type BackofficeRoleDashboardResponse,
  type BackofficeSpace,
  getBackofficeRoleDashboard,
} from "../api";


function formatValue(
  value: number,
  format: "number" | "gnf" | "percent",
) {
  if (format === "percent") {
    return `${new Intl.NumberFormat(
      "fr-FR",
    ).format(value)} %`;
  }

  if (format === "gnf") {
    return `${new Intl.NumberFormat(
      "fr-FR",
    ).format(value)} GNF`;
  }

  return new Intl.NumberFormat(
    "fr-FR",
  ).format(value);
}


function formatDate(
  value: string | null,
) {
  if (!value) {
    return "—";
  }

  return new Intl.DateTimeFormat(
    "fr-FR",
    {
      dateStyle: "medium",
      timeStyle: "short",
    },
  ).format(
    new Date(value),
  );
}


export function RoleDashboardPage({
  space,
}: {
  space: BackofficeSpace;
}) {
  const [
    data,
    setData,
  ] = useState<
    BackofficeRoleDashboardResponse | null
  >(null);

  const [
    loading,
    setLoading,
  ] = useState(true);

  const [
    error,
    setError,
  ] = useState("");


  useEffect(() => {
    const controller =
      new AbortController();

    async function load() {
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
          await getBackofficeRoleDashboard(
            token,
            space,
            controller.signal,
          );

        if(
          controller.signal.aborted
        ){
          return;
        }

        setData(result);
      }
      catch(loadError){
        if(
          controller.signal.aborted
        ){
          return;
        }

        setError(
          loadError instanceof Error
            ? loadError.message
            : "Impossible de charger le tableau de bord.",
        );
      }
      finally{
        if(
          !controller.signal.aborted
        ){
          setLoading(false);
        }
      }
    }

    void load();

    return () => {
      controller.abort();
    };
  },[
    space,
  ]);


  if(loading){
    return (
      <div className="space-y-5">
        <div className="h-24 animate-pulse rounded-2xl bg-slate-200" />

        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {Array.from({
            length: 8,
          }).map(
            (_, index) => (
              <div
                key={index}
                className="h-28 animate-pulse rounded-2xl bg-slate-200"
              />
            ),
          )}
        </div>
      </div>
    );
  }


  if(
    error
    || !data
  ){
    return (
      <div className="flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50 p-5 text-sm text-red-800">
        <CircleAlert className="mt-0.5 h-5 w-5 shrink-0" />
        {error || "Tableau de bord indisponible."}
      </div>
    );
  }


  return (
    <div className="mx-auto max-w-[1600px] space-y-6">
      <section className="rounded-2xl border bg-white p-6 shadow-sm">
        <div className="flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-slate-950 text-white">
            <Gauge className="h-5 w-5" />
          </span>

          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-950">
              {data.title}
            </h1>

            <p className="mt-1 text-sm text-slate-500">
              {data.subtitle}
            </p>
          </div>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {data.metrics.map(
          (metric) => (
            <article
              key={metric.key}
              className="rounded-2xl border bg-white p-5 shadow-sm"
            >
              <p className="text-sm text-slate-500">
                {metric.label}
              </p>

              <p className="mt-3 text-2xl font-semibold tracking-tight text-slate-950">
                {formatValue(
                  metric.value,
                  metric.format,
                )}
              </p>
            </article>
          ),
        )}
      </section>

      {(data.sections ?? []).length > 0 ? (
        <section className="grid gap-4 lg:grid-cols-2">
          {(data.sections ?? []).map((section) => (
            <article key={section.key} className="rounded-2xl border bg-white shadow-sm">
              <div className="flex items-start justify-between gap-3 border-b px-5 py-4">
                <div>
                  <h2 className="font-semibold text-slate-950">
                    {section.title}
                    {typeof section.total === "number" && section.total > 0 ? (
                      <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800">
                        {section.total}
                      </span>
                    ) : null}
                  </h2>

                  {section.description ? (
                    <p className="mt-1 text-xs text-slate-500">{section.description}</p>
                  ) : null}
                </div>

                {section.href ? (
                  <Link
                    href={section.href}
                    className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-sky-700 hover:underline"
                  >
                    Tout voir
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                ) : null}
              </div>

              {section.items.length > 0 ? (
                <ul className="divide-y">
                  {section.items.map((item) => (
                    <li key={item.id} className="flex items-start justify-between gap-3 px-5 py-3">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-slate-950">{item.primary}</p>
                        <p className="mt-0.5 truncate text-xs text-slate-500">{item.secondary || "—"}</p>
                      </div>

                      <div className="shrink-0 text-right">
                        {item.amount_gnf ? (
                          <p className="text-sm font-semibold text-slate-900">
                            {new Intl.NumberFormat("fr-FR").format(item.amount_gnf)} GNF
                          </p>
                        ) : null}

                        {item.detail ? <p className="mt-0.5 text-xs text-amber-700">{item.detail}</p> : null}
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="px-5 py-10 text-center text-sm text-slate-500">
                  {section.empty ?? "Rien à signaler."}
                </p>
              )}
            </article>
          ))}
        </section>
      ) : null}

      <section className="rounded-2xl border bg-white shadow-sm">
        <div className="flex items-center gap-2 border-b px-5 py-4">
          <Activity className="h-4 w-4 text-slate-400" />

          <h2 className="font-semibold text-slate-950">
            Activité récente
          </h2>
        </div>

        {data.activity.length
          ? (
              <div className="divide-y">
                {data.activity.map(
                  (item) => (
                    <article
                      key={item.id}
                      className="flex flex-col justify-between gap-3 px-5 py-4 sm:flex-row sm:items-center"
                    >
                      <div>
                        <p className="text-sm font-medium text-slate-950">
                          {item.primary}
                        </p>

                        <p className="mt-1 text-xs text-slate-500">
                          {item.secondary || "—"}
                        </p>
                      </div>

                      <div className="text-left sm:text-right">
                        {item.status ? (
                          <StatusBadge status={item.status} />
                        ) : (
                          <p className="text-xs font-medium text-slate-700">—</p>
                        )}

                        <p className="mt-1 text-xs text-slate-400">
                          {formatDate(
                            item.date,
                          )}
                        </p>
                      </div>
                    </article>
                  ),
                )}
              </div>
            )
          : (
              <p className="px-5 py-12 text-center text-sm text-slate-500">
                Aucune activité récente.
              </p>
            )}
      </section>
    </div>
  );
}