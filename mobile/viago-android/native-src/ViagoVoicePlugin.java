package gn.adresse.viago.dev;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.os.Build;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.TextToSpeech;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

// VIAGO G1-P5-P1: private, on-device French navigation TTS.
// No cloud connection, microphone access, recording or stored route data.
@CapacitorPlugin(name = "ViagoVoice")
public class ViagoVoicePlugin extends Plugin {
    private TextToSpeech voice;
    private boolean ready = false;
    private boolean failed = false;
    private final List<PluginCall> pending = new ArrayList<>();
    private AudioFocusRequest focusRequest;

    // La musique baisse pendant l'annonce puis remonte (comme Waze / Google Maps).
    private void requestDuck() {
        AudioManager am = (AudioManager) getContext().getSystemService(Context.AUDIO_SERVICE);
        if (am == null) return;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            focusRequest = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
                .setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                .build();
            am.requestAudioFocus(focusRequest);
        } else {
            am.requestAudioFocus(null, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK);
        }
    }

    private void releaseDuck() {
        AudioManager am = (AudioManager) getContext().getSystemService(Context.AUDIO_SERVICE);
        if (am == null) return;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            if (focusRequest != null) am.abandonAudioFocusRequest(focusRequest);
        } else {
            am.abandonAudioFocus(null);
        }
    }

    @PluginMethod
    public void speak(PluginCall call) {
        final String text = call.getString("text", "");
        if (text == null || text.trim().isEmpty() || text.length() > 240) {
            call.reject("Invalid voice announcement");
            return;
        }
        getActivity().runOnUiThread(() -> {
            if (failed) {
                call.reject("Synthese vocale francaise indisponible sur Android.");
                return;
            }
            if (ready) {
                speakNow(call);
                return;
            }
            pending.add(call);
            if (voice != null) return;
            voice = new TextToSpeech(getContext(), status -> getActivity().runOnUiThread(() -> {
                if (status != TextToSpeech.SUCCESS || voice == null) {
                    failPending("Moteur vocal Android indisponible.");
                    return;
                }
                try {
                    int language = voice.setLanguage(Locale.forLanguageTag("fr-FR"));
                    if (language == TextToSpeech.LANG_MISSING_DATA ||
                        language == TextToSpeech.LANG_NOT_SUPPORTED) {
                        failPending("Voix francaise non installee sur ce telephone.");
                        return;
                    }
                    voice.setSpeechRate(0.95f);
                    voice.setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                        .build());
                    voice.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                        @Override public void onStart(String utteranceId) {}
                        @Override public void onDone(String utteranceId) { releaseDuck(); }
                        @Override public void onError(String utteranceId) { releaseDuck(); }
                    });
                    ready = true;
                    List<PluginCall> toPlay = new ArrayList<>(pending);
                    pending.clear();
                    // Keep the most recent announcement; older GPS events are obsolete.
                    for (int i = 0; i < toPlay.size() - 1; i++) toPlay.get(i).resolve();
                    if (!toPlay.isEmpty()) speakNow(toPlay.get(toPlay.size() - 1));
                } catch (Exception error) {
                    failPending("Initialisation vocale Android echouee.");
                }
            }));
        });
    }

    private void speakNow(PluginCall call) {
        String text = call.getString("text", "");
        requestDuck();
        int status = voice.speak(text, TextToSpeech.QUEUE_FLUSH, null, "viago-" + System.nanoTime());
        if (status == TextToSpeech.ERROR) call.reject("Lecture vocale Android echouee.");
        else call.resolve();
    }

    private void failPending(String message) {
        failed = true;
        ready = false;
        for (PluginCall call : pending) call.reject(message);
        pending.clear();
    }

    @PluginMethod
    public void stop(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            for (PluginCall pendingCall : pending) pendingCall.resolve();
            pending.clear();
            if (voice != null) voice.stop();
            releaseDuck();
            call.resolve();
        });
    }

    @Override
    protected void handleOnDestroy() {
        if (voice != null) {
            voice.stop();
            voice.shutdown();
            voice = null;
        }
        ready = false;
        pending.clear();
        super.handleOnDestroy();
    }
}
