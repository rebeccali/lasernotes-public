package dev.lasernotes;

import android.app.job.*;
import android.content.*;
import java.io.*;
import java.net.*;
import java.nio.file.Files;
import java.nio.file.attribute.FileTime;
import java.util.*;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.net.ssl.HttpsURLConnection;
import org.json.*;

final class Sync {
  static final ExecutorService worker = Executors.newSingleThreadExecutor();
  static final Comparator<File> PHOTO_ORDER =
      Comparator.comparingLong(File::lastModified).thenComparing(File::getName);
  static final String EVENT = "dev.lasernotes.SYNC";
  static File photos(Context c, String id) {
    return new File(new File(c.getFilesDir(), "photos"), id);
  }
  static File[] pendingPhotos(File folder) {
    File[] pending = folder.listFiles((d, name) -> name.startsWith("pending-"));
    if (pending == null) return new File[0];
    Arrays.sort(pending, PHOTO_ORDER);
    return pending;
  }
  static boolean removesCover(File change) {
    return change.getName().startsWith("pending-remove-");
  }
  static void queuePhotoChange(File staged, boolean remove) throws IOException {
    File folder = staged.getParentFile();
    File[] pending = pendingPhotos(folder);
    if (pending.length > 0) {
      long next = pending[pending.length - 1].lastModified() + 1;
      if (staged.lastModified() < next)
        Files.setLastModifiedTime(staged.toPath(), FileTime.fromMillis(next));
    }
    String prefix = remove ? "pending-remove-" : "pending-";
    if (!staged.renameTo(new File(folder, prefix + UUID.randomUUID())))
      throw new IOException("Cannot store photo change");
  }
  static byte[] read(InputStream in, int max) throws IOException {
    try (InputStream source = in; ByteArrayOutputStream out = new ByteArrayOutputStream()) {
      byte[] buf = new byte[8192];
      int n;
      while ((n = source.read(buf)) != -1) {
        if (out.size() + n > max)
          throw new IOException("File too large");
        out.write(buf, 0, n);
      }
      return out.toByteArray();
    }
  }
  static class Failure extends IOException {
    final int code;
    Failure(int code, String msg) {
      super(msg);
      this.code = code;
    }
  }
  static final class CloudflareFailure extends Failure {
    CloudflareFailure(int code, String message) {
      super(code, message);
    }
  }
  static byte[] call(Context c, String path, JSONObject data, int limit) throws Exception {
    String origin, token, account, accessId, accessSecret;
    synchronized (Pair.class) {
      origin = Pair.origin(c);
      token = Pair.read(c, "token");
      account = Pair.prefs(c).getString("account", "owner");
      accessId = Pair.read(c, "accessId");
      accessSecret = Pair.read(c, "accessSecret");
    }
    return call(origin, token, account, accessId, accessSecret, path, data, limit);
  }
  static byte[] call(String origin, String token, String account, String accessId,
      String accessSecret, String path, JSONObject data, int limit) throws Exception {
    HttpsURLConnection conn =
        (HttpsURLConnection) new URL(origin + "/api/" + path).openConnection();
    try {
      conn.setInstanceFollowRedirects(false);
      conn.setConnectTimeout(8000);
      conn.setReadTimeout(15000);
      if (token != null)
        conn.setRequestProperty("Authorization", "Bearer " + token);
      if (account != null)
        conn.setRequestProperty("X-Laser-User", account);
      if (!accessId.isEmpty() && !accessSecret.isEmpty()) {
        conn.setRequestProperty("CF-Access-Client-Id", accessId);
        conn.setRequestProperty("CF-Access-Client-Secret", accessSecret);
      }
      if (data != null) {
        conn.setRequestMethod("POST");
        conn.setDoOutput(true);
        conn.setRequestProperty("Content-Type", "application/json");
        byte[] bytes = data.toString().getBytes("UTF-8");
        conn.setFixedLengthStreamingMode(bytes.length);
        try (OutputStream out = conn.getOutputStream()) {
          out.write(bytes);
        }
      }
      int code = conn.getResponseCode();
      String type = conn.getContentType();
      boolean html = type != null && "text/html".equalsIgnoreCase(type.split(";", 2)[0].trim());
      if ((html && (code == 401 || code == 403)) ||
          (code >= 300 && code < 400 && accessRedirect(conn))) {
        throw new CloudflareFailure(code, "Cloudflare Access refused the app. Check the service token.");
      }
      if (html && code >= 500 && code < 600)
        throw new CloudflareFailure(code, "Server unreachable through Cloudflare (HTTP " + code + ")");
      if (code != 200) {
        String msg = "Server returned " + code;
        InputStream err = conn.getErrorStream();
        if (err != null) {
          try {
            msg = new JSONObject(new String(read(err, 4096), "UTF-8")).optString("error", msg);
          } catch (Exception ignored) {
          }
        }
        throw new Failure(code, msg);
      }
      return read(conn.getInputStream(), limit);
    } finally {
      conn.disconnect();
    }
  }
  private static boolean accessRedirect(HttpsURLConnection conn) {
    String location = conn.getHeaderField("Location");
    if (location == null)
      return false;
    try {
      String host = conn.getURL().toURI().resolve(new URI(location)).getHost();
      return host != null && host.toLowerCase(Locale.ROOT).endsWith(".cloudflareaccess.com");
    } catch (URISyntaxException ignored) {
      return false;
    }
  }
  static String json(Context c, String path, JSONObject obj) throws Exception {
    return new String(call(c, path, obj, 32 * 1024 * 1024), "UTF-8");
  }
  static void schedule(Context c) {
    JobScheduler js = c.getSystemService(JobScheduler.class);
    if (js.getPendingJob(41) == null)
      js.schedule(new JobInfo.Builder(41, new ComponentName(c, SyncJob.class))
                      .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                      .setPeriodic(15 * 60 * 1000L)
                      .build());
  }
  static void start(Context c) {
    if (!Pair.origin(c).isEmpty())
      worker.execute(() -> run(c.getApplicationContext()));
  }
  static boolean run(Context c) {
    if (Pair.origin(c).isEmpty())
      return true;
    String status = "Synced";
    boolean ok = true;
    try {
      for (int attempt = 0; ; attempt++) {
        try {
          syncNotes(c);
          break;
        } catch (Failure failure) {
          if (failure.code != 409 || attempt >= 2)
            throw failure;
        }
      }
      for (JSONObject n : Store.all(c)) {
        if (n.optString("rev").isEmpty())
          continue;
        String id = n.getString("id");
        File[] queued = pendingPhotos(photos(c, id));
        int first = 0;
        for (int i = 0; i < queued.length; i++) {
          if (removesCover(queued[i])) first = i;
        }
        // A deletion supersedes the photo changes queued before it.
        for (int i = 0; i < first; i++) Files.delete(queued[i].toPath());
        SharedPreferences covers = c.getSharedPreferences("covers", Context.MODE_PRIVATE);
        for (int i = first; i < queued.length; i++) {
          File f = queued[i];
          if (removesCover(f)) {
            json(c, "photos/" + id, new JSONObject().put("removeCover", true));
            if (!covers.edit().putString(id, "").commit())
              throw new IOException("Cannot save photo deletion");
            Files.delete(f.toPath());
          } else {
            JSONObject obj =
                new JSONObject().put("data", Pair.enc(read(new FileInputStream(f), Rules.photoBytes)));
            String hash = new JSONObject(json(c, "photos/" + id, obj)).getString("id");
            if (!hash.matches("[a-f0-9]{64}"))
              throw new IOException("Invalid photo identifier");
            File dest = new File(f.getParentFile(), hash);
            if (!f.renameTo(dest))
              throw new IOException("Cannot finalize photo");
            covers.edit().putString(id, hash).apply();
          }
        }
      }
    } catch (Exception e) {
      ok = false;
      status =
          "Sync pending · " + (e.getMessage() == null ? "Connection unavailable" : e.getMessage());
    }
    Pair.prefs(c).edit().putString("status", status).apply();
    Widget.refresh(c);
    c.sendBroadcast(new Intent(EVENT).setPackage(c.getPackageName()));
    return ok;
  }
  static void syncNotes(Context c) throws Exception {
    JSONArray rows = new JSONArray(json(c, "notes", null));
    Map<String, JSONObject> remote = new HashMap<>();
    for (int i = 0; i < rows.length(); i++) {
      JSONObject n = rows.getJSONObject(i);
      String id = n.getString("id");
      if (!UUID.fromString(id).toString().equals(id) || remote.put(id, n) != null)
        throw new IOException("Invalid note identifier");
    }
    List<JSONObject> pending = new ArrayList<>();
    synchronized (Store.class) {
      for (JSONObject local : Store.all(c)) {
        String id = local.getString("id");
        JSONObject server = remote.remove(id);
        if (server == null && !local.optString("rev").isEmpty()) {
          Store.notes(c).edit().remove(id).commit();
          if (!local.optBoolean("mine", true) && UUID.fromString(id).toString().equals(id)) {
            // Do not upload a former collaborator's queued photos on a future re-share.
            File[] cached = photos(c, id).listFiles();
            if (cached != null) for (File photo : cached) photo.delete();
            c.getSharedPreferences("covers", Context.MODE_PRIVATE).edit().remove(id).apply();
          }
          continue;
        }
        if (local.optBoolean("dirty")) {
          if (server != null) {
            Store.rebase(local, server);
            if (Store.same(local, server)) {
              Store.write(c, server);
              continue;
            }
            Store.write(c, local);
          }
          local.remove("base");
          pending.add(local);
        } else if (server != null) {
          if (!local.optString("rev").equals(server.optString("rev"))
              || !Store.sameSharing(local, server))
            Store.write(c, server);
        } else
          Store.notes(c).edit().remove(id).commit();
      }
      for (JSONObject n : remote.values()) Store.write(c, n);
    }
    for (JSONObject sent : pending) {
      JSONObject result = new JSONObject(json(c, "notes", sent));
      synchronized (Store.class) {
        JSONObject latest = Store.get(c, sent.getString("id"));
        if (latest != null && Store.same(latest, sent))
          Store.write(c, result);
        else if (latest != null) {
          Store.put(latest, "rev", result.getString("rev"));
          Store.put(latest, "base", result);
          Store.copySharing(latest, result);
          Store.write(c, latest);
        }
      }
    }
  }
}
