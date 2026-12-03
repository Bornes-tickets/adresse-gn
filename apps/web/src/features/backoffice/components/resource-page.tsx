"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  Download,
  FilterX,
  Inbox,
  LoaderCircle,
  RefreshCw,
  Search,
  X,
} from "lucide-react";

import {
  toast,
} from "sonner";

import {
  getAccessToken,
} from "@/lib/supabase/browser";

import {
  cn,
} from "@/lib/utils";

import {
  type BackofficeActionDefinition,
  type BackofficeResourceColumn,
  type BackofficeResourceResponse,
  getBackofficeActionCatalog,
  listBackofficeResource,
} from "../api";

import {
  StatusBadge,
} from "./professional-ui";

import {
  ResourceActionButtons,
} from "./resource-actions";


const ACTION_LABELS: Record<string, string> = {
  create: "Création", insert: "Création", update: "Modification", delete: "Suppression",
  login: "Connexion", logout: "Déconnexion", approve: "Approbation", reject: "Refus",
  deactivate: "Désactivation", reactivate: "Réactivation", set_role: "Changement de rôle",
  generate_batch: "Génération de balises", cancel: "Annulation", validate: "Validation",
  assign: "Affectation", install: "Pose", upload: "Dépôt de document",
};

const ENTITY_LABELS: Record<string, string> = {
  beacons: "Balise", beacon: "Balise", orders: "Commande", order: "Commande",
  addresses: "Adresse", address: "Adresse", installations: "Installation",
  installation: "Installation", profiles: "Utilisateur", profile: "Utilisateur",
  agents: "Agent", agent: "Agent", lots: "Lot", lot: "Lot", payments: "Paiement",
  payment: "Paiement", communes: "Commune", zones: "Zone", subscriptions: "Abonnement",
  pending_installations: "Installation en attente", pending_installation_docs: "Justificatif",
  purchase_orders: "Commande fournisseur", suppliers: "Fournisseur", claims: "Réclamation",
  reports: "Signalement",
};


function humanizeKey(value: string) {
  const text = value.replace(/[._]/g, " ").trim();
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : value;
}


function labelForKey(key: string, value: string): string | null {
  if (key === "action") {
    return ACTION_LABELS[value] ?? humanizeKey(value);
  }

  if (key === "entity") {
    return ENTITY_LABELS[value] ?? humanizeKey(value);
  }

  return null;
}


function formatBytes(value: number) {
  if (value >= 1024 * 1024) {
    return `${(value / (1024 * 1024)).toFixed(1).replace(".", ",")} Mo`;
  }

  return `${Math.max(1, Math.round(value / 1024))} Ko`;
}


const PAGE_SIZES = [25, 50, 100];

const fr = new Intl.NumberFormat("fr-FR");


function isIsoDateTime(value: string) {
  return /^\d{4}-\d{2}-\d{2}T/.test(value);
}


function isIsoDate(value: string) {
  return /^\d{4}-\d{2}-\d{2}$/.test(value);
}


function isStatusKey(key: string) {
  return (
    key === "status"
    || key.endsWith("_status")
    || key === "role"
    || key === "niveau"
    || key === "position_check"
  );
}


function isMoneyKey(key: string) {
  return /amount|price|prix|montant|revenu|encaissement|ttc|gnf/i.test(key);
}


function isCoordinateKey(key: string) {
  return /(^|_)(lat|lng|latitude|longitude)$/i.test(key);
}


