"use client";

import { useMemo } from "react";

import type { AgentHistoryItem } from "@/features/agent/api";

function startOfDay(date: Date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

function startOfWeek(date: Date) {
  const day = startOfDay(date);
  const offset = (day.getDay() + 6) % 7; // lundi = début de semaine

  day.setDate(day.getDate() - offset);

  return day;
}

function startOfMonth(date: Date) {
  return new Date(date.getFullYear(), date.getMonth(), 1);
}

/** Chiffres personnels de l'agent, calculés à partir de son historique (aucun appel supplémentaire). */
export function AgentStatsStrip({ items }: { items: AgentHistoryItem[] }) {
  const stats = useMemo(() => {
    const now = new Date();
    const day = startOfDay(now).getTime();
    const week = startOfWeek(now).getTime();
    const month = startOfMonth(now).getTime();

    let today = 0;
    let thisWeek = 0;
    let thisMonth = 0;
    let validated = 0;
    let accuracySum = 0;
    let accuracyCount = 0;

    for (const item of items) {
      if (item.validated_at) {
        validated += 1;
      }

      const time = item.installed_at ? new Date(item.installed_at).getTime() : Number.NaN;

      if (Number.isNaN(time)) {
        continue;
      }

      if (time >= day) {
        today += 1;
      }

      if (time >= week) {
        thisWeek += 1;
      }

      if (time >= month) {
        thisMonth += 1;

        if (typeof item.gps.accuracy_m === "number") {
          accuracySum += item.gps.accuracy_m;
          accuracyCount += 1;
        }
      }
    }

    return {
      today,
      thisWeek,
      thisMonth,
      total: items.length,
      validated,
      pending: items.length - validated,
      accuracy: accuracyCount > 0 ? accuracySum / accuracyCount : null,
    };
  }, [items]);

  const tiles: { label: string; value: number }[] = [
    { label: "Aujourd’hui", value: stats.today },
    { label: "Cette semaine", value: stats.thisWeek },
    { label: "Ce mois", value: stats.thisMonth },
    { label: "Total", value: stats.total },
  ];

  return (
    <section aria-label="Mes chiffres" className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
      <div className="grid grid-cols-4 gap-2 text-center">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-xl bg-slate-50 px-1 py-2.5">
            <p className="text-xl font-bold text-slate-900">{tile.value}</p>
            <p className="mt-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-400">{tile.label}</p>
          </div>
        ))}
      </div>

      <p className="mt-3 text-xs leading-5 text-slate-600">
        <span className="font-semibold text-emerald-700">{stats.validated} validée{stats.validated > 1 ? "s" : ""}</span>
        {" · "}
        <span className="font-semibold text-amber-700">
          {stats.pending} en attente de contrôle
        </span>
        {stats.accuracy !== null ? (
          <>
            {" · "}précision moyenne du mois <span className="font-semibold">{stats.accuracy.toFixed(1)} m</span>
          </>
        ) : null}
      </p>
    </section>
  );
}
