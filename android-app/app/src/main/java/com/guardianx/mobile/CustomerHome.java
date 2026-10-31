package com.guardianx.mobile;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.view.View;
import android.widget.*;
import org.json.*;
import java.net.URLEncoder;
import java.util.Locale;

/** Simple customer home. All data comes from the authenticated, customer-scoped API. */
final class CustomerHome {
    private final MainActivity a;
    private boolean disposed=false, busy=false;
    private int generation=0, chartGeneration=0;
    private String selected="",metric="temperature";
    private double serverTime=0;private long receivedMono=0,ageMinute=-1;private JSONObject snapshot;
    private final android.os.Handler freshness=new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable expire=new Runnable(){public void run(){if(disposed)return;expireReadings();freshness.postDelayed(this,1000);}};
    private double now(){return serverTime+Math.max(0,android.os.SystemClock.elapsedRealtime()-receivedMono)/1000.0;}
    private String last(JSONObject d){double ts=d.optDouble("reading_received_at",0);return ts>0?GxLanguage.age(a,now()-ts)+" · "+android.text.format.DateFormat.format("dd MMM, HH:mm:ss",(long)(ts*1000)):GxLanguage.t(a,"Not received");}
    private void expireReadings(){if(snapshot==null)return;boolean changed=false;try{for(int i=0;i<devices.length();i++){JSONObject d=devices.optJSONObject(i);if(d==null)continue;if(d.optBoolean("telemetry_live")&&(d.isNull("reading_received_at")||now()-d.optDouble("reading_received_at")>15)){d.put("telemetry_live",false).put("sensor_fault",false).put("signal_state","UNKNOWN").put("risk_index",JSONObject.NULL).put("predictive_risk",JSONObject.NULL);JSONObject v=d.optJSONObject("readings"),h=d.optJSONObject("diagnostics");if(v!=null){java.util.Iterator<String> k=v.keys();while(k.hasNext())v.put(k.next(),JSONObject.NULL);}if(h!=null){java.util.Iterator<String> k=h.keys();while(k.hasNext())h.put(k.next(),JSONObject.NULL);}changed=true;}if("ONLINE".equals(d.optString("status"))&&(d.isNull("last_seen")||now()-d.optDouble("last_seen")>30)){d.put("status","OFFLINE");changed=true;}}if(changed)render(snapshot);else if(ageMinute!=(long)(now()/60))renderReadings();ageMinute=(long)(now()/60);}catch(JSONException ignored){}}