/** Texte lisible d'une valeur (affichage et export CSV). */
function plainText(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "";
  }

  if (typeof value === "boolean") {
    return value ? "Oui" : "Non";
  }

  if (typeof value === "string") {
    const known = labelForKey(key, value);

    if (known) {
      return known;
    }
  }

  if (typeof value === "number" && key === "size_bytes") {
    return formatBytes(value);
  }

  if (typeof value === "number") {
    if (isCoordinateKey(key)) {
      return value.toFixed(6);
    }

    const text = fr.format(value);

    if (isMoneyKey(key)) {
      return `${text} GNF`;
    }

    if (/(^|_)(accuracy_m|distance_m|moyenne_m)$/.test(key)) {
      return `${text} m`;
    }

    return text;
  }

  if (Array.isArray(value)) {
    return value.length === 0
      ? ""
      : `${value.length} élément${value.length > 1 ? "s" : ""}`;
  }

  if (typeof value === "object") {
    const pairs = Object.entries(value as Record<string, unknown>)
      .filter(([, item]) => item !== null && item !== undefined && typeof item !== "object")
      .slice(0, 3)
      .map(([name, item]) => `${name.replace(/_/g, " ")} : ${String(item)}`);

    return pairs.join(" · ");
  }

  const text = String(value);

  if (isIsoDateTime(text)) {
    const parsed = new Date(text);

    if (!Number.isNaN(parsed.getTime())) {
      return new Intl.DateTimeFormat("fr-FR", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(parsed);
    }
  }

  if (isIsoDate(text)) {
    const parsed = new Date(`${text}T00:00:00`);

    if (!Number.isNaN(parsed.getTime())) {
      return new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium" }).format(parsed);
    }
  }

  return text;
}


function Cell({ column, value }: { column: BackofficeResourceColumn; value: unknown }) {
  const key = column.key;

  if (value === null || value === undefined || value === "") {
    return <span className="text-slate-300">—</span>;
  }

  if (typeof value === "string") {
    const known = labelForKey(key, value);

    if (known) {
      return <span className="font-medium text-slate-800">{known}</span>;
    }
  }

  if (key === "size_bytes" && typeof value === "number") {
    return <span className="whitespace-nowrap">{formatBytes(value)}</span>;
  }

  if (isStatusKey(key) && typeof value === "string") {
    return <StatusBadge status={value} />;
  }

  if (typeof value === "boolean") {
    return (
      <span
        className={cn(
          "inline-flex rounded-full px-2.5 py-1 text-xs font-semibold",
          value ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500",
        )}
      >
        {value ? "Oui" : "Non"}
      </span>
    );
  }

  if (typeof value === "string") {
    if (/email/i.test(key) && value.includes("@")) {
      return (
        <a href={`mailto:${value}`} className="text-sky-700 hover:underline">
          {value}
        </a>
      );
    }

    if (/(^|_)(phone|telephone)$/i.test(key)) {
      return (
        <a href={`tel:${value.replace(/\s+/g, "")}`} className="whitespace-nowrap text-sky-700 hover:underline">
          {value}
        </a>
      );
    }

    if (/^https?:\/\//.test(value)) {
      return (
        <a href={value} target="_blank" rel="noopener noreferrer" className="text-sky-700 hover:underline">
          Ouvrir
        </a>
      );
    }
  }

  const text = plainText(key, value);
  const numeric = typeof value === "number";

  return (
    <span
      title={text.length > 60 ? text : undefined}
      className={cn("block max-w-[320px] truncate", numeric && "text-right tabular-nums")}
    >
      {text}
    </span>
  );
}


