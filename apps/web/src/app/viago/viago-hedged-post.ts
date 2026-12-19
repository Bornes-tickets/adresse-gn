/** Recalcul d'itineraire sur reseau mobile lent : au lieu de couper une requete lente puis d'en refaire une,
 * on garde la premiere en vie et on en lance d'autres (echelonnees). La premiere reponse valide gagne,
 * les autres sont annulees. Une erreur lance tout de suite l'essai suivant (pas d'attente).
 */
export type HedgeOptions = {
  signal: AbortSignal;
  /** Instants (ms) de lancement des essais supplementaires. */
  staggerMs?: number[];
  /** Delai total maximum (ms). */
  deadlineMs?: number;
  fetchImpl?: (url: string, init: RequestInit) => Promise<Response>;
};

export function hedgedPost(url: string, body: string, opt: HedgeOptions): Promise<Response> {
  const stagger = opt.staggerMs ?? [4000, 9000, 15000];
  const max = stagger.length + 1;
  const deadline = opt.deadlineMs ?? 30000;
  const doFetch = opt.fetchImpl ?? ((u: string, i: RequestInit) => fetch(u, i));
  return new Promise<Response>((resolve, reject) => {
    if (opt.signal.aborted) { reject(new Error("annule")); return; }
    const controllers = new Set<AbortController>();
    const timers: ReturnType<typeof setTimeout>[] = [];
    let settled = false;
    let started = 0;
    let failed = 0;
    const onAbort = () => { if (!settled) { cleanup(null); reject(new Error("annule")); } };
    const cleanup = (winner: AbortController | null) => {
      settled = true;
      timers.forEach(clearTimeout);
      opt.signal.removeEventListener("abort", onAbort);
      controllers.forEach((c) => { if (c !== winner) c.abort(); });
    };
    const fail = (error: Error, fatal: boolean) => {
      if (settled) return;
      failed += 1;
      if (fatal || failed >= max) { cleanup(null); reject(error); return; }
      launch();
    };
    const launch = () => {
      if (settled || started >= max) return;
      started += 1;
      const controller = new AbortController();
      controllers.add(controller);
      doFetch(url, {
        method: "POST", cache: "no-store", signal: controller.signal,
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body,
      }).then((response) => {
        if (settled) return;
        if (response.ok) { cleanup(controller); resolve(response); return; }
        // 4xx (sauf limite de debit 429) : inutile de recommencer.
        fail(new Error(`HTTP ${response.status}`), response.status < 500 && response.status !== 429);
      }).catch((error: unknown) => {
        if (!settled) fail(error instanceof Error ? error : new Error("reseau"), false);
      });
    };
    opt.signal.addEventListener("abort", onAbort);
    for (const ms of stagger) timers.push(setTimeout(launch, ms));
    timers.push(setTimeout(() => { if (!settled) { cleanup(null); reject(new Error("delai depasse")); } }, deadline));
    launch();
  });
}
