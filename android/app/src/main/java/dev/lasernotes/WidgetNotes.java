package dev.lasernotes;

import android.content.*;
import android.view.View;
import android.widget.*;
import java.util.*;
import java.util.regex.*;
import org.json.JSONObject;

public class WidgetNotes extends RemoteViewsService {
    static final int[] LINES = {R.id.line1, R.id.line2, R.id.line3};
    static final int[] BACKGROUNDS = {R.drawable.widget_paper, R.drawable.widget_sage, R.drawable.widget_apricot,
        R.drawable.widget_sky, R.drawable.widget_lilac, R.drawable.widget_rose, R.drawable.widget_butter};
    static List<JSONObject> active(Context c) {
        List<JSONObject> notes = new ArrayList<>();
        for (JSONObject n : Store.all(c)) if (n.optString("state").equals("active")) {
            notes.add(n);
            if (notes.size() == 3) break;
        }
        return notes;
    }
    static long key(JSONObject n) { return UUID.fromString(n.optString("id")).getLeastSignificantBits(); }
    static String clipped(String s) { return s.length() > 120 ? s.substring(0, 119) + "…" : s; }
    static RemoteViews card(Context c, JSONObject n, boolean compact) {
        RemoteViews v = new RemoteViews(c.getPackageName(), compact ? R.layout.widget_note_compact : R.layout.widget_note);
        String id = n.optString("id"), title = n.optString("title");
        int color = Math.max(0, Arrays.asList(Store.COLORS).indexOf(n.optString("color")));
        v.setInt(R.id.note_card, "setBackgroundResource", BACKGROUNDS[color]);
        v.setTextViewText(R.id.note_title, title.isEmpty() ? "Untitled" : clipped(title));
        Intent open = new Intent().putExtra("id", id);
        v.setOnClickFillInIntent(R.id.note_title, open);
        String[] lines = n.optString("body").split("\n", -1);
        int limit = compact ? 1 : LINES.length;
        int used = 0;
        for (int i = 0; i < lines.length && used < limit; i++) {
            String line = lines[i];
            if (line.trim().isEmpty()) continue;
            int view = LINES[used++];
            Matcher task = Format.TASK.matcher(line);
            Intent action = new Intent(open);
            String value;
            if (task.matches()) {
                action.putExtra("index", i).putExtra("updated", n.optLong("updated"));
                value = (task.group(2).equals(" ") ? "☐" : "☑") + (compact ? " " : "  ") + clipped(task.group(3));
            } else value = Format.preview(clipped(line.trim())).toString();
            v.setViewVisibility(view, View.VISIBLE);
            v.setTextViewText(view, value);
            v.setOnClickFillInIntent(view, action);
        }
        while (used < limit) v.setViewVisibility(LINES[used++], View.GONE);
        return v;
    }
    public RemoteViewsFactory onGetViewFactory(Intent intent) {
        final boolean compact = intent.getBooleanExtra("compact", false);
        return new RemoteViewsFactory() {
            List<JSONObject> notes = Collections.emptyList();
            public void onCreate() {}
            public void onDataSetChanged() { notes = active(WidgetNotes.this); }
            public void onDestroy() { notes = Collections.emptyList(); }
            public int getCount() { return notes.size(); }
            public RemoteViews getViewAt(int i) { return i < notes.size() ? card(WidgetNotes.this, notes.get(i), compact) : null; }
            public RemoteViews getLoadingView() { return null; }
            public int getViewTypeCount() { return 1; }
            public long getItemId(int i) { return key(notes.get(i)); }
            public boolean hasStableIds() { return true; }
        };
    }
}
