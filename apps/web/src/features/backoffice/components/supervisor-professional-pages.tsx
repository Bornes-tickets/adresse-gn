"use client";

import {
  useEffect,
  useMemo,
  useState,
} from "react";

import Link from "next/link";

import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Boxes,
  CalendarDays,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  ClipboardList,
  Clock,
  PackageCheck,
  RefreshCw,
  Search,
  ShieldCheck,
  UserRoundCheck,
  Wrench,
} from "lucide-react";

import {
  getAccessToken,
} from "@/lib/supabase/browser";

import {
  type BackofficeActionDefinition,
  executeBackofficeAction,
  getBackofficeActionCatalog,
  listBackofficeResource,
  publishPhysicalAddress,
} from "../api";

import {
  ResourceActionButtons,
} from "./resource-actions";

import {
  EmptyState,
  ErrorState,
  LoadingState,
  MetricCard,
  PageHeader,
  SectionCard,
  StatusBadge,
  WorkflowStepper,
} from "./professional-ui";


type Row =
  Record<string, unknown>;


type LoadedResource = {
  items: Row[];
  total: number;
};


type AssignmentFilter =
  | "all"
  | "pending"
  | "assigned"
  | "planned";


function asString(
  value: unknown,
) {
  if (
    value === null
    || value === undefined
  ) {
    return "";
  }

  return String(value);
}


function formatNumber(
  value: number,
) {
  return new Intl.NumberFormat(
    "fr-FR",
  ).format(value);
}


function formatDate(
  value: unknown,
) {
  const text =
    asString(value);

  if (!text) {
    return "—";
  }

  const parsed =
    new Date(text);

  if (
    Number.isNaN(
      parsed.getTime(),
    )
  ) {
    return text;
  }

  return new Intl.DateTimeFormat(
    "fr-FR",
    {
      dateStyle: "medium",
      timeStyle: "short",
    },
  ).format(parsed);
}


function formatDateOnly(
  value: unknown,
) {
  const text =
    asString(value);

  if (!text) {
    return "—";
  }

  const parsed =
    new Date(text);

  if (
    Number.isNaN(
      parsed.getTime(),
    )
  ) {
    return text;
  }

  return new Intl.DateTimeFormat(
    "fr-FR",
    {
      dateStyle: "medium",
    },
  ).format(parsed);
}


function formatV1PublicNumber(
  value: unknown,
) {
  const raw =
    asString(value);

  const match =
    /^([A-Z]{3}[0-9]{2})-([0-9]{8})([0-9])$/.exec(
      raw,
    );

  if (!match) {
    return raw;
  }

  return (
    `${match[1]}-${match[2]}-${match[3]}`
  );
}


function categoryLabel(
  value: unknown,
) {
  const key =
    asString(value)
      .toLowerCase();

  const labels:
    Record<string, string> = {
      residential:
        "Résidentielle",
      residential_plus:
        "Résidentielle premium",
      professional:
        "Professionnelle",
      institutional:
        "Institutionnelle",
      custom:
        "Sur mesure",
      digital_only:
        "Numérique uniquement",
    };

  return labels[key]
    ?? asString(value)
    ?? "—";
}


function assignmentStatusLabel(
  value: unknown,
) {
  const key =
    asString(value);

  const labels:
    Record<string, string> = {
      pending:
        "À affecter",
      assigned:
        "Affectée",
      planned:
        "Planifiée",
      completed:
        "Terminée",
      cancelled:
        "Annulée",
    };

  return labels[key]
    ?? key
    ?? "—";
}


function validationStatusLabel(
  value: unknown,
) {
  const key =
    asString(value);

  const labels:
    Record<string, string> = {
      pending:
        "QC à valider",
      validated:
        "Validée",
      uninstalled:
        "Déposée",
    };

  return labels[key]
    ?? key
    ?? "—";
}


function planningStatusLabel(
  value: unknown,
) {
  const key =
    asString(value);

  const labels:
    Record<string, string> = {
      planned:
        "Planifiée",
      in_progress:
        "En cours",
      completed:
        "Terminée",
      cancelled:
        "Annulée",
    };

  return labels[key]
    ?? key
    ?? "—";
}


function isV1Row(
  row: Row,
) {
  return (
    asString(
      row.numbering_version,
    ).toLowerCase()
    === "v1"
  );
}


function looksLikeV1Number(
  value: unknown,
) {
  return /^[A-Z]{3}[0-9]{2}-[0-9]{9}$/.test(
    asString(value),
  );
}


async function loadAllResource(
  accessToken: string,
  resource: string,
  signal?: AbortSignal,
): Promise<LoadedResource> {
  const first =
    await listBackofficeResource(
      accessToken,
      resource,
      {
        page: 1,
        pageSize: 100,
      },
      signal,
    );

  const items = [
    ...first.items,
  ];

  const pageSize =
    Math.max(
      first.page_size,
      1,
    );

  const totalPages =
    Math.max(
      1,
      Math.ceil(
        first.total
        / pageSize,
      ),
    );

  for (
    let page = 2;
    page <= totalPages;
    page += 1
  ) {
    if (signal?.aborted) {
      break;
    }

    const next =
      await listBackofficeResource(
        accessToken,
        resource,
        {
          page,
          pageSize,
        },
        signal,
      );

    items.push(
      ...next.items,
    );
  }

  return {
    items,
    total:
      first.total,
  };
}


function useSupervisorResource(
  resource: string,
) {
  const [
    data,
    setData,
  ] = useState<LoadedResource>({
    items: [],
    total: 0,
  });

  const [
    loading,
    setLoading,
  ] = useState(true);

  const [
    error,
    setError,
  ] = useState("");

  const [
    revision,
    setRevision,
  ] = useState(0);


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
          await loadAllResource(
            token,
            resource,
            controller.signal,
          );

        if (
          controller.signal.aborted
        ) {
          return;
        }

        setData(result);
      }
      catch (loadError) {
        if (
          controller.signal.aborted
        ) {
          return;
        }

        setError(
          loadError instanceof Error
            ? loadError.message
            : "Impossible de charger les données.",
        );
      }
      finally {
        if (
          !controller.signal.aborted
        ) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => {
      controller.abort();
    };
  },[
    resource,
    revision,
  ]);


  return {
    items:
      data.items,
    total:
      data.total,
    loading,
    error,
    refresh: () =>
      setRevision(
        (value) =>
          value + 1,
      ),
  };
}


function useSupervisorActions(
  resource: string,
) {
  const [
    actions,
    setActions,
  ] = useState<
    BackofficeActionDefinition[]
  >([]);

  const [
    error,
    setError,
  ] = useState("");

  const [
    revision,
    setRevision,
  ] = useState(0);


  useEffect(() => {
    const controller =
      new AbortController();

    async function load() {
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
          await getBackofficeActionCatalog(
            token,
            resource,
            controller.signal,
          );

        if (
          controller.signal.aborted
        ) {
          return;
        }

        setActions(
          result.actions,
        );
      }
      catch (loadError) {
        if (
          controller.signal.aborted
        ) {
          return;
        }

        setError(
          loadError instanceof Error
            ? loadError.message
            : "Actions indisponibles.",
        );
      }
    }

    void load();

    return () => {
      controller.abort();
    };
  },[
    resource,
    revision,
  ]);


  return {
    actions,
    error,
    refresh: () =>
      setRevision(
        (value) =>
          value + 1,
      ),
  };
}


function actionsByKeys(
  actions:
    BackofficeActionDefinition[],
  keys: string[],
) {
  const accepted =
    new Set(keys);

  return actions.filter(
    (action) =>
      accepted.has(
        action.key,
      ),
  );
}


