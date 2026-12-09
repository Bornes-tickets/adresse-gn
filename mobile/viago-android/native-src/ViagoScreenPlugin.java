package gn.adresse.viago.dev;

import android.app.Activity;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "ViagoScreen")
public class ViagoScreenPlugin extends Plugin {

    @PluginMethod
    public void setNavigationActive(PluginCall call) {
        Boolean active = call.getBoolean("active");

        if (active == null) {
            call.reject("active must be a boolean");
            return;
        }

        Activity activity = getActivity();

        if (!(activity instanceof MainActivity)) {
            call.reject("VIAGO MainActivity unavailable");
            return;
        }

        MainActivity main = (MainActivity) activity;

        main.runOnUiThread(() -> {
            main.setNavigationActive(active);
            call.resolve();
        });
    }
}
