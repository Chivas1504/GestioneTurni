package it.gestioneturni.tv;

import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Regole pure per scegliere l'aggiornamento dell'app TV tra le release GitHub (testabili senza Android). */
final class UpdateRules {
    static final String RELEASES_API = "https://api.github.com/repos/Chivas1504/GestioneTurni/releases?per_page=10";
    static final String DOWNLOAD_PREFIX = "https://github.com/Chivas1504/GestioneTurni/releases/download/";
    static final long MAX_APK_BYTES = 50L * 1024 * 1024;
    private static final Pattern APK = Pattern.compile("^GestioneTurniTV-(\\d+\\.\\d+\\.\\d+)\\.apk$");
    private static final Pattern DIGEST = Pattern.compile("^sha256:[0-9a-fA-F]{64}$");

    static final class Asset {
        final String version, url, digest;
        final long size;
        Asset(String version, String url, String digest, long size) {
            this.version = version; this.url = url; this.digest = digest; this.size = size;
        }
    }

    private UpdateRules() { }

    /** Versione dal nome del file allegato alla release, o null se non e' l'APK della TV. */
    static String apkVersion(String name) {
        if (name == null) return null;
        Matcher match = APK.matcher(name);
        return match.matches() ? match.group(1) : null;
    }

    static int compare(String first, String second) {
        String[] a = clean(first).split("\\."), b = clean(second).split("\\.");
        for (int i = 0; i < Math.max(a.length, b.length); i++) {
            int x = i < a.length ? number(a[i]) : 0, y = i < b.length ? number(b[i]) : 0;
            if (x != y) return Integer.compare(x, y);
        }
        return 0;
    }

    static boolean trustedDownload(String url) {
        return url != null && url.startsWith(DOWNLOAD_PREFIX) && !url.contains("..") && !url.contains("?");
    }

    static boolean validDigest(String digest) {
        return digest != null && DIGEST.matcher(digest).matches();
    }

    /** La versione piu' recente e piu' nuova di quella installata, solo se scaricabile e verificabile. */
    static Asset best(List<Asset> candidates, String current) {
        Asset result = null;
        for (Asset asset : candidates) {
            if (asset == null || asset.version == null || compare(asset.version, current) <= 0) continue;
            if (!trustedDownload(asset.url) || !validDigest(asset.digest)) continue;
            if (asset.size <= 0 || asset.size > MAX_APK_BYTES) continue;
            if (result == null || compare(asset.version, result.version) > 0) result = asset;
        }
        return result;
    }

    private static String clean(String version) {
        return version == null ? "0" : version.trim().replaceFirst("^[vV]", "");
    }

    private static int number(String part) {
        Matcher digits = Pattern.compile("^(\\d+)").matcher(part);
        return digits.find() ? Integer.parseInt(digits.group(1)) : 0;
    }
}
