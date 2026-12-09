package gn.adresse.viago.dev;

import android.Manifest;
import android.app.PictureInPictureParams;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.os.Build;
import android.os.Bundle;
import android.util.Rational;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;
import android.view.WindowManager;
import com.getcapacitor.BridgeActivity;
import android.util.Log;
import android.webkit.WebView;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceError;
import android.webkit.WebResourceResponse;
import com.getcapacitor.BridgeWebViewClient;

public class MainActivity extends BridgeActivity {

    private boolean navigationActive = false;
    private boolean inForeground = false;
    private boolean inPip = false;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(ViagoScreenPlugin.class);
        registerPlugin(ViagoVoicePlugin.class);
        super.onCreate(savedInstanceState);

        // VIAGO P1-R8: temporary, privacy-limited WebView diagnostics.
        if (bridge != null) {
            bridge.setWebViewClient(new BridgeWebViewClient(bridge) {
                @Override
                public void onReceivedHttpError(
                    WebView view,
                    WebResourceRequest request,
                    WebResourceResponse response
                ) {
                    if (request.isForMainFrame()) {
                        Log.e("VIAGO_WEBVIEW",
                            "MAIN_HTTP_STATUS=" + response.getStatusCode()
                            + " PATH=" + request.getUrl().getPath());
                    }
                    super.onReceivedHttpError(view, request, response);
                }

                @Override
                public void onReceivedError(
                    WebView view,
                    WebResourceRequest request,
                    WebResourceError error
                ) {
                    if (request.isForMainFrame()) {
                        Log.e("VIAGO_WEBVIEW",
                            "MAIN_NETWORK_ERROR=" + error.getErrorCode()
                            + " DESCRIPTION=" + error.getDescription());
                    }
                    super.onReceivedError(view, request, error);
                }

                @Override
                public void onPageFinished(WebView view, String url) {
                    Log.i("VIAGO_WEBVIEW",
                        "PAGE_FINISHED_HOST=" +
                        android.net.Uri.parse(url).getHost());
                    super.onPageFinished(view, url);
                }
            });

            // Reload once with the diagnostic client installed.
            bridge.reload();
        }
    }

    void setNavigationActive(boolean active) {
        navigationActive = active;
        updateScreenFlag();
        updateNavService(active);
    }

    // Service de premier plan : GPS + voix continuent ecran eteint / autre appli ouverte.
    private void updateNavService(boolean active) {
        Intent service = new Intent(this, ViagoNavService.class);
        try {
            if (active) {
                if (Build.VERSION.SDK_INT >= 33 &&
                    ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
                        != PackageManager.PERMISSION_GRANTED) {
                    ActivityCompat.requestPermissions(this,
                        new String[] { Manifest.permission.POST_NOTIFICATIONS }, 4107);
                }
                ContextCompat.startForegroundService(this, service);
            } else {
                stopService(service);
            }
        } catch (Exception error) {
            Log.e("VIAGO_NAV", "SERVICE_ERROR=" + error.getClass().getSimpleName());
        }
    }

    // Fenetre flottante (image dans l'image) : la carte et la voix restent au-dessus des autres applications.
    @Override
    protected void onUserLeaveHint() {
        super.onUserLeaveHint();
        if (navigationActive && Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
            getPackageManager().hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)) {
            try {
                enterPictureInPictureMode(new PictureInPictureParams.Builder()
                    .setAspectRatio(new Rational(9, 16)).build());
            } catch (Exception error) {
                Log.e("VIAGO_NAV", "PIP_ERROR=" + error.getClass().getSimpleName());
            }
        }
    }

    @Override
    public void onPictureInPictureModeChanged(boolean isInPictureInPictureMode, Configuration newConfig) {
        super.onPictureInPictureModeChanged(isInPictureInPictureMode, newConfig);
        inPip = isInPictureInPictureMode;
        updateScreenFlag();
        if (bridge != null && bridge.getWebView() != null) {
            bridge.getWebView().evaluateJavascript(
                "document.documentElement.classList.toggle('viago-pip'," + isInPictureInPictureMode + ")", null);
        }
    }

    private void updateScreenFlag() {
        if (navigationActive && (inForeground || inPip)) {
            getWindow().addFlags(
                WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
            );
        } else {
            getWindow().clearFlags(
                WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
            );
        }
    }

    @Override
    public void onResume() {
        super.onResume();
        inForeground = true;
        updateScreenFlag();
    }

    @Override
    public void onDestroy() {
        updateNavService(false);
        super.onDestroy();
    }

    @Override
    public void onPause() {
        inForeground = false;
        updateScreenFlag();
        super.onPause();
    }
}
