package it.gestioneturni.tv;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.CheckBox;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayInputStream;
import java.io.File;

public class MainActivity extends Activity {
    private final Handler handler = new Handler(Looper.getMainLooper());
    private WebView web;
    private TextView status;
    private Button settings, audio;
    private View focusHolder;
    private boolean audioOn = true;
    // Controllo automatico degli aggiornamenti: poco dopo l'avvio, poi ogni 6 ore.
    private static final long UPDATE_FIRST_CHECK_MS = 60_000L, UPDATE_CHECK_INTERVAL_MS = 6L * 60 * 60 * 1000;
    private boolean updateReady;
    private final Runnable autoUpdate = () -> autoCheckUpdates();
    private final Runnable releaseFocus = () -> { if (focusHolder != null) focusHolder.requestFocus(); };
    private SharedPreferences preferences;
    private String primary = "", backup = "";
    private boolean resumed, pageReady;
    private int failures;
    private boolean automatic = true, connecting;
    private int generation;
    private String activeUrl = "", lastServer = "";
    private final ExecutorService network = Executors.newSingleThreadExecutor();
    private final ExecutorService updates = Executors.newSingleThreadExecutor();
    private BroadcastReceiver installStatus;
    private final Runnable monitor = () -> checkConnection();
    private final Runnable retry = () -> loadDisplay();
    private final Runnable loadTimeout = () -> {
        if (web != null) web.stopLoading();
        failed();
    };

