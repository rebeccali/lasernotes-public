package dev.lasernotes;

import android.content.*;
import android.security.keystore.*;
import android.util.Base64;
import java.security.KeyStore;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;

final class Pair {
  static SharedPreferences prefs(Context c) {
    return c.getSharedPreferences("connection", 0);
  }
  static String origin(Context c) {
    return prefs(c).getString("origin", "");
  }
  static SecretKey key() throws Exception {
    KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
    ks.load(null);
    if (ks.containsAlias("laser"))
      return (SecretKey) ks.getKey("laser", null);
    KeyGenerator gen = KeyGenerator.getInstance("AES", "AndroidKeyStore");
    gen.init(new KeyGenParameterSpec
                 .Builder("laser", KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                 .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                 .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                 .build());
    return gen.generateKey();
  }
  static void checkOrigin(String origin) throws Exception {
    java.net.URI uri = new java.net.URI(origin);
    if (!"https".equals(uri.getScheme()) || uri.getHost() == null || uri.getUserInfo() != null
        || !origin.equals("https://" + uri.getRawAuthority()))
      throw new Exception("Enter an HTTPS origin without a path");
  }
  static void checkAccess(String accessId, String accessSecret) throws Exception {
    if (accessId.isEmpty() != accessSecret.isEmpty())
      throw new Exception("Enter both Cloudflare Access fields or leave both blank");
    if (!accessId.matches("[!-~]*") || !accessSecret.matches("[!-~]*"))
      throw new Exception("Enter a valid Cloudflare Access client ID and secret");
  }
  static void checkAddressChange(Context c, String origin, String token) throws Exception {
    if (!origin(c).isEmpty() && !origin(c).equals(origin) && !token.equals(read(c, "token")))
      throw new Exception("Use the same pairing key when changing the address of this notebook");
  }
  static void redeem(Context c, String origin, String invite, String accessId, String accessSecret)
      throws Exception {
    checkOrigin(origin);
    checkAccess(accessId, accessSecret);
    checkAddressChange(c, origin, invite);
    org.json.JSONObject body = new org.json.JSONObject().put("invite", invite);
    byte[] result = Sync.call(origin, null, null, accessId, accessSecret, "redeem", body, 4096);
    String key = new org.json.JSONObject(new String(result, "UTF-8")).getString("key");
    save(c, origin, key, accessId, accessSecret);
  }
  static synchronized void save(Context c, String origin, String token,
      String accessId, String accessSecret) throws Exception {
    checkOrigin(origin);
    checkAccess(accessId, accessSecret);
    checkAddressChange(c, origin, token);
    String account;
    try {
      byte[] raw = Sync.call(origin, token, null, accessId, accessSecret, "users", null, 1024 * 1024);
      account = new org.json.JSONObject(new String(raw, "UTF-8")).getString("me");
    } catch (Sync.Failure failure) {
      if (failure.code != 404) throw failure;
      // Validate the key on an older single-user server.
      Sync.call(origin, token, null, accessId, accessSecret, "notes", null, 32 * 1024 * 1024);
      account = "owner";
    }
    if (!origin(c).isEmpty() && !account.equals(prefs(c).getString("account", "owner")))
      throw new Exception("This device is paired to another user. Use that user’s key.");
    SharedPreferences.Editor edit = prefs(c).edit().putString("origin", origin)
        .putString("account", account);
    encrypt(edit, "token", "iv", token);
    if (accessId.isEmpty()) {
      edit.remove("accessId").remove("accessIdIv").remove("accessSecret").remove("accessSecretIv");
    } else {
      encrypt(edit, "accessId", "accessIdIv", accessId);
      encrypt(edit, "accessSecret", "accessSecretIv", accessSecret);
    }
    if (!edit.commit())
      throw new Exception("Could not save connection settings");
  }
  private static void encrypt(SharedPreferences.Editor edit, String field, String iv, String value)
      throws Exception {
    Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(Cipher.ENCRYPT_MODE, key());
    edit.putString(iv, enc(cipher.getIV()));
    edit.putString(field, enc(cipher.doFinal(value.getBytes("UTF-8"))));
  }
  static String enc(byte[] b) {
    return Base64.encodeToString(b, Base64.NO_WRAP);
  }
  static String read(Context c, String field) throws Exception {
    SharedPreferences settings = prefs(c);
    String encrypted = settings.getString(field, null);
    if (encrypted == null)
      return "";
    String iv = field.equals("token") ? "iv" : field + "Iv";
    Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(Cipher.DECRYPT_MODE, key(),
        new GCMParameterSpec(128, Base64.decode(settings.getString(iv, ""), 0)));
    return new String(cipher.doFinal(Base64.decode(encrypted, 0)), "UTF-8");
  }
}
