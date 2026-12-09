"use client";

import { Crosshair, Navigation2, Repeat2, Volume2, VolumeX, X } from "lucide-react";
import driving from "./viago-driving-c11.module.css";

type GpsSignal = "idle" | "waiting" | "valid" | "imprecise" | "stale" | "invalid";

type Props = {
  /** Distance (m) a parcourir pour rejoindre le debut du trace (depart eloigne). */
  joinGapM?: number | null;
  /** Position GPS precise mais hors du trace : on ne dit pas « recherche du signal ». */
  offRoute?: boolean;
  instruction: string;
  arrow: string;
  turnDistance: string | null;
  distanceQualifier: string | null;
  destination: string;
  following: { arrow: string; title: string } | null;
  speed: number | null;
  /** Limite de vitesse du troncon en cours (km/h), si connue. */
  speedLimit?: number | null;
  /** Limite estimee (type de route) : affichee avec « ~ », sans alerte de depassement. */
  speedLimitEstimated?: boolean;
  /** Numero de sortie du prochain rond-point : dessine un rond-point au lieu de la fleche. */
  roundaboutExit?: number | null;
  gpsSignal: GpsSignal;
  gpsAccuracy: number | null;
  remaining: string;
  remainingLabel: string;
  duration: string;
  durationLabel?: string;
  arrival: string;
  arrivalLabel?: string;
  /** false tant qu'aucune position routiere fiable n'est confirmee (affiche une pastille discrete). */
  confirmed?: boolean;
  roadNotice?: string | null;
  /** true quand l'utilisateur a deplace la carte : affiche le bouton « Recentrer ». */
  showRecenter?: boolean;
  voiceEnabled: boolean;
  canReplayVoice: boolean;
  voiceReplayBusy: boolean;
  onReplayVoice: () => void;
  voiceStatus: string | null;
  voiceError: string | null;
  onToggleVoice: () => void;
  onFollow: () => void;
  onOverview: () => void;
  onStop: () => void;
  onReport?: () => void;
};