    /** Versione letta dal pacchetto installato (definita solo in build.gradle.kts). */
    private String versionName() {
        try {
            String name = getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            return name == null ? "" : name;
        } catch (Exception error) {
            return "";
        }
    }

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        registerInstallStatus();
        preferences = getSharedPreferences("display", MODE_PRIVATE);
        primary = preferences.getString("primary", "");
        backup = preferences.getString("backup", "");
        automatic = preferences.getBoolean("automatic", true);
        lastServer = preferences.getString("last_server", "");
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(11, 45, 71));
        status = new TextView(this);
        status.setTextColor(Color.WHITE);
        status.setTextSize(24);
        status.setGravity(Gravity.CENTER);
        status.setPadding(48, 32, 48, 32);
        GradientDrawable statusBox = new GradientDrawable();
        statusBox.setColor(Color.argb(220, 11, 45, 71));
        statusBox.setCornerRadius(24);
        status.setBackground(statusBox);
        Button settings = cornerButton("Impostazioni");
        settings.setOnClickListener(v -> options());
        audioOn = preferences.getBoolean("audio", true);
        audio = cornerButton(audioLabel());
        audio.setOnClickListener(v -> {
            audioOn = !audioOn;
            preferences.edit().putBoolean("audio", audioOn).apply();
            audio.setText(audioLabel());
            applyPageTweaks();
        });
        // Nessun pulsante evidenziato finche' non si usa il telecomando.
        focusHolder = root;
        root.setFocusable(true);
        FrameLayout.LayoutParams statusPlace = new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER);
        FrameLayout.LayoutParams settingsPlace = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.START);
        settingsPlace.setMargins(16, 0, 0, 16);
        FrameLayout.LayoutParams audioPlace = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.END);
        audioPlace.setMargins(0, 0, 16, 16);
        try { web = new WebView(this); }
        catch (RuntimeException error) {
            root.addView(status, statusPlace);
            root.addView(settings, settingsPlace);
            this.settings = settings;
            showStatus("Motore web della TV non disponibile. Aggiorna il software della TV e riapri Gestione Turni TV.");
            setContentView(root);
            return;
        }
        WebSettings config = web.getSettings();
        config.setJavaScriptEnabled(true);
        config.setDomStorageEnabled(true);
        config.setAllowFileAccess(false);
        config.setAllowContentAccess(false);
        config.setJavaScriptCanOpenWindowsAutomatically(false);
        config.setSupportMultipleWindows(false);
        config.setMediaPlaybackRequiresUserGesture(false);
        config.setCacheMode(WebSettings.LOAD_NO_CACHE);
        config.setUserAgentString(config.getUserAgentString() + " GestioneTurniTV/" + versionName());
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !LocalAddress.permittedResource(request.getUrl().toString());
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                if (LocalAddress.permittedResource(request.getUrl().toString())) return null;
                return new WebResourceResponse("text/plain", "UTF-8", 403, "Blocked", null,
                    new ByteArrayInputStream(new byte[0]));
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) failed();
            }
            @Override public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse response) {
                if (request.isForMainFrame()) failed();
            }
            @Override public void onPageFinished(WebView view, String url) {
                if (!pageReady) return;
                handler.removeCallbacks(loadTimeout);
                handler.removeCallbacks(retry);
                failures = 0;
                status.setVisibility(View.GONE);
                applyPageTweaks();
            }
        });
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
        root.addView(status, statusPlace);
        root.addView(settings, settingsPlace);
        root.addView(audio, audioPlace);
        this.settings = settings;
        // La pagina non prende il telecomando: le frecce vanno ai pulsanti nativi.
        web.setFocusable(false);
        web.setFocusableInTouchMode(false);
        setContentView(root);
        root.requestFocus();

    }

    /** Pulsante d'angolo: discreto, ben visibile quando selezionato con il telecomando. */
    private Button cornerButton(String text) {
        Button button = new Button(this);
        button.setText(text);
        button.setTextSize(12);
        button.setAllCaps(false);
        button.setTextColor(Color.WHITE);
        button.setPadding(24, 8, 24, 8);
        button.setMinHeight(0);
        button.setMinimumHeight(0);
        GradientDrawable box = new GradientDrawable();
        box.setColor(Color.argb(200, 11, 45, 71));
        box.setCornerRadius(16);
        button.setBackground(box);
        button.setAlpha(0.35f);
        button.setOnFocusChangeListener((v, focused) -> {
            // Con un aggiornamento pronto il pulsante Impostazioni resta ben visibile.
            v.setAlpha(focused || (v == settings && updateReady) ? 1f : 0.35f);
            box.setStroke(focused ? 4 : 0, Color.WHITE);
        });
        return button;
    }

    private String audioLabel() {
        return audioOn ? "Audio attivo" : "Audio disattivato";
    }

    /** Pagina pulita (senza scritte tecniche e pulsante audio web) e suono secondo la scelta salvata. */
    private void applyPageTweaks() {
        if (web == null) return;
        web.evaluateJavascript("(function(){if(!document.getElementById('tvClean')){"
            + "var s=document.createElement('style');s.id='tvClean';"
            + "s.textContent='footer,#audioButton{display:none!important}';document.head.appendChild(s);}"
            + "var a=document.getElementById('turnSound');if(a)a.muted=" + (!audioOn) + ";})()", null);
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        int key = event.getKeyCode();
        boolean arrow = key == KeyEvent.KEYCODE_DPAD_LEFT || key == KeyEvent.KEYCODE_DPAD_RIGHT
            || key == KeyEvent.KEYCODE_DPAD_UP || key == KeyEvent.KEYCODE_DPAD_DOWN
            || key == KeyEvent.KEYCODE_DPAD_CENTER || key == KeyEvent.KEYCODE_ENTER;
        if (arrow && settings != null) {
            handler.removeCallbacks(releaseFocus);
            handler.postDelayed(releaseFocus, 10000);
            if (focusHolder != null && focusHolder.hasFocus() && !settings.hasFocus()
                    && (audio == null || !audio.hasFocus())) {
                // Primo tasto: seleziona un pulsante (destra -> audio, altrimenti impostazioni).
                if (event.getAction() == KeyEvent.ACTION_DOWN) {
                    if (key == KeyEvent.KEYCODE_DPAD_RIGHT && audio != null) audio.requestFocus();
                    else settings.requestFocus();
                }
                return true;
            }
        }
        return super.dispatchKeyEvent(event);
    }

    /** Messaggio al centro dello schermo, visibile solo finche' il display non e' collegato. */
    private void showStatus(String text) {
        status.setText(text);
        status.setVisibility(View.VISIBLE);
    }

    private void immersive() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
    }
    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        immersive();
        if (web != null) { web.onResume(); web.setKeepScreenOn(true); loadDisplay(); }
        handler.postDelayed(autoUpdate, UPDATE_FIRST_CHECK_MS);
    }

    /** Senza finestre (coprirebbero il display): se c'e' una versione nuova lo segnala il pulsante Impostazioni. */
    private void autoCheckUpdates() {
        if (!resumed) return;
        final String current = versionName();
        updates.execute(() -> {
            try {
                UpdateRules.Asset found = TvUpdater.latest(current);
                if (found != null) handler.post(() -> markUpdateReady(found.version));
            } catch (Exception ignored) {
                // Nessuna connessione o GitHub non raggiungibile: si riprova al prossimo controllo.
            }
        });
        handler.postDelayed(autoUpdate, UPDATE_CHECK_INTERVAL_MS);
    }

    private void markUpdateReady(String version) {
        if (settings == null) return;
        updateReady = true;
        settings.setText("Aggiornamento disponibile (" + version + ")");
        settings.setAlpha(1f);
        if (settings.getBackground() instanceof GradientDrawable)
            ((GradientDrawable) settings.getBackground()).setColor(Color.rgb(20, 125, 117));
    }
    @Override protected void onPause() {
        resumed = false;
        generation++;
        connecting = false;
        handler.removeCallbacksAndMessages(null);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (web != null) { web.setKeepScreenOn(false); web.onPause(); }
        super.onPause();
    }
    @Override protected void onDestroy() {
        if (installStatus != null) unregisterReceiver(installStatus);
        updates.shutdownNow();
        handler.removeCallbacksAndMessages(null);
        network.shutdownNow();
        if (web != null) web.destroy();
        super.onDestroy();
    }
    private void failed() {
        if (!resumed) return;
        handler.removeCallbacks(loadTimeout);
        handler.removeCallbacks(monitor);
        pageReady = false;
        failures++;
        handler.post(() -> showStatus("PC non raggiungibile · nuovo tentativo automatico tra 5 secondi"));
        handler.removeCallbacks(retry);
        if (resumed) handler.postDelayed(retry, 5000);
    }
    private void loadDisplay() {
        if (!resumed || web == null || connecting) return;
        handler.removeCallbacks(retry);
        handler.removeCallbacks(monitor);
        handler.removeCallbacks(loadTimeout);
        connecting = true;
        int token = ++generation;
        final boolean auto = automatic;
        final String first = primary, second = backup, last = lastServer;
        showStatus(auto ? "Ricerca automatica del PC dello studio..." : "Connessione al PC...");
        network.execute(() -> {
            final String selected = DiscoveryRules.resolve(auto, ServerDiscovery::discover,
                ServerDiscovery::reachable, last, first, second);
            handler.post(() -> {
                if (!resumed || token != generation) return;
                connecting = false;
                if (selected == null) {
                    showStatus("Nessun PC disponibile. Apri Gestione Turni sul PC: riprovo automaticamente.");
                    handler.postDelayed(retry, 5000);
                    return;
                }
                activeUrl = selected;
                lastServer = selected;
                preferences.edit().putString("last_server", selected).apply();
                pageReady = true;
                showStatus("Collegamento al display dello studio...");
                web.loadUrl(selected);
                handler.removeCallbacks(loadTimeout);
                handler.postDelayed(loadTimeout, 12000);
                handler.postDelayed(monitor, 5000);
            });
        });
    }
    private void checkConnection() {
        if (!resumed || connecting || activeUrl.isEmpty()) return;
        final int token = generation;
        final String address = activeUrl;
        network.execute(() -> {
            boolean alive = ServerDiscovery.reachable(address);
            handler.post(() -> {
                if (!resumed || token != generation) return;
                if (alive) handler.postDelayed(monitor, 5000);
                else { pageReady = false; loadDisplay(); }
            });
        });
    }
    private void showSettings() {
        LinearLayout form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        form.setPadding(32, 16, 32, 16);
        TextView help = new TextView(this);
        help.setText("Il collegamento automatico non richiede indirizzi.\n"
            + "Gli indirizzi manuali sono facoltativi. TV e PC devono essere sulla stessa rete.");
        form.addView(help);
        CheckBox auto = new CheckBox(this);
        auto.setText("Trova automaticamente il PC dello studio");
        auto.setChecked(automatic);
        form.addView(auto);
        EditText first = new EditText(this);
        first.setSingleLine(true);
        first.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        first.setHint("Indirizzo del primo PC");
        first.setText(primary);
        form.addView(first);
        EditText second = new EditText(this);
        second.setSingleLine(true);
        second.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        second.setHint("Secondo PC (facoltativo)");
        second.setText(backup);
        form.addView(second);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Gestione Turni TV " + versionName() + " · collegamento")
            .setView(form).setPositiveButton("Salva e apri", null).setNegativeButton("Annulla", null).create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String next = first.getText().toString().trim().isEmpty() && auto.isChecked() ? "" : LocalAddress.normalise(first.getText().toString());
            String other = second.getText().toString().trim().isEmpty() ? "" : LocalAddress.normalise(second.getText().toString());
            if (next == null) { first.setError("Inserisci un indirizzo IPv4 locale valido (porta 8080)"); return; }
            if (other == null) { second.setError("Indirizzo non valido"); return; }
            generation++; connecting = false;
            automatic = auto.isChecked(); primary = next; backup = other;
            preferences.edit().putString("primary", primary).putString("backup", backup).putBoolean("automatic", automatic).apply();
            failures = 0;
            dialog.dismiss();
            loadDisplay();
            if (web != null) web.requestFocus();
        }));
        dialog.show();
    }
    // ===== Aggiornamenti (come sul PC: Impostazioni > Controlla aggiornamenti) =====

    private void registerInstallStatus() {
        installStatus = new BroadcastReceiver() {
            @Override public void onReceive(Context context, Intent intent) {
                int result = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
                if (result == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                    Intent confirm = intent.getParcelableExtra(Intent.EXTRA_INTENT);
                    if (confirm != null) {
                        confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        try { startActivity(confirm); }
                        catch (RuntimeException error) { message("Aggiornamento", "La TV non ha aperto la conferma di installazione."); }
                    }
                } else if (result != PackageInstaller.STATUS_SUCCESS && result != PackageInstaller.STATUS_FAILURE_ABORTED) {
                    String detail = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
                    message("Aggiornamento non riuscito", "L'app non e' stata aggiornata." + (detail == null ? "" : "\n\n" + detail));
                }
            }
        };
        IntentFilter filter = new IntentFilter(TvUpdater.ACTION_INSTALL_STATUS);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(installStatus, filter, Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(installStatus, filter);
    }

    private void message(String title, String text) {
        if (isFinishing()) return;
        new AlertDialog.Builder(this).setTitle(title).setMessage(text).setPositiveButton("OK", null).show();
    }

    private void checkUpdates() {
        final String current = versionName();
        final AlertDialog wait = new AlertDialog.Builder(this).setTitle("Aggiornamenti")
            .setMessage("Controllo degli aggiornamenti in corso...").show();
        updates.execute(() -> {
            try {
                UpdateRules.Asset found = TvUpdater.latest(current);
                handler.post(() -> {
                    wait.dismiss();
                    if (found == null) { message("Aggiornamenti", "Gestione Turni TV e' gia' aggiornata (versione " + current + ")."); return; }
                    if (isFinishing()) return;
                    new AlertDialog.Builder(this).setTitle("Aggiornamento disponibile")
                        .setMessage("E' disponibile la versione " + found.version + " (installata: " + current + ").\n\n"
                            + "Dopo il download la TV chiedera' di confermare: premere Installa con il telecomando.")
                        .setPositiveButton("Aggiorna", (d, w) -> downloadAndInstall(found))
                        .setNegativeButton("Non ora", null).show();
                });
            } catch (Exception error) {
                handler.post(() -> {
                    wait.dismiss();
                    message("Aggiornamenti", "Impossibile controllare gli aggiornamenti. Verificare che la TV sia collegata a Internet e riprovare.");
                });
            }
        });
    }

    /** Android 8+: l'utente deve permettere a questa app di installare aggiornamenti (una volta sola). */
    private boolean installAllowed() {
        if (Build.VERSION.SDK_INT < 26 || getPackageManager().canRequestPackageInstalls()) return true;
        new AlertDialog.Builder(this).setTitle("Permesso necessario")
            .setMessage("Per aggiornarsi, Gestione Turni TV deve poter installare app.\n\n"
                + "Impostazioni > La mia Fire TV > Opzioni sviluppatore > Installa app sconosciute > Gestione Turni TV: Attivo.\n\n"
                + "Poi tornare qui e scegliere di nuovo Controlla aggiornamenti.")
            .setPositiveButton("Apri impostazioni", (d, w) -> {
                try { startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName()))); }
                catch (RuntimeException error) { message("Permesso necessario", "Aprire manualmente il percorso indicato nelle impostazioni della TV."); }
            })
            .setNegativeButton("Annulla", null).show();
        return false;
    }

    private void downloadAndInstall(UpdateRules.Asset asset) {
        if (!installAllowed()) return;
        final AlertDialog progress = new AlertDialog.Builder(this).setTitle("Aggiornamento " + asset.version)
            .setMessage("Download in corso... 0%").setCancelable(false).show();
        updates.execute(() -> {
            try {
                File apk = TvUpdater.download(this, asset, percent ->
                    handler.post(() -> progress.setMessage("Download in corso... " + percent + "%")));
                TvUpdater.install(this, apk);
                handler.post(progress::dismiss);
            } catch (Exception error) {
                handler.post(() -> {
                    progress.dismiss();
                    message("Aggiornamento non riuscito", "L'app non e' stata modificata. Riprovare piu' tardi.\n\n" + error.getMessage());
                });
            }
        });
    }

    private void options() {
        new AlertDialog.Builder(this).setTitle("Gestione Turni TV " + versionName())
            .setItems(new String[]{"Controlla aggiornamenti", "Collegamento automatico / indirizzi", "Ricarica display", "Esci"}, (dialog, which) -> {
                if (which == 0) checkUpdates();
                else if (which == 1) showSettings();
                else if (which == 2) { failures = 0; loadDisplay(); }
                else finish();
            }).setNegativeButton("Torna al display", null).show();
    }
    @Override public boolean onKeyDown(int key, KeyEvent event) {
        if (key == KeyEvent.KEYCODE_MENU && event.getRepeatCount() == 0) { options(); return true; }
        return super.onKeyDown(key, event);
    }
    @Override public void onBackPressed() { options(); }
}
