package dev.lasernotes;

import android.text.*;
import android.text.style.URLSpan;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.regex.*;

final class Format {
  static final Pattern LINK = Pattern.compile(Rules.link);
  static final Pattern TASK = Pattern.compile(Rules.task);
  static final Pattern AMOUNT = Pattern.compile(Rules.amount);
  static boolean isCheckedTask(String line) {
    Matcher task = TASK.matcher(line);
    return task.matches() && !task.group(2).equals(" ");
  }
  static String clearChecked(String text) {
    return String.join("\n", java.util.Arrays.stream(text.split("\n", -1))
        .filter(line -> !isCheckedTask(line)).toArray(String[]::new));
  }
  static CharSequence preview(String text) {
    text = text.replaceAll("(?m)^([ \\t]*)[-*] \\[ \\]( |$)", "$1☐$2")
               .replaceAll("(?m)^([ \\t]*)[-*] \\[[xX]\\]( |$)", "$1☑$2")
               .replaceAll("(?m)^([ \\t]*)[-*] ", "$1• ");
    SpannableStringBuilder out = new SpannableStringBuilder();
    Matcher m = LINK.matcher(text);
    int end = 0;
    while (m.find()) {
      out.append(text.substring(end, m.start()));
      int start = out.length();
      out.append(m.group(1) == null ? m.group(3) : m.group(1));
      out.setSpan(new URLSpan(m.group(2) == null ? m.group(3) : m.group(2)), start, out.length(),
          Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
      end = m.end();
    }
    return out.append(text.substring(end));
  }
  static double num(Matcher m, int g) {
    return Double.parseDouble(m.group(g));
  }
  static String scale(String text, double factor) {
    String[] lines = text.split("\n", -1);
    for (int i = 0; i < lines.length; i++) {
      Matcher m = AMOUNT.matcher(lines[i]);
      if (!m.find())
        continue;
      double q;
      if (m.group(2) != null)
        q = num(m, 2) + num(m, 3) / num(m, 4);
      else if (m.group(5) != null)
        q = num(m, 5) / num(m, 6);
      else if (m.group(8) != null)
        q = (m.group(7) == null ? 0 : num(m, 7)) + Rules.fractions[Rules.glyphs.indexOf(m.group(8))];
      else
        q = num(m, 9);
      if (Double.isFinite(q * factor))
        lines[i] = m.group(1)
            + BigDecimal.valueOf(q * factor)
                  .setScale(3, RoundingMode.HALF_UP)
                  .stripTrailingZeros()
                  .toPlainString()
            + lines[i].substring(m.end());
    }
    return String.join("\n", lines);
  }
}
