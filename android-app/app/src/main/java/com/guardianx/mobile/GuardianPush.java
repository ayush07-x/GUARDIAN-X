package com.guardianx.mobile;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Build;
import com.google.firebase.FirebaseApp;
import com.google.firebase.messaging.FirebaseMessaging;
import org.json.JSONObject;
import java.net.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Optional Firebase registration; the app still runs on a LAN without Firebase configuration. */
public final class GuardianPush {
    static final ExecutorService IO=Executors.newSingleThreadExecutor();
    static final String BINDING="push_binding", FCM_TOKEN="fcm_token";
    static SharedPreferences prefs(Context c){return c.getSharedPreferences(MainActivity.PREFS,0);}
    static void sync(Context context){
        flushReceipts(context.getApplicationContext());
        Context c=context.getApplicationContext();
        try{
            if(FirebaseApp.getApps(c).isEmpty()&&FirebaseApp.initializeApp(c)==null)return;
            if(prefs(c).getString(MainActivity.TOKEN_KEY,"").isEmpty())return;
            FirebaseMessaging.getInstance().getToken().addOnSuccessListener(value->register(c,value));
        }catch(IllegalStateException unavailable){ /* No google-services.json: LAN monitoring remains available. */ }
    }
    static void register(Context c,String value){
        SharedPreferences p=prefs(c);String session=p.getString(MainActivity.TOKEN_KEY,""),base=p.getString(MainActivity.URL_KEY,"");
        if(session.isEmpty()||base.isEmpty())return;
        String binding=p.getString(BINDING,"");
        if(binding.isEmpty()||!(base+"|"+session).equals(p.getString("push_owner",""))){binding=UUID.randomUUID().toString().replace("-","");p.edit().putString(BINDING,binding).putString("push_owner",base+"|"+session).apply();}
        final String bound=binding;p.edit().putString(FCM_TOKEN,value).apply();
        IO.execute(()->{try{if(!session.equals(p.getString(MainActivity.TOKEN_KEY,""))||!bound.equals(p.getString(BINDING,"")))return;JSONObject body=new JSONObject().put("token",value).put("binding",bound);
            JSONObject result=new JSONObject(request(base+"/api/mobile/push/register",session,body.toString()));
            if(session.equals(p.getString(MainActivity.TOKEN_KEY,"")))p.edit().putBoolean("push_configured",result.optBoolean("configured")).apply();
        }catch(Exception ignored){if(session.equals(p.getString(MainActivity.TOKEN_KEY,"")))p.edit().putBoolean("push_configured",false).apply();}});
    }
    static void receipt(Context c,java.util.Map<String,String> data){
        if(data.get("job_id")==null||data.get("receipt_key")==null)return;
        try{JSONObject b=new JSONObject().put("job_id",Long.parseLong(data.get("job_id"))).put("receipt_key",data.get("receipt_key")).put("binding",data.get("binding"));
            synchronized(GuardianPush.class){java.util.Set<String> values=new java.util.HashSet<>(prefs(c).getStringSet("pending_receipts",new java.util.HashSet<>()));if(values.size()<500)values.add(b.toString());prefs(c).edit().putStringSet("pending_receipts",values).apply();}flushReceipts(c);
        }catch(Exception ignored){}
    }
    static void flushReceipts(Context c){final String session=prefs(c).getString(MainActivity.TOKEN_KEY,""),base=prefs(c).getString(MainActivity.URL_KEY,"");if(session.isEmpty()||base.isEmpty())return;
        IO.execute(()->{java.util.Set<String> pending;synchronized(GuardianPush.class){pending=new java.util.HashSet<>(prefs(c).getStringSet("pending_receipts",new java.util.HashSet<>()));}
            for(String raw:pending){if(!session.equals(prefs(c).getString(MainActivity.TOKEN_KEY,"")))return;boolean remove=false;try{JSONObject b=new JSONObject(raw);if(!b.optString("binding").equals(prefs(c).getString(BINDING,"")))remove=true;else{request(base+"/api/mobile/push/receipt",session,raw);remove=true;}}catch(Exception unavailable){}
                if(remove)synchronized(GuardianPush.class){java.util.Set<String> values=new java.util.HashSet<>(prefs(c).getStringSet("pending_receipts",new java.util.HashSet<>()));values.remove(raw);prefs(c).edit().putStringSet("pending_receipts",values).apply();}}
        });
    }
    static void clear(Context c){
        SharedPreferences p=prefs(c);String session=p.getString(MainActivity.TOKEN_KEY,""),base=p.getString(MainActivity.URL_KEY,"");
        String token=p.getString(FCM_TOKEN,""),binding=p.getString(BINDING,"");
        p.edit().remove("pending_receipts").remove(BINDING).putBoolean("push_configured",false).apply();
        ((NotificationManager)c.getSystemService(Context.NOTIFICATION_SERVICE)).cancelAll();
        if(!session.isEmpty()&&!token.isEmpty()&&!binding.isEmpty())IO.execute(()->{try{request(base+"/api/mobile/push/unregister",session,new JSONObject().put("token",token).put("binding",binding).toString());}catch(Exception ignored){}});
    }
    static String request(String url,String token,String body)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setConnectTimeout(4000);c.setReadTimeout(5000);c.setRequestMethod("POST");
        c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Content-Type","application/json");c.setDoOutput(true);
        try{try(OutputStream out=c.getOutputStream()){out.write(body.getBytes(StandardCharsets.UTF_8));}
            if(c.getResponseCode()!=200)throw new IOException("Push registration failed");
            try(BufferedReader in=new BufferedReader(new InputStreamReader(c.getInputStream(),StandardCharsets.UTF_8))){StringBuilder text=new StringBuilder();String line;while((line=in.readLine())!=null)text.append(line);return text.toString();}
        }finally{c.disconnect();}
    }
    static int notificationId(String id){return 20000+(id.hashCode()&0x3fffffff)%100000;}
    static void notify(Context c,String id,String event,String device,String site,int revision,boolean sound){
        if(id.isEmpty()||(Build.VERSION.SDK_INT>=33&&c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED))return;
        NotificationManager manager=(NotificationManager)c.getSystemService(Context.NOTIFICATION_SERVICE);
        NotificationChannel channel=new NotificationChannel(AlertService.INCIDENT_CHANNEL,"Guardian X EMERGENCY",NotificationManager.IMPORTANCE_HIGH);
        channel.enableVibration(true);channel.setLockscreenVisibility(Notification.VISIBILITY_PRIVATE);manager.createNotificationChannel(channel);
        String key="revision_"+id;int previous=prefs(c).getInt(key,-1);
        if(previous>revision)return;
        prefs(c).edit().putInt(key,revision).apply();
        Intent open=new Intent(c,MainActivity.class).setAction("com.guardianx.mobile.OPEN_INCIDENT").putExtra("incident_id",id)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent intent=PendingIntent.getActivity(c,notificationId(id),open,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
        String text=site+" · "+device+" · "+(revision>0?"Incident photo available":"Open incident details");
        Notification n=new Notification.Builder(c,AlertService.INCIDENT_CHANNEL).setSmallIcon(R.drawable.guardian_x_notify)
            .setContentTitle("GUARDIAN-X · "+event).setContentText(text).setStyle(new Notification.BigTextStyle().bigText(text))
            .setContentIntent(intent).setColor(Color.rgb(255,54,72)).setCategory(Notification.CATEGORY_ALARM)
            .setVisibility(Notification.VISIBILITY_PRIVATE).setAutoCancel(true).setOnlyAlertOnce(!sound||previous>=0).build();
        manager.notify(notificationId(id),n);
    }
}