function csvEscape(text: string) {
  return /[;"\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}


function SortIcon({ active, direction }: { active: boolean; direction: "asc" | "desc" }) {
  if (!active) {
    return <ArrowUpDown className="h-3.5 w-3.5 text-slate-300 group-hover:text-slate-500" />;
  }

  return direction === "asc"
    ? <ArrowUp className="h-3.5 w-3.5 text-slate-900" />
    : <ArrowDown className="h-3.5 w-3.5 text-slate-900" />;
}


export function ResourcePage({
  title,
  subtitle,
  resource,
}: {
  title: string;
  subtitle: string;
  resource: string;
}) {
  const [data, setData] = useState<BackofficeResourceResponse | null>(null);
  const [actions, setActions] = useState<BackofficeActionDefinition[]>([]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [queryDraft, setQueryDraft] = useState("");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState("");
  const [direction, setDirection] = useState<"asc" | "desc">("asc");
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState("");

  // Recherche instantanée : on attend une courte pause de frappe avant d'interroger le serveur.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      const next = queryDraft.trim();

      if (next !== query) {
        setQuery(next);
        setPage(1);
      }
    }, 350);

    return () => window.clearTimeout(timer);
  }, [queryDraft, query]);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      setLoading(true);
      setError("");

      try {
        const token = await getAccessToken();

        if (!token) {
          throw new Error("Votre session a expiré. Reconnectez-vous pour continuer.");
        }

        const [resourceResult, actionResult] = await Promise.all([
          listBackofficeResource(
            token,
            resource,
            { page, pageSize, query, sort, direction, status },
            controller.signal,
          ),
          getBackofficeActionCatalog(token, resource, controller.signal),
        ]);

        if (controller.signal.aborted) {
          return;
        }

        setData(resourceResult);
        setActions(actionResult.actions);
      } catch (loadError) {
        if (controller.signal.aborted) {
          return;
        }

        setError(
          loadError instanceof Error
            ? loadError.message
            : "Impossible de charger ces données pour le moment.",
        );
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => controller.abort();
  }, [page, pageSize, query, sort, direction, status, resource, revision]);

  const visibleColumns = useMemo(
    () => (data?.columns ?? []).filter((column) => !column.hidden),
    [data],
  );

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const hasRowActions = actions.some((item) => item.scope === "row");
  const filtersActive = Boolean(query || status);
  const facets = data?.status_facets ?? [];
  const firstRow = data && data.total > 0 ? (data.page - 1) * data.page_size + 1 : 0;
  const lastRow = data ? Math.min(data.total, data.page * data.page_size) : 0;

  const reload = useCallback(() => setRevision((value) => value + 1), []);

  function toggleSort(key: string) {
    setPage(1);

    if (sort !== key) {
      setSort(key);
      setDirection("asc");

      return;
    }

    if (direction === "asc") {
      setDirection("desc");

      return;
    }

    setSort("");
    setDirection("asc");
  }

  function resetFilters() {
    setQueryDraft("");
    setQuery("");
    setStatus("");
    setPage(1);
  }

  async function exportCsv() {
    if (!data || exporting) {
      return;
    }

    setExporting(true);

    try {
      const token = await getAccessToken();

      if (!token) {
        throw new Error("Votre session a expiré. Reconnectez-vous pour continuer.");
      }

      const all = await listBackofficeResource(
        token,
        resource,
        { page: 1, pageSize: 5000, query, sort, direction, status, exportAll: true },
      );

      const columns = all.columns.filter((column) => !column.hidden);
      const lines = [
        columns.map((column) => csvEscape(column.label)).join(";"),
        ...all.items.map((row) =>
          columns.map((column) => csvEscape(plainText(column.key, row[column.key]))).join(";"),
        ),
      ];

      const blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      const day = new Date().toISOString().slice(0, 10);
      const slug = title
        .toLowerCase()
        .normalize("NFD")
        .replace(/[̀-ͯ]/g, "")
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "");

      link.href = url;
      link.download = `${slug || "export"}-${day}.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);

      toast.success(
        `${fr.format(all.items.length)} ligne${all.items.length > 1 ? "s" : ""} exportée${all.items.length > 1 ? "s" : ""}`,
        {
          description:
            all.total > all.items.length
              ? `Export limité aux ${fr.format(all.items.length)} premières lignes sur ${fr.format(all.total)}. Affinez la recherche pour exporter le reste.`
              : undefined,
        },
      );
    } catch (exportError) {
      toast.error("Export impossible", {
        description: exportError instanceof Error ? exportError.message : "Réessayez dans un instant.",
      });
    } finally {
      setExporting(false);
    }
  }

  const columnCount = Math.max(1, visibleColumns.length + (hasRowActions ? 1 : 0));

  return (
    <div className="mx-auto max-w-[1700px] space-y-5">
      <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
        <div className="min-w-0">
          <h1 className="text-3xl font-semibold tracking-tight text-slate-950">{title}</h1>

          <p className="mt-2 max-w-3xl text-sm text-slate-500">{subtitle}</p>

          <div className="mt-4">
            <ResourceActionButtons
              resource={resource}
              actions={actions}
              row={null}
              scope="global"
              onComplete={reload}
            />
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={reload}
            disabled={loading}
            aria-label="Actualiser"
            title="Actualiser"
            className="flex h-10 w-10 items-center justify-center rounded-xl border bg-white text-slate-600 shadow-sm transition hover:text-slate-950 disabled:opacity-50"
          >
            <RefreshCw className={cn("h-4 w-4", loading && "animate-spin")} />
          </button>

          <button
            type="button"
            onClick={() => void exportCsv()}
            disabled={!data || data.total === 0 || exporting}
            className="inline-flex h-10 items-center gap-2 rounded-xl border bg-white px-4 text-sm font-medium text-slate-700 shadow-sm transition hover:text-slate-950 disabled:opacity-50"
          >
            {exporting ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
            Exporter
          </button>
        </div>
      </section>

      <section className="space-y-3 rounded-2xl border bg-white p-4 shadow-sm">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />

            <input
              value={queryDraft}
              onChange={(event) => setQueryDraft(event.target.value)}
              placeholder="Rechercher un nom, un numéro, un téléphone…"
              aria-label="Rechercher"
              className="h-11 w-full rounded-xl border bg-white pl-10 pr-10 text-sm outline-none focus:border-slate-500"
            />

            {queryDraft ? (
              <button
                type="button"
                onClick={() => setQueryDraft("")}
                aria-label="Effacer la recherche"
                className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            ) : null}
          </div>

          {filtersActive ? (
            <button
              type="button"
              onClick={resetFilters}
              className="inline-flex h-11 items-center justify-center gap-2 rounded-xl border px-4 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <FilterX className="h-4 w-4" />
              Réinitialiser
            </button>
          ) : null}
        </div>

        {facets.length > 1 ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">Statut</span>

            <button
              type="button"
              onClick={() => {
                setStatus("");
                setPage(1);
              }}
              className={cn(
                "rounded-full border px-3 py-1 text-xs font-semibold transition",
                status === ""
                  ? "border-slate-900 bg-slate-900 text-white"
                  : "bg-white text-slate-600 hover:bg-slate-50",
              )}
            >
              Tous
            </button>

            {facets.map((facet) => (
              <button
                key={facet.value}
                type="button"
                onClick={() => {
                  setStatus(status === facet.value ? "" : facet.value);
                  setPage(1);
                }}
                className={cn(
                  "inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold transition",
                  status === facet.value
                    ? "border-slate-900 bg-slate-900 text-white"
                    : "bg-white text-slate-600 hover:bg-slate-50",
                )}
              >
                <StatusBadge
                  status={facet.value}
                  className="h-auto border-0 bg-transparent p-0 text-[12px] text-inherit"
                />
                <span className={status === facet.value ? "text-white/70" : "text-slate-400"}>
                  {fr.format(facet.count)}
                </span>
              </button>
            ))}
          </div>
        ) : null}
      </section>

      {error ? (
        <div className="flex items-start justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          <div className="flex items-start gap-3">
            <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" />
            {error}
          </div>

          <button type="button" onClick={reload} className="shrink-0 font-semibold underline">
            Réessayer
          </button>
        </div>
      ) : null}

      <section className="overflow-hidden rounded-2xl border bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-left">
            <thead className="border-b bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                {visibleColumns.map((column) => {
                  const active = sort === column.key;

                  return (
                    <th
                      key={column.key}
                      aria-sort={active ? (direction === "asc" ? "ascending" : "descending") : "none"}
                      className="whitespace-nowrap px-4 py-3"
                    >
                      <button
                        type="button"
                        onClick={() => toggleSort(column.key)}
                        className={cn(
                          "group inline-flex items-center gap-1.5 font-semibold uppercase tracking-wide",
                          active && "text-slate-900",
                        )}
                      >
                        {column.label}
                        <SortIcon active={active} direction={direction} />
                      </button>
                    </th>
                  );
                })}

                {hasRowActions ? (
                  <th className="whitespace-nowrap px-4 py-3 text-right font-semibold">Actions</th>
                ) : null}
              </tr>
            </thead>

            <tbody className={cn("divide-y transition-opacity", loading && data && "opacity-50")}>
              {!data && loading
                ? Array.from({ length: 6 }).map((_, row) => (
                    <tr key={row}>
                      <td colSpan={columnCount} className="px-4 py-4">
                        <div className="h-4 w-full animate-pulse rounded bg-slate-100" />
                      </td>
                    </tr>
                  ))
                : data && data.items.length > 0
                  ? data.items.map((row, index) => (
                      <tr key={String(row.id ?? `${page}-${index}`)} className="align-middle hover:bg-slate-50">
                        {visibleColumns.map((column) => (
                          <td key={column.key} className="px-4 py-3 text-sm text-slate-700">
                            <Cell column={column} value={row[column.key]} />
                          </td>
                        ))}

                        {hasRowActions ? (
                          <td className="px-4 py-3">
                            <div className="flex justify-end">
                              <ResourceActionButtons
                                resource={resource}
                                actions={actions}
                                row={row}
                                scope="row"
                                onComplete={reload}
                              />
                            </div>
                          </td>
                        ) : null}
                      </tr>
                    ))
                  : (
                      <tr>
                        <td colSpan={columnCount} className="px-6 py-16">
                          <div className="flex flex-col items-center gap-2 text-center">
                            <Inbox className="h-8 w-8 text-slate-300" />

                            <p className="text-sm font-semibold text-slate-700">
                              {filtersActive ? "Aucun résultat pour cette recherche" : "Rien à afficher pour le moment"}
                            </p>

                            <p className="text-xs text-slate-500">
                              {filtersActive
                                ? "Essayez d’autres mots ou retirez les filtres."
                                : "Les éléments apparaîtront ici dès qu’ils existeront."}
                            </p>

                            {filtersActive ? (
                              <button
                                type="button"
                                onClick={resetFilters}
                                className="mt-2 inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                              >
                                <FilterX className="h-4 w-4" />
                                Réinitialiser les filtres
                              </button>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    )}
            </tbody>
          </table>
        </div>

        {data ? (
          <div className="flex flex-col justify-between gap-3 border-t px-4 py-3 sm:flex-row sm:items-center">
            <p className="text-sm text-slate-500">
              {data.total === 0
                ? "0 résultat"
                : `${fr.format(firstRow)}–${fr.format(lastRow)} sur ${fr.format(data.total)}`}
            </p>

            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-sm text-slate-500">
                Lignes
                <select
                  value={pageSize}
                  onChange={(event) => {
                    setPageSize(Number(event.target.value));
                    setPage(1);
                  }}
                  className="h-9 rounded-lg border bg-white px-2 text-sm text-slate-700"
                >
                  {PAGE_SIZES.map((size) => (
                    <option key={size} value={size}>
                      {size}
                    </option>
                  ))}
                </select>
              </label>

              <span className="text-sm text-slate-500">
                Page {data.page} / {totalPages}
              </span>

              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={loading || page <= 1}
                  onClick={() => setPage((value) => Math.max(1, value - 1))}
                  className="inline-flex items-center gap-1 rounded-lg border px-3 py-2 text-sm hover:bg-slate-50 disabled:opacity-40"
                >
                  <ChevronLeft className="h-4 w-4" />
                  Précédent
                </button>

                <button
                  type="button"
                  disabled={loading || page >= totalPages}
                  onClick={() => setPage((value) => Math.min(totalPages, value + 1))}
                  className="inline-flex items-center gap-1 rounded-lg border px-3 py-2 text-sm hover:bg-slate-50 disabled:opacity-40"
                >
                  Suivant
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        ) : null}
      </section>
    </div>
  );
}
