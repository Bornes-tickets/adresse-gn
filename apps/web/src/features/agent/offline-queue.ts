"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  AgentApiError,
  type AgentCompletePayload,
  completeAgentTask,
} from "@/features/agent/api";

import { getAccessToken } from "@/lib/supabase/browser";

/**
 * File d'attente locale des poses terminées hors connexion.
 *
 * La pose complète (3 mesures GPS, photo, détails) est conservée dans IndexedDB puis envoyée
 * dès que le réseau revient. La clé client (client_uuid) est conservée : un envoi répété ne crée
 * jamais de doublon côté serveur.
 */

const DB_NAME = "adresse-gn-agent";
const STORE = "pending-completions";
const CLIENT_UUID_KEY_PREFIX = "adresse-gn-agent-install-client-uuid:";

export type QueuedCompletion = {
  pendingInstallationId: string;
  beaconNumber: string;
  payload: AgentCompletePayload;
  savedAt: string;
  attempts: number;
  /** "pending" : à envoyer ; "failed" : refusée par le serveur, à signaler au superviseur. */
  status: "pending" | "failed";
  lastError: string | null;
};

type Listener = () => void;
const listeners = new Set<Listener>();
const notify = () => listeners.forEach((listener) => listener());

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") {
      reject(new Error("IndexedDB indisponible"));

      return;
    }

    const request = indexedDB.open(DB_NAME, 1);

    request.onupgradeneeded = () => {
      request.result.createObjectStore(STORE, { keyPath: "pendingInstallationId" });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error("IndexedDB"));
  });
}

async function withStore<T>(
  mode: IDBTransactionMode,
  run: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const db = await openDb();

  try {
    return await new Promise<T>((resolve, reject) => {
      const request = run(db.transaction(STORE, mode).objectStore(STORE));

      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error ?? new Error("IndexedDB"));
    });
  } finally {
    db.close();
  }
}

export async function listQueued(): Promise<QueuedCompletion[]> {
  try {
    const items = await withStore("readonly", (store) => store.getAll() as IDBRequest<QueuedCompletion[]>);

    return items.sort((left, right) => left.savedAt.localeCompare(right.savedAt));
  } catch {
    return [];
  }
}

export async function enqueueCompletion(
  item: Pick<QueuedCompletion, "pendingInstallationId" | "beaconNumber" | "payload">,
): Promise<void> {
  const record: QueuedCompletion = {
    ...item,
    savedAt: new Date().toISOString(),
    attempts: 0,
    status: "pending",
    lastError: null,
  };

  await withStore("readwrite", (store) => store.put(record));
  notify();
}

async function updateQueued(record: QueuedCompletion): Promise<void> {
  await withStore("readwrite", (store) => store.put(record));
}

export async function removeQueued(pendingInstallationId: string): Promise<void> {
  await withStore("readwrite", (store) => store.delete(pendingInstallationId));
  notify();
}

/** Erreurs de transport ou de passerelle : la pose reste en file et sera renvoyée. */
export function isTransientError(error: unknown): boolean {
  return (
    error instanceof AgentApiError &&
    (error.statusCode === 0 || error.statusCode === 502 || error.statusCode === 503 || error.statusCode === 504)
  );
}

let flushing = false;

/**
 * Envoie les poses en attente, une par une. S'arrête au premier problème de réseau ou d'identité.
 * Retourne le nombre de poses envoyées.
 */
export async function flushQueue(): Promise<{ sent: number; authRequired: boolean }> {
  if (flushing || (typeof navigator !== "undefined" && navigator.onLine === false)) {
    return { sent: 0, authRequired: false };
  }

  flushing = true;
  let sent = 0;
  let authRequired = false;

  try {
    const token = await getAccessToken();

    if (!token) {
      return { sent: 0, authRequired: true };
    }

    for (const item of await listQueued()) {
      if (item.status === "failed") {
        continue;
      }

      try {
        await completeAgentTask(item.pendingInstallationId, token, item.payload);
        await removeQueued(item.pendingInstallationId);

        try {
          window.localStorage.removeItem(`${CLIENT_UUID_KEY_PREFIX}${item.pendingInstallationId}`);
        } catch {
          // stockage indisponible : sans conséquence
        }

        sent += 1;
      } catch (error) {
        if (error instanceof AgentApiError && (error.statusCode === 401 || error.statusCode === 403)) {
          authRequired = true;
          break;
        }

        if (isTransientError(error)) {
          await updateQueued({ ...item, attempts: item.attempts + 1, lastError: "Réseau indisponible." });
          break;
        }

        // Refus définitif du serveur (donnée invalide, intervention déjà traitée, etc.).
        await updateQueued({
          ...item,
          attempts: item.attempts + 1,
          status: "failed",
          lastError: error instanceof Error ? error.message : "Pose refusée par le serveur.",
        });
      }
    }
  } finally {
    flushing = false;
    notify();
  }

  return { sent, authRequired };
}

/** Liste des poses en attente + envoi automatique (au chargement, au retour du réseau, toutes les 60 s). */
export function useOfflineQueue(onSent?: (count: number) => void) {
  const [items, setItems] = useState<QueuedCompletion[]>([]);
  const [syncing, setSyncing] = useState(false);
  const onSentRef = useRef(onSent);

  onSentRef.current = onSent;

  const refresh = useCallback(async () => {
    setItems(await listQueued());
  }, []);

  const syncNow = useCallback(async () => {
    setSyncing(true);

    try {
      const result = await flushQueue();

      if (result.sent > 0) {
        onSentRef.current?.(result.sent);
      }
    } finally {
      setSyncing(false);
      await refresh();
    }
  }, [refresh]);

  useEffect(() => {
    void refresh();
    void syncNow();

    listeners.add(refresh as Listener);

    const onOnline = () => void syncNow();
    const timer = window.setInterval(() => void syncNow(), 60000);

    window.addEventListener("online", onOnline);

    return () => {
      listeners.delete(refresh as Listener);
      window.removeEventListener("online", onOnline);
      window.clearInterval(timer);
    };
  }, [refresh, syncNow]);

  return { items, syncing, syncNow };
}