    private JSONArray devices=new JSONArray();
    private JSONArray assignedFacilities=new JSONArray();
    private String activeFacilityId="",activeFacilityType="other";
    private Spinner facilityPicker;
    private TextView facilityHeading, facilityLocations;
    private boolean bindingFacility=false;
    private java.util.List<String> previousFacilityLabels=new java.util.ArrayList<>();
    private LinearLayout readings,safety,safetyTools;
    private boolean moreSensors=false; private Button moreButton; private int minutes=60; private double historyStart,historyEnd;
    private TextView welcome,facility,counts,connection,deviceStatus,riskState,chartTitle,chartNote;
    private Spinner picker;
    private HistoryChart chart;
    private boolean binding=false;
    private java.util.List<String> previousLabels=new java.util.ArrayList<>();
    private String chartKey="",chartMetric="";
    private final String[][] fields={{"temperature","Temperature","°C","temperature_sensor_ok"},{"flame","Flame","state","flame_sensor_ok"},{"smoke","Smoke","index /100","smoke_sensor_ok"},{"humidity","Humidity","%RH","temperature_sensor_ok"},{"motion","Motion","state",""},{"sos","SOS button","state",""}};
    CustomerHome(MainActivity activity){a=activity;}
    void dispose(){disposed=true;generation++;chartGeneration++;freshness.removeCallbacks(expire);snapshot=null;}
    private boolean current(String token,String base,int g){return !disposed&&generation==g&&token.equals(a.token)&&base.equals(a.base)&&!a.isFinishing();}
    private void addText(LinearLayout target,TextView t){a.margin(t,0,a.dp(8),0,a.dp(8));target.addView(t);}
    void show(){
        a.root.removeAllViews();
        LinearLayout header=new LinearLayout(a);header.setPadding(a.dp(16),a.dp(10),a.dp(12),a.dp(10));header.setGravity(android.view.Gravity.CENTER_VERTICAL);
        TextView name=a.tv("GUARDIAN-X",20,a.white);name.setTypeface(null,1);header.addView(name,new LinearLayout.LayoutParams(0,-2,1));
        Button settings=a.btn("English / हिन्दी");header.addView(settings);settings.setOnClickListener(v->a.showLanguage());a.root.addView(header);
        ScrollView scroll=new ScrollView(a);scroll.setFillViewport(true);scroll.setSmoothScrollingEnabled(!a.reducedMotion());
        a.content=new LinearLayout(a);a.content.setOrientation(LinearLayout.VERTICAL);a.content.setPadding(a.dp(18),a.dp(14),a.dp(18),a.dp(26));scroll.addView(a.content);
        a.root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));LinearLayout c=a.content;
        safety=new LinearLayout(a);safety.setOrientation(1);safety.addView(a.tv("Checking safety records…",16,a.muted));
        LinearLayout hero=new LinearLayout(a);hero.setGravity(android.view.Gravity.CENTER_VERTICAL);hero.setPadding(a.dp(16),a.dp(16),a.dp(16),a.dp(16));hero.setBackground(new GxNeonDrawable(a.blue,a.red,a.dp(16),true));
        LinearLayout copy=new LinearLayout(a);copy.setOrientation(LinearLayout.VERTICAL);hero.addView(copy,new LinearLayout.LayoutParams(0,-2,1));
        facilityHeading=a.tv("My Facility",14,a.blue);facilityHeading.setTypeface(null,1);copy.addView(facilityHeading);
        facility=a.tv("Loading your facility…",23,a.white);facility.setTypeface(null,1);addText(copy,facility);
        welcome=a.tv("Welcome back",13,a.muted);copy.addView(welcome);
        hero.addView(new GxIconView(a,"home"),new LinearLayout.LayoutParams(a.dp(64),a.dp(70)));a.margin(hero,0,a.dp(12),0,0);c.addView(hero);
        facilityPicker=new Spinner(a);facilityPicker.setContentDescription("Switch between your assigned facilities");facilityPicker.setMinimumHeight(a.dp(48));facilityPicker.setVisibility(View.GONE);c.addView(facilityPicker,new LinearLayout.LayoutParams(-1,a.dp(54)));
        facilityPicker.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){public void onNothingSelected(AdapterView<?> p){}public void onItemSelected(AdapterView<?> p,View v,int position,long id){
            if(bindingFacility||position<0||position>=assignedFacilities.length())return;
            JSONObject item=assignedFacilities.optJSONObject(position);if(item==null)return;
            String idValue=item.optString("building_id");if(idValue.isEmpty()||idValue.equals(activeFacilityId))return;
            activeFacilityId=idValue;selected="";chartKey="";chartGeneration++;chart.clear();busy=false;refresh();
        }});
        facilityLocations=a.tv("",12,a.muted);addText(c,facilityLocations);
        c.addView(safety);
        counts=a.tv("Loading device counts…",16,a.white);counts.setVisibility(View.VISIBLE);addText(c,counts);
        connection=a.tv("Connecting…",13,a.muted);addText(c,connection);
        a.alertBanner=a.tv("Checking alerts…",14,a.white);a.alertBanner.setPadding(a.dp(14),a.dp(12),a.dp(14),a.dp(12));a.alertBanner.setBackground(a.panel(a.gxStroke));a.alertBanner.setFocusable(true);a.alertBanner.setOnClickListener(v->a.openResponseCenter());c.addView(a.alertBanner);a.alertBanner.setVisibility(View.GONE);
        TextView label=a.tv("Sensor overview",20,a.white);label.setTypeface(null,1);addText(c,label);
        picker=new Spinner(a);picker.setContentDescription("Choose your device");c.addView(picker,new LinearLayout.LayoutParams(-1,a.dp(54)));
        picker.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){public void onNothingSelected(AdapterView<?> p){} public void onItemSelected(AdapterView<?> p,View v,int pos,long id){
            if(binding||pos>=devices.length())return;JSONObject d=devices.optJSONObject(pos);if(d==null)return;
            String next=d.optString("device_id");if(next.equals(selected))return;selected=next;renderReadings();loadHistory();
        }});
        deviceStatus=a.tv("",13,a.muted);addText(c,deviceStatus);
        riskState=a.tv("Sensor fusion risk · unavailable",12,a.muted);addText(c,riskState);
        readings=new LinearLayout(a);readings.setOrientation(LinearLayout.VERTICAL);c.addView(readings);
        moreButton=a.btn("More sensors +");moreButton.setTextSize(12);moreButton.setOnClickListener(v->{moreSensors=!moreSensors;moreButton.setText(moreSensors?"Fewer sensors −":"More sensors +");if(!moreSensors&&!metric.equals("temperature")&&!metric.equals("flame")&&!metric.equals("smoke"))metric="temperature";renderReadings();loadHistory();});c.addView(moreButton);
        LinearLayout heading=new LinearLayout(a);heading.setGravity(android.view.Gravity.CENTER_VERTICAL);chartTitle=a.tv("Temperature · °C",18,a.white);chartTitle.setTypeface(null,1);heading.addView(chartTitle,new LinearLayout.LayoutParams(0,-2,1));Spinner period=new Spinner(a);period.setContentDescription("Sensor history period");period.setAdapter(new ArrayAdapter<String>(a,android.R.layout.simple_spinner_dropdown_item,GxLanguage.translated(a,new String[]{"15 min","1 hour","6 hours","24 hours"})));period.setSelection(1);heading.addView(period,new LinearLayout.LayoutParams(a.dp(112),a.dp(48)));a.margin(heading,0,a.dp(14),0,a.dp(8));c.addView(heading);
        chart=new HistoryChart();c.addView(chart,new LinearLayout.LayoutParams(-1,a.dp(225)));chartNote=a.tv("Select a device to view its history.",12,a.muted);addText(c,chartNote);period.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){public void onNothingSelected(AdapterView<?> p){}public void onItemSelected(AdapterView<?> p,View v,int pos,long id){int next=new int[]{15,60,360,1440}[pos];if(next!=minutes){minutes=next;chart.clear();loadHistory();}}});
        safetyTools=new LinearLayout(a);safetyTools.setOrientation(1);a.margin(safetyTools,0,a.dp(14),0,a.dp(10));c.addView(safetyTools);
        LinearLayout actions=new LinearLayout(a);Button refresh=a.btn("Refresh"),help=a.btn("Get help");actions.addView(refresh,new LinearLayout.LayoutParams(0,-2,1));actions.addView(help,new LinearLayout.LayoutParams(0,-2,1));c.addView(actions);
        refresh.setOnClickListener(v->refresh());help.setText("Report a device issue");help.setOnClickListener(v->{JSONObject d=selectedDevice();android.content.Intent intent=new android.content.Intent(a,OperationsActivity.class).putExtra("view","support").putExtra("new_ticket",true);if(d!=null)intent.putExtra("device_id",d.optString("device_id")).putExtra("issue_subject","Device issue — "+d.optString("name")).putExtra("issue_description",d.optString("name")+" · "+(d.optBoolean("telemetry_live")?"Fresh report":"Data unavailable")+". Last received "+last(d)+". Please inspect this device.");a.startActivity(intent);});
        Button alerts=a.btn("Enable phone alerts");a.margin(alerts,0,a.dp(10),0,0);c.addView(alerts);alerts.setOnClickListener(v->a.toggleBackgroundMonitor(alerts));
        addText(c,a.tv("Tap a device, then a sensor. Unknown readings appear as —. Follow your local alarm and site response plan during an emergency.",12,a.muted));
        LinearLayout bottom=new LinearLayout(a);bottom.setBackgroundColor(Color.rgb(24,27,41));bottom.setPadding(a.dp(4),a.dp(6),a.dp(4),a.dp(6));String[] titles={"Home","Incidents","Support","Billing","Settings"},icons={"home","incidents","support","billing","settings"};
        for(int i=0;i<titles.length;i++){String title=titles[i];LinearLayout b=new LinearLayout(a);b.setOrientation(1);b.setGravity(android.view.Gravity.CENTER);b.setMinimumHeight(a.dp(76));b.setContentDescription(GxLanguage.t(a,title));b.setSelected(i==0);b.setFocusable(true);b.setClickable(true);if(i==0)b.setBackground(a.gxCardBackground(true));b.addView(new GxIconView(a,icons[i]),new LinearLayout.LayoutParams(a.dp(32),a.dp(34)));TextView navLabel=a.tv(title,14,a.white);navLabel.setGravity(android.view.Gravity.CENTER);navLabel.setMaxLines(2);b.addView(navLabel);bottom.addView(b,a.getResources().getConfiguration().fontScale>1.3f?new LinearLayout.LayoutParams(a.dp(112),-2):new LinearLayout.LayoutParams(0,-2,1));b.setOnClickListener(v->{if(title.equals("Home")){if(a.reducedMotion())scroll.scrollTo(0,0);else scroll.smoothScrollTo(0,0);}else if(title.equals("Support"))a.startActivity(new android.content.Intent(a,OperationsActivity.class).putExtra("view","support"));else if(title.equals("Settings"))a.showCustomerSettings();else if(title.equals("Billing"))a.showNativeBilling();else a.openResponseCenter();});}if(a.getResources().getConfiguration().fontScale>1.3f){HorizontalScrollView navScroll=new HorizontalScrollView(a);navScroll.addView(bottom);a.root.addView(navScroll);}else a.root.addView(bottom);
        freshness.postDelayed(expire,1000);a.animateIn(c);
    }
    void refresh(){
        if(disposed||busy||a.token.isEmpty())return;busy=true;GuardianPush.flushReceipts(a);final String t=a.token,u=a.base,facilityId=activeFacilityId;final int g=generation;
        a.io.execute(()->{try{
            JSONObject data=new JSONObject(a.http(u+"/api/customer/home"+(facilityId.isEmpty()?"":"?building_id="+URLEncoder.encode(facilityId,"UTF-8")),"GET",null,t));
            a.runOnUiThread(()->{if(!current(t,u,g)||!facilityId.equals(activeFacilityId))return;busy=false;serverTime=data.optDouble("server_time",System.currentTimeMillis()/1000.0);receivedMono=android.os.SystemClock.elapsedRealtime();snapshot=data;render(data);loadSafety();a.checkBillingReminder();});
        }catch(Exception e){a.runOnUiThread(()->{if(!current(t,u,g)||!facilityId.equals(activeFacilityId))return;busy=false;
            String msg=e.getMessage();if(msg!=null&&msg.startsWith("HTTP 403")&&!facilityId.isEmpty()){
                // Facility assignment may have been revoked. Reload owned choices, not a stale site.
                activeFacilityId="";selected="";busy=false;refresh();return;
            }
            if(msg!=null&&(msg.startsWith("HTTP 401")||msg.startsWith("HTTP 403"))){a.logout();return;}
            snapshot=null;devices=new JSONArray();selected="";chartGeneration++;chart.clear();readings.removeAllViews();picker.setAdapter(null);previousLabels.clear();picker.setEnabled(false);
            counts.setText("Device counts unavailable");connection.setText("Connection lost. Trying again…");deviceStatus.setText("Current readings unavailable");riskState.setText("Sensor fusion risk · unavailable");chartNote.setText("History unavailable. Tap Refresh to try again.");
            a.alertBanner.setVisibility(View.VISIBLE);a.alertBanner.setText("Connection lost · check local alarms and incident updates");a.alertBanner.setTextColor(a.red);
        });}});
    }
    private void openSafety(String view){a.startActivity(new android.content.Intent(a,SafetyActivity.class).putExtra("view",view).putExtra("building_id",activeFacilityId));}
    private void loadSafety(){final String t=a.token,u=a.base,facilityId=activeFacilityId;final int g=generation;a.io.execute(()->{try{JSONObject d=new JSONObject(a.http(u+"/api/safety/home"+(facilityId.isEmpty()?"":"?building_id="+URLEncoder.encode(facilityId,"UTF-8")),"GET",null,t));a.runOnUiThread(()->{if(current(t,u,g)&&facilityId.equals(activeFacilityId))renderSafety(d);});}catch(Exception e){a.runOnUiThread(()->{if(current(t,u,g)&&facilityId.equals(activeFacilityId)){safety.removeAllViews();safetyTools.removeAllViews();safety.addView(a.tv("Safety status unavailable. Check local alarms and reconnect.",17,Color.rgb(246,193,105)));}});}});}
    private void renderSafety(JSONObject d){
        safety.removeAllViews();safetyTools.removeAllViews();TextView title=a.tv("Current monitoring",20,a.white);title.setTypeface(null,1);safety.addView(title);LinearLayout stats=new LinearLayout(a);String[][] values={{"Connected",d.optInt("connected_devices")+" / "+d.optInt("total_devices")},{"Attention",String.valueOf(d.optInt("needs_attention"))},{"Incidents",String.valueOf(d.optInt("open_incidents"))}};
        for(String[] item:values){LinearLayout tile=new LinearLayout(a);tile.setOrientation(1);tile.setPadding(a.dp(10),a.dp(10),a.dp(7),a.dp(10));tile.setBackground(a.gxCardBackground(false));tile.addView(a.tv(item[0],11,a.muted));TextView value=a.tv(item[1],22,a.white);value.setTypeface(null,1);tile.addView(value);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);lp.setMargins(0,a.dp(10),a.dp(5),a.dp(6));stats.addView(tile,lp);}safety.addView(stats);
        JSONArray rows=d.optJSONArray("actions");if(rows!=null)for(int i=0;i<Math.min(2,rows.length());i++){JSONObject item=rows.optJSONObject(i);boolean danger="danger".equals(item.optString("severity"));Button b=a.btn(item.optString("title")+"\n"+item.optString("detail")+"  →");b.setTextSize(13);b.setGravity(android.view.Gravity.START|android.view.Gravity.CENTER_VERTICAL);b.setTextColor(danger?Color.rgb(255,177,188):Color.rgb(246,204,139));b.setBackground(a.panel(danger?a.red:Color.rgb(174,130,62)));a.margin(b,0,a.dp(4),0,a.dp(4));safety.addView(b);b.setOnClickListener(v->{if(item.has("incident_id"))a.startActivity(new android.content.Intent(a,IncidentActivity.class).putExtra("incident_id",item.optString("incident_id")));else if("drill".equals(item.optString("kind")))a.startActivity(new android.content.Intent(a,OperationsActivity.class).putExtra("view","readiness"));else openSafety(item.has("device_id")?"health":"checks");});}
        if(rows!=null&&rows.length()>2){Button more=a.btn("View all "+rows.length()+" actions");more.setOnClickListener(v->openSafety("actions"));safety.addView(more);}if(d.optInt("open_incidents")>0)a.closeBillingDialogs();JSONObject test=d.optJSONObject("last_system_test");String checked=test==null?"Not recorded":new java.text.SimpleDateFormat("dd MMM yyyy",Locale.getDefault()).format(new java.util.Date((long)(test.optDouble("occurred_at")*1000)))+" · "+test.optString("outcome");safetyTools.addView(a.tv(FacilityUi.readiness(activeFacilityType),18,a.white));addText(safetyTools,a.tv("Last system test · "+checked,13,a.muted));
        LinearLayout links=new LinearLayout(a);for(String[] item:new String[][]{{"Facility map","map"},{"Checks","checks"},{"Contacts","contacts"}}){LinearLayout b=new LinearLayout(a);b.setOrientation(1);b.setGravity(android.view.Gravity.CENTER);b.setPadding(a.dp(6),a.dp(10),a.dp(6),a.dp(10));b.setBackground(a.gxCardBackground(false));b.addView(new GxIconView(a,item[1].equals("contacts")?"users":item[1]),new LinearLayout.LayoutParams(a.dp(38),a.dp(40)));b.addView(a.tv(item[0],12,a.white));b.setContentDescription(item[0]);b.setClickable(true);b.setFocusable(true);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);lp.setMargins(0,0,a.dp(5),0);links.addView(b,lp);b.setOnClickListener(v->openSafety(item[1]));}safetyTools.addView(links);Button policy=a.btn("Emergency service policy & renewal notices");policy.setTextSize(12);policy.setOnClickListener(v->openSafety("policy"));safetyTools.addView(policy);addText(safetyTools,a.tv(d.optString("notice"),11,a.muted));
        final String t=a.token,u=a.base;final int g=generation;a.io.execute(()->{try{JSONObject p=new JSONObject(a.http(u+"/api/safety/policy","GET",null,t));JSONArray ns=p.optJSONArray("notices");if(ns!=null&&ns.length()>0){JSONObject n=ns.optJSONObject(0);int days=n.optInt("threshold_days");String message="Renewal notice · "+(days>0?days+" days before expiry":days==0?"Renewal due":Math.abs(days)+" days after expiry")+". Commercial grace: 7 days. Emergency functions remain available.";a.runOnUiThread(()->{if(current(t,u,g)&&policy.getParent()==safetyTools)safetyTools.addView(a.tv(message,12,a.muted));});}}catch(Exception ignored){}});
    }
    private void render(JSONObject data){
        JSONObject person=data.optJSONObject("customer");welcome.setText("Welcome, "+(person==null?"":person.optString("display_name","")));
        assignedFacilities=data.optJSONArray("facilities");if(assignedFacilities==null)assignedFacilities=new JSONArray();
        java.util.List<String> siteLabels=new java.util.ArrayList<>();int siteIndex=0;boolean found=false;
        for(int i=0;i<assignedFacilities.length();i++){
            JSONObject site=assignedFacilities.optJSONObject(i);if(site==null)continue;
            siteLabels.add(site.optString("name","Facility")+" · "+FacilityUi.heading(site.optString("site_type")).substring(3));
            if(activeFacilityId.equals(site.optString("building_id"))){siteIndex=i;found=true;}
        }
        if(!found&&assignedFacilities.length()>0){JSONObject first=assignedFacilities.optJSONObject(0);activeFacilityId=first==null?"":first.optString("building_id");siteIndex=0;}
        JSONObject chosen=assignedFacilities.optJSONObject(siteIndex);
        activeFacilityType=chosen==null?"other":chosen.optString("site_type","other");
        facilityHeading.setText(FacilityUi.heading(activeFacilityType));
        facility.setText(chosen==null?"No facility assigned":chosen.optString("name","Unnamed facility"));
        facilityLocations.setText(chosen==null?"Ask your Guardian X team to assign a facility.":"Monitored areas · "+FacilityUi.locations(activeFacilityType));
        bindingFacility=true;
        if(!siteLabels.equals(previousFacilityLabels)){
            facilityPicker.setAdapter(new ArrayAdapter<String>(a,android.R.layout.simple_spinner_dropdown_item,siteLabels));
            previousFacilityLabels=new java.util.ArrayList<>(siteLabels);
        }
        if(chosen!=null)facilityPicker.setSelection(siteIndex);
        facilityPicker.setVisibility(siteLabels.size()>1?View.VISIBLE:View.GONE);
        bindingFacility=false;
        JSONArray responseDevices=data.optJSONArray("devices");devices=new JSONArray();
        if(responseDevices!=null)for(int i=0;i<responseDevices.length();i++){
            JSONObject d=responseDevices.optJSONObject(i);
            if(d!=null&&!activeFacilityId.isEmpty()&&activeFacilityId.equals(d.optString("building_id")))devices.put(d);
        }
        int online=0,offline=0,faults=0,critical=0,index=0;java.util.List<String> labels=new java.util.ArrayList<>();boolean retained=false;
        for(int i=0;i<devices.length();i++){JSONObject d=devices.optJSONObject(i);if(d==null)continue;
            if("ONLINE".equals(d.optString("status")))online++;else offline++;
            if(d.optBoolean("sensor_fault"))faults++;if("CRITICAL".equals(d.optString("signal_state")))critical++;
            labels.add(d.optString("name",d.optString("device_id"))+" · "+state(d.optString("status")));
            if(selected.equals(d.optString("device_id"))){index=i;retained=true;}
        }
        counts.setText(devices.length()+" devices · "+online+" online · "+offline+" offline/inactive · "+faults+" faults");
        double newest=0;for(int i=0;i<devices.length();i++){JSONObject d=devices.optJSONObject(i);if(d!=null)newest=Math.max(newest,d.optDouble("reading_received_at",0));}
        connection.setText(newest>0?"Last physical sensor report · "+android.text.format.DateFormat.format("dd MMM, HH:mm",(long)(newest*1000)):"No physical sensor report available");
        a.alertBanner.setVisibility(critical>0||a.dangerActive?View.VISIBLE:View.GONE);
        a.alertBanner.setText(critical>0?"Alert reported by "+critical+" device(s) · Open incidents":a.dangerActive?"Incident alert received · Review incidents across facilities":"View incidents and response updates");a.alertBanner.setTextColor(critical>0||a.dangerActive?a.red:a.white);
        if(critical>0&&!a.dangerActive){
            a.dangerActive=true;a.closeBillingDialogs();
            a.dangerDialog=new android.app.AlertDialog.Builder(a).setTitle("Device alert reported")
                .setMessage("A device has reported a critical condition. Follow your local alarm and site response plan. Open incidents for the affected location and evidence.")
                .setPositiveButton("Open incidents",(dialog,which)->a.openResponseCenter()).setNegativeButton("Close",null).create();
            a.dangerDialog.show();
        }
        binding=true;
        ArrayAdapter<String> adapter=new ArrayAdapter<>(a,android.R.layout.simple_spinner_dropdown_item,labels);if(!labels.equals(previousLabels)){picker.setAdapter(adapter);previousLabels=new java.util.ArrayList<>(labels);}picker.setSelection(index);picker.setEnabled(!labels.isEmpty());
        if(!retained)selected=devices.length()>0?devices.optJSONObject(index).optString("device_id"):"";
        binding=false;renderReadings();loadHistory();
    }
    private static String state(String s){switch(s){case "ONLINE":return "Online";case "OFFLINE":return "Offline";case "NEVER_SEEN":return "Awaiting connection";case "REVOKED":return "Disabled";case "ACCESS_INACTIVE":return "Plan inactive";default:return "Unknown";}}
    private JSONObject selectedDevice(){for(int i=0;i<devices.length();i++){JSONObject d=devices.optJSONObject(i);if(d!=null&&selected.equals(d.optString("device_id")))return d;}return null;}
    private void renderReadings(){
        readings.removeAllViews();JSONObject d=selectedDevice();moreButton.setVisibility(d==null?View.GONE:View.VISIBLE);if(d==null){deviceStatus.setText("No devices assigned yet. Contact your Guardian X team.");riskState.setText("Sensor fusion risk · unavailable");return;}boolean live=d.optBoolean("telemetry_live");deviceStatus.setText(d.optString("site_name")+" · "+state(d.optString("status"))+"\n"+(live?"Latest physical readings · tap a sensor for its graph":GxLanguage.t(a,"Data unavailable")+". "+GxLanguage.t(a,"Last received")+" "+last(d)+". "+GxLanguage.t(a,"Inspect connection")));JSONObject values=d.optJSONObject("readings"),health=d.optJSONObject("diagnostics");
        String risk="Sensor fusion risk · unavailable";
        if(live&&!d.isNull("risk_index")&&d.has("risk_index"))risk="Sensor fusion risk score · "+String.format(Locale.ROOT,"%.1f",d.optDouble("risk_index"))+" (reported value; not a safety certification)";
        if(live&&!d.isNull("predictive_risk")&&d.has("predictive_risk"))risk+="\nPredictive indicator · "+String.format(Locale.ROOT,"%.1f",d.optDouble("predictive_risk"))+" (experimental; not an emergency decision)";
        riskState.setText(risk);int columns=a.screenWidthDp()<700||a.getResources().getConfiguration().fontScale>1.25f?1:3;LinearLayout row=null;
        for(int i=0;i<(moreSensors?fields.length:3);i++){String[] f=fields[i];if(i%columns==0){row=new LinearLayout(a);row.setBaselineAligned(false);readings.addView(row);}Object raw=values==null?null:values.opt(f[0]);boolean binary=f[0].equals("flame")||f[0].equals("motion")||f[0].equals("sos"),fault=health!=null&&!f[3].isEmpty()&&!health.isNull(f[3])&&!health.optBoolean(f[3]),known=live&&!fault&&raw!=null&&raw!=JSONObject.NULL&&(raw instanceof Number||raw instanceof Boolean);
            String value=known?(binary?((raw instanceof Boolean?(Boolean)raw:((Number)raw).doubleValue()!=0)?"Detected":"Not detected"):String.format(Locale.ROOT,"%.1f",((Number)raw).doubleValue())):"—",diagnostic=!live?"No fresh report":health==null||f[3].isEmpty()||health.isNull(f[3])?"Health not reported":health.optBoolean(f[3])?"Reports OK":"Fault reported";
            LinearLayout tile=new LinearLayout(a);tile.setOrientation(1);tile.setPadding(a.dp(10),a.dp(12),a.dp(8),a.dp(12));tile.setMinimumHeight(a.dp(190));boolean detected=f[0].equals("flame")&&known&&value.equals("Detected");int border=fault?Color.rgb(200,157,82):detected?a.red:metric.equals(f[0])?(f[0].equals("temperature")?a.blue:Color.rgb(228,132,155)):a.gxStroke;tile.setBackground(a.panel(border));String symbol=i<3?f[0]:f[0].equals("humidity")?"temperature":f[0].equals("motion")?"device":"notifications";tile.addView(new GxIconView(a,symbol),new LinearLayout.LayoutParams(a.dp(40),a.dp(43)));tile.addView(a.tv(f[1],16,a.white));TextView number=a.tv(value,binary?15:25,detected?Color.rgb(255,166,181):a.white);number.setTypeface(null,1);a.margin(number,0,a.dp(7),0,a.dp(4));tile.addView(number);tile.addView(a.tv(binary?"Detection state":f[0].equals("smoke")?"Signal index (0–100)":f[2],13,a.muted));TextView note=a.tv(diagnostic,10,fault?Color.rgb(242,196,124):a.muted);a.margin(note,0,a.dp(7),0,0);tile.addView(note);JSONObject sensors=d.optJSONObject("sensors"),meta=sensors==null?null:sensors.optJSONObject(f[0]),interpretation=meta==null?null:meta.optJSONObject("interpretation");String meaning=!live?GxLanguage.t(a,"Data unavailable. Inspect the connection. Previous readings are not current."):interpretation==null?"":interpretation.optString(GxLanguage.hindi(a)?"hi":"en");if(!f[3].isEmpty()){tile.addView(a.tv("Not calibrated",14,Color.rgb(255,207,130)));tile.addView(a.tv("No verified calibration record",12,a.muted));}tile.addView(a.tv(GxLanguage.t(a,"Last received")+" "+last(d),12,a.muted));tile.addView(a.tv(meaning,14,a.white));if(f[0].equals("smoke")&&known&&meta!=null&&!meta.isNull("raw_input"))tile.addView(a.tv(GxLanguage.t(a,"Raw input")+": "+meta.optString("raw_input"),13,a.muted));tile.setFocusable(true);tile.setClickable(true);tile.setSelected(metric.equals(f[0]));tile.setContentDescription(GxLanguage.t(a,f[1])+", "+GxLanguage.t(a,value)+", "+GxLanguage.t(a,diagnostic)+". "+(!f[3].isEmpty()?GxLanguage.t(a,"Not calibrated")+". ":"")+meaning);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);lp.setMargins(0,a.dp(4),a.dp(5),a.dp(4));row.addView(tile,lp);tile.setOnClickListener(v->{metric=f[0];renderReadings();loadHistory();});
        }
    }
    private void loadHistory(){
        final int request=++chartGeneration,g=generation;final String t=a.token,u=a.base,key=selected,field=metric;final int period=minutes;
        if(!key.equals(chartKey)||!field.equals(chartMetric)){chart.clear();chartKey=key;chartMetric=field;}String label=metric;for(String[] f:fields)if(f[0].equals(metric))label=f[1]+" ("+f[2]+")";chartTitle.setText(label);
        JSONObject d=selectedDevice();if(d==null||!d.optBoolean("accessible")){chart.clear();chartNote.setText("No history available for this device.");return;}
        chartNote.setText("Loading history…");
        a.io.execute(()->{try{
            JSONObject data=new JSONObject(a.http(u+"/api/operations/trends?device_ids="+URLEncoder.encode(key,"UTF-8")+"&minutes="+period+"&points=30","GET",null,t));
            JSONArray series=data.optJSONArray("series");JSONObject first=series==null?null:series.optJSONObject(0);JSONArray items=first==null?null:first.optJSONArray("items");
            double[] points=new double[30];java.util.Arrays.fill(points,Double.NaN);if(items!=null)for(int i=0;i<items.length();i++){JSONObject item=items.optJSONObject(i);if(item==null)continue;int b=item.optInt("bucket",-1);if(b>=0&&b<30&&!item.isNull(field))points[b]=item.optDouble(field,Double.NaN);}
            boolean fresh=first!=null&&first.optBoolean("fresh");
            a.runOnUiThread(()->{if(!current(t,u,g)||request!=chartGeneration)return;historyStart=data.optDouble("start");historyEnd=data.optDouble("end");chart.set(points);chartNote.setText((fresh?"":"History may be stale. ")+"Peak per interval. Gaps mean no reading. Oldest to newest. "+(field.equals("flame")?"0 = not detected · 1 = detected.":""));});
        }catch(Exception e){a.runOnUiThread(()->{if(current(t,u,g)&&request==chartGeneration){chart.clear();chartNote.setText("History unavailable. Tap Refresh to retry.");}});}});
    }
    private final class HistoryChart extends View {
        private double[] points=new double[0];private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        HistoryChart(){super(a);setBackground(a.gxCardBackground(false));setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);setFocusable(true);}
        void clear(){points=new double[0];setContentDescription("Sensor history unavailable");invalidate();}
        void set(double[] p){points=p;StringBuilder text=new StringBuilder(metric+" history, oldest to newest. ");for(double v:p)text.append(Double.isFinite(v)?String.format(Locale.ROOT,"%.1f",v):"gap").append(", ");setContentDescription(text);invalidate();}
        @Override protected void onDraw(Canvas c){super.onDraw(c);float l=a.dp(38),r=getWidth()-a.dp(16),top=a.dp(26),bottom=getHeight()-a.dp(34);double min=0,max=1;boolean any=false,discrete=metric.equals("flame")||metric.equals("motion")||metric.equals("sos");for(double v:points)if(Double.isFinite(v)){any=true;if(!discrete){min=Math.min(min,v);max=Math.max(max,v);}}if(!discrete)max*=1.1;paint.setShader(null);paint.setStyle(Paint.Style.FILL);paint.setTextSize(a.dp(10));paint.setStrokeWidth(a.dp(1));
            for(int i=0;i<3;i++){float y=top+(bottom-top)*i/2;paint.setColor(a.gxStroke);c.drawLine(l,y,r,y,paint);paint.setColor(a.muted);c.drawText(discrete?(i==0?"Yes":i==2?"No":""):String.format(Locale.ROOT,"%.0f",max-(max-min)*i/2),a.dp(7),y,paint);}if(!any){paint.setColor(a.muted);c.drawText("No physical readings in this period",l,top+(bottom-top)/2,paint);return;}int color=metric.equals("smoke")||metric.equals("flame")?Color.rgb(237,140,156):Color.rgb(123,175,255);
            for(int i=0;i<points.length;){if(!Double.isFinite(points[i])){i++;continue;}int start=i;while(i+1<points.length&&Double.isFinite(points[i+1]))i++;int end=i++;android.graphics.Path line=new android.graphics.Path();float firstX=l+(r-l)*start/(points.length-1),firstY=bottom-(float)((points[start]-min)/(max-min))*(bottom-top);line.moveTo(firstX,firstY);float lastX=firstX,lastY=firstY;for(int k=start+1;k<=end;k++){float x=l+(r-l)*k/(points.length-1),y=bottom-(float)((points[k]-min)/(max-min))*(bottom-top);if(discrete)line.lineTo(x,lastY);line.lineTo(x,y);lastX=x;lastY=y;}
                if(end>start){android.graphics.Path area=new android.graphics.Path(line);area.lineTo(lastX,bottom);area.lineTo(firstX,bottom);area.close();paint.setStyle(Paint.Style.FILL);paint.setShader(new android.graphics.LinearGradient(0,top,0,bottom,new int[]{(color&0x00ffffff)|0x45000000,color&0x00ffffff},null,android.graphics.Shader.TileMode.CLAMP));c.drawPath(area,paint);paint.setShader(null);paint.setColor(color);paint.setStrokeWidth(a.dp(2.5f));paint.setStyle(Paint.Style.STROKE);paint.setStrokeJoin(Paint.Join.ROUND);c.drawPath(line,paint);}paint.setStyle(Paint.Style.FILL);paint.setColor(color);for(int k=start;k<=end;k++)c.drawCircle(l+(r-l)*k/(points.length-1),bottom-(float)((points[k]-min)/(max-min))*(bottom-top),a.dp(2.5f),paint);
            }paint.setColor(a.muted);java.text.SimpleDateFormat time=new java.text.SimpleDateFormat("HH:mm",Locale.getDefault());c.drawText(time.format(new java.util.Date((long)(historyStart*1000))),l,getHeight()-a.dp(12),paint);String end=time.format(new java.util.Date((long)(historyEnd*1000)));c.drawText(end,r-paint.measureText(end),getHeight()-a.dp(12),paint);
        }
    }
}
