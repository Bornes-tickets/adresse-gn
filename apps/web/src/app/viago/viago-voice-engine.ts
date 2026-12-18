// VIAGO G1-P5-P1: Android TextToSpeech bridge with browser speech fallback.
// On Android native we intentionally require the installed ViagoVoice plugin.
// An old APK must report unavailable rather than silently pretend speech worked.
// La voix suit la langue du telephone (voir resolveViagoVoice) ; repli sur le francais.
import { Capacitor, registerPlugin } from "@capacitor/core";
import { VOICE_LANGS, type VoiceLang } from "./viago-voice-i18n";

type NativeVoice = {
  speak(options: { text: string; lang?: string }): Promise<void>;
  stop(): Promise<void>;
  /** Absent des anciens APK : l'appel echoue alors et la voix reste en francais. */
  languageAvailable(options: { lang: string }): Promise<{ available: boolean }>;
};
const nativeVoice = registerPlugin<NativeVoice>("ViagoVoice");

export type ViagoVoiceChoice = { lang: VoiceLang; tag: string };
export const FRENCH_VOICE: ViagoVoiceChoice = { lang: "fr", tag: "fr-FR" };

function phoneLocale(): string {
  if (typeof navigator === "undefined") return "fr-FR";
  const list = navigator.languages && navigator.languages.length > 0 ? navigator.languages : [navigator.language];
  return String(list[0] || "fr-FR").replace("_", "-");
}

/** Langue de la voix : celle du telephone si on a ses phrases ET une voix installee, sinon le francais. */
export async function resolveViagoVoice(): Promise<ViagoVoiceChoice> {
  try {
    const tag = phoneLocale();
    const base = tag.split("-")[0].toLowerCase() as VoiceLang;
    if (base === "fr" || !VOICE_LANGS.includes(base)) return FRENCH_VOICE;
    const choice: ViagoVoiceChoice = { lang: base, tag };
    if (typeof window === "undefined") return FRENCH_VOICE;
    if (Capacitor.isNativePlatform()) {
      if (!Capacitor.isPluginAvailable("ViagoVoice")) return FRENCH_VOICE;
      const result = await nativeVoice.languageAvailable({ lang: tag });
      return result.available ? choice : FRENCH_VOICE;
    }
    if (!("speechSynthesis" in window)) return FRENCH_VOICE;
    let voices = window.speechSynthesis.getVoices();
    if (voices.length === 0) {
      await new Promise<void>((resolve) => {
        const done = () => { window.speechSynthesis.removeEventListener("voiceschanged", done); resolve(); };
        window.speechSynthesis.addEventListener("voiceschanged", done);
        window.setTimeout(done, 1500);
      });
      voices = window.speechSynthesis.getVoices();
    }
    if (voices.length === 0) return FRENCH_VOICE;
    return voices.some((voice) => voice.lang.toLowerCase().replace("_", "-").startsWith(base)) ? choice : FRENCH_VOICE;
  } catch {
    return FRENCH_VOICE;
  }
}

export async function speakViagoVoice(text: string, tag: string = "fr-FR"): Promise<void> {
  if (typeof window === "undefined") throw new Error("Audio non disponible sur ce terminal.");
  if (Capacitor.isNativePlatform()) {
    if (!Capacitor.isPluginAvailable("ViagoVoice")) {
      throw new Error("Guidage vocal indisponible : mettez l’application à jour.");
    }
    await nativeVoice.speak({ text, lang: tag });
    return;
  }
  if (!("speechSynthesis" in window) || typeof SpeechSynthesisUtterance === "undefined") {
    throw new Error("Synthèse vocale non disponible dans ce navigateur.");
  }
  const engine = window.speechSynthesis;
  engine.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = tag;
  utterance.rate = 0.95;
  utterance.volume = 1;
  const base = tag.split("-")[0].toLowerCase();
  const wanted = engine.getVoices().find((voice) => voice.lang.toLowerCase().replace("_", "-").startsWith(base));
  if (wanted) utterance.voice = wanted;
  engine.speak(utterance);
}
/** Ancien nom conserve : voix francaise. */
export function speakViagoFrench(text: string): Promise<void> {
  return speakViagoVoice(text, "fr-FR");
}
export async function stopViagoSpeech(): Promise<void> {
  if (typeof window === "undefined") return;
  if (Capacitor.isNativePlatform()) {
    if (Capacitor.isPluginAvailable("ViagoVoice")) await nativeVoice.stop();
  } else if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}
