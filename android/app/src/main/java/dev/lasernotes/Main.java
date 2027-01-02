package dev.lasernotes;

import android.app.*;
import android.content.*;
import android.os.*;
import android.net.Uri;
import android.graphics.Typeface;
import android.text.InputType;
import android.widget.*;
import java.util.*;
import org.json.*;

public class Main extends UI {
  String state = "active", query = "";
  LinearLayout cards;
  TextView status;
  Button downloadUpdate;
  String pairingProblem = "";
  AlertDialog connectDialog;
  boolean redeeming;
  BroadcastReceiver updates = new BroadcastReceiver() {
    public void onReceive(Context c, Intent i) {
      draw();
    }
  };
  @Override
  public void onCreate(Bundle savedInstanceState) {
    super.onCreate(savedInstanceState);
    page();
    LinearLayout top = row(page);
    stretch(top, heading("LaserNotes", 33));
    button(top,"Widget",()->{
      android.appwidget.AppWidgetManager widgets=android.appwidget.AppWidgetManager.getInstance(this);
      if(widgets.isRequestPinAppWidgetSupported())
        widgets.requestPinAppWidget(new ComponentName(this,Widget.class),null,null);
      else toast("Long-press the home screen and choose Widgets → LaserNotes");
    });
    button(top, "Connect", this::pair);
    EditText search = new EditText(this);
    search.setSingleLine();
    search.setHint("Search notes");
    page.addView(search);
    changed(search, () -> {
      query = search.getText().toString().toLowerCase(Locale.ROOT);
      draw();
    });
    LinearLayout actions = row(page);
    button(actions, "＋ Note", () -> open(null, false));
    button(actions, "☑ List", () -> open(null, true));
    LinearLayout views = row(page);
    String[] viewNames = {"Notes", "Archive", "Trash"};
    String[] states = {"active", "archived", "trash"};
    for (int i = 0; i < viewNames.length; i++) {
      String destination = states[i];
      Button view = button(views, viewNames[i], () -> {
        state = destination;
        for (int j = 0; j < states.length; j++)
          selectView((Button) views.getChildAt(j), states[j].equals(state));
        draw();
      });
      view.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1));
      selectView(view, destination.equals(state));
    }
    ScrollView scroll = new ScrollView(this);
    page.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
    cards = new LinearLayout(this);
    cards.setOrientation(1);
    scroll.addView(cards);
    status = label("", 13);
    LinearLayout footer = row(page);
    stretch(footer, status);
    downloadUpdate = button(footer, "Download update", () -> UpdateApk.download(this, downloadUpdate));
    status.setOnClickListener(v -> {
      if (Pair.origin(this).isEmpty())
        pair();
      else
        Sync.start(this);
    });
    Sync.schedule(this);
    if (savedInstanceState == null) openInvite(getIntent());
  }
  @Override
  protected void onNewIntent(Intent intent) {
    super.onNewIntent(intent);
    setIntent(intent);
    openInvite(intent);
  }
  void openInvite(Intent intent) {
    Uri link = intent.getData();
    if (!Intent.ACTION_VIEW.equals(intent.getAction()) || link == null ||
        !"lasernotes".equals(link.getScheme()) || !"pair".equals(link.getHost())) return;
    intent.setData(null);
    String origin = link.getQueryParameter("origin");
    String invite = link.getQueryParameter("invite");
    if (origin == null || invite == null || !invite.matches("[A-Za-z0-9_-]{43}")) {
      showPairingProblem("Open the full LaserNotes invite link.");
      return;
    }
    redeem(origin, invite, null, null);
  }
  void showPairingProblem(String message) {
    pairingProblem = message;
    draw();
    toast(message);
  }
  void redeem(String origin, String invite, String clientId, String clientSecret) {
    if (redeeming) return;
    redeeming = true;
    pairingProblem = "";
    status.setText("Pairing…");
    Sync.worker.execute(() -> {
      try {
        boolean sameOrigin = origin.equals(Pair.origin(this));
        String id = clientId != null ? clientId : (sameOrigin ? Pair.read(this, "accessId") : "");
        String secret = clientSecret != null ? clientSecret : (sameOrigin ? Pair.read(this, "accessSecret") : "");
        Pair.redeem(this, origin, invite, id, secret);
        runOnUiThread(() -> {
          redeeming = false;
          draw();
        });
        Sync.start(this);
      } catch (Sync.CloudflareFailure e) {
        runOnUiThread(() -> {
          redeeming = false;
          showPairingProblem(e.getMessage());
          if (e.code < 500) pair(origin, invite);
        });
      } catch (Exception e) {
        runOnUiThread(() -> {
          redeeming = false;
          showPairingProblem(e instanceof Sync.Failure ? e.getMessage()
              : (e.getMessage() == null ? "Could not pair with this invite." : e.getMessage()));
          if (clientId != null && !(e instanceof Sync.Failure)) pair(origin, invite);
        });
      }
    });
  }
  void selectView(Button view, boolean selected) {
    view.setSelected(selected);
    view.setTypeface(selected ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
    view.setBackgroundColor(selected ? 0x1925362b : android.graphics.Color.TRANSPARENT);
  }
  void open(String id, boolean list) {
    startActivity(new Intent(this, Capture.class).putExtra("id", id).putExtra("list", list));
  }
  void draw() {
    if (cards == null)
      return;
    cards.removeAllViews();
    for (JSONObject n : Store.all(this)) {
      if (!state.equals(n.optString("state"))
          || !(n.optString("title") + " " + n.optString("body"))
                  .toLowerCase(Locale.ROOT)
                  .contains(query))
        continue;
      LinearLayout card = new LinearLayout(this);
      card.setOrientation(1);
      card.setPadding(dp(16), dp(13), dp(16), dp(13));
      int color = Math.max(0, Arrays.asList(Store.COLORS).indexOf(n.optString("color")));
      card.setBackground(bg(Store.PALETTE[color]));
      LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
      lp.bottomMargin = dp(8);
      cards.addView(card, lp);
      if (!n.optBoolean("mine", true))
        card.addView(label("Shared by " + n.optString("ownerName"), 13));
      else if (n.optJSONArray("sharedWith") != null && n.optJSONArray("sharedWith").length() > 0)
        card.addView(label("Shared", 13));
      String title = n.optString("title");
      LinearLayout titleRow = row(card);
      stretch(titleRow, heading(title.isEmpty() ? "Untitled" : title, 24));
      if (n.optBoolean("pinned")) {
        ImageView pin = new ImageView(this);
        pin.setImageResource(R.drawable.pin);
        pin.setRotation(32);
        pin.setContentDescription("Pinned");
        titleRow.addView(pin, new LinearLayout.LayoutParams(dp(20), dp(20)));
      }
      TextView preview = label("", 15);
      preview.setText(Format.preview(n.optString("body")));
      preview.setMovementMethod(android.text.method.LinkMovementMethod.getInstance());
      preview.setMaxLines(4);
      card.addView(preview);
      Runnable show = () -> open(n.optString("id"), false);
      card.setOnClickListener(v -> show.run());
      preview.setOnClickListener(v -> {
        if (android.text.Selection.getSelectionStart(preview.getText()) < 0)
          show.run();
      });
    }
    if (cards.getChildCount() == 0)
      cards.addView(label(query.isEmpty() ? "No notes here yet." : "No matching notes.", 16));
    status.setText(redeeming ? "Pairing…" : !pairingProblem.isEmpty() ? pairingProblem
        : Pair.origin(this).isEmpty()
            ? "On this phone · Tap to connect"
            : Pair.prefs(this).getString("status", "Tap to sync"));
  }
  void pair() {
    pair(Pair.origin(this), null);
  }
  void pair(String address, String invite) {
    if (connectDialog != null) connectDialog.dismiss();
    LinearLayout box = new LinearLayout(this);
    box.setPadding(dp(22), dp(8), dp(22), 0);
    box.setOrientation(1);
    EditText url = new EditText(this), key = new EditText(this);
    url.setSingleLine();
    url.setHint("https://notebook.example");
    url.setText(address);
    url.setEnabled(invite == null);
    box.addView(url);
    key.setSingleLine();
    key.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
    key.setHint("Pairing key");
    if (invite == null) box.addView(key);
    EditText accessId = new EditText(this), accessSecret = new EditText(this);
    accessId.setSingleLine();
    accessId.setHint("Cloudflare Access client ID (optional)");
    box.addView(accessId);
    accessSecret.setSingleLine();
    accessSecret.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
    accessSecret.setHint("Cloudflare Access client secret (optional)");
    box.addView(accessSecret);
    ScrollView form = new ScrollView(this);
    form.addView(box);
    connectDialog = new AlertDialog.Builder(this)
        .setTitle("Connect to server")
        .setMessage(invite == null ? null : "Enter the Cloudflare Access service token for this invite.")
        .setView(form)
        .setNegativeButton("Cancel", null)
        .setPositiveButton("Connect",
            (d, w) -> {
              String token = key.getText().toString().trim();
              String origin = url.getText().toString().trim();
              if (invite == null && token.isEmpty()) {
                toast("Enter your pairing key");
                return;
              }
              String clientId = accessId.getText().toString().trim();
              String clientSecret = accessSecret.getText().toString().trim();
              if (invite != null) {
                redeem(address, invite, clientId, clientSecret);
                return;
              }
              Sync.worker.execute(() -> {
                try {
                  Pair.save(this, origin, token, clientId, clientSecret);
                  runOnUiThread(() -> { pairingProblem = ""; draw(); });
                  Sync.start(this);
                } catch (Exception e) {
                  runOnUiThread(() -> toast(e.getMessage()));
                }
              });
            })
        .show();
  }
  @Override
  public void onResume() {
    super.onResume();
    IntentFilter f = new IntentFilter(Sync.EVENT);
    if (Build.VERSION.SDK_INT >= 33)
      registerReceiver(updates, f, Context.RECEIVER_NOT_EXPORTED);
    else
      registerReceiver(updates, f);
    draw();
    Sync.start(this);
  }
  @Override
  public void onPause() {
    unregisterReceiver(updates);
    super.onPause();
  }
}