function searchRows(
  rows: Row[],
  query: string,
  keys: string[],
) {
  const normalized =
    query.trim()
      .toLowerCase();

  if (!normalized) {
    return rows;
  }

  return rows.filter(
    (row) =>
      keys.some(
        (key) =>
          asString(
            row[key],
          )
            .toLowerCase()
            .includes(
              normalized,
            ),
      ),
  );
}


function RefreshButton({
  onClick,
}: {
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex h-9 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-600 transition hover:bg-slate-50"
    >
      <RefreshCw className="h-3.5 w-3.5" />
      Actualiser
    </button>
  );
}


function SearchBox({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  return (
    <div className="relative w-full">
      <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />

      <input
        value={value}
        onChange={
          (event) =>
            onChange(
              event.target.value,
            )
        }
        placeholder={placeholder}
        className="h-11 w-full rounded-xl border border-slate-200 bg-white pl-10 pr-3 text-sm outline-none transition focus:border-violet-600 focus:ring-2 focus:ring-violet-600/10"
      />
    </div>
  );
}


export function SupervisorDashboardPage() {
  const available =
    useSupervisorResource(
      "supervisor_available_beacons",
    );

  const installations =
    useSupervisorResource(
      "supervisor_installations",
    );

  const planning =
    useSupervisorResource(
      "supervisor_planning",
    );


  const dispatchRows =
    useMemo(
      () =>
        installations.items.filter(
          (row) =>
            asString(
              row.record_kind,
            ) === "dispatch"
            && isV1Row(row),
        ),
      [
        installations.items,
      ],
    );


  const qcRows =
    useMemo(
      () =>
        installations.items.filter(
          (row) =>
            asString(
              row.record_kind,
            ) === "qc"
            && isV1Row(row),
        ),
      [
        installations.items,
      ],
    );


  const pending =
    dispatchRows.filter(
      (row) =>
        asString(
          row.status,
        ) === "pending",
    ).length;

  const assigned =
    dispatchRows.filter(
      (row) =>
        asString(
          row.status,
        ) === "assigned",
    ).length;

  const planned =
    dispatchRows.filter(
      (row) =>
        asString(
          row.status,
        ) === "planned",
    ).length;

  const qcPending =
    qcRows.filter(
      (row) =>
        asString(
          row.validation_status,
        ) === "pending",
    ).length;

  const qcValidated =
    qcRows.filter(
      (row) =>
        asString(
          row.validation_status,
        ) === "validated",
    ).length;

  const now = Date.now();

  const overdueRows =
    dispatchRows
      .filter((row) => {
        const status = asString(row.status);
        const when = Date.parse(asString(row.scheduled_at));

        return (
          (status === "assigned" || status === "planned")
          && !Number.isNaN(when)
          && when < now
        );
      })
      .sort(
        (left, right) =>
          Date.parse(asString(left.scheduled_at))
          - Date.parse(asString(right.scheduled_at)),
      );

  const outsideCount =
    qcRows.filter(
      (row) =>
        asString(row.validation_status) === "pending"
        && asString(row.position_check) === "outside",
    ).length;


  function refreshAll() {
    available.refresh();
    installations.refresh();
    planning.refresh();
  }


  const loading =
    available.loading
    || installations.loading
    || planning.loading;

  const error =
    available.error
    || installations.error
    || planning.error;


  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Supervision · Terrain"
        title="Pilotage des affectations"
        description="Suivez le passage du stock physique reçu vers l’affectation, la planification, l’installation et le contrôle qualité."
        icon={ShieldCheck}
        actions={
          <RefreshButton
            onClick={
              refreshAll
            }
          />
        }
        meta={
          <span className="inline-flex items-center gap-2 rounded-full border border-violet-200 bg-violet-50 px-3 py-1.5 text-xs font-semibold text-violet-800">
            Balises physiques
          </span>
        }
      />

      {loading ? (
        <LoadingState label="Chargement du pilotage…" />
      ) : error ? (
        <ErrorState
          title="Pilotage indisponible"
          description={error}
          onRetry={
            refreshAll
          }
        />
      ) : (
        <>
          <section className="grid gap-3 md:grid-cols-2 xl:grid-cols-6">
            <MetricCard
              label="Balises disponibles"
              value={
                formatNumber(
                  available.items.length,
                )
              }
              detail="Stock reçu par OPS"
              icon={Boxes}
              accent="teal"
            />

            <MetricCard
              label="À affecter"
              value={
                formatNumber(
                  pending,
                )
              }
              detail="Demandes terrain en attente"
              icon={ClipboardList}
              accent="amber"
            />

            <MetricCard
              label="Affectées"
              value={
                formatNumber(
                  assigned,
                )
              }
              detail="À planifier"
              icon={UserRoundCheck}
              accent="violet"
            />

            <MetricCard
              label="Planifiées"
              value={
                formatNumber(
                  planned,
                )
              }
              detail="Terrain programmé"
              icon={CalendarDays}
              accent="brand"
            />

            <MetricCard
              label="QC à valider"
              value={
                formatNumber(
                  qcPending,
                )
              }
              detail={`${formatNumber(
                qcValidated,
              )} déjà validée(s)`}
              icon={ClipboardCheck}
              accent="rose"
            />

            <MetricCard
              label="En retard"
              value={formatNumber(overdueRows.length)}
              detail={
                overdueRows.length > 0
                  ? "Date prévue dépassée"
                  : "Aucune intervention en retard"
              }
              icon={AlertTriangle}
              accent={overdueRows.length > 0 ? "rose" : "teal"}
            />
          </section>

          <SectionCard
            title="Chaîne terrain"
            description="Chaque étape a son écran et son action principale."
            icon={Activity}
          >
            <WorkflowStepper
              steps={[
                {
                  key:
                    "available",
                  label:
                    "Disponible",
                  description:
                    "Balise physique reçue et QC conforme.",
                  state:
                    available.items.length
                      ? "complete"
                      : "upcoming",
                },
                {
                  key:
                    "assignment",
                  label:
                    "Affectation",
                  description:
                    "Demande compatible + agent.",
                  state:
                    pending
                      ? "current"
                      : assigned
                        ? "complete"
                        : "upcoming",
                },
                {
                  key:
                    "planning",
                  label:
                    "Planification",
                  description:
                    "Date et organisation du terrain.",
                  state:
                    assigned
                      ? "current"
                      : planned
                        ? "complete"
                        : "upcoming",
                },
                {
                  key:
                    "installation",
                  label:
                    "Installation",
                  description:
                    "Pose effectuée par l’agent.",
                  state:
                    planned
                      ? "current"
                      : qcRows.length
                        ? "complete"
                        : "upcoming",
                },
                {
                  key:
                    "qc",
                  label:
                    "Contrôle QC",
                  description:
                    "Validation superviseur.",
                  state:
                    qcPending
                      ? "current"
                      : qcValidated
                        ? "complete"
                        : "upcoming",
                },
              ]}
            />
          </SectionCard>

          <section className="grid gap-4 lg:grid-cols-2">
            <SectionCard
              title="À traiter maintenant"
              description="Les actions qui font avancer le flux terrain."
              icon={AlertTriangle}
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <Link
                  href="/supervisor/balises-disponibles"
                  className="rounded-2xl border border-teal-200 bg-teal-50/60 p-4 transition hover:bg-teal-50"
                >
                  <p className="text-xs font-bold uppercase tracking-[0.12em] text-teal-700">
                    Stock prêt terrain
                  </p>
                  <p className="mt-2 text-3xl font-semibold text-slate-950">
                    {formatNumber(
                      available.items.length,
                    )}
                  </p>
                  <p className="mt-2 flex items-center gap-1 text-xs font-semibold text-teal-700">
                    Voir les balises
                    <ArrowRight className="h-3.5 w-3.5" />
                  </p>
                </Link>

                <Link
                  href="/supervisor/affectations"
                  className="rounded-2xl border border-amber-200 bg-amber-50/60 p-4 transition hover:bg-amber-50"
                >
                  <p className="text-xs font-bold uppercase tracking-[0.12em] text-amber-700">
                    Demandes à affecter
                  </p>
                  <p className="mt-2 text-3xl font-semibold text-slate-950">
                    {formatNumber(
                      pending,
                    )}
                  </p>
                  <p className="mt-2 flex items-center gap-1 text-xs font-semibold text-amber-700">
                    Ouvrir les affectations
                    <ArrowRight className="h-3.5 w-3.5" />
                  </p>
                </Link>

                <Link
                  href="/supervisor/planning"
                  className="rounded-2xl border border-violet-200 bg-violet-50/60 p-4 transition hover:bg-violet-50"
                >
                  <p className="text-xs font-bold uppercase tracking-[0.12em] text-violet-700">
                    Affectées à planifier
                  </p>
                  <p className="mt-2 text-3xl font-semibold text-slate-950">
                    {formatNumber(
                      assigned,
                    )}
                  </p>
                  <p className="mt-2 flex items-center gap-1 text-xs font-semibold text-violet-700">
                    Organiser le terrain
                    <ArrowRight className="h-3.5 w-3.5" />
                  </p>
                </Link>

                <Link
                  href="/supervisor/installations"
                  className="rounded-2xl border border-rose-200 bg-rose-50/60 p-4 transition hover:bg-rose-50"
                >
                  <p className="text-xs font-bold uppercase tracking-[0.12em] text-rose-700">
                    QC à valider
                  </p>
                  <p className="mt-2 text-3xl font-semibold text-slate-950">
                    {formatNumber(
                      qcPending,
                    )}
                  </p>
                  <p className="mt-2 flex items-center gap-1 text-xs font-semibold text-rose-700">
                    Contrôler les installations
                    <ArrowRight className="h-3.5 w-3.5" />
                  </p>
                </Link>
              </div>
            </SectionCard>

            <SectionCard
              title="Points d’attention"
              description="Ce qui demande votre décision en priorité."
              icon={ShieldCheck}
            >
              <div className="space-y-3 text-sm">
                {overdueRows.length === 0 && outsideCount === 0 ? (
                  <p className="rounded-xl bg-emerald-50 p-3 font-medium text-emerald-800">
                    Rien d’urgent : aucune intervention en retard, aucune position à vérifier.
                  </p>
                ) : null}

                {overdueRows.length > 0 ? (
                  <div className="rounded-xl border border-rose-200 bg-rose-50/60 p-3">
                    <div className="flex items-center justify-between gap-3">
                      <p className="font-semibold text-rose-800">
                        {formatNumber(overdueRows.length)} intervention{overdueRows.length > 1 ? "s" : ""} en retard
                      </p>

                      <Link href="/supervisor/planning" className="text-xs font-semibold text-rose-700 hover:underline">
                        Replanifier
                      </Link>
                    </div>

                    <ul className="mt-2 space-y-1 text-xs text-slate-700">
                      {overdueRows.slice(0, 5).map((row) => {
                        const days = Math.max(
                          1,
                          Math.floor((now - Date.parse(asString(row.scheduled_at))) / 86400000),
                        );

                        return (
                          <li key={asString(row.id)} className="flex justify-between gap-3">
                            <span className="truncate">
                              <strong>{asString(row.public_number) || "Balise"}</strong>
                              {" · "}
                              {asString(row.agent_name) || asString(row.agent_badge) || "Agent non renseigné"}
                            </span>

                            <span className="shrink-0 text-rose-700">
                              {days} jour{days > 1 ? "s" : ""} de retard
                            </span>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                ) : null}

                {outsideCount > 0 ? (
                  <Link
                    href="/supervisor/installations"
                    className="block rounded-xl border border-amber-200 bg-amber-50/70 p-3 transition hover:bg-amber-50"
                  >
                    <p className="font-semibold text-amber-900">
                      {formatNumber(outsideCount)} pose{outsideCount > 1 ? "s" : ""} hors de la commune attendue
                    </p>
                    <p className="mt-1 text-xs text-amber-800">
                      À vérifier avant validation : la position GPS ne correspond pas à la commune de la commande.
                    </p>
                  </Link>
                ) : null}

                <Link
                  href="/supervisor/agents"
                  className="flex items-center justify-between rounded-xl bg-slate-50 p-3 font-medium text-slate-700 transition hover:bg-slate-100"
                >
                  Charge et production de chaque agent
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            </SectionCard>
          </section>
        </>
      )}
    </div>
  );
}


export function SupervisorAvailableBeaconsPage() {
  const resource =
    useSupervisorResource(
      "supervisor_available_beacons",
    );

  const actionCatalog =
    useSupervisorActions(
      "supervisor_available_beacons",
    );

  const [query, setQuery] =
    useState("");
  const [commune, setCommune] =
    useState("");
  const [category, setCategory] =
    useState("");
  const [selected, setSelected] =
    useState<string[]>([]);
  const [agent, setAgent] =
    useState("");
  const [busy, setBusy] =
    useState(false);
  const [report, setReport] =
    useState<{
      ok: boolean;
      text: string;
    } | null>(null);


  const stock =
    useMemo(
      () =>
        resource.items.filter(
          (row) =>
            isV1Row(row)
            && asString(
              row.status,
            ) === "available",
        ),
      [resource.items],
    );

  const communes =
    useMemo(
      () =>
        Array.from(
          new Set(
            stock.map(
              (row) =>
                asString(
                  row.commune_code_at_issue,
                ),
            ).filter(Boolean),
          ),
        ).sort(),
      [stock],
    );

  const categories =
    useMemo(
      () =>
        Array.from(
          new Set(
            stock.map(
              (row) =>
                asString(row.category),
            ).filter(Boolean),
          ),
        ).sort(),
      [stock],
    );

  const rows =
    useMemo(
      () =>
        searchRows(
          stock.filter(
            (row) =>
              (!commune
                || asString(
                  row.commune_code_at_issue,
                ) === commune)
              && (!category
                || asString(
                  row.category,
                ) === category),
          ),
          query,
          [
            "public_number",
            "commune_code_at_issue",
            "category",
            "lot_code",
            "supplier",
          ],
        ),
      [
        stock,
        commune,
        category,
        query,
      ],
    );

  const rowIds =
    rows.map(
      (row) => asString(row.id),
    );

  const selectedIds =
    selected.filter(
      (id) => rowIds.includes(id),
    );

  const handOver =
    actionsByKeys(
      actionCatalog.actions,
      ["hand_over"],
    )[0];

  const agentOptions =
    handOver?.fields
      ?.find(
        (field) =>
          field.name === "agent_id",
      )?.options ?? [];


  function refreshAll() {
    resource.refresh();
    actionCatalog.refresh();
  }

  function toggle(id: string) {
    setSelected(
      (current) =>
        current.includes(id)
          ? current.filter(
              (item) => item !== id,
            )
          : [...current, id],
    );
  }

  async function confier() {
    if (
      !agent
      || !selectedIds.length
      || busy
    ) {
      return;
    }

    setBusy(true);
    setReport(null);

    try {
      const token =
        await getAccessToken();

      if (!token) {
        throw new Error(
          "Session expirée.",
        );
      }

      const result =
        await executeBackofficeAction(
          token,
          "supervisor_available_beacons",
          "hand_over",
          {
            data: {
              agent_id: agent,
              beacon_ids: selectedIds,
              _origin:
                window.location.origin,
            },
          },
        );

      const done =
        Number(result.done_count ?? 0);
      const failed =
        (result.failed as Array<{
          beacon: string;
          error: string;
        }> | undefined) ?? [];

      setReport({
        ok: failed.length === 0,
        text:
          `${done} balise(s) confiée(s) à l’agent`
          + (failed.length
            ? ` · ${failed.length} refusée(s) : `
              + failed
                .map(
                  (item) =>
                    `${item.beacon} (${item.error})`,
                )
                .join(" | ")
            : ". L’agent les voit dans « Mes tâches »."),
      });
      setSelected([]);
      refreshAll();
    } catch (error) {
      setReport({
        ok: false,
        text:
          error instanceof Error
            ? error.message
            : "Action impossible.",
      });
    } finally {
      setBusy(false);
    }
  }


  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Supervision · Balises"
        title="Confier des balises aux agents"
        description="Cochez les balises en stock, choisissez l’agent, cliquez sur « Confier ». L’agent les voit aussitôt et les pose à l’adresse qu’il détermine sur place. Aucune demande ni commande n’est nécessaire."
        icon={Boxes}
        actions={
          <RefreshButton
            onClick={
              refreshAll
            }
          />
        }
        meta={
          <span className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800">
            {formatNumber(
              stock.length,
            )}
            {" balise(s) en stock"}
          </span>
        }
      />

      <SectionCard
        title="Stock prêt pour le terrain"
        description="Balises reçues et contrôlées par l’équipe OPS."
        icon={PackageCheck}
      >
        <div className="mb-4 grid gap-3 lg:grid-cols-[minmax(0,1fr)_200px_220px]">
          <SearchBox
            value={query}
            onChange={
              setQuery
            }
            placeholder="Rechercher un numéro, un lot…"
          />

          <select
            value={commune}
            onChange={(event) =>
              setCommune(
                event.target.value,
              )
            }
            className="h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm"
          >
            <option value="">
              Toutes les communes
            </option>
            {communes.map(
              (code) => (
                <option
                  key={code}
                  value={code}
                >
                  {code}
                </option>
              ),
            )}
          </select>

          <select
            value={category}
            onChange={(event) =>
              setCategory(
                event.target.value,
              )
            }
            className="h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm"
          >
            <option value="">
              Tous les types
            </option>
            {categories.map(
              (code) => (
                <option
                  key={code}
                  value={code}
                >
                  {categoryLabel(code)}
                </option>
              ),
            )}
          </select>
        </div>

        {rows.length ? (
          <div className="sticky top-2 z-10 mb-3 flex flex-col gap-2 rounded-2xl border border-emerald-200 bg-emerald-50/95 p-3 shadow-sm backdrop-blur sm:flex-row sm:items-center">
            <label className="flex items-center gap-2 text-xs font-semibold text-emerald-900">
              <input
                type="checkbox"
                checked={
                  selectedIds.length > 0
                  && selectedIds.length
                    === rowIds.length
                }
                onChange={(event) =>
                  setSelected(
                    event.target.checked
                      ? rowIds
                      : [],
                  )
                }
              />
              Tout sélectionner ({rowIds.length})
            </label>

            <select
              value={agent}
              onChange={(event) =>
                setAgent(
                  event.target.value,
                )
              }
              className="h-10 min-w-0 flex-1 rounded-xl border border-emerald-200 bg-white px-3 text-sm"
            >
              <option value="">
                Choisir l’agent…
              </option>
              {agentOptions.map(
                (option) => (
                  <option
                    key={option.value}
                    value={option.value}
                  >
                    {option.label}
                  </option>
                ),
              )}
            </select>

            <button
              type="button"
              disabled={
                !agent
                || !selectedIds.length
                || busy
              }
              onClick={() =>
                void confier()
              }
              className="h-10 rounded-xl bg-emerald-700 px-4 text-sm font-semibold text-white transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy
                ? "En cours…"
                : `Confier ${selectedIds.length || ""} balise(s)`}
            </button>
          </div>
        ) : null}

        {report ? (
          <p
            className={[
              "mb-3 rounded-xl border px-3 py-2 text-xs",
              report.ok
                ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                : "border-amber-200 bg-amber-50 text-amber-900",
            ].join(" ")}
          >
            {report.text}
          </p>
        ) : null}

        {resource.loading ? (
          <LoadingState label="Chargement du stock…" />
        ) : resource.error
          || actionCatalog.error ? (
          <ErrorState
            title="Stock indisponible"
            description={
              resource.error
              || actionCatalog.error
            }
            onRetry={
              refreshAll
            }
          />
        ) : rows.length ? (
          <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white">
            {rows.map(
              (row) => {
                const id =
                  asString(row.id);

                return (
                  <li key={id}>
                    <label className="flex cursor-pointer items-center gap-3 px-4 py-3 transition hover:bg-slate-50">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(
                          id,
                        )}
                        onChange={() =>
                          toggle(id)
                        }
                      />
                      <span className="min-w-0 flex-1">
                        <span className="block font-mono text-sm font-semibold text-slate-950">
                          {formatV1PublicNumber(
                            row.public_number,
                          )}
                        </span>
                        <span className="block text-xs text-slate-500">
                          {categoryLabel(
                            row.category,
                          )}
                          {" · "}
                          {asString(
                            row.commune_code_at_issue,
                          )
                          || "—"}
                          {" · lot "}
                          {asString(
                            row.lot_code,
                          )
                          || "—"}
                        </span>
                      </span>
                    </label>
                  </li>
                );
              },
            )}
          </ul>
        ) : (
          <EmptyState
            title="Aucune balise en stock"
            description="Les balises reçues par l’équipe OPS, avec contrôle qualité conforme, apparaîtront ici."
          />
        )}
      </SectionCard>
    </div>
  );
}

export function SupervisorAssignmentsPage() {
  const resource =
    useSupervisorResource(
      "supervisor_installations",
    );

  const actionCatalog =
    useSupervisorActions(
      "supervisor_installations",
    );

  const [
    query,
    setQuery,
  ] = useState("");

  const [
    filter,
    setFilter,
  ] = useState<AssignmentFilter>(
    "all",
  );

  const [selected, setSelected] =
    useState<string[]>([]);
  const [bulkAgent, setBulkAgent] =
    useState("");
  const [bulkBusy, setBulkBusy] =
    useState(false);
  const [bulkReport, setBulkReport] =
    useState<string | null>(null);


  const dispatchRows =
    useMemo(
      () =>
        resource.items.filter(
          (row) =>
            asString(
              row.record_kind,
            ) === "dispatch"
            && isV1Row(row)
            && [
              "pending",
              "assigned",
              "planned",
            ].includes(
              asString(
                row.status,
              ),
            ),
        ),
      [
        resource.items,
      ],
    );


  const rows =
    useMemo(
      () => {
        const filtered =
          filter === "all"
            ? dispatchRows
            : dispatchRows.filter(
                (row) =>
                  asString(
                    row.status,
                  ) === filter,
              );

        return searchRows(
          filtered,
          query,
          [
            "order_ref",
            "customer_name",
            "customer_phone",
            "public_number",
            "commune_code_at_issue",
            "beacon_category",
            "agent_badge",
            "agent_name",
          ],
        );
      },
      [
        dispatchRows,
        filter,
        query,
      ],
    );


  const counts =
    useMemo(
      () => ({
        pending:
          dispatchRows.filter(
            (row) =>
              asString(
                row.status,
              ) === "pending",
          ).length,
        assigned:
          dispatchRows.filter(
            (row) =>
              asString(
                row.status,
              ) === "assigned",
          ).length,
        planned:
          dispatchRows.filter(
            (row) =>
              asString(
                row.status,
              ) === "planned",
          ).length,
      }),
      [
        dispatchRows,
      ],
    );


  function refreshAll() {
    resource.refresh();
    actionCatalog.refresh();
  }

  const agentOptions =
    actionsByKeys(
      actionCatalog.actions,
      ["assign"],
    )[0]?.fields
      ?.find(
        (field) =>
          field.name === "agent_id",
      )?.options ?? [];

  const pendingIds =
    rows
      .filter(
        (row) =>
          asString(row.status)
          === "pending",
      )
      .map(
        (row) => asString(row.id),
      );

  const selectedIds =
    selected.filter(
      (id) =>
        pendingIds.includes(id),
    );

  function toggleSelected(
    id: string,
  ) {
    setSelected(
      (current) =>
        current.includes(id)
          ? current.filter(
              (item) => item !== id,
            )
          : [...current, id],
    );
  }

  async function assignSelected() {
    if (
      !bulkAgent
      || !selectedIds.length
      || bulkBusy
    ) {
      return;
    }

    setBulkBusy(true);
    setBulkReport(null);

    const failures: string[] = [];
    let done = 0;

    try {
      const token =
        await getAccessToken();

      if (!token) {
        throw new Error(
          "Session expirée.",
        );
      }

      for (const id of selectedIds) {
        try {
          await executeBackofficeAction(
            token,
            "supervisor_installations",
            "assign",
            {
              rowId: id,
              data: {
                agent_id: bulkAgent,
                _origin:
                  window.location.origin,
              },
            },
          );
          done += 1;
        } catch (error) {
          const row =
            rows.find(
              (item) =>
                asString(item.id) === id,
            );
          failures.push(
            `${
              asString(row?.order_ref)
              || asString(row?.public_number)
              || id.slice(0, 8)
            } : ${
              error instanceof Error
                ? error.message
                : "échec"
            }`,
          );
        }
      }
    } catch (error) {
      failures.push(
        error instanceof Error
          ? error.message
          : "Erreur inattendue.",
      );
    } finally {
      setBulkBusy(false);
      setSelected([]);
      setBulkReport(
        `${done} affectation(s) réussie(s)`
        + (failures.length
          ? ` · ${failures.length} échec(s) — ${failures.join(" | ")}`
          : "."),
      );
      refreshAll();
    }
  }


  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Supervision · Affectation"
        title="Affectations terrain"
        description="Sélectionnez une ou plusieurs demandes, choisissez l’agent : la balise compatible est attribuée automatiquement. Vous pouvez aussi attribuer sans commande client."
        icon={UserRoundCheck}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <ResourceActionButtons
              resource="supervisor_installations"
              actions={
                actionsByKeys(
                  actionCatalog.actions,
                  [
                    "grant_installation",
                    "grant_batch",
                  ],
                )
              }
              row={null}
              scope="global"
              onComplete={
                refreshAll
              }
            />
            <RefreshButton
              onClick={
                refreshAll
              }
            />
          </div>
        }
      />

      <section className="grid gap-3 md:grid-cols-3">
        <MetricCard
          label="À affecter"
          value={
            formatNumber(
              counts.pending,
            )
          }
          detail="Demande + balise + agent"
          icon={ClipboardList}
          accent="amber"
        />

        <MetricCard
          label="Affectées"
          value={
            formatNumber(
              counts.assigned,
            )
          }
          detail="Prêtes à planifier"
          icon={UserRoundCheck}
          accent="violet"
        />

        <MetricCard
          label="Planifiées"
          value={
            formatNumber(
              counts.planned,
            )
          }
          detail="Interventions programmées"
          icon={CalendarDays}
          accent="brand"
        />
      </section>

      <SectionCard
        title="Demandes terrain"
        description="Une seule action principale est mise en avant selon l’état de la demande."
        icon={ClipboardCheck}
      >
        <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="w-full lg:max-w-xl">
            <SearchBox
              value={query}
              onChange={
                setQuery
              }
              placeholder="Rechercher une commande, un client, une commune ou un agent…"
            />
          </div>

          <div className="flex flex-wrap gap-2">
            {[
              [
                "all",
                "Toutes",
              ],
              [
                "pending",
                "À affecter",
              ],
              [
                "assigned",
                "Affectées",
              ],
              [
                "planned",
                "Planifiées",
              ],
            ].map(
              ([
                key,
                label,
              ]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() =>
                    setFilter(
                      key as AssignmentFilter,
                    )
                  }
                  className={[
                    "rounded-xl border px-3 py-2 text-xs font-semibold transition",
                    filter === key
                      ? "border-violet-700 bg-violet-700 text-white"
                      : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50",
                  ].join(" ")}
                >
                  {label}
                </button>
              ),
            )}
          </div>
        </div>

        {resource.loading ? (
          <LoadingState label="Chargement des affectations…" />
        ) : resource.error
          || actionCatalog.error ? (
          <ErrorState
            title="Affectations indisponibles"
            description={
              resource.error
              || actionCatalog.error
            }
            onRetry={
              refreshAll
            }
          />
        ) : rows.length ? (
          <div className="grid gap-3">
            {pendingIds.length ? (
              <div className="sticky top-2 z-10 flex flex-col gap-2 rounded-2xl border border-violet-200 bg-violet-50/95 p-3 shadow-sm backdrop-blur sm:flex-row sm:items-center">
                <label className="flex items-center gap-2 text-xs font-semibold text-violet-900">
                  <input
                    type="checkbox"
                    checked={
                      selectedIds.length
                      === pendingIds.length
                    }
                    onChange={(event) =>
                      setSelected(
                        event.target.checked
                          ? pendingIds
                          : [],
                      )
                    }
                  />
                  Tout sélectionner ({pendingIds.length})
                </label>

                <select
                  value={bulkAgent}
                  onChange={(event) =>
                    setBulkAgent(
                      event.target.value,
                    )
                  }
                  className="h-10 min-w-0 flex-1 rounded-xl border border-violet-200 bg-white px-3 text-sm"
                >
                  <option value="">
                    Choisir l’agent…
                  </option>
                  {agentOptions.map(
                    (option) => (
                      <option
                        key={option.value}
                        value={option.value}
                      >
                        {option.label}
                      </option>
                    ),
                  )}
                </select>

                <button
                  type="button"
                  disabled={
                    !bulkAgent
                    || !selectedIds.length
                    || bulkBusy
                  }
                  onClick={() =>
                    void assignSelected()
                  }
                  className="h-10 rounded-xl bg-violet-700 px-4 text-sm font-semibold text-white transition hover:bg-violet-800 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {bulkBusy
                    ? "Affectation…"
                    : `Affecter ${selectedIds.length || ""} à l’agent`}
                </button>
              </div>
            ) : null}

            {bulkReport ? (
              <p className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700">
                {bulkReport}
              </p>
            ) : null}

            {rows.map(
              (row) => {
                const status =
                  asString(
                    row.status,
                  );

                const primaryKeys =
                  status === "pending"
                    ? [
                        "assign",
                      ]
                    : status === "assigned"
                      ? [
                          "schedule",
                        ]
                      : [];

                const secondaryKeys =
                  status === "assigned"
                  || status === "planned"
                    ? [
                        "reassign",
                      ]
                    : [];

                return (
                  <article
                    key={
                      asString(
                        row.id,
                      )
                    }
                    className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
                  >
                    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_240px] xl:items-center">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          {status === "pending" ? (
                            <input
                              type="checkbox"
                              aria-label="Sélectionner cette demande"
                              checked={selectedIds.includes(
                                asString(row.id),
                              )}
                              onChange={() =>
                                toggleSelected(
                                  asString(row.id),
                                )
                              }
                            />
                          ) : null}
                          <p className="text-base font-semibold text-slate-950">
                            {asString(
                              row.order_ref,
                            )
                            || "Demande physique"}
                          </p>

                          <StatusBadge
                            status={status}
                            label={
                              assignmentStatusLabel(
                                status,
                              )
                            }
                          />
                        </div>

                        <p className="mt-1 text-sm text-slate-600">
                          {asString(
                            row.customer_name,
                          )
                          || "Client non renseigné"}

                          {asString(
                            row.customer_phone,
                          )
                            ? (
                                <>
                                  {" · "}
                                  {asString(
                                    row.customer_phone,
                                  )}
                                </>
                              )
                            : null}
                        </p>

                        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                              Commune
                            </p>
                            <p className="mt-1 text-sm font-semibold text-slate-800">
                              {asString(
                                row.commune_code_at_issue,
                              )
                              || "—"}
                            </p>
                          </div>

                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                              Type
                            </p>
                            <p className="mt-1 text-sm font-semibold text-slate-800">
                              {categoryLabel(
                                row.beacon_category,
                              )}
                            </p>
                          </div>

                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                              Agent
                            </p>
                            <p className="mt-1 text-sm font-semibold text-slate-800">
                              {asString(
                                row.agent_name,
                              )
                              || asString(
                                row.agent_badge,
                              )
                              || "À choisir"}
                            </p>
                          </div>

                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                              Planification
                            </p>
                            <p className="mt-1 text-sm font-semibold text-slate-800">
                              {formatDate(
                                row.scheduled_at,
                              )}
                            </p>
                          </div>
                        </div>

                        {status !== "pending"
                          && asString(
                            row.public_number,
                          ) ? (
                            <p className="mt-3 text-xs text-slate-500">
                              Balise affectée :
                              {" "}
                              <strong className="text-slate-700">
                                {formatV1PublicNumber(
                                  row.public_number,
                                )}
                              </strong>
                            </p>
                          ) : null}
                      </div>

                      <div className="rounded-2xl border border-violet-200 bg-violet-50 p-4">
                        <p className="text-[10px] font-bold uppercase tracking-[0.14em] text-violet-700">
                          Action suivante
                        </p>

                        <p className="mt-2 text-xs leading-5 text-violet-900">
                          {status === "pending"
                            ? "Choisir une balise reçue disponible et un agent actif."
                            : status === "assigned"
                              ? "Programmer la date d’intervention terrain."
                              : "Intervention planifiée : suivre l’exécution terrain."}
                        </p>

                        {primaryKeys.length ? (
                          <div className="mt-3 [&_button]:w-full [&_button]:border-violet-700 [&_button]:bg-violet-700 [&_button]:px-4 [&_button]:py-3 [&_button]:font-semibold [&_button]:text-white [&_button]:hover:bg-violet-800">
                            <ResourceActionButtons
                              resource="supervisor_installations"
                              actions={
                                actionsByKeys(
                                  actionCatalog.actions,
                                  primaryKeys,
                                )
                              }
                              row={row}
                              scope="row"
                              onComplete={
                                refreshAll
                              }
                            />
                          </div>
                        ) : (
                          <div className="mt-3 rounded-xl border border-violet-200 bg-white px-3 py-2 text-xs font-semibold text-violet-700">
                            Suivi terrain en cours
                          </div>
                        )}

                        {secondaryKeys.length ? (
                          <details className="mt-3">
                            <summary className="cursor-pointer text-xs font-semibold text-violet-800">
                              Autres actions
                            </summary>
                            <div className="mt-2">
                              <ResourceActionButtons
                                resource="supervisor_installations"
                                actions={
                                  actionsByKeys(
                                    actionCatalog.actions,
                                    secondaryKeys,
                                  )
                                }
                                row={row}
                                scope="row"
                                onComplete={
                                  refreshAll
                                }
                              />
                            </div>
                          </details>
                        ) : null}
                      </div>
                    </div>
                  </article>
                );
              },
            )}
          </div>
        ) : (
          <EmptyState
            title="Aucune affectation correspondante"
            description="Les demandes d’installation à traiter apparaîtront ici."
          />
        )}
      </SectionCard>
    </div>
  );
}


