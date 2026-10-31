package com.guardianx.mobile;

import android.app.*;
import android.content.*;
import android.graphics.Color;
import android.os.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.json.*;

/** App-owned incident alert feed. No Telegram/BotFather integration.
 *  Foreground polling is for a connected pilot; Android may stop the service,
 *  especially on recent OS versions or under aggressive battery management.
 */
public class AlertService extends Service {
    static final int MONITOR_ID=8001;
    static final String MONITOR_CHANNEL="gx_monitor_v25", INCIDENT_CHANNEL="gx_incident_v25";
    private final Handler handler=new Handler(Looper.getMainLooper());
    private final Map<String,Integer> lastPhotoCount=new HashMap<>();
    private final Set<String> seen=new HashSet<>();
    private final Map<String,Integer> activeNotifs=new HashMap<>();
    private volatile String base="",token="";
    private volatile int generation=0;
    private volatile boolean destroyed=false;
    private volatile boolean busy=false;
    private boolean monitorConnected=false;
    private final Runnable poll=new Runnable(){@Override public void run(){if(!busy){busy=true;new Thread(()->{try{check();}finally{busy=false;}},"gx-incident-poll").start();}handler.postDelayed(this,5000);}};

    @Override public void onCreate(){super.onCreate();createChannels();startForeground(MONITOR_ID,buildMonitor());}
    @Override public int onStartCommand(Intent i,int flags,int startId){
        String oldToken=token,oldBase=base;generation++;
        if(i!=null){if(i.hasExtra("server_url"))base=i.getStringExtra("server_url");if(i.hasExtra("token"))token=i.getStringExtra("token");}
        if(base==null||base.isEmpty())base=getSharedPreferences(MainActivity.PREFS,0).getString(MainActivity.URL_KEY,"");
        if(token==null||token.isEmpty())token=getSharedPreferences(MainActivity.PREFS,0).getString(MainActivity.TOKEN_KEY,"");
        if(!java.util.Objects.equals(oldToken,token)||!java.util.Objects.equals(oldBase,base)){clearIncidentNotifications();monitorConnected=false;}
        handler.removeCallbacks(poll);if(base!=null&&!base.isEmpty()&&token!=null&&!token.isEmpty())handler.post(poll);
        else stopSelf();
        return START_NOT_STICKY;
    }
    private void check(){
        final int request=generation;final String requestToken=token,requestBase=base;
        try{JSONObject root=new JSONObject(http(requestBase+"/api/response/overview?view=active",requestToken));
            handler.post(()->{if(!destroyed&&request==generation&&requestToken.equals(getSharedPreferences(MainActivity.PREFS,0).getString(MainActivity.TOKEN_KEY,"")))applyOverview(root);});
        }catch(SecurityException expired){handler.post(()->{if(destroyed||request!=generation)return;Intent b=new Intent("com.guardianx.mobile.SESSION_EXPIRED");b.setPackage(getPackageName());sendBroadcast(b);stopSelf();});}
        catch(Exception error){handler.post(()->{if(!destroyed&&request==generation)setMonitorConnected(false);});}
    }
    private void applyOverview(JSONObject root){
            JSONArray items=root.optJSONArray("items");if(items==null)return;
            Set<String> current=new HashSet<>();
            for(int idx=0;idx<items.length();idx++){
                JSONObject item=items.optJSONObject(idx);if(item==null)continue;
                String id=item.optString("incident_id","");if(id.isEmpty())continue;
                if(item.optInt("acknowledged",0)!=0||"RESOLVED".equals(item.optString("response_state")))continue;
                current.add(id);
                int photos=item.optInt("photo_count",0);
                if(!seen.contains(id)||lastPhotoCount.getOrDefault(id,-1)!=photos){
                    boolean first=!seen.contains(id);
                    seen.add(id);lastPhotoCount.put(id,photos);
                    notifyIncident(item,first);
                    if(first){Intent b=new Intent("com.guardianx.mobile.ALERT");b.setPackage(getPackageName());
                        b.putExtra("incident_id",id);b.putExtra("message",item.optString("event","EMERGENCY"));
                        b.putExtra("risk",item.optDouble("risk_score",0));sendBroadcast(b);}
                }
            }
            setMonitorConnected(true);
            for(String id:new HashSet<>(activeNotifs.keySet()))if(!current.contains(id)&&root.optInt("total",items.length())<=items.length()){
                ((NotificationManager)getSystemService(NOTIFICATION_SERVICE)).cancel(activeNotifs.remove(id));
                seen.remove(id);lastPhotoCount.remove(id);
            }
    }
    private void clearIncidentNotifications(){
        NotificationManager manager=(NotificationManager)getSystemService(NOTIFICATION_SERVICE);
        for(Integer id:activeNotifs.values())manager.cancel(id);
        activeNotifs.clear();seen.clear();lastPhotoCount.clear();
    }
    private void setMonitorConnected(boolean connected){
        if(monitorConnected==connected)return;
        monitorConnected=connected;
        ((NotificationManager)getSystemService(NOTIFICATION_SERVICE)).notify(MONITOR_ID,buildMonitor());
    }
    private String http(String url,String bearer)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setConnectTimeout(3500);c.setReadTimeout(3500);
        c.setRequestProperty("Authorization","Bearer "+bearer);c.setRequestProperty("Accept","application/json");
        int code=c.getResponseCode();InputStream stream=code<400?c.getInputStream():c.getErrorStream();
        StringBuilder sb=new StringBuilder();if(stream!=null)try(BufferedReader r=new BufferedReader(new InputStreamReader(stream,StandardCharsets.UTF_8))){for(String line;(line=r.readLine())!=null;)sb.append(line);}
        c.disconnect();if(code==401||code==403)throw new SecurityException("Session inactive");if(code<200||code>=300)throw new IOException("Server: "+code);return sb.toString();
    }
    private void createChannels(){
        NotificationManager n=(NotificationManager)getSystemService(NOTIFICATION_SERVICE);
        NotificationChannel mon=new NotificationChannel(MONITOR_CHANNEL,"Guardian X monitoring",NotificationManager.IMPORTANCE_LOW);
        mon.setDescription("Continuous connected monitoring; you can stop this service in the app");n.createNotificationChannel(mon);
        NotificationChannel alerts=new NotificationChannel(INCIDENT_CHANNEL,"Guardian X EMERGENCY",NotificationManager.IMPORTANCE_HIGH);
        alerts.setDescription("Fire / SOS incident notifications requiring acknowledgement");alerts.enableVibration(true);
        alerts.setLockscreenVisibility(Notification.VISIBILITY_PRIVATE);n.createNotificationChannel(alerts);
    }
    private Notification buildMonitor(){return new Notification.Builder(this,MONITOR_CHANNEL)
        .setSmallIcon(R.drawable.guardian_x_notify).setContentTitle("GUARDIAN-X MONITORING")
        .setContentText(monitorConnected?"Checking incidents · server connected":"SERVER UNREACHABLE · alerts may be delayed")
        .setOngoing(true).setCategory(Notification.CATEGORY_SERVICE).build();}
    private void notifyIncident(JSONObject event,boolean sound){
        String id=event.optString("incident_id","");JSONObject context=event.optJSONObject("context");
        GuardianPush.notify(this,id,("DEMO".equals(event.optString("data_source"))?"SIMULATION · ":"")+event.optString("event","EMERGENCY"),
            event.optString("device_id",""),context==null?"":context.optString("site",""),event.optInt("photo_count",0),sound);
        activeNotifs.put(id,GuardianPush.notificationId(id));
    }
    @Override public IBinder onBind(Intent i){return null;}
    @Override public void onDestroy(){destroyed=true;generation++;handler.removeCallbacks(poll);clearIncidentNotifications();stopForeground(STOP_FOREGROUND_REMOVE);super.onDestroy();}
    @Override public void onTimeout(int startId,int fgsType){stopSelf(startId);}
    @Override public void onTimeout(int startId){if(Build.VERSION.SDK_INT>=34)stopSelf(startId);}
}
