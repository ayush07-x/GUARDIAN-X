package com.guardianx.mobile;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.DecelerateInterpolator;
import android.widget.*;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * First-party mobile Map & Voice workspace. All requests use the same authenticated
 * GUARDIAN-X server and role permissions as the web dashboard.
 *
 * This studio intentionally does not publish an evacuation route based only on OCR/AI;
 * formal route verification and physical commissioning remain human tasks.
 */
public final class DeploymentStudioActivity extends Activity {
    private static final int PICK_MAP=4101, SAVE_AUDIO=4102;
    private final int navy=Color.rgb(2,9,25), panel=Color.rgb(13,28,59), panel2=Color.rgb(19,41,79);
    private final int blue=Color.rgb(0,177,255), red=Color.rgb(255,35,89), white=Color.rgb(240,245,255);
    private final int muted=Color.rgb(166,184,211), stroke=Color.rgb(28,101,181);
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private final Handler handler=new Handler(Looper.getMainLooper());
    private String base="", token="", selectedId="", tab="map", pendingUploadId="", previewLanguage="";
    private final ArrayList<String> siteIds=new ArrayList<>(), siteNames=new ArrayList<>();
    private final ArrayList<String> ttsModels=new ArrayList<>(), ttsLabels=new ArrayList<>();
    private String language="en", voice="female", voiceModel="";
    private boolean voicePreviewReady=false, loading=false, destroyed=false;
    private LinearLayout root, inner;
    private Spinner siteSpinner, ttsSpinner, langSpinner, profileSpinner;
    private TextView message, siteStatus;
    private int previewCount=0;

    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        getWindow().setStatusBarColor(navy);
        getWindow().setNavigationBarColor(navy);
        base=getSharedPreferences(MainActivity.PREFS,0).getString(MainActivity.URL_KEY,"");
        token=getSharedPreferences(MainActivity.PREFS,0).getString(MainActivity.TOKEN_KEY,"");
        String role=getSharedPreferences(MainActivity.PREFS,0).getString(MainActivity.ROLE_KEY,"");
        if(!"admin".equalsIgnoreCase(role)||token.isEmpty()||base.isEmpty()){
            Toast.makeText(this,"Admin sign-in required for Map & Voice Studio",Toast.LENGTH_LONG).show();finish();return;
        }
        tab="voice".equals(getIntent().getStringExtra("tab"))?"voice":"map";
        makeUI();loadBuildings();if("voice".equals(tab))loadTtsModels();
    }
    int dp(float x){return Math.round(x*getResources().getDisplayMetrics().density);}
    TextView text(String s,int sp,int color,boolean bold){TextView t=new TextView(this);t.setText(s);t.setTextColor(color);t.setTextSize(sp);t.setIncludeFontPadding(true);if(bold)t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);return t;}
    GradientDrawable bg(int background,int edge,int radius){GradientDrawable d=new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{background,panel});d.setCornerRadius(dp(radius));d.setStroke(dp(1),edge);return d;}
    Button button(String value,boolean primary){
        Button b=new Button(this);b.setAllCaps(false);b.setText(value);b.setTextSize(13);b.setTextColor(white);b.setGravity(Gravity.CENTER);
        b.setMinHeight(dp(50));b.setMinimumHeight(dp(50));b.setPadding(dp(12),dp(12),dp(12),dp(12));
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x554A89FF),bg(primary?panel2:panel,primary?blue:stroke,14),null));return b;
    }
    LinearLayout column(){LinearLayout c=new LinearLayout(this);c.setOrientation(LinearLayout.VERTICAL);return c;}
    void addMargin(LinearLayout target,View view,int top){LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.topMargin=dp(top);target.addView(view,p);}
    void action(LinearLayout target,String title,boolean primary,Runnable runnable){Button b=button(title,primary);addMargin(target,b,10);b.setOnClickListener(v->runnable.run());}
    LinearLayout card(String heading,String description,String iconName){
        LinearLayout c=column();c.setPadding(dp(16),dp(16),dp(16),dp(16));c.setBackground(bg(panel,stroke,18));
        LinearLayout title=new LinearLayout(this);title.setGravity(Gravity.CENTER_VERTICAL);
        GxIconView mark=new GxIconView(this,iconName);title.addView(mark,new LinearLayout.LayoutParams(dp(38),dp(38)));
        TextView h=text(heading,17,white,true);h.setPadding(dp(12),0,0,0);title.addView(h,new LinearLayout.LayoutParams(0,-2,1));c.addView(title);
        TextView desc=text(description,12,muted,false);desc.setPadding(0,dp(8),0,0);c.addView(desc);
        LinearLayout.LayoutParams cp=new LinearLayout.LayoutParams(-1,-2);cp.topMargin=dp(14);inner.addView(c,cp);
        float anim=android.provider.Settings.Global.getFloat(getContentResolver(),"animator_duration_scale",1f);
        if(anim>0){c.setAlpha(0f);c.setTranslationY(dp(14));c.animate().alpha(1f).translationY(0).setDuration(230).setInterpolator(new DecelerateInterpolator()).start();}
        return c;
    }
    void makeUI(){
        root=column();root.setBackgroundColor(navy);setContentView(root);
        LinearLayout header=new LinearLayout(this);header.setGravity(Gravity.CENTER_VERTICAL);header.setPadding(dp(14),dp(12),dp(14),dp(12));header.setBackgroundColor(panel);
        TextView back=text("‹",31,white,true);back.setGravity(Gravity.CENTER);header.addView(back,new LinearLayout.LayoutParams(dp(48),dp(50)));back.setOnClickListener(v->finish());
        LinearLayout titles=column();header.addView(titles,new LinearLayout.LayoutParams(0,-2,1));titles.addView(text("GUARDIAN-X",10,blue,true));titles.addView(text("Deployment & Voice Studio",18,white,true));
        ImageView logo=new ImageView(this);logo.setImageResource(R.drawable.guardian_x_shield_v14_transparent);logo.setScaleType(ImageView.ScaleType.FIT_CENTER);header.addView(logo,new LinearLayout.LayoutParams(dp(42),dp(44)));
        root.addView(header);
        LinearLayout tabs=new LinearLayout(this);tabs.setPadding(dp(14),dp(12),dp(14),dp(7));tabs.setGravity(Gravity.CENTER);
        Button map=button("▣ Map Studio",tab.equals("map")),audio=button("♫ Voice Studio",tab.equals("voice"));
        tabs.addView(map,new LinearLayout.LayoutParams(0,dp(52),1));LinearLayout.LayoutParams bp=new LinearLayout.LayoutParams(0,dp(52),1);bp.leftMargin=dp(9);tabs.addView(audio,bp);root.addView(tabs);
        map.setOnClickListener(v->switchTab("map"));audio.setOnClickListener(v->switchTab("voice"));
        ScrollView scroll=new ScrollView(this);scroll.setFillViewport(true);scroll.setVerticalScrollBarEnabled(false);
        inner=column();inner.setPadding(dp(16),dp(3),dp(16),dp(34));scroll.addView(inner);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        buildContent();
    }
    void switchTab(String name){if(!tab.equals(name)){tab=name;makeUI();if("voice".equals(tab)&&ttsModels.isEmpty())loadTtsModels();}}
    void buildContent(){
        inner.removeAllViews();
        TextView lead=text(tab.equals("map")?"Plan · Analyze · Review":"Write · Preview · Generate",22,white,true);addMargin(inner,lead,8);
        TextView tagline=text(tab.equals("map")?"India/English floor-plan PDFs and images. All sensor locations are REVIEW TARGETS until surveyed.":
          "Generate emergency audio files for reviewed site maps. No automated evacuation instruction is safety-certified.",12,muted,false);addMargin(inner,tagline,5);
        LinearLayout selector=card("Select building","Available deployment projects in your Guardian X server","deployment");
        siteSpinner=new Spinner(this);siteSpinner.setBackground(bg(panel2,stroke,12));
        String[] choices=siteNames.isEmpty()?new String[]{"No building yet · refresh or create"}:siteNames.toArray(new String[0]);
        ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_spinner_item,choices);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);siteSpinner.setAdapter(adapter);
        addMargin(selector,siteSpinner,12);
        if(siteIds.contains(selectedId))siteSpinner.setSelection(siteIds.indexOf(selectedId));
        siteSpinner.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){
            @Override public void onItemSelected(android.widget.AdapterView<?> p,View v,int position,long id){
                if(position<siteIds.size()){String next=siteIds.get(position);if(!next.equals(selectedId)){
                    selectedId=next;voicePreviewReady=false;previewLanguage="";refreshSiteStatus();
                }}
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> p){}
        });
        LinearLayout pair=new LinearLayout(this);pair.setOrientation(LinearLayout.HORIZONTAL);
        Button refresh=button("↻ Refresh",false);pair.addView(refresh,new LinearLayout.LayoutParams(0,dp(50),1));
        Button create=button("+ New site",true);LinearLayout.LayoutParams createLp=new LinearLayout.LayoutParams(0,dp(50),1);createLp.leftMargin=dp(8);pair.addView(create,createLp);
        addMargin(selector,pair,10);refresh.setOnClickListener(v->loadBuildings());create.setOnClickListener(v->createSite());
        siteStatus=text("Select a building to continue.",12,muted,false);addMargin(selector,siteStatus,12);
        if("map".equals(tab))buildMapContent();else buildVoiceContent();
        LinearLayout note=card("Safety & permissions","Only administrator accounts can change deployment maps or generate voice packs. Always review real building exits and commissioning checks before installation.","lock");
        TextView t=text("Never use AI/OCR label positions as certified detector coordinates or an automatically approved evacuation route.",12,muted,false);addMargin(note,t,10);
        message=text("",12,muted,false);addMargin(inner,message,14);
    }
    void buildMapContent(){
        LinearLayout upload=card("Floor-plan upload","Select PDF, JPG, PNG or WEBP from phone storage (up to 25 MB).","deployment");
        action(upload,"Choose map file",true,this::pickMap);
        action(upload,"View floor-plan preview",false,this::showMapPreview);
        LinearLayout review=card("Analysis & placement review","Extract room/exit labels locally; optional Gemini adds draft analysis if configured.","ai");
        action(review,"Analyze selected map",true,this::analyzeMap);
        action(review,"Review suggested survey points",false,this::showRecommendations);
        action(review,"Check installation readiness",false,this::showReadiness);
        LinearLayout detail=card("Advanced floor editor","Multi-page drag/drop annotation and route verification still require the full web editor to avoid imprecise phone placement.","health");
        action(detail,"Why web review is required",false,()->new AlertDialog.Builder(this).setTitle("Human map verification")
            .setMessage("The mobile app uploads, previews and analyzes maps, but never marks OCR suggestions as final mounting positions. Use the advanced Guardian X web editor to confirm page geometry, route connections, device positions and commissioning before publishing.")
            .setPositiveButton("OK",null).show());
    }
    void buildVoiceContent(){
        LinearLayout preview=card("Voice announcement scripts","Preview map-specific English or Hindi emergency wording BEFORE generating audio.","notifications");
        langSpinner=new Spinner(this);styleSpinner(langSpinner,new String[]{"English","Hindi"},language.equals("hi")?1:0);
        addMargin(preview,langSpinner,10);
        langSpinner.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){
            @Override public void onItemSelected(android.widget.AdapterView<?> p,View v,int pos,long id){String next=pos==1?"hi":"en";if(!next.equals(language)){language=next;voicePreviewReady=false;}}
            @Override public void onNothingSelected(android.widget.AdapterView<?> p){}
        });
        action(preview,"Preview scripts",true,this::previewVoiceScripts);
        LinearLayout audio=card("Audio pack generation","Choose a real server-supported TTS model. Offline Windows SAPI uses installed Windows voices.","notifications");
        profileSpinner=new Spinner(this);styleSpinner(profileSpinner,new String[]{"Female voice","Male voice","Both profiles"},voice.equals("male")?1:voice.equals("both")?2:0);
        addMargin(audio,profileSpinner,10);
        ttsSpinner=new Spinner(this);String[] names=ttsLabels.isEmpty()?new String[]{"Loading server voice models..."}:ttsLabels.toArray(new String[0]);styleSpinner(ttsSpinner,names,Math.max(0,ttsModels.indexOf(voiceModel)));
        addMargin(audio,ttsSpinner,10);
        action(audio,"Refresh TTS models",false,this::loadTtsModels);
        action(audio,"Generate reviewed draft pack",true,this::confirmGenerateAudio);
        action(audio,"Download voice ZIP",false,this::downloadAudio);
        action(audio,"Check current voice pack",false,this::showVoiceStatus);
        action(audio,"Listen to generated clips",false,this::reviewAudio);
    }
    void styleSpinner(Spinner s,String[] data,int position){
        s.setPadding(dp(8),dp(8),dp(8),dp(8));s.setBackground(bg(panel2,stroke,12));
        ArrayAdapter<String> a=new ArrayAdapter<>(this,android.R.layout.simple_spinner_item,data);
        a.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);s.setAdapter(a);s.setSelection(Math.min(position,data.length-1));
    }
    void loadBuildings(){
        task("Loading buildings...",()->{
            JSONObject j=json("/api/deployment/buildings","GET",null,12000);JSONArray a=j.optJSONArray("items");
            ArrayList<String> ids=new ArrayList<>(), names=new ArrayList<>();
            if(a!=null)for(int i=0;i<a.length();i++){JSONObject item=a.optJSONObject(i);if(item!=null){ids.add(item.optString("building_id"));names.add(item.optString("name")+" · "+item.optString("status")+" · "+item.optString("building_id"));}}
            ui(()->{siteIds.clear();siteIds.addAll(ids);siteNames.clear();siteNames.addAll(names);if(!siteIds.contains(selectedId))selectedId=siteIds.isEmpty()?"":siteIds.get(0);buildContent();refreshSiteStatus();});
        });
    }
    void refreshSiteStatus(){
        if(selectedId.isEmpty()||siteStatus==null)return;
        String id=selectedId;task("Checking site...",()->{
            JSONObject j=json("/api/deployment/buildings/"+encode(id),"GET",null,12000);JSONObject c=j.optJSONObject("config");
            int pages=c==null?0:c.optJSONObject("map")==null?0:c.optJSONObject("map").optInt("pages");
            int exits=c==null?0:c.optJSONArray("exits")==null?0:c.optJSONArray("exits").length();
            int devices=c==null?0:c.optJSONArray("devices")==null?0:c.optJSONArray("devices").length();
            ui(()->{if(selectedId.equals(id)&&siteStatus!=null)siteStatus.setText("STATUS: "+j.optString("status","DRAFT")+"  ·  Pages: "+pages+"  ·  Exit labels: "+exits+"  ·  Devices: "+devices+"\nAll locations need human survey confirmation.");});
        });
    }
    void createSite(){
        LinearLayout c=column();c.setPadding(dp(14),0,dp(14),0);
        EditText name=new EditText(this),type=new EditText(this);
        name.setSingleLine(true);name.setHint("Building / site name");type.setSingleLine(true);type.setHint("Site type: school / hospital / office / coaching / commercial / home / other");type.setText("other");
        c.addView(name);c.addView(type);
        new AlertDialog.Builder(this).setTitle("Create deployment draft").setView(c).setNegativeButton("CANCEL",null)
            .setPositiveButton("CREATE",(dialog,which)->{
                String n=name.getText().toString().trim(), t=type.getText().toString().trim();
                if(n.isEmpty()){toast("Enter a site name.");return;}
                task("Creating draft...",()->{JSONObject b=new JSONObject();b.put("name",n);b.put("site_type",t.isEmpty()?"other":t);
                    JSONObject d=json("/api/admin/buildings","POST",b,12000);ui(()->{selectedId=d.optString("building_id");loadBuildings();});});
            }).show();
    }
    void pickMap(){
        if(!ensureSite())return;
        pendingUploadId=selectedId;
        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.addCategory(Intent.CATEGORY_OPENABLE);i.setType("*/*");
        i.putExtra(Intent.EXTRA_MIME_TYPES,new String[]{"application/pdf","image/jpeg","image/png","image/webp"});
        startActivityForResult(i,PICK_MAP);
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(result!=RESULT_OK||data==null||data.getData()==null)return;
        Uri uri=data.getData();
        if(request==PICK_MAP){String id=pendingUploadId;task("Uploading and validating map...",()->{
            JSONObject r=uploadMap(id,uri);ui(()->{toast("Map uploaded as DRAFT. Run analysis next.");refreshSiteStatus();});});}
        else if(request==SAVE_AUDIO){String id=selectedId;task("Saving audio ZIP...",()->{
            downloadToUri("/api/deployment/buildings/"+encode(id)+"/voice-pack/download",uri,"application/zip",80L*1024*1024);
            ui(()->{toast("Voice ZIP saved to selected folder.");openDocument(uri,"application/zip");});});}
    }
    private JSONObject uploadMap(String id,Uri uri)throws Exception{
        if(id==null||id.isEmpty())throw new IllegalStateException("Select a site first");
        String display="floorplan.pdf";String mime=getContentResolver().getType(uri);
        try(Cursor c=getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
            if(c!=null&&c.moveToFirst()){String name=c.getString(0);if(name!=null)display=name;}
        }
        display=display.replaceAll("[\\r\\n\\\"]","_");
        if(mime==null)mime=display.toLowerCase().endsWith(".pdf")?"application/pdf":"image/jpeg";
        String boundary="gx"+System.currentTimeMillis();
        HttpURLConnection c=(HttpURLConnection)new URL(base+"/api/deployment/buildings/"+encode(id)+"/upload-map").openConnection();
        c.setRequestMethod("POST");c.setConnectTimeout(10000);c.setReadTimeout(90000);c.setDoOutput(true);c.setChunkedStreamingMode(8192);
        c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Content-Type","multipart/form-data; boundary="+boundary);
        try(OutputStream out=c.getOutputStream();InputStream in=getContentResolver().openInputStream(uri)){
            if(in==null)throw new Exception("Cannot open selected floor plan");
            String head="--"+boundary+"\r\nContent-Disposition: form-data; name=\"file\"; filename=\""+display+"\"\r\nContent-Type: "+mime+"\r\n\r\n";
            out.write(head.getBytes(StandardCharsets.UTF_8));
            byte[] buf=new byte[8192];int len;long count=0;
            while((len=in.read(buf))!=-1){count+=len;if(count>25L*1024*1024)throw new Exception("Map exceeds 25 MB limit");out.write(buf,0,len);}
            out.write(("\r\n--"+boundary+"--\r\n").getBytes(StandardCharsets.UTF_8));
        }
        return response(c);
    }
    void analyzeMap(){
        if(!ensureSite())return;String id=selectedId;
        new AlertDialog.Builder(this).setTitle("Analyze floor plan")
            .setMessage("The local reader runs first. If Gemini map analysis is enabled, the server may use your configured AI provider. All findings stay DRAFT until human review.")
            .setNegativeButton("CANCEL",null).setNeutralButton("LOCAL ONLY",(d,w)->doAnalyze(id,false))
            .setPositiveButton("USE CONFIGURED AI",(d,w)->doAnalyze(id,true)).show();
    }
    void doAnalyze(String id,boolean useAi){task("Analyzing map...",()->{
        JSONObject r=json("/api/deployment/buildings/"+encode(id)+"/analyze?use_ai="+useAi,"POST",new JSONObject(),120000);
        ui(()->{toast("Analysis complete · "+(r.optBoolean("ai_used")?"AI + LOCAL":"LOCAL")+" · human review required");refreshSiteStatus();showRecommendations();});
    });}
    void showMapPreview(){if(!ensureSite())return;String id=selectedId;
        task("Checking floor-plan pages...",()->{
            JSONObject site=json("/api/deployment/buildings/"+encode(id),"GET",null,12000);
            JSONObject config=site.optJSONObject("config");JSONObject map=config==null?null:config.optJSONObject("map");
            int pages=map==null?1:Math.max(1,Math.min(30,map.optInt("pages",1)));
            ui(()->{
                if(pages==1){renderMapPage(id,1);return;}
                String[] options=new String[pages];for(int i=0;i<pages;i++)options[i]="Floor plan page "+(i+1);
                new AlertDialog.Builder(this).setTitle("Choose map page · "+pages+" total")
                    .setItems(options,(dialog,which)->renderMapPage(id,which+1))
                    .setNegativeButton("CLOSE",null).show();
            });
        });
    }
    void renderMapPage(String id,int page){
        task("Rendering floor plan page "+page+"...",()->{
            byte[] data=binary("/api/deployment/buildings/"+encode(id)+"/map-preview?page="+page,12L*1024*1024,30000);
            BitmapFactory.Options op=new BitmapFactory.Options();op.inJustDecodeBounds=true;BitmapFactory.decodeByteArray(data,0,data.length,op);
            op.inSampleSize=Math.max(1,Math.max(op.outWidth,op.outHeight)/1600);op.inJustDecodeBounds=false;
            Bitmap bitmap=BitmapFactory.decodeByteArray(data,0,data.length,op);if(bitmap==null)throw new Exception("Preview is not an image");
            ui(()->{
                LinearLayout layout=column();
                TextView warn=text("Page "+page+" · Draft preview only. Labels are not verified mounting points.",12,muted,false);
                warn.setPadding(dp(12),dp(8),dp(12),dp(8));layout.addView(warn);
                ImageView view=new ImageView(this);view.setImageBitmap(bitmap);view.setAdjustViewBounds(true);view.setScaleType(ImageView.ScaleType.FIT_CENTER);
                layout.addView(view,new LinearLayout.LayoutParams(-1,-2));
                ScrollView scroll=new ScrollView(this);scroll.addView(layout);
                new AlertDialog.Builder(this).setTitle("GUARDIAN-X · Map preview").setView(scroll)
                   .setPositiveButton("CLOSE",null).show();
            });
        });
    }
    void showRecommendations(){if(!ensureSite())return;String id=selectedId;
        task("Loading survey notes...",()->{
            JSONObject j=json("/api/deployment/buildings/"+encode(id)+"/node-recommendations","GET",null,15000);
            JSONObject r=j.optJSONObject("recommendations");StringBuilder b=new StringBuilder();
            if(r==null)throw new Exception("No recommendations returned");
            JSONObject counts=r.optJSONObject("count_estimate");if(counts!=null)b.append("SITE SURVEY TARGETS (not device quantities)\nHigh: ").append(counts.optInt("minimum"))
                .append("  ·  Suggested: ").append(counts.optInt("recommended")).append("\n\n");
            JSONArray rec=r.optJSONArray("recommended");if(rec!=null)for(int i=0;i<Math.min(rec.length(),40);i++){
                JSONObject x=rec.optJSONObject(i);if(x==null)continue;
                b.append(i+1).append(". ").append(x.optString("priority")).append(" · ").append(x.optString("target_name"))
                 .append(" · Page ").append(x.optInt("page",1)).append("\nWhy: ").append(x.optString("reason"))
                 .append("\nInstallation review: ").append(x.optString("installation_note")).append("\n\n");
            }
            if(rec!=null&&rec.length()>40)b.append("Showing first 40 of ").append(rec.length()).append(" survey targets; open the web editor for the full dataset.\n\n");
            JSONArray warn=r.optJSONArray("warnings");if(warn!=null){b.append("REVIEW WARNINGS\n");for(int i=0;i<warn.length();i++)b.append("• ").append(warn.optString(i)).append("\n");}
            if(rec==null||rec.length()==0)b.append("\nNo reliable labels found. Annotate manually on desktop web editor.");
            ui(()->showLongText("Installation review · DRAFT",b.toString()));
        });
    }
    void showReadiness(){if(!ensureSite())return;String id=selectedId;
        task("Checking readiness...",()->{
            JSONObject j=json("/api/deployment/buildings/"+encode(id)+"/readiness","GET",null,16000);
            StringBuilder b=new StringBuilder(j.optString("status","NOT READY")).append("\n\n");
            JSONArray c=j.optJSONArray("checks");if(c!=null)for(int i=0;i<c.length();i++){JSONObject x=c.optJSONObject(i);if(x!=null)b.append(x.optBoolean("ok")?"✓ ":"✕ ").append(x.optString("name")).append("\n").append(x.optString("detail")).append("\n\n");}
            b.append("Do not publish before qualified human route review and commissioning.");
            ui(()->showLongText("Deployment readiness",b.toString()));
        });
    }
    void loadTtsModels(){
        task("Checking voice engines...",()->{
            JSONObject j=json("/api/ai/tts-models","GET",null,25000);JSONArray models=j.optJSONArray("models");
            ArrayList<String> ids=new ArrayList<>(), labels=new ArrayList<>();
            if(models!=null)for(int i=0;i<models.length();i++){JSONObject m=models.optJSONObject(i);if(m!=null&&!m.optString("name").isEmpty()){
                ids.add(m.optString("name"));labels.add(m.optString("display_name",m.optString("name")));}}
            if(ids.isEmpty())throw new Exception("No voice models available on server");
            ui(()->{ttsModels.clear();ttsModels.addAll(ids);ttsLabels.clear();ttsLabels.addAll(labels);
                if(!ttsModels.contains(voiceModel))voiceModel=ttsModels.get(0);
                if(ttsSpinner!=null){styleSpinner(ttsSpinner,ttsLabels.toArray(new String[0]),ttsModels.indexOf(voiceModel));}
                toast("Voice engines loaded from your server");});
        });
    }
    void previewVoiceScripts(){if(!ensureSite())return;String id=selectedId;String lang=language;
        task("Previewing scripts...",()->{
            JSONObject j=json("/api/deployment/buildings/"+encode(id)+"/voice-pack/preview?language="+lang,"GET",null,25000);
            JSONArray scripts=j.optJSONArray("scripts");int n=scripts==null?0:scripts.length();StringBuilder b=new StringBuilder();
            b.append("DRAFT · Human approval required\n\n");
            if(scripts!=null)for(int i=0;i<scripts.length();i++){JSONObject x=scripts.optJSONObject(i);if(x!=null)b.append(i+1).append(" · ").append(x.optString("id")).append("\n").append(x.optString("text")).append("\n\n");}
            if(n==0)b.append("No scripts generated. Validate room/exit labels and route config first.");
            ui(()->{voicePreviewReady=n>0;previewLanguage=lang;previewCount=n;showLongText("Voice script preview · "+n+" lines",b.toString());});
        });
    }
    void confirmGenerateAudio(){
        if(!ensureSite())return;
        if(!voicePreviewReady||!previewLanguage.equals(language)){toast("Preview scripts in the selected language first.");return;}
        int modelIndex=ttsSpinner==null?0:ttsSpinner.getSelectedItemPosition();
        if(modelIndex<0||modelIndex>=ttsModels.size()){toast("Choose an available voice engine.");return;}
        voiceModel=ttsModels.get(modelIndex);
        int profile=profileSpinner==null?0:profileSpinner.getSelectedItemPosition();
        voice=profile==1?"male":profile==2?"both":"female";
        final String site=selectedId,lang=language,model=voiceModel,chosen=voice;
        int calls=previewCount*("both".equals(chosen)?2:1);
        String advisory=model.startsWith("offline-")?"Windows local audio synthesis (installed language voices required).":
            "Gemini API synthesis may consume quota or incur charges. " + calls + " generation attempts estimated.";
        new AlertDialog.Builder(this).setTitle("Generate evacuation audio draft?")
            .setMessage(advisory+"\n\nDrafts must be reviewed before loading any real speaker/DFPlayer installation.")
            .setNegativeButton("CANCEL",null).setPositiveButton("GENERATE",(d,w)->task("Generating audio · this may take several minutes...",()->{
                JSONObject body=new JSONObject();body.put("language",lang);body.put("tts_model",model);
                JSONArray arr=new JSONArray();arr.put("male".equals(chosen)?"male":"female");if("both".equals(chosen)){arr=new JSONArray();arr.put("male");arr.put("female");}
                body.put("voices",arr);
                JSONObject result=json("/api/deployment/buildings/"+encode(site)+"/voice-pack","POST",body,300000);
                String summary="Generated "+result.optInt("generated")+" audio files · Complete: "+result.optBoolean("complete")+"\n\n";
                JSONArray errors=result.optJSONArray("errors");if(errors!=null)for(int i=0;i<errors.length();i++)summary+=errors.optJSONObject(i).optString("error")+"\n";
                final String msg=summary;
                ui(()->showLongText("Audio generator result",msg));
            })).show();
    }
    private android.media.MediaPlayer previewPlayer;
    void stopPreviewAudio(){if(previewPlayer!=null){previewPlayer.release();previewPlayer=null;}}
    void reviewAudio(){if(!ensureSite())return;String site=selectedId;
        task("Loading audio clips...",()->{JSONObject info=json("/api/deployment/buildings/"+encode(site)+"/voice-pack/status","GET",null,20000);JSONObject profiles=info.optJSONObject("profiles");ArrayList<String> labels=new ArrayList<>(),paths=new ArrayList<>();if(profiles!=null){java.util.Iterator<String> keys=profiles.keys();while(keys.hasNext()){String profile=keys.next();JSONArray clips=profiles.getJSONObject(profile).optJSONArray("assets");if(clips!=null)for(int i=0;i<clips.length();i++){JSONObject clip=clips.getJSONObject(i);labels.add(profile+" · "+clip.optString("id")+" · "+clip.optDouble("duration_seconds",0)+"s");paths.add("/api/deployment/buildings/"+encode(site)+"/voice-pack/audio/"+encode(profile)+"/"+encode(clip.optString("id")));}}}
        ui(()->{if(labels.isEmpty()){showLongText("Audio review","No generated clips are available.");return;}AlertDialog chooser=new AlertDialog.Builder(this).setTitle("Listen before installation").setItems(labels.toArray(new String[0]),(d,which)->{stopPreviewAudio();try{android.media.MediaPlayer player=new android.media.MediaPlayer();previewPlayer=player;java.util.Map<String,String> headers=new java.util.HashMap<>();headers.put("Authorization","Bearer "+token);player.setDataSource(this,android.net.Uri.parse(base+paths.get(which)),headers);player.setOnPreparedListener(mp->{if(previewPlayer==mp)mp.start();});player.setOnCompletionListener(mp->stopPreviewAudio());player.setOnErrorListener((mp,what,extra)->{stopPreviewAudio();Toast.makeText(this,"Audio playback unavailable",Toast.LENGTH_LONG).show();return true;});player.prepareAsync();new AlertDialog.Builder(this).setTitle(labels.get(which)).setMessage("Review wording, pronunciation and volume before using this draft.").setPositiveButton("Stop / Close",(a,b)->stopPreviewAudio()).setOnCancelListener(a->stopPreviewAudio()).show();}catch(Exception e){stopPreviewAudio();Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show();}}).setNegativeButton("Close",null).create();chooser.show();});});
    }
    void showVoiceStatus(){if(!ensureSite())return;String id=selectedId;
        task("Checking pack...",()->{
            JSONObject j=json("/api/deployment/buildings/"+encode(id)+"/voice-pack/status","GET",null,20000);
            String text="Status: "+(j.optBoolean("configured")?"PACK READY":"DRAFT / NOT READY")+
               "\nModel: "+j.optString("model")+"\nLanguage: "+j.optString("language")+
               "\nZIP downloadable: "+j.optBoolean("download_available")+"\nGemini TTS calls today: "+j.optInt("tts_calls_today")+
               "\nServer budget: "+j.optInt("tts_daily_budget")+"\n\nHuman script and local speaker testing still required.";
            ui(()->showLongText("Audio pack status",text));
        });
    }
    void downloadAudio(){if(!ensureSite())return;String id=selectedId;
        task("Checking voice ZIP readiness...",()->{
            JSONObject info=json("/api/deployment/buildings/"+encode(id)+"/voice-pack/status","GET",null,20000);
            if(!info.optBoolean("download_available",false))throw new Exception("No complete generated voice ZIP is ready. Preview scripts, generate a pack, and check generation errors first.");
            ui(()->{
                Intent save=new Intent(Intent.ACTION_CREATE_DOCUMENT);save.addCategory(Intent.CATEGORY_OPENABLE);save.setType("application/zip");
                save.putExtra(Intent.EXTRA_TITLE,"GUARDIAN-X_"+id+"_Voice_Pack.zip");startActivityForResult(save,SAVE_AUDIO);
            });
        });
    }
    void downloadToUri(String path,Uri destination,String expectedType,long limit)throws Exception{
        HttpURLConnection c=connection(path,"GET",null,300000);
        try{
            int code=c.getResponseCode();if(code<200||code>=300)throw new Exception("Server returned "+code+" when downloading");
            String type=c.getContentType();if(type==null||!type.toLowerCase().contains(expectedType.split("/")[1]))throw new Exception("Server did not return requested file type");
            try(InputStream in=c.getInputStream();OutputStream out=getContentResolver().openOutputStream(destination,"wt")){
                if(out==null)throw new Exception("Cannot open selected destination");byte[] buf=new byte[8192];int n;long total=0;
                while((n=in.read(buf))!=-1){total+=n;if(total>limit)throw new Exception("Download exceeds safety limit");out.write(buf,0,n);}
            }
        }finally{c.disconnect();}
    }
    void openDocument(Uri uri,String mime){try{Intent intent=new Intent(Intent.ACTION_VIEW);intent.setDataAndType(uri,mime);intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);startActivity(intent);}catch(Exception ignored){/* File saved even without viewer */}}
    boolean ensureSite(){if(!selectedId.isEmpty())return true;toast("Create or select a building first.");return false;}
    String encode(String s)throws Exception{return java.net.URLEncoder.encode(s,"UTF-8");}
    HttpURLConnection connection(String path,String method,JSONObject body,int timeout)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL(base+path).openConnection();c.setRequestMethod(method);c.setConnectTimeout(10000);c.setReadTimeout(timeout);
        c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Accept","application/json");
        if(body!=null){c.setDoOutput(true);c.setRequestProperty("Content-Type","application/json; charset=utf-8");
            try(OutputStream out=c.getOutputStream()){out.write(body.toString().getBytes(StandardCharsets.UTF_8));}}
        return c;
    }
    JSONObject json(String path,String method,JSONObject body,int timeout)throws Exception{
        HttpURLConnection c=connection(path,method,body,timeout);return response(c);
    }
    JSONObject response(HttpURLConnection c)throws Exception{
        try{int code=c.getResponseCode();InputStream in=code>=400?c.getErrorStream():c.getInputStream();
            StringBuilder b=new StringBuilder();if(in!=null)try(BufferedReader r=new BufferedReader(new InputStreamReader(in,StandardCharsets.UTF_8))){for(String line;(line=r.readLine())!=null;)b.append(line);}
            JSONObject j=new JSONObject(b.length()==0?"{}":b.toString());
            if(code<200||code>=300)throw new Exception("HTTP "+code+" · "+j.optString("detail",b.toString()));return j;
        }finally{c.disconnect();}
    }
    byte[] binary(String path,long limit,int timeout)throws Exception{
        HttpURLConnection c=connection(path,"GET",null,timeout);
        try{int code=c.getResponseCode();if(code<200||code>=300)throw new Exception("HTTP "+code);
            try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){
                byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1){out.write(buf,0,n);if(out.size()>limit)throw new Exception("Preview too large");}return out.toByteArray();}
        }finally{c.disconnect();}
    }
    void task(String progress,CheckedJob job){
        if(destroyed)return;
        // One serial executor: follow-up refreshes are queued rather than silently dropped
        // while their parent operation is still finishing.
        loading=true;if(message!=null)message.setText(progress);
        io.execute(()->{try{job.execute();}catch(Exception e){ui(()->showError(e.getMessage()));}finally{ui(()->{loading=false;if(message!=null)message.setText("");});}});
    }
    interface CheckedJob{void execute()throws Exception;}
    void ui(Runnable work){handler.post(()->{if(!destroyed&&!isFinishing())work.run();});}
    void toast(String s){Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
    void showError(String s){new AlertDialog.Builder(this).setTitle("GUARDIAN-X · Operation failed").setMessage(s==null?"Unknown error":s).setPositiveButton("OK",null).show();}
    void showLongText(String title,String body){ScrollView s=new ScrollView(this);TextView text=text(body,13,white,false);text.setPadding(dp(18),dp(16),dp(18),dp(16));s.addView(text);
        new AlertDialog.Builder(this).setTitle(title).setView(s).setPositiveButton("CLOSE",null).show();}
    @Override protected void onPause(){stopPreviewAudio();super.onPause();}
    @Override protected void onDestroy(){stopPreviewAudio();destroyed=true;io.shutdownNow();handler.removeCallbacksAndMessages(null);super.onDestroy();}
}