export function SupervisorPlanningPage() {
  const resource =
    useSupervisorResource(
      "supervisor_planning",
    );

  const actionCatalog =
    useSupervisorActions(
      "supervisor_planning",
    );

  const [
    query,
    setQuery,
  ] = useState("");


  const rows =
    useMemo(
      () =>
        searchRows(
          resource.items.filter(
            (row) =>
              looksLikeV1Number(
                row.public_number,
              ),
          ),
          query,
          [
            "public_number",
            "agent_badge",
            "agent_name",
            "commune_name",
            "address_hint",
            "status",
          ],
        ),
      [
        query,
        resource.items,
      ],
    );


  const planned =
    rows.filter(
      (row) =>
        asString(
          row.status,
        ) === "planned",
    ).length;

  const inProgress =
    rows.filter(
      (row) =>
        asString(
          row.status,
        ) === "in_progress",
    ).length;


  function refreshAll() {
    resource.refresh();
    actionCatalog.refresh();
  }


  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Supervision · Organisation terrain"
        title="Planification"
        description="Suivez les interventions déjà affectées et leur planification."
        icon={CalendarDays}
        actions={
          <Link
            href="/supervisor/affectations"
            className="inline-flex h-10 items-center gap-2 rounded-xl border border-violet-200 bg-violet-50 px-4 text-sm font-semibold text-violet-800 transition hover:bg-violet-100"
          >
            Voir les affectations
            <ArrowRight className="h-4 w-4" />
          </Link>
        }
      />

      <section className="grid gap-3 md:grid-cols-3">
        <MetricCard
          label="Planifiées"
          value={
            formatNumber(
              planned,
            )
          }
          detail="Interventions programmées"
          icon={CalendarDays}
          accent="brand"
        />

        <MetricCard
          label="En cours"
          value={
            formatNumber(
              inProgress,
            )
          }
          detail="Terrain en exécution"
          icon={Wrench}
          accent="amber"
        />

        <MetricCard
          label="Total suivi"
          value={
            formatNumber(
              rows.length,
            )
          }
          detail="Plannings nouvelle codification"
          icon={ClipboardList}
          accent="violet"
        />
      </section>

      <SectionCard
        title="Agenda terrain"
        description="Les informations techniques restent secondaires ; l’agent, la commune, la date et le statut sont prioritaires."
        icon={CalendarDays}
        actions={
          <RefreshButton
            onClick={
              refreshAll
            }
          />
        }
      >
        <div className="mb-4 max-w-xl">
          <SearchBox
            value={query}
            onChange={
              setQuery
            }
            placeholder="Rechercher un numéro, un agent, une commune ou un statut…"
          />
        </div>

        {resource.loading ? (
          <LoadingState label="Chargement du planning…" />
        ) : resource.error
          || actionCatalog.error ? (
          <ErrorState
            title="Planning indisponible"
            description={
              resource.error
              || actionCatalog.error
            }
            onRetry={
              refreshAll
            }
          />
        ) : rows.length ? (
          <div className="grid gap-3 lg:grid-cols-2">
            {rows.map(
              (row) => (
                <article
                  key={
                    asString(
                      row.id,
                    )
                  }
                  className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="font-semibold text-slate-950">
                        {formatV1PublicNumber(
                          row.public_number,
                        )}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {asString(
                          row.commune_name,
                        )
                        || "Commune non renseignée"}
                      </p>
                    </div>

                    <StatusBadge
                      status={
                        asString(
                          row.status,
                        )
                      }
                      label={
                        planningStatusLabel(
                          row.status,
                        )
                      }
                    />
                  </div>

                  <div className="mt-4 grid gap-3 sm:grid-cols-2">
                    <div className="rounded-xl bg-slate-50 p-3">
                      <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                        Date terrain
                      </p>
                      <p className="mt-1 text-sm font-semibold text-slate-800">
                        {formatDateOnly(
                          row.scheduled_date,
                        )}
                      </p>
                    </div>

                    <div className="rounded-xl bg-slate-50 p-3">
                      <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                        Agent
                      </p>
                      <p className="mt-1 text-sm font-semibold text-slate-800">
                        {asString(
                          row.agent_name,
                        )
                        || asString(
                          row.agent_badge,
                        )
                        || "Non affecté"}
                      </p>
                    </div>
                  </div>

                  {asString(
                    row.address_hint,
                  )
                    || asString(
                      row.notes,
                    ) ? (
                    <div className="mt-3 rounded-xl border border-slate-200 p-3 text-xs leading-5 text-slate-600">
                      {asString(
                        row.address_hint,
                      )
                        ? (
                            <p>
                              <strong>
                                Indication :
                              </strong>
                              {" "}
                              {asString(
                                row.address_hint,
                              )}
                            </p>
                          )
                        : null}

                      {asString(
                        row.notes,
                      )
                        ? (
                            <p className="mt-1">
                              <strong>
                                Notes :
                              </strong>
                              {" "}
                              {asString(
                                row.notes,
                              )}
                            </p>
                          )
                        : null}
                    </div>
                  ) : null}

                  <div className="mt-4 border-t border-slate-100 pt-3">
                    <ResourceActionButtons
                      resource="supervisor_planning"
                      actions={
                        actionsByKeys(
                          actionCatalog.actions,
                          [
                            "update",
                            "delete",
                          ],
                        )
                      }
                      row={row}
                      scope="row"
                      onComplete={
                        refreshAll
                      }
                    />
                  </div>
                </article>
              ),
            )}
          </div>
        ) : (
          <EmptyState
            title="Aucune intervention planifiée"
            description="Affectez d’abord une balise et un agent, puis utilisez Planifier depuis l’écran Affectations."
          />
        )}
      </SectionCard>
    </div>
  );
}


