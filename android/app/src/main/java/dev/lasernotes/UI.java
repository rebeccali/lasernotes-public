package dev.lasernotes;

import android.app.*;
import android.content.*;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.text.*;
import android.view.*;
import android.widget.*;

abstract class UI extends Activity {
  LinearLayout page;
  int dp(float v) {
    return Math.round(getResources().getDisplayMetrics().density * v);
  }
  void page() {
    page = new LinearLayout(this);
    page.setOrientation(1);
    page.setPadding(dp(16), dp(12), dp(16), dp(12));
    if (Build.VERSION.SDK_INT >= 35)
      page.setOnApplyWindowInsetsListener((v, in) -> {
        android.graphics.Insets i =
            in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime());
        page.setPadding(dp(16) + i.left, dp(12) + i.top, dp(16) + i.right, dp(12) + i.bottom);
        return in;
      });
    setContentView(page);
  }
  LinearLayout row(LinearLayout parent) {
    LinearLayout r = new LinearLayout(this);
    r.setGravity(Gravity.CENTER_VERTICAL);
    parent.addView(r);
    return r;
  }
  TextView label(String s, int size) {
    TextView t = new TextView(this);
    t.setText(s);
    t.setTextSize(size);
    t.setTextColor(0xff25362b);
    return t;
  }
  TextView heading(String s, int size) {
    TextView t = label(s, size);
    t.setTypeface(Typeface.SERIF);
    return t;
  }
  void stretch(LinearLayout r, View v) {
    r.addView(v, new LinearLayout.LayoutParams(0, -2, 1));
  }
  Button button(LinearLayout r, String name, Runnable fn) {
    Button b = new Button(this, null, android.R.attr.borderlessButtonStyle);
    b.setText(name);
    b.setAllCaps(false);
    b.setMinWidth(0);
    b.setMinimumWidth(0);
    b.setOnClickListener(v -> fn.run());
    r.addView(b);
    return b;
  }
  GradientDrawable bg(int color) {
    GradientDrawable d = new GradientDrawable();
    d.setColor(color);
    d.setCornerRadius(dp(13));
    d.setStroke(dp(1), 0x22000000);
    return d;
  }
  void changed(EditText t, Runnable fn) {
    t.addTextChangedListener(new TextWatcher() {
      public void beforeTextChanged(CharSequence s, int st, int n, int a) {}
      public void onTextChanged(CharSequence s, int st, int before, int count) {
        fn.run();
      }
      public void afterTextChanged(Editable e) {}
    });
  }
  void toast(String msg) {
    Toast.makeText(this, msg, Toast.LENGTH_LONG).show();
  }
}
