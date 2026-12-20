package dev.lasernotes;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.os.ext.SdkExtensions;
import android.provider.MediaStore;
import android.text.InputFilter;
import android.text.SpannableStringBuilder;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;
import java.io.*;
import java.util.*;
import java.util.regex.Matcher;
import org.json.*;

public class Capture extends UI {
  private static final int PICK_PHOTO = 7;
  private static final java.util.regex.Pattern LIST_ROW = java.util.regex.Pattern.compile(Rules.row);
  JSONObject note;
  EditText title, body;
  TextView message;
  FrameLayout photoArea;
  ImageView cover;
  ImageButton pin;
  Button clearChecked;
  Handler timer = new Handler(Looper.getMainLooper());
  Runnable push = () -> {
    Widget.refresh(this);
    Sync.start(this);
  };
  boolean ready, saved;
  LinearLayout palette;
  @Override
  public void onCreate(Bundle state) {
    super.onCreate(state);
    String id = state == null ? getIntent().getStringExtra("id") : state.getString("id");
    note = id == null ? null : Store.get(this, id);
    if (id != null && note == null) {
      finish();
      return;
    }
    boolean fresh = note == null;
    saved = !fresh;
    if (fresh)
      note = Store.fresh(getIntent().getBooleanExtra("list", false));
    page();
    LinearLayout top = row(page);
    button(top, "‹ Back", this::finish);
    stretch(top, label("", 12));
    pin = new ImageButton(this, null, android.R.attr.borderlessButtonStyle);
    pin.setImageResource(R.drawable.pin);
    pin.setOnClickListener(v -> option("pinned", !note.optBoolean("pinned")));
    top.addView(pin, new LinearLayout.LayoutParams(dp(48), dp(48)));
    button(top, "Options", this::options);
    photoArea = new FrameLayout(this);
    photoArea.setVisibility(View.GONE);
    page.addView(photoArea, new LinearLayout.LayoutParams(-1, dp(180)));
    cover = new ImageView(this);
    cover.setScaleType(ImageView.ScaleType.CENTER_CROP);
    cover.setContentDescription("Note cover photo");
    photoArea.addView(cover, new FrameLayout.LayoutParams(-1, -1));
    ImageButton deletePhoto = new ImageButton(this);
    deletePhoto.setImageResource(android.R.drawable.ic_menu_delete);
    deletePhoto.setColorFilter(0xff852c22);
    deletePhoto.setBackground(bg(0xfffaf8f2));
    deletePhoto.setContentDescription("Delete photo");
    deletePhoto.setTooltipText("Delete photo");
    deletePhoto.setOnClickListener(v -> deleteCover());
    FrameLayout.LayoutParams deletePosition =
        new FrameLayout.LayoutParams(dp(48), dp(48), Gravity.TOP | Gravity.END);
    deletePosition.setMargins(dp(4), dp(4), dp(4), dp(4));
    photoArea.addView(deletePhoto, deletePosition);
    page.getViewTreeObserver().addOnGlobalLayoutListener(this::resizePhoto);
    title = new EditText(this);
    title.setTextSize(26);
    title.setTypeface(Typeface.SERIF);
    title.setSingleLine();
    title.setFilters(new InputFilter[] {new InputFilter.LengthFilter(Rules.titleLength)});
    title.setHint("Title");
    title.setText(note.optString("title"));
    page.addView(title);
    palette=row(page);
    for(int i=0;i<Store.COLORS.length;i++){
      final int index=i;
      TextView swatch=label("",18);
      swatch.setGravity(Gravity.CENTER);
      swatch.setContentDescription("Note color "+Store.COLORS[i]);
      swatch.setBackground(bg(Store.PALETTE[i]));
      LinearLayout.LayoutParams cell=new LinearLayout.LayoutParams(0,dp(40),1);
      cell.setMargins(dp(2),dp(6),dp(2),dp(6));
      palette.addView(swatch,cell);
      swatch.setOnClickListener(v->option("color",Store.COLORS[index]));
    }
    LinearLayout bar=row(page);
    button(bar,"Scale recipe",this::scale);
    button(bar,"Checklist",()->line("check"));
    button(bar,"Format ▾",()->new AlertDialog.Builder(this).setItems(
      new String[]{"Bullet","Indent","Outdent","Link","Photo"},(dialog,index)->{
        switch(index){ case 0:line("bullet");break;case 1:line("indent");break;case 2:line("outdent");break;
        case 3:link();break;case 4:choosePhoto();break;}
      }).show());
    body = new GripEditor(this);
    body.setGravity(Gravity.TOP | Gravity.START);
    body.setTextSize(18);
    body.setHint("Write a note…");
    body.setText(note.optString("body"));
    body.setFilters(new InputFilter[]{(source,start,end,dest,dstart,dend)->{
      CharSequence original = source;
      if (end > start && source.charAt(start) != ' ' && source.charAt(start) != '\n'
          && dstart > 0 && dest.charAt(dstart - 1) == ']'
          && (dend == dest.length() || dest.charAt(dend) == '\n')) {
        int lineStart = dstart - 1;
        while (lineStart > 0 && dest.charAt(lineStart - 1) != '\n') lineStart--;
        if (Format.TASK.matcher(dest.subSequence(lineStart, dstart)).matches()) {
          source = new SpannableStringBuilder(" ").append(source, start, end);
          start = 0;
          end = source.length();
        }
      }
      // Most edits fit even at the maximum UTF-8 bytes per UTF-16 unit.
      int length=dest.length()-(dend-dstart)+(end-start);
      if(length<=Rules.bodyBytes/3 || end==start)return source == original ? null : source;
      String next=dest.subSequence(0,dstart).toString()+source.subSequence(start,end)+dest.subSequence(dend,dest.length());
      if(next.getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=Rules.bodyBytes)
        return source == original ? null : source;
      toast("A note can hold up to 256 KiB of text");return dest.subSequence(dstart,dend);
  }
});
body.setSelection(body.length());
page.addView(body, new LinearLayout.LayoutParams(-1, 0, 1));
clearChecked = button(page, "Clear checked items", this::clearCheckedItems);
updateClearChecked(body.getText().toString());
if (note.optBoolean("mine", true)) {
  LinearLayout location = row(page);
  String current = note.optString("state");
  if (!current.equals("active")) button(location, "Restore", () -> move("active"));
  if (!current.equals("archived")) button(location, "Archive", () -> move("archived"));
  if (!current.equals("trash")) button(location, "Trash", () -> move("trash"));
}
message = label("", 13);
page.addView(message);
ready = true;
changed(title, () -> persist("title", title.getText().toString()));
body.addTextChangedListener(new android.text.TextWatcher() {
  int newline = -1;
  public void beforeTextChanged(CharSequence text, int start, int count, int after) {}
  public void onTextChanged(CharSequence text, int start, int before, int count) {
    newline = count == 1 && before == 0 && text.charAt(start) == '\n' ? start : -1;
  }
  public void afterTextChanged(android.text.Editable text) {
    int end = newline;
    newline = -1;
    if (end >= 0) {
      int start = text.subSequence(0, end).toString().lastIndexOf('\n') + 1;
      Matcher row = LIST_ROW.matcher(text.subSequence(start, end));
      if (row.matches()) {
        if (row.group(3).isEmpty())
          text.delete(start, end + 1);
        else
          text.insert(end + 1, row.group(1) + row.group(2).replaceAll("\\[[xX]\\]", "[ ]"));
        return;
      }
    }
    persist("body", text.toString());
    updateClearChecked(text.toString());
  }
});
tint();
localPhotos();
if (!fresh) fetchPhotos();
if (fresh) {
  body.requestFocus();
  body.post(()
                -> getSystemService(InputMethodManager.class)
                       .showSoftInput(body, InputMethodManager.SHOW_IMPLICIT));
}
}
void tint() {
  int i = Math.max(0, Arrays.asList(Store.COLORS).indexOf(note.optString("color")));
  page.setBackgroundColor(Store.PALETTE[i]);
  boolean pinned = note.optBoolean("pinned");
  pin.setSelected(pinned);
  pin.setContentDescription(pinned ? "Unpin note" : "Pin note");
  pin.setTooltipText(pinned ? "Unpin note" : "Pin note");
  pin.setRotation(pinned ? 32 : 0);
  pin.setImageAlpha(pinned ? 255 : 150);
  for(int j=0;j<palette.getChildCount();j++){TextView chip=(TextView)palette.getChildAt(j);chip.setText(i==j?"✓":"");chip.setSelected(i==j);}
}
void persist(String field, Object value) {
  if (!ready)
    return;
  synchronized (Store.class) {
    JSONObject current = Store.get(this, note.optString("id"));
    if (current == null && saved) {
      finish();
      return;
    }
    if (current != null)
      note = current;
    if (field != null)
      Store.put(note, field, value);
    Store.dirty(this, note);
    saved = true;
  }
  message.setText("Saved on this phone");
  timer.removeCallbacks(push);
  timer.postDelayed(push, 1400);
}
void option(String key, Object value) {
  persist(key, value);
  tint();
  timer.removeCallbacks(push);
  timer.postDelayed(push, 250);
}
void dragIndent(int start,float distance){
  if(Math.abs(distance)<dp(20))return;
  int levels=Math.max(1,Math.round(Math.abs(distance)/dp(36)));
  int spaces=GripEditor.spaces(body.getText(),start);
  int next=distance>0?Math.max(spaces,Math.min(12,spaces+2*levels)):Math.max(0,spaces-2*levels);
  StringBuilder indent=new StringBuilder();
  for(int i=0;i<next;i++)indent.append(' ');
  body.getText().replace(start,start+spaces,indent);
}
void updateClearChecked(String text) {
  clearChecked.setVisibility(Arrays.stream(text.split("\n", -1)).anyMatch(Format::isCheckedTask)
      ? View.VISIBLE : View.GONE);
}
void clearCheckedItems() {
  String current = body.getText().toString();
  String cleared = Format.clearChecked(current);
  if (cleared.equals(current)) return;
  int cursor = Math.max(0, body.getSelectionStart());
  body.getText().replace(0, body.length(), cleared);
  body.setSelection(Math.min(cursor, body.length()));
}
void move(String state) {
  option("state", state);
  finish();
}
void options() {
  boolean mine = note.optBoolean("mine", true);
  boolean share = mine && note.optString("state").equals("active");
  String[] items = share ? new String[] {"Color", "Share note…"} : new String[] {"Color"};
  new AlertDialog.Builder(this)
      .setTitle(mine ? "Note options" : "Shared by " + note.optString("ownerName"))
      .setItems(items, (d, i) -> {
        if (i == 0) {
          new AlertDialog.Builder(this)
              .setTitle("Note color")
              .setItems(Store.COLORS, (c, k) -> option("color", Store.COLORS[k]))
              .show();
        } else {
          if (!saved) persist(null, null);
          Sharing.open(this, note.optString("id"));
        }
      })
      .show();
}
void line(String mode) {
  String s = body.getText().toString();
  int cursor = Math.max(0, body.getSelectionStart()),
      start = s.substring(0, cursor).lastIndexOf('\n') + 1,
      end = s.indexOf('\n', Math.max(cursor, body.getSelectionEnd()));
  if (end < 0)
    end = s.length();
  String[] lines = s.substring(start, end).split("\n", -1);
  for (int i = 0; i < lines.length; i++) {
    String l = lines[i];
    if (mode.equals("indent"))
      l = "  " + l;
    else if (mode.equals("outdent"))
      l = l.replaceFirst("^ {1,2}", "");
    else {
      String marker = mode.equals("check") ? "- [ ] " : "- ";
      String rx =
          mode.equals("check") ? "^(\\s*)[-*] \\[[ xX]\\](?: |$)" : "^(\\s*)[-*] (?!\\[[ xX]\\](?: |$))";
      l = java.util.regex.Pattern.compile(rx).matcher(l).find()
          ? l.replaceFirst(rx, "$1")
          : l.replaceFirst("^(\\s*)(?:[-*] (?:\\[[ xX]\\](?: |$))?)?", "$1" + marker);
    }
    lines[i] = l;
  }
  String result = String.join("\n", lines);
  body.getText().replace(start, end, result);
  body.setSelection(start + result.length());
}
void link() {
  String s = body.getText().toString();
  int a = Math.max(0, body.getSelectionStart()), b = Math.max(a, body.getSelectionEnd());
  String name = s.substring(a, b), url = "https://";
  Matcher m = Format.LINK.matcher(s);
  while (m.find())
    if (m.start() <= a && b <= m.end()) {
      a = m.start();
      b = m.end();
      url = m.group(2) == null ? m.group(3) : m.group(2);
      name = m.group(1) == null ? url : m.group(1);
      break;
    }
  final int start = a, end = b;
  LinearLayout fields = new LinearLayout(this);
  fields.setOrientation(1);
  fields.setPadding(dp(20), 0, dp(20), 0);
  EditText label = new EditText(this), address = new EditText(this);
  label.setSingleLine();
  address.setSingleLine();
  label.setHint("Display name");
  label.setText(name);
  address.setText(url);
  fields.addView(label);
  fields.addView(address);
  AlertDialog.Builder dialog = new AlertDialog.Builder(this)
      .setTitle("Edit link")
      .setView(fields)
      .setNegativeButton("Cancel", null)
      .setPositiveButton("Insert",
          (d, i) -> {
            String u = address.getText().toString().trim(), n = label.getText().toString().trim();
            if (!u.matches("(?i)https?://[^\\s)]+") || n.contains("]")) {
              toast("Use an HTTP(S) URL and a label without ]");
              return;
            }
            body.getText().replace(start, end, "[" + (n.isEmpty() ? u : n) + "](" + u + ")");
          })
      .setNeutralButton("Open link", (d, i) -> {
        String u = address.getText().toString().trim();
        if (!u.matches("(?i)https?://[^\\s)]+")) {
          toast("Use an HTTP(S) URL");
          return;
        }
        try {
          startActivity(new Intent(Intent.ACTION_VIEW, android.net.Uri.parse(u)));
        } catch (ActivityNotFoundException e) {
          toast("No browser available");
        }
          });
  if (!url.equals("https://")) {
    Uri destination = Uri.parse(url);
    dialog.setNeutralButton("Open link", (d, i) -> {
      try {
        startActivity(new Intent(Intent.ACTION_VIEW, destination));
      } catch (ActivityNotFoundException e) {
        toast("No browser is available");
      }
    });
  }
  dialog.show();
}
void scale() {
  EditText factor = new EditText(this);
  factor.setSingleLine();
  factor.setInputType(8194);
  factor.setText("2");
  factor.selectAll();
  LinearLayout panel=new LinearLayout(this);panel.setOrientation(1);panel.setPadding(dp(24),dp(8),dp(24),0);
  panel.addView(label("Multiply ingredient quantities by",16));panel.addView(factor);
  LinearLayout presets=row(panel);
  for(String value:new String[]{"0.5","2","3"})button(presets,value+"×",()->factor.setText(value));
  TextView sample=label("",16);panel.addView(sample);
  String original=body.getText().toString();
  Runnable update=()->{
    try{double f=Double.parseDouble(factor.getText().toString());
      if(!Double.isFinite(f)||f<=0)throw new NumberFormatException();
      String[] before=original.split("\n"),after=Format.scale(original,f).split("\n");
      sample.setText(f==1?"Original quantities":"No leading quantities to scale");
      for(int i=0;i<before.length;i++)if(!before[i].equals(after[i])){
        sample.setText(Format.preview(before[i].trim()+"  →  "+after[i].trim()));break;
      }
    }catch(NumberFormatException e){sample.setText("Enter a positive multiplier");}
  };
  changed(factor,update);update.run();
  AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Scale recipe").setView(panel)
    .setNegativeButton("Cancel",null).setPositiveButton("Apply",null).create();
  dialog.show();
  dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{
    try{double f=Double.parseDouble(factor.getText().toString());
      if(!Double.isFinite(f)||f<=0)throw new NumberFormatException();
      body.getText().replace(0, body.length(), Format.scale(original, f));
      dialog.dismiss();
    }catch(NumberFormatException e){factor.setError("Use a positive number");}
  });
}
void choosePhoto() {
  if (Build.VERSION.SDK_INT >= 33 ||
      (Build.VERSION.SDK_INT >= 30 && SdkExtensions.getExtensionVersion(Build.VERSION_CODES.R) >= 2)) {
    new AlertDialog.Builder(this)
        .setTitle("Add photo")
        .setItems(new String[] {"Photo library", "Browse files"}, (dialog, choice) -> {
          if (choice == 0 && launchPhotoPicker(new Intent(MediaStore.ACTION_PICK_IMAGES).setType("image/*")))
            return;
          browsePhotoFiles();
        })
        .show();
  } else {
    browsePhotoFiles();
  }
}
void browsePhotoFiles() {
  if (!launchPhotoPicker(new Intent(Intent.ACTION_OPEN_DOCUMENT)
      .setType("image/*")
      .addCategory(Intent.CATEGORY_OPENABLE)
      .putExtra(Intent.EXTRA_MIME_TYPES, new String[] {"image/jpeg", "image/png", "image/webp"})))
    toast("No photo picker is available");
}
boolean launchPhotoPicker(Intent intent) {
  try {
    startActivityForResult(intent, PICK_PHOTO);
    return true;
  } catch (ActivityNotFoundException e) {
    return false;
  }
}
@Override
public void onActivityResult(int req, int result, Intent data) {
  super.onActivityResult(req, result, data);
  if (req != PICK_PHOTO || result != RESULT_OK || data == null || data.getData() == null)
    return;
  persist(null, null);
  if (isFinishing()) return;
  String id = note.optString("id");
  Uri photo = data.getData();
  Sync.worker.execute(() -> importPhoto(id, photo));
}
void importPhoto(String id, Uri photo) {
  File folder = Sync.photos(this, id);
  File tmp = null;
  try {
    byte[] raw = Sync.read(getContentResolver().openInputStream(photo), Rules.photoBytes);
    BitmapFactory.Options info = new BitmapFactory.Options();
    info.inJustDecodeBounds = true;
    BitmapFactory.decodeByteArray(raw, 0, raw.length, info);
    if (!Arrays.asList("image/jpeg", "image/png", "image/webp").contains(info.outMimeType))
      throw new IOException("Choose JPEG, PNG or WebP");
    folder.mkdirs();
    tmp = File.createTempFile("import-", ".tmp", folder);
    try (FileOutputStream out = new FileOutputStream(tmp)) {
      out.write(raw);
    }
    Sync.queuePhotoChange(tmp, false);
    runOnUiThread(() -> {
      if (!isDestroyed() && id.equals(note.optString("id")))
        localPhotos();
    });
    Sync.start(this);
  } catch (Exception e) {
    runOnUiThread(() -> {
      if (!isDestroyed())
        toast("Photo could not be added · " + e.getMessage());
    });
  } finally {
    if (tmp != null) tmp.delete();
  }
}
void resizePhoto() {
  if (photoArea.getVisibility() == View.GONE) return;
  boolean keyboardVisible;
  WindowInsets insets = page.getRootWindowInsets();
  if (Build.VERSION.SDK_INT >= 30 && insets != null) {
    keyboardVisible = insets.isVisible(WindowInsets.Type.ime());
  } else {
    Rect visible = new Rect();
    page.getWindowVisibleDisplayFrame(visible);
    keyboardVisible = page.getRootView().getHeight() - visible.height() > dp(100);
  }
  int available = page.getHeight() - page.getPaddingTop() - page.getPaddingBottom();
  int height = Math.min(dp(keyboardVisible ? 56 : 180), Math.max(dp(56), available - dp(280)));
  ViewGroup.LayoutParams params = photoArea.getLayoutParams();
  if (params.height != height) {
    params.height = height;
    photoArea.setLayoutParams(params);
  }
}
void deleteCover() {
  String id = note.optString("id");
  Sync.worker.execute(() -> {
    File staged = null;
    try {
      if (Store.get(this, id) == null) return;
      File folder = Sync.photos(this, id);
      folder.mkdirs();
      staged = File.createTempFile("remove-", ".tmp", folder);
      Sync.queuePhotoChange(staged, true);
      runOnUiThread(() -> {
        if (!isDestroyed()) {
          localPhotos();
          message.setText("Saved on this phone");
        }
      });
      Sync.start(this);
    } catch (IOException e) {
      runOnUiThread(() -> {
        if (!isDestroyed()) toast("Could not delete this photo");
      });
    } finally {
      if (staged != null) staged.delete();
    }
  });
}
void display(File file, ImageView view, int size) {
  BitmapFactory.Options o = new BitmapFactory.Options();
  o.inJustDecodeBounds = true;
  BitmapFactory.decodeFile(file.toString(), o);
  o.inJustDecodeBounds = false;
  o.inSampleSize = 1;
  while (Math.max(o.outWidth, o.outHeight) / o.inSampleSize > size * 2) o.inSampleSize *= 2;
  view.setImageBitmap(BitmapFactory.decodeFile(file.toString(), o));
}
void localPhotos() {
  String id = note.optString("id");
  File folder = Sync.photos(this, id);
  File[] pending = Sync.pendingPhotos(folder);
  File file = null;
  if (pending.length > 0) {
    File latest = pending[pending.length - 1];
    if (!Sync.removesCover(latest)) file = latest;
  } else {
    String hash = getSharedPreferences("covers", MODE_PRIVATE).getString(id, null);
    if (hash == null) {
      // Older installations only cached attachments, in hash order.
      File[] cached = folder.listFiles((d, name) -> name.matches("[0-9a-f]{64}"));
      if (cached != null && cached.length > 0) file = Collections.min(Arrays.asList(cached));
    } else if (!hash.isEmpty()) {
      file = new File(folder, hash);
    }
  }
  boolean visible = file != null && file.isFile();
  photoArea.setVisibility(visible ? View.VISIBLE : View.GONE);
  if (!visible) {
    cover.setImageDrawable(null);
    return;
  }
  File current = file;
  display(current, cover, getResources().getDisplayMetrics().widthPixels);
  cover.setOnClickListener(v -> {
    ImageView big = new ImageView(this);
    File full = current;
    if (!full.isFile()) {
      // An upload can rename the pending file while the editor is open.
      String hash = getSharedPreferences("covers", MODE_PRIVATE).getString(id, "");
      full = new File(folder, hash);
    }
    if (full.isFile()) display(full, big, 1200);
    else big.setImageDrawable(cover.getDrawable());
    new AlertDialog.Builder(this).setView(big).setPositiveButton("Close", null).show();
  });
}
void fetchPhotos() {
  String id = note.optString("id");
  if (Pair.origin(this).isEmpty() || note.optString("rev").isEmpty())
    return;
  Sync.worker.execute(() -> {
    try {
      JSONArray list = new JSONArray(Sync.json(this, "photos/" + id + "?cover=1", null));
      File folder = Sync.photos(this, id);
      folder.mkdirs();
      String h = list.optString(0, "");
      if (!h.isEmpty()) {
        if (!h.matches("[a-f0-9]{64}")) throw new IOException("Invalid cover identifier");
        File dest = new File(folder, h);
        if (!dest.exists()) {
          byte[] raw = Sync.call(this, "photos/" + id + "/" + h, null, Rules.photoBytes);
          File tmp = File.createTempFile("fetch-", ".tmp", folder);
          try {
            try (FileOutputStream out = new FileOutputStream(tmp)) {
              out.write(raw);
            }
            if (!tmp.renameTo(dest)) throw new IOException("Cannot cache photo");
          } finally {
            tmp.delete();
          }
        }
      }
      getSharedPreferences("covers", MODE_PRIVATE).edit().putString(id, h).apply();
      runOnUiThread(() -> {
        if (!isDestroyed())
          localPhotos();
      });
    } catch (Exception e) {
      runOnUiThread(() -> {
        if (!isDestroyed())
          message.setText(e instanceof Sync.CloudflareFailure
              ? e.getMessage() : "Showing photos saved on this phone");
      });
    }
  });
}
@Override
public void onSaveInstanceState(Bundle s) {
  super.onSaveInstanceState(s);
  if (Store.get(this, note.optString("id")) != null)
    s.putString("id", note.optString("id"));
}
@Override
public void onPause() {
  super.onPause();
  timer.removeCallbacks(push);
  if (note != null) {
    Widget.refresh(this);
    Sync.start(this);
  }
}
}