export function SupervisorInstallationsQcPage() {
  const resource =
    useSupervisorResource(
      "supervisor_installations",
    );

  const publications =
    useSupervisorResource(
      "supervisor_publications",
    );

  const [publishingId, setPublishingId] = useState<string | null>(null);
  const [publishError, setPublishError] = useState("");
  const [publishNotice, setPublishNotice] = useState("");

  const actionCatalog =
    useSupervisorActions(
      "supervisor_installations",
    );

  const [
    query,
    setQuery,
  ] = useState("");


  const qcRows =
    useMemo(
      () =>
        resource.items.filter(
          (row) =>
            asString(
              row.record_kind,
            ) === "qc"
            && isV1Row(row),
        ),
      [
        resource.items,
      ],
    );


  const rows =
    useMemo(
      () => {
        // Les poses à vérifier d'abord : hors commune, puis proches de la limite.
        const priority = (row: Record<string, unknown>) =>
          asString(row.validation_status) !== "pending"
            ? 3
            : asString(row.position_check) === "outside"
              ? 0
              : asString(row.position_check) === "near"
                ? 1
                : 2;

        return searchRows(
          qcRows,
          query,
          [
            "public_number",
            "order_ref",
            "agent_badge",
            "agent_name",
            "validation_status",
          ],
        )
          .map((row, index) => ({ row, index }))
          .sort(
            (left, right) =>
              priority(left.row) - priority(right.row)
              || left.index - right.index,
          )
          .map((entry) => entry.row);
      },
      [
        qcRows,
        query,
      ],
    );


  const pending =
    qcRows.filter(
      (row) =>
        asString(
          row.validation_status,
        ) === "pending",
    ).length;

  const validated =
    qcRows.filter(
      (row) =>
        asString(
          row.validation_status,
        ) === "validated",
    ).length;

  const uninstalled =
    qcRows.filter(
      (row) =>
        asString(
          row.validation_status,
        ) === "uninstalled",
    ).length;


  function refreshAll() {
    resource.refresh();
    publications.refresh();
    actionCatalog.refresh();
  }

  async function publishAddress(pendingInstallationId: string) {
    if (publishingId) return;
    if (!window.confirm("Publier cette adresse vérifiée dans la recherche publique ?")) return;

    setPublishingId(pendingInstallationId);
    setPublishError("");
    setPublishNotice("");

    try {
      const token = await getAccessToken();
      if (!token) throw new Error("Session expirée.");

      const result = await publishPhysicalAddress(token, pendingInstallationId);
      if (result.status !== "published") {
        throw new Error("La publication n'a pas été confirmée par le serveur.");
      }
      setPublishNotice("Adresse publiée. Vérifiez ensuite sa recherche publique.");
      refreshAll();
    } catch (error) {
      setPublishError(error instanceof Error ? error.message : "Publication impossible.");
    } finally {
      setPublishingId(null);
    }
  }


  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Supervision · Installation terrain"
        title="Installations & contrôle QC"
        description="Contrôlez les installations réalisées par les agents : photo, position GPS et cohérence avec la commune."
        icon={ClipboardCheck}
        actions={
          <ResourceActionButtons
            resource="supervisor_installations"
            actions={
              actionsByKeys(
                actionCatalog.actions,
                [
                  "draw_qc",
                ],
              )
            }
            row={null}
            scope="global"
            onComplete={
              refreshAll
            }
          />
        }
      />

      <section className="grid gap-3 md:grid-cols-3">
        <MetricCard
          label="QC à valider"
          value={
            formatNumber(
              pending,
            )
          }
          detail="Installations en attente"
          icon={Clock}
          accent="amber"
        />

        <MetricCard
          label="Validées"
          value={
            formatNumber(
              validated,
            )
          }
          detail="Contrôles terminés"
          icon={CheckCircle2}
          accent="teal"
        />

        <MetricCard
          label="Déposées"
          value={
            formatNumber(
              uninstalled,
            )
          }
          detail="Balises retirées"
          icon={Wrench}
          accent="rose"
        />
      </section>

      <SectionCard
        title="Contrôle des installations"
        description="Photo, GPS, précision, agent et décision QC sans afficher les URLs techniques complètes."
        icon={Camera}
        actions={
          <RefreshButton
            onClick={
              refreshAll
            }
          />
        }
      >
        <div className="mb-4 max-w-xl">
          <SearchBox
            value={query}
            onChange={
              setQuery
            }
            placeholder="Rechercher un numéro, une commande, un agent ou un statut QC…"
          />
        </div>

        {resource.loading ? (
          <LoadingState label="Chargement des installations…" />
        ) : resource.error
          || actionCatalog.error ? (
          <ErrorState
            title="Installations indisponibles"
            description={
              resource.error
              || actionCatalog.error
            }
            onRetry={
              refreshAll
            }
          />
        ) : rows.length ? (
          <div className="grid gap-3">
            {rows.map(
              (row) => {
                const validation =
                  asString(
                    row.validation_status,
                  );

                const pendingQc =
                  validation === "pending";

                return (
                  <article
                    key={
                      asString(
                        row.id,
                      )
                    }
                    className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
                  >
                    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_240px] xl:items-center">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="text-base font-semibold text-slate-950">
                            {formatV1PublicNumber(
                              row.public_number,
                            )}
                          </p>

                          <StatusBadge
                            status={validation}
                            label={
                              validationStatusLabel(
                                validation,
                              )
                            }
                          />
                        </div>

                        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                              Agent
                            </p>
                            <p className="mt-1 text-sm font-semibold text-slate-800">
                              {asString(
                                row.agent_name,
                              )
                              || asString(
                                row.agent_badge,
                              )
                              || "—"}
                            </p>
                          </div>

                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                              Installée le
                            </p>
                            <p className="mt-1 text-sm font-semibold text-slate-800">
                              {formatDate(
                                row.installed_at,
                              )}
                            </p>
                          </div>

                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                              GPS
                            </p>
                            <p className="mt-1 text-sm font-semibold text-slate-800">
                              {asString(
                                row.gps_lat,
                              )
                              || "—"}
                              {asString(
                                row.gps_lng,
                              )
                                ? (
                                    <>
                                      {" / "}
                                      {asString(
                                        row.gps_lng,
                                      )}
                                    </>
                                  )
                                : null}
                            </p>
                          </div>

                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                              Précision
                            </p>
                            <p className="mt-1 text-sm font-semibold text-slate-800">
                              {asString(
                                row.accuracy_m,
                              )
                                ? `${asString(
                                    row.accuracy_m,
                                  )} m`
                                : "—"}
                            </p>
                          </div>

                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                              Position / commune
                            </p>
                            {(() => {
                              const check = asString(row.position_check);
                              const distance = Number(asString(row.position_check_distance_m));
                              const gap = Number.isFinite(distance) && distance > 0
                                ? ` · écart ${distance >= 1000 ? `${(distance / 1000).toFixed(1)} km` : `${distance} m`}`
                                : "";
                              if (check === "ok") {
                                return <p className="mt-1 text-sm font-semibold text-emerald-700">Cohérente</p>;
                              }
                              if (check === "near") {
                                return <p className="mt-1 text-sm font-semibold text-amber-700">Proche de la limite{gap}</p>;
                              }
                              if (check === "outside") {
                                return <p className="mt-1 text-sm font-semibold text-red-700">Hors commune{gap} — à vérifier</p>;
                              }
                              return <p className="mt-1 text-sm font-semibold text-slate-500">Non contrôlée</p>;
                            })()}
                          </div>

                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                              Preuve
                            </p>
                            {asString(
                              row.photo_url,
                            ) ? (
                              <a
                                href={
                                  asString(
                                    row.photo_url,
                                  )
                                }
                                target="_blank"
                                rel="noreferrer"
                                className="mt-1 inline-flex items-center gap-1 text-sm font-semibold text-violet-700 hover:underline"
                              >
                                <Camera className="h-3.5 w-3.5" />
                                Voir la photo
                              </a>
                            ) : (
                              <p className="mt-1 text-sm font-semibold text-slate-500">
                                —
                              </p>
                            )}
                          </div>
                        </div>

                        {asString(
                          row.order_ref,
                        ) ? (
                          <p className="mt-3 text-xs text-slate-500">
                            Commande :
                            {" "}
                            <strong className="text-slate-700">
                              {asString(
                                row.order_ref,
                              )}
                            </strong>
                          </p>
                        ) : null}
                      </div>

                      <div className={[
                        "rounded-2xl border p-4",
                        pendingQc
                          ? "border-amber-200 bg-amber-50"
                          : "border-emerald-200 bg-emerald-50",
                      ].join(" ")}
                      >
                        <p className={[
                          "text-[10px] font-bold uppercase tracking-[0.14em]",
                          pendingQc
                            ? "text-amber-700"
                            : "text-emerald-700",
                        ].join(" ")}
                        >
                          Contrôle superviseur
                        </p>

                        {pendingQc ? (
                          <>
                            <p className="mt-2 text-xs leading-5 text-amber-900">
                              Vérifiez la preuve terrain avant de valider ou demander une reprise.
                            </p>

                            <div className="mt-3">
                              <ResourceActionButtons
                                resource="supervisor_installations"
                                actions={
                                  actionsByKeys(
                                    actionCatalog.actions,
                                    [
                                      "validate",
                                      "reject",
                                    ],
                                  )
                                }
                                row={row}
                                scope="row"
                                onComplete={
                                  refreshAll
                                }
                              />
                            </div>
                          </>
                        ) : (
                          <div className="mt-3 rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs font-semibold text-emerald-700">
                            {validationStatusLabel(
                              validation,
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                  </article>
                );
              },
            )}
          </div>
        ) : (
          <EmptyState
            title="Aucune installation à contrôler"
            description="Les installations de la nouvelle codification apparaîtront ici après exécution terrain."
          />
        )}
      </SectionCard>

      <SectionCard
        title="Publication des adresses"
        description="Après validation de la pose : publication explicite des adresses vérifiées."
        icon={ShieldCheck}
        actions={<RefreshButton onClick={refreshAll} />}
      >
        {publishError ? (
          <p role="alert" className="mb-3 text-sm font-semibold text-red-700">{publishError}</p>
        ) : null}
        {publishNotice ? (
          <p role="status" className="mb-3 text-sm font-semibold text-emerald-700">{publishNotice}</p>
        ) : null}
        {publications.loading ? (
          <LoadingState label="Chargement des adresses à publier…" />
        ) : publications.error ? (
          <ErrorState
            title="Publications indisponibles"
            description={publications.error}
            onRetry={refreshAll}
          />
        ) : publications.items.length ? (
          <div className="grid gap-3">
            {publications.items.map((row) => {
              const pendingId = asString(row.id);
              const isPublished = asString(row.visibility) === "public";
              return (
                <article key={pendingId} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4">
                  <div>
                    <p className="font-semibold text-slate-900">
                      {formatV1PublicNumber(row.public_number)}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Commande : {asString(row.order_ref) || "—"}
                    </p>
                    <p className="mt-1 text-xs text-slate-600">
                      {isPublished ? "Adresse publiée" : "Installation validée · adresse privée"}
                    </p>
                  </div>
                  {isPublished ? (
                    <span className="rounded-xl bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-700">
                      Publiée
                    </span>
                  ) : (
                    <button
                      type="button"
                      disabled={Boolean(publishingId)}
                      onClick={() => void publishAddress(pendingId)}
                      className="rounded-xl bg-violet-700 px-4 py-2 text-sm font-semibold text-white hover:bg-violet-800 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {publishingId === pendingId ? "Publication…" : "Publier l’adresse"}
                    </button>
                  )}
                </article>
              );
            })}
          </div>
        ) : (
          <EmptyState
            title="Aucune adresse validée à publier"
            description="Les demandes terminées et vérifiées apparaîtront ici."
          />
        )}
      </SectionCard>
    </div>
  );
}
