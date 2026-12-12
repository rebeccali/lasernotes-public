package dev.lasernotes;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.os.Bundle;
import android.text.*;
import android.text.style.LeadingMarginSpan;
import android.text.style.ReplacementSpan;
import android.text.style.URLSpan;
import android.view.*;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import android.widget.EditText;

/** Displays note formatting directly in the editable text. */
final class GripEditor extends EditText {
    final Capture screen;
    final Paint dots = new Paint(Paint.ANTI_ALIAS_FLAG);
    private static final Pattern BULLET = Pattern.compile("^([ \\t]*)[-*](?: |$)");
    private static final int TOGGLE_TASK = 0x10000001;
    int anchor = -1;
    Marker pressed;
    float downY;
    float downX;

    GripEditor(Capture screen) {
        super(screen);
        this.screen = screen;
        dots.setColor(0xff788575);
        setBackgroundColor(0x00000000);
        setPadding(screen.dp(34), screen.dp(12), screen.dp(8), screen.dp(12));
        setLineSpacing(screen.dp(8), 1);
        addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s,int st,int n,int a) {}
            public void onTextChanged(CharSequence s,int st,int before,int count) {}
            public void afterTextChanged(Editable text) { format(text); }
        });
    }
    static int spaces(CharSequence line, int start) {
        int i=start;
        while(i<line.length() && line.charAt(i)==' ') i++;
        return i-start;
    }
    static boolean item(String line) { return BULLET.matcher(line).lookingAt(); }
    private static class Depth extends LeadingMarginSpan.Standard {
        Depth(int margin) { super(margin); }
    }
    private static class Marker extends ReplacementSpan {
        final boolean task;
        final boolean checked;
        final Paint ink = new Paint(Paint.ANTI_ALIAS_FLAG);

        Marker(boolean task, boolean checked) {
            this.task = task;
            this.checked = checked;
        }

        @Override
        public int getSize(Paint paint, CharSequence text, int start, int end, Paint.FontMetricsInt fm) {
            return Math.round(paint.getTextSize() * (task ? 1.1f : .65f));
        }

        @Override
        public void draw(Canvas canvas, CharSequence text, int start, int end, float x,
                int top, int baseline, int bottom, Paint paint) {
            float size = paint.getTextSize();
            float centerY = baseline + (paint.ascent() + paint.descent()) / 2;
            ink.setColor(paint.getColor());
            ink.setStyle(Paint.Style.FILL);
            if (!task) {
                canvas.drawCircle(x + size * .3f, centerY, size * .095f, ink);
                return;
            }
            float left = x + size * .09f, right = x + size * .94f;
            float upper = centerY - size * .425f, lower = centerY + size * .425f;
            ink.setStyle(Paint.Style.STROKE);
            ink.setStrokeWidth(size * .075f);
            canvas.drawRoundRect(left, upper, right, lower, size * .09f, size * .09f, ink);
            if (checked) {
                Path tick = new Path();
                tick.moveTo(left + size * .17f, centerY);
                tick.lineTo(left + size * .36f, centerY + size * .18f);
                tick.lineTo(left + size * .68f, centerY - size * .20f);
                canvas.drawPath(tick, ink);
            }
        }
    }

    private static class NamedLink extends ReplacementSpan {
        final String label;

        NamedLink(String label) {
            this.label = label;
            if (android.os.Build.VERSION.SDK_INT >= 30) setContentDescription(label);
        }

        @Override
        public int getSize(Paint paint, CharSequence text, int start, int end, Paint.FontMetricsInt fm) {
            return (int) Math.ceil(paint.measureText(label));
        }

        @Override
        public void draw(Canvas canvas, CharSequence text, int start, int end, float x,
                int top, int baseline, int bottom, Paint paint) {
            Paint link = new Paint(paint);
            link.setColor(0xff285e63);
            link.setUnderlineText(true);
            canvas.drawText(label, x, baseline, link);
        }
    }

    private static class Address extends URLSpan {
        Address(String url) { super(url); }
    }

    private void format(Editable text) {
        for (Depth span : text.getSpans(0, text.length(), Depth.class)) text.removeSpan(span);
        for (Marker span : text.getSpans(0, text.length(), Marker.class)) text.removeSpan(span);
        for (NamedLink span : text.getSpans(0, text.length(), NamedLink.class)) text.removeSpan(span);
        for (Address span : text.getSpans(0, text.length(), Address.class)) text.removeSpan(span);
        Matcher links = Format.LINK.matcher(text);
        while (links.find()) {
            Object span = links.group(1) == null ? new Address(links.group(3)) : new NamedLink(links.group(1));
            text.setSpan(span, links.start(), links.end(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        }

        String value = text.toString();
        Matcher task = Format.TASK.matcher(value), bullet = BULLET.matcher(value);
        for (int start = 0; start < value.length();) {
            int end = value.indexOf('\n', start);
            if (end < 0) end = value.length();
            boolean isTask = task.region(start, end).matches();
            if (isTask || bullet.region(start, end).lookingAt()) {
                int markerStart = isTask ? task.end(1) : bullet.end(1);
                int markerEnd = isTask ? task.end(2) + 1 : markerStart + 1;
                Marker marker = new Marker(isTask, isTask && !task.group(2).equals(" "));
                if (isTask && android.os.Build.VERSION.SDK_INT >= 30)
                    marker.setContentDescription(marker.checked ? "Checked" : "Unchecked");
                text.setSpan(marker, markerStart, markerEnd, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                int depth = Math.min(spaces(value, start) / 2, 6);
                if (depth > 0)
                    text.setSpan(new Depth(screen.dp(20 * depth)), start, end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            }
            start = end + 1;
        }
    }

    private Marker taskOnLine(int start, int end) {
        for (Marker marker : getText().getSpans(start, end, Marker.class))
            if (marker.task) return marker;
        return null;
    }

    private void toggle(Marker marker) {
        int mark = getText().getSpanEnd(marker) - 2;
        getText().replace(mark, mark + 1, marker.checked ? " " : "x");
    }

    @Override
    public void onInitializeAccessibilityNodeInfo(AccessibilityNodeInfo info) {
        super.onInitializeAccessibilityNodeInfo(info);
        if (taskAtCursor() != null)
            info.addAction(new AccessibilityNodeInfo.AccessibilityAction(TOGGLE_TASK, "Toggle checkbox"));
    }

    @Override
    public boolean performAccessibilityAction(int action, Bundle args) {
        if (action == TOGGLE_TASK) {
            Marker marker = taskAtCursor();
            if (marker == null) return false;
            toggle(marker);
            return true;
        }
        return super.performAccessibilityAction(action, args);
    }

    private Marker taskAtCursor() {
        Layout layout = getLayout();
        int cursor = getSelectionStart();
        if (layout == null || cursor < 0) return null;
        String text = getText().toString();
        int start = text.lastIndexOf('\n', cursor - 1) + 1;
        int end = text.indexOf('\n', cursor);
        return taskOnLine(start, end < 0 ? text.length() : end);
    }

    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        Layout layout=getLayout();
        if(layout==null)return;
        int top=getTotalPaddingTop(), first=layout.getLineForVertical(Math.max(0,getScrollY()-top));
        int last=layout.getLineForVertical(getScrollY()+getHeight());
        Editable text=getText();
        for(int i=first;i<=last;i++) {
            int start=layout.getLineStart(i), end=layout.getLineEnd(i);
            if(start>0 && text.charAt(start-1)!='\n') continue;
            String line=text.subSequence(start,end).toString().replaceFirst("\\s+$", "");
            if (!item(line)) continue;
            float y=top+(layout.getLineTop(i)+layout.getLineBottom(i))/2f;
            for(int x=0;x<2;x++)for(int r=-1;r<=1;r++)
                canvas.drawCircle(screen.dp(10+5*x),y+screen.dp(5*r),screen.dp(1.5f),dots);
        }
    }
    @Override
    public boolean onTouchEvent(MotionEvent event) {
        if (event.getActionMasked() == MotionEvent.ACTION_DOWN && getLayout() != null) {
            Layout layout = getLayout();
            int y = (int) (event.getY() + getScrollY() - getTotalPaddingTop());
            int line = layout.getLineForVertical(y);
            int start = layout.getLineStart(line), end = layout.getLineEnd(line);
            Editable text = getText();
            boolean firstLine = start == 0 || text.charAt(start - 1) == '\n';
            if (firstLine && event.getX() < getPaddingLeft() && item(text.subSequence(start, end).toString())) {
                anchor = start;
                downX = event.getRawX();
                getParent().requestDisallowInterceptTouchEvent(true);
                return true;
            }
            Marker task = taskOnLine(start, end);
            if (task != null && y >= layout.getLineTop(line) && y < layout.getLineBottom(line)) {
                float x = event.getX() + getScrollX() - getTotalPaddingLeft();
                float left = layout.getPrimaryHorizontal(text.getSpanStart(task));
                float right = layout.getPrimaryHorizontal(text.getSpanEnd(task));
                if (x >= Math.min(left, right) && x <= Math.max(left, right)) {
                    pressed = task;
                    downY = event.getRawY();
                    downX = event.getRawX();
                    return true;
                }
            }
        }
        if (pressed != null) {
            if (event.getActionMasked() == MotionEvent.ACTION_UP) {
                Marker task = pressed;
                pressed = null;
                int slop = ViewConfiguration.get(getContext()).getScaledTouchSlop();
                if (Math.abs(event.getRawY() - downY) <= slop
                        && Math.abs(event.getRawX() - downX) <= slop && getText().getSpanEnd(task) >= 0)
                    toggle(task);
            } else if (event.getActionMasked() == MotionEvent.ACTION_CANCEL) pressed = null;
            return true;
        }
        if (anchor >= 0) {
            if (event.getActionMasked() == MotionEvent.ACTION_UP) {
                int start = anchor;
                anchor = -1;
                screen.dragIndent(start, event.getRawX() - downX);
            } else if (event.getActionMasked() == MotionEvent.ACTION_CANCEL) anchor = -1;
            return true;
        }
        return super.onTouchEvent(event);
    }
}
