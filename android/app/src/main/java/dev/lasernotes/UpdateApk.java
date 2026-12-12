package dev.lasernotes;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.Settings;
import android.widget.Button;
import java.io.File;
import java.io.FileNotFoundException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;

public final class UpdateApk extends ContentProvider {
  private static final String NAME = "LaserNotes.apk";
  private static final String TYPE = "application/vnd.android.package-archive";

  private static Uri uri(Context context) {
    return Uri.parse("content://" + context.getPackageName() + ".updates/" + NAME);
  }

  static void download(Main screen, Button button) {
    if (Pair.origin(screen).isEmpty()) {
      screen.pair();
      return;
    }
    if (!screen.getPackageManager().canRequestPackageInstalls()) {
      screen.toast("Allow installs from LaserNotes, then tap Download update again");
      screen.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
          Uri.fromParts("package", screen.getPackageName(), null)));
      return;
    }
    button.setEnabled(false);
    button.setText("Downloading…");
    Context app = screen.getApplicationContext();
    Sync.worker.execute(() -> {
      String message = null;
      try {
        message = fetch(app);
      } catch (Exception e) {
        message = "Update download failed · " + e.getMessage();
      }
      String result = message;
      screen.runOnUiThread(() -> {
        if (screen.isFinishing() || screen.isDestroyed()) return;
        button.setEnabled(true);
        button.setText("Download update");
        if (result != null) {
          screen.toast(result);
          return;
        }
        try {
          screen.startActivity(new Intent(Intent.ACTION_VIEW)
              .setDataAndType(uri(screen), TYPE)
              .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
        } catch (android.content.ActivityNotFoundException e) {
          screen.toast("Android’s package installer is unavailable");
        }
      });
    });
  }

  private static String fetch(Context context) throws Exception {
    byte[] apk = Sync.call(context, "android/" + NAME, null, 32 * 1024 * 1024);
    File temp = File.createTempFile("update-", ".apk", context.getCacheDir());
    try {
      Files.write(temp.toPath(), apk);
      PackageInfo update = context.getPackageManager().getPackageArchiveInfo(temp.getPath(), 0);
      String app = context.getPackageName();
      if (update == null || !app.equals(update.packageName))
        return "The download is not a LaserNotes APK";
      PackageInfo installed = context.getPackageManager().getPackageInfo(app, 0);
      if (update.getLongVersionCode() <= installed.getLongVersionCode())
        return "LaserNotes is up to date";
      File ready = new File(context.getCacheDir(), NAME);
      Files.move(temp.toPath(), ready.toPath(), StandardCopyOption.ATOMIC_MOVE,
          StandardCopyOption.REPLACE_EXISTING);
      return null;
    } finally {
      Files.deleteIfExists(temp.toPath());
    }
  }

  @Override public boolean onCreate() { return true; }
  @Override public String getType(Uri request) { return TYPE; }

  @Override public ParcelFileDescriptor openFile(Uri request, String mode) throws FileNotFoundException {
    Context context = getContext();
    if (!uri(context).equals(request) || !"r".equals(mode)) throw new FileNotFoundException();
    return ParcelFileDescriptor.open(new File(context.getCacheDir(), NAME),
        ParcelFileDescriptor.MODE_READ_ONLY);
  }

  @Override public Cursor query(Uri uri, String[] projection, String selection,
      String[] selectionArgs, String sortOrder) {
    if (!uri(getContext()).equals(uri)) return null;
    String[] columns = projection != null ? projection : new String[] {"_display_name", "_size"};
    android.database.MatrixCursor cursor = new android.database.MatrixCursor(columns);
    android.database.MatrixCursor.RowBuilder row = cursor.newRow();
    row.add("_display_name", NAME);
    row.add("_size", new File(getContext().getCacheDir(), NAME).length());
    return cursor;
  }

  @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
  @Override public int update(Uri uri, ContentValues values, String where, String[] args) { throw new UnsupportedOperationException(); }
  @Override public int delete(Uri uri, String where, String[] args) { throw new UnsupportedOperationException(); }
}
