package it.gestioneturni.tv;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.os.Build;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/** Aggiornamento dell'app TV dalle release GitHub, come il programma PC: controllo, download verificato, installazione confermata dall'utente. */
final class TvUpdater {
    static final String ACTION_INSTALL_STATUS = "it.gestioneturni.tv.INSTALL_STATUS";

    interface Progress { void update(int percent); }

    private TvUpdater() { }

    /** Release piu' recente con un APK della TV piu' nuovo della versione installata, oppure null. */
    static UpdateRules.Asset latest(String currentVersion) throws Exception {
        HttpURLConnection connection = open(UpdateRules.RELEASES_API);
        connection.setRequestProperty("Accept", "application/vnd.github+json");
        String body;
        try (InputStream input = connection.getInputStream()) {
            if (connection.getResponseCode() != 200) throw new IOException("GitHub ha risposto " + connection.getResponseCode());
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            copy(input, buffer, 5L * 1024 * 1024, null, 0);
            body = new String(buffer.toByteArray(), StandardCharsets.UTF_8);
        } finally { connection.disconnect(); }
        JSONArray releases = new JSONArray(body);
        List<UpdateRules.Asset> candidates = new ArrayList<>();
        for (int i = 0; i < releases.length(); i++) {
            JSONObject release = releases.getJSONObject(i);
            if (release.optBoolean("draft") || release.optBoolean("prerelease")) continue;
            JSONArray assets = release.optJSONArray("assets");
            if (assets == null) continue;
            for (int j = 0; j < assets.length(); j++) {
                JSONObject asset = assets.getJSONObject(j);
                String version = UpdateRules.apkVersion(asset.optString("name"));
                if (version == null) continue;
                candidates.add(new UpdateRules.Asset(version, asset.optString("browser_download_url"),
                    asset.optString("digest", null), asset.optLong("size")));
            }
        }
        return UpdateRules.best(candidates, currentVersion);
    }

    /** Scarica l'APK nella cache dell'app e controlla dimensione e SHA-256 dichiarati da GitHub. */
    static File download(Context context, UpdateRules.Asset asset, Progress progress) throws Exception {
        if (!UpdateRules.trustedDownload(asset.url) || !UpdateRules.validDigest(asset.digest))
            throw new IOException("Aggiornamento non verificabile.");
        File target = new File(context.getCacheDir(), "aggiornamento.apk");
        MessageDigest sha = MessageDigest.getInstance("SHA-256");
        HttpURLConnection connection = open(asset.url);
        try (InputStream input = connection.getInputStream(); OutputStream output = new FileOutputStream(target)) {
            if (connection.getResponseCode() != 200) throw new IOException("Download non riuscito (" + connection.getResponseCode() + ")");
            long written = copy(input, output, asset.size, progress, asset.size);
            if (written != asset.size) throw new IOException("Download incompleto.");
        } finally { connection.disconnect(); }
        try (InputStream check = new FileInputStream(target)) {
            byte[] chunk = new byte[64 * 1024];
            for (int read; (read = check.read(chunk)) > 0; ) sha.update(chunk, 0, read);
        }
        StringBuilder hex = new StringBuilder();
        for (byte value : sha.digest()) hex.append(String.format("%02x", value));
        if (!hex.toString().equalsIgnoreCase(asset.digest.substring(7))) {
            target.delete();
            throw new IOException("Verifica SHA-256 non riuscita: aggiornamento scartato.");
        }
        return target;
    }

    /** Avvia l'installazione: Android mostra la conferma sulla TV (esito in ACTION_INSTALL_STATUS). */
    static void install(Context context, File apk) throws IOException {
        PackageInstaller installer = context.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(context.getPackageName());
        int sessionId = installer.createSession(params);
        try (PackageInstaller.Session session = installer.openSession(sessionId)) {
            try (OutputStream output = session.openWrite("app.apk", 0, apk.length()); InputStream input = new FileInputStream(apk)) {
                copy(input, output, apk.length(), null, 0);
                session.fsync(output);
            }
            Intent status = new Intent(ACTION_INSTALL_STATUS).setPackage(context.getPackageName());
            int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            session.commit(PendingIntent.getBroadcast(context, sessionId, status, flags).getIntentSender());
        } catch (IOException | RuntimeException error) {
            installer.abandonSession(sessionId);
            throw error;
        } finally {
            apk.delete();
        }
    }

    private static HttpURLConnection open(String url) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        connection.setConnectTimeout(15000);
        connection.setReadTimeout(30000);
        connection.setInstanceFollowRedirects(true);
        connection.setRequestProperty("User-Agent", "GestioneTurniTV");
        return connection;
    }

    private static long copy(InputStream input, OutputStream output, long limit, Progress progress, long total) throws IOException {
        byte[] chunk = new byte[64 * 1024];
        long written = 0;
        int lastPercent = -1;
        for (int read; (read = input.read(chunk)) > 0; ) {
            written += read;
            if (written > limit) throw new IOException("File piu' grande del previsto.");
            output.write(chunk, 0, read);
            if (progress != null && total > 0) {
                int percent = (int) (written * 100 / total);
                if (percent != lastPercent) { lastPercent = percent; progress.update(percent); }
            }
        }
        return written;
    }
}