/** Presentational-only HUD. Receives real navigation data; never derives a turn or GPS fix. */
export default function ViagoDrivingHud(props: Props) {
  const { instruction, arrow, turnDistance, distanceQualifier, destination, following, speed, speedLimit = null, speedLimitEstimated = false, roundaboutExit = null, gpsSignal,
    gpsAccuracy, remaining, duration, durationLabel, arrival,
    confirmed = true, offRoute = false, joinGapM = null, roadNotice = null, showRecenter = false, voiceEnabled, canReplayVoice, voiceReplayBusy, onReplayVoice,
    voiceError, onToggleVoice, onFollow, onOverview, onStop, onReport } = props;
  const accuracy = gpsAccuracy === null ? "" : ` · ±${Math.round(gpsAccuracy)} m`;
  const searching = !confirmed;
  const signalLabel = gpsSignal === "stale" ? "Signal GPS perdu" : gpsSignal === "imprecise" ? "GPS peu précis" : "Recherche GPS";
  return (
    <section className={driving.shell} style={{ colorScheme: "only light" }} aria-label="Guidage routier Viago">
      <div className={driving.top}>
      {searching ? (
        <header data-pip="pill" className={driving.searchPill} role="status" aria-live="polite">
          <span className={driving.searchDot} aria-hidden="true" />
          <div data-pip="pilltext" className={driving.searchText}>
            <strong>{joinGapM !== null ? `Rejoignez le tracé · ${joinGapM} m` : offRoute ? "Hors itinéraire · recalcul…" : gpsSignal === "valid" && gpsAccuracy !== null && gpsAccuracy <= 25 ? "Position à confirmer…" : "Recherche du signal GPS…"}</strong>
            <span>{destination}{accuracy}</span>
          </div>
        </header>
      ) : (
        <>
          <header data-pip="turn" className={driving.turnCard}>
            <div data-pip="arrow" className={driving.turnArrow} aria-hidden="true">
              {roundaboutExit !== null ? (
                <svg viewBox="0 0 48 48" width="46" height="46" role="img" aria-label={`Rond-point, sortie ${roundaboutExit}`}>
                  <circle cx="24" cy="24" r="15" fill="none" stroke="currentColor" strokeWidth="5" opacity="0.45" />
                  <path d="M24 46 V36" stroke="currentColor" strokeWidth="5" strokeLinecap="round" />
                  <text x="24" y="30" textAnchor="middle" fontSize="19" fontWeight="900" fill="currentColor">{roundaboutExit}</text>
                </svg>
              ) : arrow}
            </div>
            <div className={driving.turnBody} aria-live="polite" aria-atomic="true">
              {turnDistance !== null && <span data-pip="dist" className={driving.turnDistance}>{turnDistance}</span>}
              <strong data-pip="street" className={driving.turnStreet}>{instruction}</strong>
              <span data-pip="hide" className={driving.turnHint}>{distanceQualifier ? `${distanceQualifier} · ` : ""}{destination}</span>
              {voiceError && <span role="alert" className={driving.voiceAlert}>{voiceError}</span>}
            </div>
          </header>
          {following && (
            <div data-pip="hide" className={driving.thenChip} aria-label="Instruction suivante">
              <span>Puis</span><b aria-hidden="true">{following.arrow}</b><span>{following.title}</span>
            </div>
          )}
          {roadNotice && (
            <div data-pip="hide" className={driving.roadChip} role="status"><i aria-hidden="true" />{roadNotice}</div>
          )}
          {gpsSignal !== "valid" && (
            <div data-pip="hide" className={driving.signalChip} role="status"><i aria-hidden="true" />{signalLabel}</div>
          )}
        </>
      )}
      </div>

      <div data-pip="hide" className={driving.controls} aria-label="Contrôles de la carte">
        {onReport && (
          <button type="button" onClick={onReport} className={driving.roundButton} style={{ width: "auto", gap: 6, padding: "0 14px 0 12px", borderRadius: 21 }} aria-label="Signaler un événement sur la route" title="Signaler">
            <span aria-hidden="true" style={{ fontSize: 22, fontWeight: 900, color: "#ffd27a", lineHeight: 1 }}>!</span>
            <span style={{ fontSize: 13, fontWeight: 800 }}>Signaler</span>
          </button>
        )}
        <button type="button" onClick={onToggleVoice}
          className={`${driving.roundButton} ${voiceEnabled ? "" : driving.roundButtonOff}`}
          aria-pressed={voiceEnabled} aria-label={voiceEnabled ? "Désactiver le guidage vocal" : "Activer le guidage vocal"}
          title={voiceEnabled ? "Couper la voix" : "Activer la voix française"}>
          {voiceEnabled ? <Volume2 size={22} aria-hidden="true" /> : <VolumeX size={22} aria-hidden="true" />}
        </button>
        {voiceEnabled && canReplayVoice && (
          <button type="button" onClick={onReplayVoice} className={driving.roundButton}
            aria-label={voiceReplayBusy ? "Répétition vocale en cours" : "Réécouter la dernière instruction confirmée"}
            title="Réécouter la direction">
            <Repeat2 size={21} aria-hidden="true" />
          </button>
        )}
        <button type="button" onClick={onFollow} className={driving.roundButton} aria-label="Recentrer sur ma position"><Crosshair size={22} aria-hidden="true" /></button>
        <button type="button" onClick={onOverview} className={driving.roundButton} aria-label="Afficher le parcours entier"><Navigation2 size={22} aria-hidden="true" /></button>
      </div>

      {speed !== null && (
        <div data-pip="hide" className={driving.speed} aria-label={`Vitesse GPS ${speed} kilomètres par heure`}>
          <span className={driving.speedNumber} style={speedLimit !== null && !speedLimitEstimated && speed > speedLimit + 5 ? { color: "#dc2626" } : undefined}>{speed}</span><span className={driving.speedUnit}>km/h</span>
          {speedLimit !== null && (
            <span aria-label={`${speedLimitEstimated ? "Limite estimée" : "Limite"} ${speedLimit} kilomètres par heure`} title={speedLimitEstimated ? "Limite estimée selon le type de route" : "Limite de vitesse"}
              style={{ marginLeft: 8, display: "inline-flex", alignItems: "center", justifyContent: "center", width: 34, height: 34, borderRadius: "50%", border: speedLimitEstimated ? "4px dashed #f59e0b" : "4px solid #dc2626", background: "#fff", color: "#111", fontWeight: 900, fontSize: 14, lineHeight: 1 }}>
              {speedLimitEstimated ? `~${speedLimit}` : speedLimit}
            </span>
          )}
        </div>
      )}

      {showRecenter && (
        <button type="button" onClick={onFollow} data-pip="hide" className={driving.recenterPill} aria-label="Recentrer sur ma position">
          <Crosshair size={18} aria-hidden="true" /><span>Recentrer</span>
        </button>
      )}

      <footer data-pip="hide" className={driving.dock} aria-label="Informations du trajet">
        <div className={driving.eta}>
          <div className={driving.etaMain}>
            <span className={driving.etaTime}>{duration}</span>
            <span className={driving.etaSub}>{remaining} · {arrival}</span>
          </div>
          <span className={driving.etaNote}>{durationLabel ?? "Estimation"} · hors trafic en direct</span>
        </div>
        <button type="button" className={driving.stopButton} onClick={onStop} aria-label="Arrêter la navigation">
          <X size={20} aria-hidden="true" /><span>Terminer</span>
        </button>
      </footer>
    </section>
  );
}
