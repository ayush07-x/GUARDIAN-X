package com.guardianx.mobile;
import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;
import java.util.Map;
public final class GuardianMessagingService extends FirebaseMessagingService {
    @Override public void onNewToken(String token){GuardianPush.register(getApplicationContext(),token);}
    @Override public void onMessageReceived(RemoteMessage message){
        Map<String,String> d=message.getData();String binding=GuardianPush.prefs(this).getString(GuardianPush.BINDING,"");
        if(binding.isEmpty()||!binding.equals(d.get("binding"))||GuardianPush.prefs(this).getString(MainActivity.TOKEN_KEY,"").isEmpty())return;
        int revision=0;try{revision=Integer.parseInt(d.getOrDefault("revision","0"));}catch(NumberFormatException ignored){}
        GuardianPush.receipt(this,d);
        GuardianPush.notify(this,d.getOrDefault("incident_id",""),
            ("DEMO".equals(d.get("data_source"))?"SIMULATION · ":"")+d.getOrDefault("event","Incident update"),
            d.getOrDefault("device_id",""),d.getOrDefault("site",""),revision,revision==0);
    }
}
