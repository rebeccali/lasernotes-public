package dev.lasernotes;

import android.app.job.*;
import android.content.*;
import java.io.*;
import java.net.*;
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
  static byte[] call(Context c, String path, JSONObject data, int limit) throws Exception {
    HttpsURLConnection conn =
        (HttpsURLConnection) new URL(Pair.origin(c) + "/api/" + path).openConnection();
    try {
      conn.setInstanceFollowRedirects(false);
      conn.setConnectTimeout(8000);
      conn.setReadTimeout(15000);
      conn.setRequestProperty("Authorization", "Bearer " + Pair.token(c));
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
      JSONArray rows = new JSONArray(json(c, "notes", null));
      Map<String, JSONObject> remote = new HashMap<>();
      for (int i = 0; i < rows.length(); i++) {
        JSONObject n = rows.getJSONObject(i);
        remote.put(n.getString("id"), n);
      }
      List<JSONObject> pending = new ArrayList<>();
      synchronized (Store.class) {
        for (JSONObject local : Store.all(c)) {
          String id = local.getString("id");
          JSONObject server = remote.remove(id);
          if (local.optBoolean("dirty")) {
            if (server != null && Store.same(local, server)) {
              Store.write(c, server);
              continue;
            }
            if (!local.optString("rev").equals(server == null ? "" : server.optString("rev"))) {
              Store.fork(local);
              Store.dirty(c, local);
              movePending(c, id, local.getString("id"));
              if (server != null)
                Store.write(c, server);
              else
                Store.notes(c).edit().remove(id).commit();
            }
            pending.add(local);
          } else if (server != null) {
            if (!local.optString("rev").equals(server.optString("rev")))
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
            Store.write(c, latest);
          }
        }
      }
      for (JSONObject n : Store.all(c)) {
        if (n.optString("rev").isEmpty())
          continue;
        String id = n.getString("id");
        File[] queued = photos(c, id).listFiles((d, name) -> name.startsWith("pending-"));
        if (queued != null) {
          Arrays.sort(queued, PHOTO_ORDER);
          for (File f : queued) {
            JSONObject obj =
                new JSONObject().put("data", Pair.enc(read(new FileInputStream(f), Rules.photoBytes)));
            String hash = new JSONObject(json(c, "photos/" + id, obj)).getString("id");
            if (!hash.matches("[a-f0-9]{64}"))
              throw new IOException("Invalid photo identifier");
            File dest = new File(f.getParentFile(), hash);
            if (!f.renameTo(dest))
              throw new IOException("Cannot finalize photo");
            c.getSharedPreferences("covers", Context.MODE_PRIVATE).edit().putString(id, hash).apply();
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
  static void movePending(Context c, String oldId, String newId) throws IOException {
    File[] items = photos(c, oldId).listFiles((d, n) -> n.startsWith("pending-"));
    if (items == null)
      return;
    File dir = photos(c, newId);
    dir.mkdirs();
    for (File f : items)
      if (!f.renameTo(new File(dir, f.getName())))
        throw new IOException("Cannot move queued photo");
  }
}
