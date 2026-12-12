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
  static synchronized void save(Context c, String origin, String token) throws Exception {
    java.net.URI uri = new java.net.URI(origin);
    if (!"https".equals(uri.getScheme()) || uri.getHost() == null || uri.getUserInfo() != null
        || !origin.equals("https://" + uri.getRawAuthority()))
      throw new Exception("Enter an HTTPS origin without a path");
    if (!origin(c).isEmpty() && !origin(c).equals(origin))
      throw new Exception("Clear app storage before switching servers");
    Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(Cipher.ENCRYPT_MODE, key());
    prefs(c)
        .edit()
        .putString("origin", origin)
        .putString("iv", enc(cipher.getIV()))
        .putString("token", enc(cipher.doFinal(token.getBytes("UTF-8"))))
        .commit();
  }
  static String enc(byte[] b) {
    return Base64.encodeToString(b, Base64.NO_WRAP);
  }
  static synchronized String token(Context c) throws Exception {
    Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(Cipher.DECRYPT_MODE, key(),
        new GCMParameterSpec(128, Base64.decode(prefs(c).getString("iv", ""), 0)));
    return new String(cipher.doFinal(Base64.decode(prefs(c).getString("token", ""), 0)), "UTF-8");
  }
}
