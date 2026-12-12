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
    put(n, "dirty", true);
    put(n, "updated", System.currentTimeMillis());
    write(c, n);
  }
  static boolean same(JSONObject a, JSONObject b) {
    for (String k : new String[] {"title", "body", "state", "color", "pinned"})
      if (!a.optString(k).equals(b.optString(k)))
        return false;
    return true;
  }
  static void fork(JSONObject n) {
    put(n, "id", UUID.randomUUID().toString());
    put(n, "rev", "");
    String t = n.optString("title");
    put(n, "title", t.substring(0, Math.min(t.length(), 480)) + " (conflict copy)");
  }
}
