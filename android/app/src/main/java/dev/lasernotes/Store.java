package dev.lasernotes;

import android.content.*;
import java.util.*;
import org.json.*;

final class Store {
  static final String[] COLORS = Rules.colors;
  static final int[] PALETTE = Rules.palette;
  static SharedPreferences notes(Context c) {
    return c.getSharedPreferences("notes", 0);
  }
  static JSONObject parse(String s) {
    try {
      return new JSONObject(s);
    } catch (JSONException e) {
      throw new IllegalStateException(e);
    }
  }
  static void put(JSONObject o, String k, Object v) {
    try {
      o.put(k, v);
    } catch (JSONException e) {
      throw new IllegalStateException(e);
    }
  }
  static JSONObject fresh(boolean list) {
    JSONObject n = new JSONObject();
    put(n, "id", UUID.randomUUID().toString());
    put(n, "title", "");
    put(n, "body", list ? "- [ ] " : "");
    put(n, "color", "paper");
    put(n, "state", "active");
    put(n, "pinned", false);
    put(n, "rev", "");
    return n;
  }
  static synchronized JSONObject get(Context c, String id) {
    String raw = notes(c).getString(id, null);
    return raw == null ? null : parse(raw);
  }
  static synchronized List<JSONObject> all(Context c) {
    List<JSONObject> out = new ArrayList<>();
    for (Object raw : notes(c).getAll().values()) out.add(parse((String) raw));
    out.sort((a, b) -> {
      int pin = Boolean.compare(b.optBoolean("pinned"), a.optBoolean("pinned"));
      return pin != 0 ? pin : Long.compare(b.optLong("updated"), a.optLong("updated"));
    });
    return out;
  }
  static synchronized void write(Context c, JSONObject n) {
    if (!notes(c).edit().putString(n.optString("id"), n.toString()).commit())
      throw new IllegalStateException("Local storage full");
  }
  static synchronized void dirty(Context c, JSONObject n) {
    JSONObject previous = get(c, n.optString("id"));
    if (previous != null && !previous.optBoolean("dirty"))
      put(n, "base", previous);
    put(n, "dirty", true);
    put(n, "updated", System.currentTimeMillis());
    write(c, n);
  }
  static final String[] FIELDS = {"title", "body", "state", "color", "pinned"};
  static boolean same(JSONObject a, JSONObject b) {
    for (String k : FIELDS)
      if (!a.optString(k).equals(b.optString(k)))
        return false;
    return true;
  }
  private static final String[] SHARING = {"mine", "ownerName", "sharedWith"};
  static boolean sameSharing(JSONObject local, JSONObject server) {
    for (String field : SHARING)
      if (!local.optString(field).equals(server.optString(field)))
        return false;
    return true;
  }
  static void copySharing(JSONObject local, JSONObject server) {
    for (String field : SHARING)
      put(local, field, server.opt(field));
  }
  // The baseline is local-only. An older installation may have dirty
  // notes without one, in which case the pending edit wins as a whole.
  static void rebase(JSONObject local, JSONObject server) {
    JSONObject base = local.optJSONObject("base");
    if (base != null) {
      for (String field : FIELDS)
        if (local.optString(field).equals(base.optString(field)))
          put(local, field, server.opt(field));
    }
    copySharing(local, server);
    if (!server.optBoolean("mine", true))
      put(local, "state", server.optString("state"));
    put(local, "rev", server.optString("rev"));
    put(local, "base", server);
  }
}
