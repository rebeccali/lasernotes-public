package dev.lasernotes;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import java.util.regex.Matcher;
import org.json.JSONObject;

public class WidgetAction extends Activity {
    public void onCreate(Bundle saved){
        super.onCreate(saved);
        Intent intent=getIntent();String id=intent.getStringExtra("id");
        if(id!=null)synchronized(Store.class){
            JSONObject n=Store.get(this,id);
            if(n!=null && n.optString("state").equals("active")){
                if(!intent.hasExtra("index")){
                    startActivity(new Intent(this,Capture.class).setFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("id",id));
                }else if(n.optLong("updated")==intent.getLongExtra("updated",-1)){
                    String[] lines=n.optString("body").split("\n",-1);int i=intent.getIntExtra("index",-1);
                    if(i>=0 && i<lines.length){
                        Matcher m=Format.TASK.matcher(lines[i]);
                        if(m.matches()){
                            lines[i]=lines[i].substring(0,m.start(2))+(m.group(2).equals(" ")?"x":" ")+lines[i].substring(m.end(2));
                            Store.put(n,"body",String.join("\n",lines));Store.dirty(this,n);
                            Widget.refresh(this);Sync.schedule(this);Sync.start(this);
                        }
                    }
                }
            }
        }
        finish();
    }
}
