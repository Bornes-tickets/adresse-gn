"use client";
// Écran d'accueil obligatoire (première ouverture) : informe de la contribution anonyme au trafic.
// L'utilisation de Viago est conditionnée à cette acceptation. Plus tard : à l'inscription / connexion.
import { useState } from "react";
import { AlertTriangle, Gauge, ShieldCheck, MapPinOff } from "lucide-react";

type Props = { onAccept: () => void };

export default function ViagoWelcomeGate({ onAccept }: Props) {
  const [declined, setDeclined] = useState(false);
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="viago-welcome-title"
      className="pointer-events-auto absolute inset-0 z-[1000] flex items-end justify-center bg-[#0a3d5c]/95 p-3 sm:items-center">
      <div className="max-h-full w-full max-w-[460px] overflow-y-auto rounded-3xl bg-white p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom,0px))] text-slate-800 shadow-2xl">
        <h2 id="viago-welcome-title" className="text-xl font-extrabold text-[#0a3d5c]">Bienvenue sur Viago</h2>
        {declined ? (
          <>
            <p className="mt-3 text-sm leading-relaxed">
              Viago fonctionne grâce à la contribution de chaque conducteur : sans elle, l’application ne peut pas être utilisée.
              Vous pouvez fermer l’application, ou revenir en arrière si vous changez d’avis.
            </p>
            <button type="button" onClick={() => setDeclined(false)}
              className="mt-5 w-full rounded-full bg-[#12b886] py-3 text-[15px] font-bold text-white">Revenir en arrière</button>
          </>
        ) : (
          <>
            <p className="mt-2 text-sm leading-relaxed">
              Pour annoncer les bouchons à tous, comme les autres applications de navigation, Viago utilise la vitesse de ceux qui roulent avec lui.
            </p>
            <ul className="mt-4 space-y-3 text-sm leading-snug">
              <li className="flex gap-3"><AlertTriangle className="mt-0.5 size-5 shrink-0 text-amber-500" aria-hidden="true" />
                <span><strong>Sécurité</strong> : ne touchez jamais à votre téléphone en voiture ou à moto en roulant. Fixez-le sur un support et laissez la voix vous guider.</span></li>
              <li className="flex gap-3"><Gauge className="mt-0.5 size-5 shrink-0 text-[#12b886]" aria-hidden="true" />
                <span>En navigation voiture ou moto, Viago mesure la <strong>vitesse sur la route</strong> où vous êtes, pour savoir où ça roule et où ça bouchonne.</span></li>
              <li className="flex gap-3"><ShieldCheck className="mt-0.5 size-5 shrink-0 text-[#12b886]" aria-hidden="true" />
                <span><strong>Anonyme</strong> : aucun nom, aucun identifiant, aucun trajet enregistré. Seule une vitesse moyenne par tronçon de route est conservée.</span></li>
              <li className="flex gap-3"><MapPinOff className="mt-0.5 size-5 shrink-0 text-[#12b886]" aria-hidden="true" />
                <span>Jamais près de votre <strong>départ ni de votre arrivée</strong> (les 300 premiers et derniers mètres sont ignorés). À pied, rien n’est mesuré.</span></li>
            </ul>
            <p className="mt-4 text-xs leading-relaxed text-slate-500">
              En continuant, vous acceptez cette contribution, nécessaire pour utiliser Viago. Détails dans notre{" "}
              <a href="/confidentialite" className="font-semibold text-[#0a6f7e] underline">politique de confidentialité</a>.
            </p>
            <button type="button" onClick={onAccept}
              className="mt-4 w-full rounded-full bg-[#12b886] py-3 text-[15px] font-bold text-white shadow-md">J’accepte et j’utilise Viago</button>
            <button type="button" onClick={() => setDeclined(true)}
              className="mt-2 w-full rounded-full py-2.5 text-sm font-semibold text-slate-500">Je refuse</button>
          </>
        )}
      </div>
    </div>
  );
}
