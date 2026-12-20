package dev.lasernotes;

import android.app.AlertDialog;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;

final class Sharing {
  static void open(Capture screen, String id) {
    if (Pair.origin(screen).isEmpty()) {
      screen.toast("Connect to a server before sharing");
      return;
    }
    screen.message.setText("Loading people…");
    Sync.worker.execute(() -> {
      try {
        JSONObject directory = new JSONObject(Sync.json(screen, "users", null));
        if (!Sync.run(screen)) throw new Exception("Sync this note before sharing");
        JSONObject note = Store.get(screen, id);
        if (note == null || !note.optBoolean("mine") || note.optString("rev").isEmpty())
          throw new Exception("Only the owner of a synced note can share it");
        JSONArray users = directory.getJSONArray("users");
        JSONArray shared = note.getJSONArray("sharedWith");
        Set<String> selected = new HashSet<>();
        for (int i = 0; i < shared.length(); i++) selected.add(shared.getString(i));
        List<JSONObject> others = new ArrayList<>();
        for (int i = 0; i < users.length(); i++) {
          JSONObject user = users.getJSONObject(i);
          if (!user.getString("id").equals(directory.getString("me"))) others.add(user);
        }
        screen.runOnUiThread(() -> show(screen, id, others, selected));
      } catch (Sync.CloudflareFailure e) {
        screen.runOnUiThread(() -> screen.message.setText(e.getMessage()));
      } catch (Exception e) {
        screen.runOnUiThread(() -> screen.message.setText(
            e instanceof Sync.Failure && ((Sync.Failure) e).code == 404
                ? "Update the server to enable sharing" : "Cannot load people · Check your connection"));
      }
    });
  }

  private static void show(Capture screen, String id, List<JSONObject> users, Set<String> selected) {
    if (screen.isFinishing() || screen.isDestroyed()) return;
    screen.message.setText("Synced");
    if (users.isEmpty()) {
      screen.toast("There are no other users on this server yet");
      return;
    }
    String[] choices = new String[users.size()];
    for (int i = 0; i < users.size(); i++) {
      JSONObject user = users.get(i);
      choices[i] = user.optString("name") + (selected.contains(user.optString("id"))
          ? " · Stop sharing" : " · Share");
    }
    new AlertDialog.Builder(screen)
        .setTitle("Share note and cover for editing")
        .setItems(choices, (dialog, index) -> {
          String user = users.get(index).optString("id");
          boolean enable = !selected.contains(user);
          screen.message.setText("Updating access…");
          Sync.worker.execute(() -> {
            try {
              JSONObject change = new JSONObject().put("user", user).put("enabled", enable);
              JSONObject result = new JSONObject(Sync.json(screen, "shares/" + id, change));
              synchronized (Store.class) {
                JSONObject latest = Store.get(screen, id);
                if (latest != null) {
                  Store.copySharing(latest, result);
                  Store.write(screen, latest);
                }
              }
              screen.runOnUiThread(() -> screen.message.setText(enable ? "Note shared" : "Sharing stopped"));
            } catch (Sync.CloudflareFailure e) {
              screen.runOnUiThread(() -> screen.message.setText(e.getMessage()));
            } catch (Exception e) {
              screen.runOnUiThread(() -> screen.message.setText("Reopen sharing to check access"));
            }
          });
        })
        .setNegativeButton("Cancel", null)
        .show();
  }
}
