package it.gestioneturni.tv;
import org.junit.Test;
import static org.junit.Assert.*;
import java.util.Arrays;
public class UpdateRulesTest {
    private static final String DIGEST = "sha256:" + "a".repeat(64);
    private static UpdateRules.Asset asset(String version) {
        return new UpdateRules.Asset(version, UpdateRules.DOWNLOAD_PREFIX + "v1.16.0/GestioneTurniTV-" + version + ".apk", DIGEST, 25000);
    }
    @Test public void readsVersionOnlyFromTvApk() {
        assertEquals("1.1.4", UpdateRules.apkVersion("GestioneTurniTV-1.1.4.apk"));
        assertNull(UpdateRules.apkVersion("GestioneTurniTV_FireTV_1.1.4.zip"));
        assertNull(UpdateRules.apkVersion("Setup_GestioneTurni_v1.16.0.exe"));
        assertNull(UpdateRules.apkVersion("GestioneTurniTV-1.1.4.apk.idsig"));
    }
    @Test public void comparesNumericallyNotAsText() {
        assertTrue(UpdateRules.compare("1.1.10", "1.1.9") > 0);
        assertTrue(UpdateRules.compare("1.2.0", "1.1.99") > 0);
        assertEquals(0, UpdateRules.compare("v1.1.3", "1.1.3"));
    }
    @Test public void picksNewestNewerVersion() {
        assertEquals("1.2.0", UpdateRules.best(Arrays.asList(asset("1.1.4"), asset("1.2.0"), asset("1.1.9")), "1.1.3").version);
    }
    @Test public void noUpdateWhenAlreadyCurrentOrNewer() {
        assertNull(UpdateRules.best(Arrays.asList(asset("1.1.3"), asset("1.1.2")), "1.1.3"));
    }
    @Test public void rejectsUnverifiableOrForeignDownloads() {
        UpdateRules.Asset foreign = new UpdateRules.Asset("1.2.0", "https://example.com/GestioneTurniTV-1.2.0.apk", DIGEST, 25000);
        UpdateRules.Asset noDigest = new UpdateRules.Asset("1.2.0", asset("1.2.0").url, null, 25000);
        UpdateRules.Asset huge = new UpdateRules.Asset("1.2.0", asset("1.2.0").url, DIGEST, UpdateRules.MAX_APK_BYTES + 1);
        assertNull(UpdateRules.best(Arrays.asList(foreign, noDigest, huge), "1.1.3"));
        assertFalse(UpdateRules.trustedDownload(UpdateRules.DOWNLOAD_PREFIX + "../x.apk"));
    }
}
