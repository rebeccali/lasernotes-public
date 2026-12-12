package dev.lasernotes;

import android.app.PendingIntent;
import android.appwidget.*;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.view.View;
import android.widget.RemoteViews;
import org.json.JSONObject;

public class Widget extends AppWidgetProvider {
    static final int FIXED = PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT;
    static final int COMPACT_DP = 110;
    static PendingIntent open(Context c, String key) {
        Intent i = new Intent(c, key.equals("home") ? Main.class : Capture.class)
            .setData(Uri.parse("lasernotes://widget/" + key)).putExtra("list", key.equals("list"));
        return PendingIntent.getActivity(c, 0, i, FIXED);
    }
    static void display(Context c, AppWidgetManager manager, int id) {
        display(c, manager, id, manager.getAppWidgetOptions(id));
    }
    static void display(Context c, AppWidgetManager manager, int id, Bundle opts) {
        int width = opts == null ? 200 : opts.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH, 200);
        boolean compact = width < COMPACT_DP;
        RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget);
        float density = c.getResources().getDisplayMetrics().density;
        int hPad = Math.round((compact ? 3 : 6) * density);
        int vPad = Math.round((compact ? 4 : 6) * density);
        v.setViewPadding(R.id.widget_root, hPad, vPad, hPad, vPad);
        v.setViewVisibility(R.id.home, compact ? View.GONE : View.VISIBLE);
        v.setViewVisibility(R.id.list, width < 155 ? View.GONE : View.VISIBLE);
        v.setOnClickPendingIntent(R.id.home, open(c, "home"));
        v.setOnClickPendingIntent(R.id.create, open(c, "new"));
        v.setOnClickPendingIntent(R.id.list, open(c, "list"));
        Intent action = new Intent(c, WidgetAction.class).setData(Uri.parse("lasernotes://action/" + id));
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
        v.setPendingIntentTemplate(R.id.collection, PendingIntent.getActivity(c, id, action, flags));
        if (Build.VERSION.SDK_INT >= 31) {
            RemoteViews.RemoteCollectionItems.Builder rows = new RemoteViews.RemoteCollectionItems.Builder()
                .setHasStableIds(true).setViewTypeCount(1);
            for (JSONObject n : WidgetNotes.active(c))
                rows.addItem(WidgetNotes.key(n), WidgetNotes.card(c, n, compact));
            v.setRemoteAdapter(R.id.collection, rows.build());
        } else {
            Intent source = new Intent(c, WidgetNotes.class)
                .setData(Uri.parse("lasernotes://collection/" + id + "/" + (compact ? "c" : "w")))
                .putExtra("compact", compact);
            v.setRemoteAdapter(R.id.collection, source);
        }
        v.setEmptyView(R.id.collection, R.id.empty);
        manager.updateAppWidget(id, v);
        if (Build.VERSION.SDK_INT < 31) manager.notifyAppWidgetViewDataChanged(id, R.id.collection);
    }
    static void refresh(Context c) {
        AppWidgetManager manager = AppWidgetManager.getInstance(c);
        for (int id : manager.getAppWidgetIds(new ComponentName(c, Widget.class))) display(c, manager, id);
    }
    @Override public void onAppWidgetOptionsChanged(Context c, AppWidgetManager m, int id, Bundle options) {
        display(c, m, id, options);
    }
    @Override public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        for (int id : ids) display(c, m, id);
        Sync.schedule(c);
    }
}
