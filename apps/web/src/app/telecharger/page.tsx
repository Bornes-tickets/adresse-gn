import type { Metadata } from "next";
import { readFile } from "node:fs/promises";

export const dynamic = "force-dynamic";

// Page de test non listee : elle n'est liee depuis aucun menu et n'est pas indexee.
export const metadata: Metadata = {
  title: "Télécharger Viago",
  robots: { index: false, follow: false },
};

type ApkInfo = { version: string; sha256: string; sizeBytes: number; date: string };

async function readInfo(): Promise<ApkInfo | null> {
  try {
    const raw = JSON.parse(await readFile("/var/lib/viago-downloads/latest.json", "utf8")) as Record<string, unknown>;
    if (
      typeof raw.version !== "string" || !/^\d+\.\d+\.\d+$/.test(raw.version) ||
      typeof raw.sha256 !== "string" || !/^[0-9a-f]{64}$/.test(raw.sha256) ||
      typeof raw.sizeBytes !== "number" || !Number.isFinite(raw.sizeBytes) ||
      typeof raw.date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(raw.date)
    ) return null;
    return { version: raw.version, sha256: raw.sha256, sizeBytes: raw.sizeBytes, date: raw.date };
  } catch {
    return null;
  }
}

export default async function TelechargerPage() {
  const info = await readInfo();
  const mo = info ? (info.sizeBytes / 1_000_000).toFixed(1).replace(".", ",") : null;
  return (
    <main className="mx-auto min-h-screen max-w-xl bg-slate-50 px-5 py-8 text-slate-800">
      <h1 className="text-2xl font-extrabold text-[#0a3d5c]">Télécharger Viago</h1>
      <p className="mt-2 text-sm leading-relaxed">
        Viago est une application de navigation GPS pour la Guinée. Cette version est une <strong>version de test</strong> pour Android : elle peut contenir des erreurs, et vos remarques nous aident à l’améliorer.
      </p>

      {info ? (
        <section className="mt-5 rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200">
          <a href="/telecharger/viago.apk" download
            className="block w-full rounded-full bg-[#12b886] py-3 text-center text-[15px] font-bold text-white shadow-md">
            Télécharger Viago pour Android
          </a>
          <p className="mt-3 text-center text-xs text-slate-500">
            Version {info.version} · {mo} Mo · publiée le {info.date}
          </p>
          <details className="mt-3 text-xs text-slate-500">
            <summary className="cursor-pointer font-semibold">Vérifier le fichier (facultatif)</summary>
            <p className="mt-2 break-all font-mono">SHA-256 : {info.sha256}</p>
          </details>
        </section>
      ) : (
        <section className="mt-5 rounded-2xl bg-amber-50 p-5 text-sm ring-1 ring-amber-300">
          Le téléchargement n’est pas encore ouvert. Revenez bientôt.
        </section>
      )}

      <h2 className="mt-8 text-lg font-bold text-[#0a3d5c]">Comment l’installer</h2>
      <ol className="mt-3 list-decimal space-y-3 pl-5 text-sm leading-relaxed">
        <li>Touchez <strong>Télécharger</strong>, puis ouvrez le fichier <em>viago.apk</em> quand le téléchargement est terminé.</li>
        <li>Android demande d’autoriser l’installation depuis votre navigateur : touchez <strong>Paramètres</strong>, activez <strong>Autoriser depuis cette source</strong>, puis revenez en arrière. C’est normal, l’application ne vient pas du Play Store.</li>
        <li>Touchez <strong>Installer</strong>. Si « Play Protect » signale une application non reconnue, choisissez <strong>Installer quand même</strong>.</li>
        <li>À la première ouverture, lisez et acceptez l’écran d’accueil, puis autorisez la <strong>localisation précise</strong> : sans elle, la navigation ne peut pas fonctionner.</li>
      </ol>

      <h2 className="mt-8 text-lg font-bold text-[#0a3d5c]">Bon à savoir</h2>
      <ul className="mt-3 list-disc space-y-2 pl-5 text-sm leading-relaxed">
        <li>Ne touchez jamais à votre téléphone en conduisant : fixez-le sur un support et laissez la voix vous guider.</li>
        <li>Les améliorations de l’écran et du guidage arrivent toutes seules. Un nouveau fichier n’est nécessaire que de temps en temps (nouveautés du téléphone, comme la voix) : revenez alors sur cette page.</li>
        <li>Vos données : Viago ne conserve ni nom ni trajet. Voir notre <a href="/confidentialite" className="font-semibold text-[#0a6f7e] underline">politique de confidentialité</a>.</li>
      </ul>
    </main>
  );
}
