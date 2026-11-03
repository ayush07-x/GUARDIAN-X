package com.guardianx.mobile;

import android.Manifest;
import android.animation.ArgbEvaluator;
import android.animation.ObjectAnimator;
import android.animation.ValueAnimator;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.Dialog;
import android.content.*;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.net.wifi.WifiManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.LinkProperties;
import android.net.LinkAddress;
import android.graphics.Color;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.view.*;
import android.view.animation.AccelerateDecelerateInterpolator;
import android.widget.*;
import android.graphics.drawable.ColorDrawable;
import android.view.Gravity;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;

public class MainActivity extends Activity {
    public static final String PREFS="guardianx";
    public static final String URL_KEY="server_url";
    public static final String TOKEN_KEY="auth_token";
    public static final String USER_KEY="user_name";
    public static final String ROLE_KEY="user_role";
    public static final String NOTIF_PROMPTED_KEY="notif_prompted";
    static final int REQ_NOTIFICATIONS=42;
    static final int SAVE_INCIDENT_PDF=4207;
    String pendingPdfIncident="";
    ExecutorService io=Executors.newFixedThreadPool(5);
    private final Handler uiHandler=new Handler(Looper.getMainLooper());
    private boolean dashboardActive=false, activityVisible=false;
    private volatile boolean statusRequestBusy=false;
    private final Runnable refreshLoop=new Runnable(){@Override public void run(){
        if(activityVisible && dashboardActive && !previewMode && token!=null && !token.isEmpty()) {
            fetchStatus();fetchResponseSummary(); uiHandler.postDelayed(this,6000);
        }
    }};
    LinearLayout root, content, topBar, loginPanel;
    TextView status, riskValue, eventValue, deviceValue, serverValue, alertBanner, userValue;
    TextView commandServerTitle, commandServerHint, telemetryDetails, responseSummary;
    private volatile boolean responseBusy=false;
    private LinearLayout appCenterAnchor;
    Dialog workspaceDialog;
    ProgressBar riskBar;
    private final java.util.Map<String,TextView> metricViews=new java.util.HashMap<>();
    private ValueAnimator dangerPulseAnimator,dangerFlashAnimator;
    EditText emailInput,passwordInput;
    Button signInButton; boolean loginBusy=false; int loginGeneration=0;
    CustomerHome customerHome;
    BroadcastReceiver alertReceiver;
    String base="", token=""; String pendingIncidentId=""; boolean dangerActive=false, previewMode=false, previewAdmin=false, backgroundMonitor=false; Dialog dangerDialog;
    static final String EMULATOR_URL="http://10.0.2.2:8000";
    
    // Shared GUARDIAN-X palette — matches the web App Center tokens.
    int blue=Color.rgb(59,130,255), red=Color.rgb(255,54,90), white=Color.rgb(245,247,251), muted=Color.rgb(181,194,215), bg=Color.rgb(7,15,32);
    int gxPanel=Color.rgb(17,36,73), gxStroke=Color.rgb(69,80,105), gxMint=Color.rgb(81,222,176);

    @Override public void onCreate(Bundle b){ super.onCreate(b); getWindow().setStatusBarColor(bg); getWindow().setNavigationBarColor(bg);
        String saved=getSharedPreferences(PREFS,0).getString(URL_KEY,"");
        String packaged=ServerAddress.normalize(BuildConfig.GUARDIAN_SERVER_URL,BuildConfig.DEBUG);
        base=packaged!=null?packaged:normalize(saved);
        if(base==null)base=defaultServerUrl();
        token=getSharedPreferences(PREFS,0).getString(TOKEN_KEY,"");
        if(!saved.equals(base) && !token.isEmpty()){
            stopService(new Intent(this,AlertService.class));clearSavedSession();
        }
        getSharedPreferences(PREFS,0).edit().putString(URL_KEY,base).apply();
        buildRoot();
        captureIncidentIntent(getIntent());
        registerAlertReceiver();
        if(token.isEmpty()) showLogin(); else { showSessionLoading(); validateSessionAndOpen(); }
    }

    TextView tv(String text,float size,int color){ TextView t=new GxLanguage.Text(this); t.setText(text); t.setTextSize(size); t.setTextColor(getSharedPreferences(PREFS,0).getBoolean("high_contrast",false)&&color==muted?Color.rgb(224,236,250):color); t.setTypeface(android.graphics.Typeface.create("sans-serif",0)); return t; }
    void validateSessionAndOpen(){
        if(base==null||base.isEmpty()||token==null||token.isEmpty()){showLogin();return;}
        final String savedBase=base, savedToken=token;
        io.execute(()->{try{
            http(savedBase+"/api/auth/me","GET",null,savedToken);
            runOnUiThread(()->{if(!isFinishing() && savedToken.equals(token)){showDashboard();openPendingIncident();}});
        }catch(Exception e){
            boolean unauthorised=e.getMessage()!=null &&
                (e.getMessage().startsWith("HTTP 401")||e.getMessage().startsWith("HTTP 403"));
            runOnUiThread(()->{
                if(isFinishing() || !savedToken.equals(token))return;
                if(unauthorised){clearSavedSession();showLogin();
                    Toast.makeText(this,"Session expired. Sign in again.",Toast.LENGTH_LONG).show();}
                else showServerUnreachable(e.getMessage());
            });
        }});
    }
    void clearSavedSession(){
        GuardianPush.clear(this);
        getSharedPreferences(PREFS,0).edit().remove(TOKEN_KEY).remove(USER_KEY).remove(ROLE_KEY).apply();
        token="";
    }
    void showServerUnreachable(String detail){
        showSessionLoading();
        new AlertDialog.Builder(this).setTitle("Unable to connect")
            .setMessage("Your saved login is safe. Check your internet or site Wi-Fi connection. If the problem continues, contact your Guardian X team.")
            .setCancelable(false)
            .setPositiveButton("RETRY",(d,w)->validateSessionAndOpen())
            .setNegativeButton("SIGN IN AGAIN",(d,w)->logout()).show();
    }
    GradientDrawable panel(int stroke){ GradientDrawable g=new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{Color.rgb(8,31,64),gxPanel}); g.setCornerRadius(dp(10)); g.setStroke(dp(1),stroke); return g; }
    Button btn(String text){ Button b=new GxLanguage.Button(this); b.setText(text); b.setTextColor(white); b.setTextSize(compactPhone()?11:12); b.setAllCaps(false); b.setGravity(Gravity.CENTER); b.setIncludeFontPadding(false); b.setBackground(panel(Color.rgb(48,83,148))); b.setPadding(dp(14),dp(10),dp(14),dp(10)); b.setMinHeight(tapHeight()); b.setMinimumHeight(tapHeight()); return b; }
    void margin(View v,int l,int t,int r,int b){ LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2); p.setMargins(l,t,r,b); v.setLayoutParams(p); }

    void buildRoot(){
        root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(bg);
        // Android 15 edge-to-edge: keep content away from status and gesture bars.
        if(Build.VERSION.SDK_INT>=30){
            root.setOnApplyWindowInsetsListener((v,insets)->{
                android.graphics.Insets bars=insets.getInsets(WindowInsets.Type.systemBars());
                v.setPadding(bars.left,bars.top,bars.right,bars.bottom);
                return insets;
            });
        }
        setContentView(root);
    }
    // Always show a visible state while checking a saved session. Otherwise a slow/offline
    // local server leaves users staring at the navy root with no indication of progress.
    void showSessionLoading(){
        root.removeAllViews();
        LinearLayout loading=new LinearLayout(this);
        loading.setOrientation(LinearLayout.VERTICAL);
        loading.setGravity(Gravity.CENTER);
        loading.setPadding(dp(28),dp(32),dp(28),dp(32));
        root.addView(loading,new LinearLayout.LayoutParams(-1,-1));
        ImageView logo=new ImageView(this);
        logo.setImageResource(R.drawable.guardian_x_brand_v31);
        logo.setScaleType(ImageView.ScaleType.FIT_CENTER);
        LinearLayout.LayoutParams logoLp=new LinearLayout.LayoutParams(dp(82),dp(102));
        logoLp.bottomMargin=dp(4);
        loading.addView(logo,logoLp);
        TextView brand=tv("GUARDIAN-X",25,white);brand.setGravity(Gravity.CENTER);brand.setTypeface(null,1);
        LinearLayout.LayoutParams brandLp=new LinearLayout.LayoutParams(-1,-2);brandLp.bottomMargin=dp(20);
        loading.addView(brand,brandLp);
        ProgressBar spinner=new ProgressBar(this);
        loading.addView(spinner,new LinearLayout.LayoutParams(dp(48),dp(48)));
        TextView title=tv("SECURE COMMAND APP",18,white);
        title.setTypeface(null,1);
        title.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams tp=new LinearLayout.LayoutParams(-1,-2);
        tp.setMargins(0,dp(22),0,dp(8));
        loading.addView(title,tp);
        TextView desc=tv("Checking saved login with your Guardian X server…",13,muted);
        desc.setGravity(Gravity.CENTER);
        loading.addView(desc);
    }

    // Device-independent pixel sizing for touch targets and visual consistency.
    int dp(float n){return Math.round(n*getResources().getDisplayMetrics().density);}    
    int screenWidthDp(){ return Math.round(getResources().getDisplayMetrics().widthPixels / getResources().getDisplayMetrics().density); }
    boolean compactPhone(){ return screenWidthDp() <= 380; }
    int tapHeight(){ return compactPhone()?dp(46):dp(50); }
    TextView dashboardValueText(String value,int sizeSp){
        TextView t=tv(value,sizeSp,white);
        t.setTypeface(null,1);
        t.setMaxLines(2);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        t.setIncludeFontPadding(false);
        return t;
    }
    void styleActionButton(Button b,int sizeSp){
        b.setTextSize(sizeSp);
        b.setAllCaps(false);
        b.setGravity(Gravity.CENTER);
        b.setIncludeFontPadding(false);
        b.setMinHeight(tapHeight());
        b.setMinimumHeight(tapHeight());
        b.setPadding(dp(12),dp(10),dp(12),dp(10));
    }
    GradientDrawable gxCardBackground(boolean accent){
        GradientDrawable shape=new GradientDrawable(GradientDrawable.Orientation.TL_BR,
            accent?new int[]{Color.rgb(36,55,86),Color.rgb(64,35,52)}:new int[]{Color.rgb(30,36,53),Color.rgb(23,28,42)});
        shape.setCornerRadius(dp(14));shape.setStroke(dp(1),accent?blue:gxStroke);return shape;
    }
    void addUnifiedAppCenter(LinearLayout parent){
        LinearLayout h=new LinearLayout(this);appCenterAnchor=h;h.setOrientation(1);h.setPadding(dp(20),dp(20),dp(20),dp(20));h.setBackground(new GxNeonDrawable(blue,red,dp(18),true));LinearLayout.LayoutParams hp=new LinearLayout.LayoutParams(-1,-2);hp.setMargins(0,dp(18),0,dp(14));parent.addView(h,hp);LinearLayout top=new LinearLayout(this);top.setGravity(Gravity.CENTER_VERTICAL);LinearLayout copy=new LinearLayout(this);copy.setOrientation(1);copy.addView(tv("GUARDIAN X / WORKSPACE",11,muted));TextView title=tv("Everything in its place.",22,white);title.setTypeface(null,1);title.setPadding(0,dp(7),0,dp(7));copy.addView(title);copy.addView(tv("Facilities, devices, safety and accounts.",13,muted));top.addView(copy,new LinearLayout.LayoutParams(0,-2,1));top.addView(new GxIconView(this,"workspace"),new LinearLayout.LayoutParams(dp(74),dp(80)));h.addView(top);Button open=btn("Open Workspace →");margin(open,0,dp(16),0,0);h.addView(open);open.setOnClickListener(v->WorkspaceSheet.show(this));
    }
    void scrollDashboardTo(int y){ViewParent parent=content.getParent();if(parent instanceof ScrollView){ScrollView sc=(ScrollView)parent;if(reducedMotion())sc.scrollTo(0,y);else sc.smoothScrollTo(0,y);}}
    void scrollTop(){scrollDashboardTo(0);}
    void showEvacuationStatus(){
        if(isAdmin()){showVoiceStudio();return;}
        showAssignedSiteGuidance();
    }
    void showVoiceStudio(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("GUARDIAN-X Voice Studio · Preview")
            .setMessage("After administrator login you can preview English/Hindi map-based evacuation scripts, select available Gemini/Windows voice engines, generate draft audio, and export a ZIP. Human route approval and physical speaker tests are mandatory.")
            .setPositiveButton("OK",null).show();return;}
        if(!isAdmin()){showAssignedSiteGuidance();return;}
        startActivity(new Intent(this,DeploymentStudioActivity.class).putExtra("tab","voice"));
    }
    void showAssignedSiteGuidance(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("Assigned sites · Preview")
            .setMessage("Your customer account will display only its assigned buildings, active plan and approved deployment status. Draft AI-generated routes are not shown as emergency instructions.")
            .setPositiveButton("OK",null).show();return;}
        if(isAdmin()){showMapDeployment();return;}
        if(isStaff()){new AlertDialog.Builder(this).setTitle("Site information")
            .setMessage("Site configuration is managed by the administrator. Use the reviewed emergency plan posted in the building. This app does not certify evacuation routes.")
            .setPositiveButton("OK",null).show();return;}
        io.execute(()->{try{
            JSONObject j=new JSONObject(http(base+"/api/customer/overview","GET",null,token));
            JSONArray sites=j.optJSONArray("buildings");StringBuilder b=new StringBuilder();
            if(sites==null||sites.length()==0)b.append("No active assigned site. Contact your Guardian X administrator.");
            else for(int i=0;i<sites.length();i++){
                JSONObject x=sites.optJSONObject(i);if(x==null)continue;
                b.append(x.optString("name","Assigned site")).append("\n")
                 .append("ID: ").append(x.optString("building_id","--")).append("\n")
                 .append("Deployment: ").append(x.optString("status","NOT READY")).append("\n\n");
            }
            b.append("Do not use unreviewed AI routes for evacuation. Follow local alarms, signs and trained site staff.");
            String info=b.toString();runOnUiThread(()->new AlertDialog.Builder(this).setTitle("My Guardian X Sites")
                .setMessage(info).setPositiveButton("CLOSE",null).show());
        }catch(Exception e){runOnUiThread(()->Toast.makeText(this,"Site information unavailable · "+e.getMessage(),Toast.LENGTH_LONG).show());}});
    }
    void showAlertSettings(){
        new AlertDialog.Builder(this).setTitle("APP INCIDENT ALERTS")
        .setMessage("Guardian X monitors incidents while its foreground service is active. Android can stop background activity, so this cannot replace an independent local fire alarm.\n\nUse ENABLE APP INCIDENT ALERTS on the Live Dashboard to start or stop monitoring.")
        .setPositiveButton("GOT IT",(d,w)->scrollTop()).show();
    }
    void showGsmStatus(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("GSM CALLING & SMS · PREVIEW")
          .setMessage("SIM: NOT VERIFIED\n2G NETWORK: NOT VERIFIED\nSIGNAL: --\nLAST ACTION: NONE\n\nStatus comes only from the assigned ESP32 / SIM800L modem report. Commercial voice/SMS SIM may be used if 2G service, validity and outbound calls are supported.")
          .setPositiveButton("CLOSE",null).show();return;}
        io.execute(()->{try{
            JSONObject data=new JSONObject(http(base+"/api/gsm/status","GET",null,token));JSONArray entries=data.optJSONArray("items");
            StringBuilder report=new StringBuilder();
            if(entries==null||entries.length()==0)report.append("No GSM reports from your assigned devices. Check modem power, SIM, 2G network and ESP32 telemetry.");
            else for(int i=0;i<entries.length();i++){
                JSONObject d=entries.optJSONObject(i);if(d==null)continue;
                report.append("DEVICE: ").append(d.optString("device_id","--"))
                    .append("\nSIM: ").append(d.isNull("sim_ready")?"NOT VERIFIED":d.optBoolean("sim_ready")?"READY":"NOT READY")
                    .append("\n2G NETWORK: ").append(d.isNull("network_registered")?"NOT VERIFIED":d.optBoolean("network_registered")?"REGISTERED":"NOT REGISTERED")
                    .append("\nSIGNAL: ").append(d.optString("signal_rssi","--"))
                    .append("\nSTATUS: ").append(d.optString("connection","UNKNOWN"))
                    .append("\nLAST ACTION: ").append(d.optString("last_action","NONE"))
                    .append("\nRESULT: ").append(d.optString("last_result","--"))
                    .append("\n\n");
            }
            report.append("\nCall attempts do not prove the call was answered or an SMS was received.");
            runOnUiThread(()->new AlertDialog.Builder(this).setTitle("GSM CALLING & SMS")
                    .setMessage(report.toString()).setPositiveButton("CLOSE",null).show());
        }catch(Exception e){runOnUiThread(()->new AlertDialog.Builder(this).setTitle("GSM STATUS UNAVAILABLE")
            .setMessage(e.getMessage()).setPositiveButton("CLOSE",null).show());}});
    }

    void showLogin(){ if(workspaceDialog!=null){workspaceDialog.dismiss();workspaceDialog=null;}loginGeneration++;loginBusy=false;if(customerHome!=null){customerHome.dispose();customerHome=null;} closeBillingDialogs();billingReminderToken="";dashboardActive=false; uiHandler.removeCallbacks(refreshLoop);
        dangerActive=false;
        if(dangerPulseAnimator!=null)dangerPulseAnimator.cancel();
        if(dangerFlashAnimator!=null)dangerFlashAnimator.cancel();
        if(dangerDialog!=null&&dangerDialog.isShowing())dangerDialog.dismiss();
        alertBanner=null;
        root.removeAllViews();
        previewMode=false; backgroundMonitor=false;
        ScrollView sc=new ScrollView(this); sc.setFillViewport(true);
        LinearLayout box=new LinearLayout(this); box.setOrientation(LinearLayout.VERTICAL); box.setPadding(dp(18),dp(18),dp(18),dp(28)); box.setGravity(Gravity.CENTER_HORIZONTAL); sc.addView(box);
        // Fix V26.2 blank navy login screen: the ScrollView was built but NEVER attached
        // to the activity root. Without this line every form element stays invisible.
        root.addView(sc,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout brand=new LinearLayout(this);brand.setOrientation(LinearLayout.VERTICAL);brand.setGravity(Gravity.CENTER);brand.setPadding(dp(12),dp(12),dp(12),dp(12));brand.setBackground(new GxNeonDrawable(blue,red,dp(14),true));
        box.addView(brand,new LinearLayout.LayoutParams(-1,-2));
        ImageView mark=new ImageView(this);mark.setImageResource(R.drawable.guardian_x_brand_v31);mark.setScaleType(ImageView.ScaleType.FIT_CENTER);
        mark.setContentDescription("Guardian X blue and red fire shield logo");brand.addView(mark,new LinearLayout.LayoutParams(dp(100),dp(132)));
        TextView bt1=tv("GUARDIAN-X",compactPhone()?23:25,white);bt1.setGravity(Gravity.CENTER);bt1.setTypeface(null,1);bt1.setLetterSpacing(.05f);brand.addView(bt1);
        TextView bt2=tv("DETECT  ·  VERIFY  ·  GUIDE  ·  CONNECT",compactPhone()?9:10,blue);bt2.setGravity(Gravity.CENTER);brand.addView(bt2);
        TextView title=tv("Welcome back",27,white); title.setTypeface(null,1); margin(title,0,dp(15),0,dp(2)); box.addView(title);
        title.setTextSize(compactPhone()?23:27);
        TextView sub=tv("YOUR FACILITY. ONE SIMPLE VIEW.",compactPhone()?10:11,blue); sub.setLetterSpacing(.11f); box.addView(sub);
        TextView intro=tv("Sign in with the ID and password provided by your Guardian X team.",14,muted);
        intro.setGravity(Gravity.CENTER);margin(intro,0,dp(12),0,dp(8));box.addView(intro);
        TextView loginLabel=tv("Your account",14,white);margin(loginLabel,0,dp(12),0,0);box.addView(loginLabel);
        emailInput=field("Login ID","");emailInput.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);box.addView(emailInput);
        passwordInput=field("Password",""); passwordInput.setInputType(0x81); box.addView(passwordInput);
        Button showPassword=btn("Show password");showPassword.setTextSize(11);box.addView(showPassword,new LinearLayout.LayoutParams(-1,dp(44)));showPassword.setOnClickListener(v->{boolean hidden=passwordInput.getTransformationMethod() instanceof android.text.method.PasswordTransformationMethod;passwordInput.setTransformationMethod(hidden?null:android.text.method.PasswordTransformationMethod.getInstance());showPassword.setText(hidden?"Hide password":"Show password");passwordInput.setSelection(passwordInput.length());});
        passwordInput.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_DONE);passwordInput.setOnEditorActionListener((v,action,event)->{if(action==android.view.inputmethod.EditorInfo.IME_ACTION_DONE){auth(false);return true;}return false;});
        LinearLayout row=new LinearLayout(this); row.setOrientation(LinearLayout.HORIZONTAL); row.setGravity(Gravity.CENTER); margin(row,0,10,0,0); box.addView(row);
        Button login=btn("SIGN IN  →"); styleActionButton(login,15);login.setBackground(new GxNeonDrawable(blue,red,dp(10),false,true)); row.addView(login,new LinearLayout.LayoutParams(-1,compactPhone()?dp(50):dp(54)));
        Button recovery=btn("FORGOT CUSTOMER ID / PASSWORD?"); recovery.setTextSize(compactPhone()?9:10); recovery.setTextColor(Color.rgb(158,210,255)); margin(recovery,0,dp(4),0,dp(2)); box.addView(recovery,new LinearLayout.LayoutParams(-1,compactPhone()?dp(44):dp(42)));
        recovery.setOnClickListener(v->showRecoveryRequestDialog());
        signInButton=login;
        login.setOnClickListener(v->auth(false));
        if(base.isEmpty()){
            TextView setup=tv("Connection setup pending. Ask your Guardian X installer to connect this app once.",13,muted);
            setup.setGravity(Gravity.CENTER);margin(setup,0,dp(12),0,dp(4));box.addView(setup);
            login.setEnabled(false);
        }
        Button help=btn("Connection help");help.setTextSize(12);margin(help,0,dp(12),0,0);box.addView(help);
        help.setOnClickListener(v->showConnectionHelp());
        animateIn(box);
    }
    EditText field(String hint,String value){ EditText e=new EditText(this); e.setHint(hint); e.setHintTextColor(Color.rgb(80,106,126)); e.setTextColor(white); e.setTextSize(compactPhone()?14:15); e.setText(value); e.setSingleLine(true); e.setPadding(dp(18),0,dp(18),0); e.setBackground(panel(Color.rgb(24,69,98))); LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,compactPhone()?dp(54):dp(58)); p.setMargins(0,dp(8),0,0); e.setLayoutParams(p); return e; }

    void auth(boolean register){
        if(loginBusy)return;
        final String u=normalize(base);
        final String email=emailInput.getText().toString().trim(),pw=passwordInput.getText().toString();
        if(u==null){showConnectionHelp();return;}
        if(email.isEmpty()||pw.isEmpty()){emailInput.setError("Enter your login ID and password");return;}
        final int generation=loginGeneration;
        loginBusy=true;signInButton.setEnabled(false);signInButton.setText("Signing in…");
        emailInput.setEnabled(false);passwordInput.setEnabled(false);
        io.execute(()->{try{
            JSONObject body=new JSONObject();body.put("identifier",email);body.put("password",pw);
            JSONObject j=new JSONObject(http(u+"/api/auth/login","POST",body.toString(),null));
            final String t=j.optString("token","");JSONObject usr=j.optJSONObject("user");
            if(t.isEmpty()||usr==null)throw new IOException("Invalid login response");
            final String name=usr.optString("display_name",email),role=usr.optString("role","");
            if(!role.equals("customer")&&!role.equals("admin")&&!role.equals("operator"))throw new IOException("Unknown account role");
            runOnUiThread(()->{
                if(isFinishing()||generation!=loginGeneration||!u.equals(base))return;
                getSharedPreferences(PREFS,0).edit().putString(URL_KEY,u).putString(TOKEN_KEY,t).putString(USER_KEY,name).putString(ROLE_KEY,role).apply();
                token=t;loginBusy=false;passwordInput.setText("");showDashboard();openPendingIncident();
            });
        }catch(Exception ex){runOnUiThread(()->{
            if(isFinishing()||generation!=loginGeneration)return;
            loginBusy=false;signInButton.setEnabled(true);signInButton.setText("Sign in →");emailInput.setEnabled(true);passwordInput.setEnabled(true);
            String msg=ex.getMessage()!=null&&ex.getMessage().startsWith("HTTP 401")?"Login ID or password is incorrect.":"Unable to sign in. Check your connection or contact your Guardian X team.";
            Toast.makeText(this,msg,Toast.LENGTH_LONG).show();
        });}});
    }
    void showConnectionHelp(){
        if(loginBusy)return;
        boolean fixed=!BuildConfig.GUARDIAN_SERVER_URL.isEmpty();
        AlertDialog.Builder help=new AlertDialog.Builder(this).setTitle("Connection help")
            .setMessage(fixed?"This app is already configured for your organisation. Check your internet connection and contact your Guardian X team if you cannot sign in.":"Your installer sets up the connection once. You only need your login ID and password for everyday use.")
            .setPositiveButton("Close",null);
        if(!fixed)help.setNeutralButton("Installer setup",(d,w)->showConnection());
        help.show();
    }
    void testServerConnectionImpl(String u){io.execute(()->{try{
        JSONObject j=new JSONObject(http(u+"/api/health","GET",null,null));
        if(!j.optString("service","").toLowerCase().contains("guardian"))throw new IOException("Not a Guardian X service");
        runOnUiThread(()->Toast.makeText(this,"Connection is working.",Toast.LENGTH_LONG).show());
    }catch(Exception e){runOnUiThread(()->Toast.makeText(this,"Connection failed. Check the address with your installer.",Toast.LENGTH_LONG).show());}});}
    void renderPreviewData(){
        JSONObject d=new JSONObject();
        try{d.put("risk_score",24);d.put("status","SAFE");d.put("event","SYSTEM NORMAL");d.put("device_id","GX-DEMO-01");d.put("temperature",26);d.put("humidity",55);d.put("smoke",12);d.put("flame",false);d.put("motion",false);d.put("emergency_button",false);d.put("telemetry_live",true);d.put("data_source","DEMO");d.put("telemetry_age_seconds",0);}
        catch(Exception ignored){}
        renderData(d);
        setMetricValue("RISK","24%"); setMetricValue("SERVER","PREVIEW");
    }
    void setMetricValue(String label,String value){View v=findMetricValue(label); if(v instanceof TextView)((TextView)v).setText(value);}
    void toggleBackgroundMonitor(Button button){
        if(previewMode){Toast.makeText(this,"Preview Mode does not start background monitoring.",Toast.LENGTH_LONG).show();return;}
        try{if(backgroundMonitor){stopService(new Intent(this,AlertService.class));backgroundMonitor=false;button.setText("◉ ENABLE APP INCIDENT ALERTS");Toast.makeText(this,"Background monitor stopped.",Toast.LENGTH_SHORT).show();}
            else{
                if(Build.VERSION.SDK_INT>=33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){
                    requestNotificationPermission();Toast.makeText(this,"Allow notifications, then tap BACKGROUND ALERT MONITOR again.",Toast.LENGTH_LONG).show();return;
                }
                startServiceNow();backgroundMonitor=true;button.setText("■ STOP APP INCIDENT ALERTS");
                Toast.makeText(this,"Incident alerts enabled while this app service and server are reachable.",Toast.LENGTH_LONG).show();}}
        catch(Exception e){Toast.makeText(this,"Monitor could not start: "+e.getMessage(),Toast.LENGTH_LONG).show();}
    }

    String defaultServerUrl(){
        String configured=normalize(BuildConfig.GUARDIAN_SERVER_URL);
        return configured!=null?configured:BuildConfig.DEBUG&&isEmulator()?EMULATOR_URL:"";
    }
    boolean isEmulator(){
        String fp=Build.FINGERPRINT==null?"":Build.FINGERPRINT.toLowerCase();
        String model=Build.MODEL==null?"":Build.MODEL.toLowerCase();
        String product=Build.PRODUCT==null?"":Build.PRODUCT.toLowerCase();
        return fp.contains("generic") || fp.contains("emulator") || model.contains("emulator") || product.contains("sdk");
    }
    String normalize(String u){return ServerAddress.normalize(u,BuildConfig.DEBUG);}

    void showDashboard(){
        if(!previewMode&&!isStaff()){
            if(customerHome!=null)customerHome.dispose();
            GuardianPush.sync(this);dashboardActive=true;responseSummary=null;uiHandler.removeCallbacks(refreshLoop);
            customerHome=new CustomerHome(this);customerHome.show();
            if(activityVisible)uiHandler.post(refreshLoop);else fetchStatus();return;
        }
        if(customerHome!=null){customerHome.dispose();customerHome=null;}
        if(!previewMode)GuardianPush.sync(this); dashboardActive=true; uiHandler.removeCallbacks(refreshLoop);
        root.removeAllViews(); metricViews.clear();
        topBar=new LinearLayout(this); topBar.setGravity(Gravity.CENTER_VERTICAL); topBar.setPadding(dp(12),dp(8),dp(8),dp(8)); topBar.setBackground(panel(Color.rgb(12,35,54))); root.addView(topBar,new LinearLayout.LayoutParams(-1,compactPhone()?dp(60):dp(64)));
        ImageView icon=new ImageView(this);icon.setImageResource(R.drawable.guardian_x_brand_v31);icon.setScaleType(ImageView.ScaleType.FIT_CENTER);
        topBar.addView(icon,new LinearLayout.LayoutParams(dp(32),dp(44)));
        LinearLayout titles=new LinearLayout(this);titles.setOrientation(LinearLayout.VERTICAL);titles.setPadding(dp(10),0,0,0);topBar.addView(titles,new LinearLayout.LayoutParams(0,-2,1));
        TextView t=tv("GUARDIAN-X",compactPhone()?17:19,white);t.setTypeface(null,1);t.setLetterSpacing(.04f);titles.addView(t);
        TextView st=tv("SAFETY COMMAND  ·  LOCAL-FIRST",compactPhone()?8:9,blue);titles.addView(st);
        Button menu=btn("⋮"); menu.setTextSize(26); topBar.addView(menu,new LinearLayout.LayoutParams(dp(48),dp(48))); menu.setOnClickListener(v->showMenu(menu));
        ScrollView sc=new ScrollView(this); sc.setFillViewport(true); sc.setSmoothScrollingEnabled(!reducedMotion()); content=new LinearLayout(this); content.setOrientation(LinearLayout.VERTICAL); content.setPadding(dp(12),dp(12),dp(12),dp(26)); sc.addView(content); root.addView(sc,new LinearLayout.LayoutParams(-1,0,1));
        addServerBanner(content);
        addDashboardSection(content,"Live overview","Current safety state and device readings");
        alertBanner=tv("SYSTEM INITIALIZING",compactPhone()?12:14,white); alertBanner.setGravity(Gravity.CENTER_VERTICAL); alertBanner.setPadding(dp(16),dp(12),dp(16),dp(12)); alertBanner.setMaxLines(2); alertBanner.setBackground(panel(blue)); margin(alertBanner,0,0,0,dp(12)); content.addView(alertBanner,new LinearLayout.LayoutParams(-1,-2));
        LinearLayout hero=new LinearLayout(this); hero.setOrientation(compactPhone()?LinearLayout.VERTICAL:LinearLayout.HORIZONTAL); hero.setPadding(dp(16),dp(14),dp(16),dp(14)); hero.setBackground(new GxNeonDrawable(red,blue,dp(10),false)); LinearLayout.LayoutParams heroLp=new LinearLayout.LayoutParams(-1,-2); content.addView(hero,heroLp);
        LinearLayout left=new LinearLayout(this); left.setOrientation(LinearLayout.VERTICAL); hero.addView(left,new LinearLayout.LayoutParams(0,-2,1));
        left.addView(tv("LIVE SAFETY STATUS",compactPhone()?10:10,blue)); status=dashboardValueText("CONNECTING",compactPhone()?16:22); left.addView(status); serverValue=tv("SERVER CONNECTION MANAGED",compactPhone()?10:10,muted); serverValue.setMaxLines(2); left.addView(serverValue);
        LinearLayout.LayoutParams leftLp=new LinearLayout.LayoutParams(compactPhone()?-1:0,-2,1); hero.removeView(left); hero.addView(left,leftLp);
        riskValue=dashboardValueText("--",compactPhone()?28:34); riskValue.setGravity(Gravity.CENTER); LinearLayout.LayoutParams riskLp=new LinearLayout.LayoutParams(compactPhone()?-1:dp(105),-2); riskLp.topMargin=compactPhone()?dp(10):0; hero.addView(riskValue,riskLp);
        LinearLayout grid=new LinearLayout(this); grid.setOrientation(LinearLayout.VERTICAL); margin(grid,0,14,0,0); content.addView(grid);
        LinearLayout r1=new LinearLayout(this); r1.setOrientation(LinearLayout.HORIZONTAL); grid.addView(r1); addMetric(r1,"RISK","--",true); addMetric(r1,"EVENT","--",false);
        LinearLayout r2=new LinearLayout(this); r2.setOrientation(LinearLayout.HORIZONTAL); grid.addView(r2); addMetric(r2,"DEVICE","--",false); addMetric(r2,"SERVER","CHECKING",false);
        LinearLayout r3=new LinearLayout(this); r3.setOrientation(LinearLayout.HORIZONTAL); grid.addView(r3); addMetric(r3,"SOURCE","--",false); addMetric(r3,"TELEMETRY","--",false);
        LinearLayout actions=new LinearLayout(this); actions.setOrientation(LinearLayout.HORIZONTAL); margin(actions,0,12,0,0); content.addView(actions);
        Button refresh=btn("↻ REFRESH"); Button diag=btn("◉ DIAGNOSTICS"); styleActionButton(refresh,compactPhone()?10:11); styleActionButton(diag,compactPhone()?10:11); actions.addView(refresh,new LinearLayout.LayoutParams(0,tapHeight(),1)); LinearLayout.LayoutParams dp=new LinearLayout.LayoutParams(0,tapHeight(),1);dp.setMargins(dp(10),0,0,0);actions.addView(diag,dp);
        refresh.setOnClickListener(v->{if(previewMode)renderPreviewData();else fetchStatus();}); diag.setOnClickListener(v->showDiagnostics());
        LinearLayout actions2=new LinearLayout(this); actions2.setOrientation(LinearLayout.HORIZONTAL); margin(actions2,0,8,0,0); content.addView(actions2);
        Button monitor=btn("◉ ENABLE APP INCIDENT ALERTS"); monitor.setTextSize(compactPhone()?9:10); styleActionButton(monitor,compactPhone()?9:10); actions2.addView(monitor,new LinearLayout.LayoutParams(0,compactPhone()?dp(44):dp(48),1));
        Button logoutBtn=btn("↪ SIGN OUT"); logoutBtn.setTextSize(compactPhone()?9:10); styleActionButton(logoutBtn,compactPhone()?9:10); LinearLayout.LayoutParams lp2=new LinearLayout.LayoutParams(0,compactPhone()?dp(44):dp(48),1);lp2.setMargins(dp(10),0,0,0);actions2.addView(logoutBtn,lp2);
        monitor.setOnClickListener(v->toggleBackgroundMonitor(monitor)); logoutBtn.setOnClickListener(v->logout());
        TextView hint=tv(previewMode?"PREVIEW MODE · server and login are not required.":"REAL-TIME APP MONITOR · Android notifications are an additional alert channel.",compactPhone()?10:11,muted); hint.setGravity(Gravity.CENTER); hint.setMaxLines(3); margin(hint,0,dp(14),0,0); content.addView(hint);
        addDashboardSection(content,"Response & devices","Incident queue and assigned customer devices");
        addResponseEntry(content);
        addDashboardSection(content,"Site & telemetry","Floor plan context and sensor details");
        addDashboardMap(content);
        addTelemetryPanel(content);
        addUnifiedAppCenter(content);
        LinearLayout bottom=new LinearLayout(this);bottom.setPadding(dp(8),dp(6),dp(8),dp(6));bottom.setBackground(panel(gxStroke));root.addView(bottom,new LinearLayout.LayoutParams(-1,-2));
        String[] navTitles={"Overview","Response","Devices","Workspace"},navIcons={"home","incidents","device","workspace"};Runnable[] navActions={()->scrollTop(),()->openResponseCenter(),()->openFleetCenter(),()->WorkspaceSheet.show(this)};
        for(int i=0;i<navTitles.length;i++){LinearLayout item=new LinearLayout(this);item.setOrientation(1);item.setGravity(Gravity.CENTER);item.setMinimumHeight(dp(66));item.addView(new GxIconView(this,navIcons[i]),new LinearLayout.LayoutParams(dp(32),dp(35)));item.addView(tv(navTitles[i],10,white));item.setContentDescription(navTitles[i]);item.setFocusable(true);item.setClickable(true);Runnable action=navActions[i];item.setOnClickListener(v->action.run());bottom.addView(item,new LinearLayout.LayoutParams(0,-2,1));}
        maybePromptNotificationPermission();
        if(previewMode){ renderPreviewData(); }
        else if(activityVisible){ uiHandler.post(refreshLoop); }
        else fetchStatus();
        animateIn(content);
        if(!reducedMotion())content.post(()->{
            if(!dashboardActive||!activityVisible)return;
            int count=0;
            for(int n=0;n<content.getChildCount()&&count<5;n++){
                View child=content.getChildAt(n);if(child==alertBanner||child.getTop()>sc.getHeight())continue;
                child.setTranslationY(dp(10));child.animate().translationY(0).setStartDelay(count++*35L).setDuration(320).setInterpolator(new android.view.animation.DecelerateInterpolator(1.6f)).start();
            }
        });
    }

    void addDashboardSection(LinearLayout target,String title,String subtitle){
        TextView heading=tv(title,19,white);heading.setTypeface(null,1);heading.setPadding(dp(2),dp(20),0,dp(4));target.addView(heading);
        TextView description=tv(subtitle,12,muted);description.setPadding(dp(2),0,0,dp(12));target.addView(description);
    }
    void openFleetCenter(){if(previewMode){Toast.makeText(this,"Sign in to view assigned devices.",Toast.LENGTH_LONG).show();return;}startActivity(new Intent(this,FleetActivity.class));}
    void addResponseEntry(LinearLayout target){
        LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(dp(16),dp(16),dp(16),dp(16));box.setBackground(new GxNeonDrawable(blue,gxStroke,dp(14),false));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(12);target.addView(box,lp);
        LinearLayout heading=new LinearLayout(this);heading.setGravity(Gravity.CENTER_VERTICAL);box.addView(heading);
        heading.addView(new GxIconView(this,"incidents"),new LinearLayout.LayoutParams(dp(52),dp(52)));
        responseSummary=tv(previewMode?"PREVIEW · No live response queue":"Checking incident response queue…",13,white);responseSummary.setPadding(dp(12),0,0,0);heading.addView(responseSummary,new LinearLayout.LayoutParams(0,-2,1));
        LinearLayout actions=new LinearLayout(this);actions.setPadding(0,dp(14),0,0);box.addView(actions);
        Button open=btn("Response center"),fleet=btn("My devices");open.setTextSize(12);fleet.setTextSize(12);
        actions.addView(open,new LinearLayout.LayoutParams(0,dp(52),1));LinearLayout.LayoutParams fp=new LinearLayout.LayoutParams(0,dp(52),1);fp.leftMargin=dp(10);actions.addView(fleet,fp);
        fleet.setOnClickListener(v->openFleetCenter());open.setOnClickListener(v->openResponseCenter());
    }
    void openResponseCenter(){if(previewMode){new AlertDialog.Builder(this).setTitle("Response Center · Preview").setMessage("After login: view active incidents, acknowledge, add notes, track responders, record reviewed closure, and inspect offline devices. Preview does not create or update incident records.").setPositiveButton("OK",null).show();return;}startActivity(new Intent(this,ResponseCenterActivity.class));}
    void fetchResponseSummary(){if(responseBusy||previewMode||!dashboardActive||token.isEmpty()||responseSummary==null)return;responseBusy=true;final String t=token,u=base;
        io.execute(()->{try{JSONObject d=new JSONObject(http(u+"/api/response/overview","GET",null,t));JSONObject counts=d.optJSONObject("counts");if(counts==null)throw new IOException("Response state missing");JSONObject devices=d.optJSONObject("device_counts");int missing=devices==null?0:devices.optInt("OFFLINE")+devices.optInt("NEVER_SEEN");String summary=counts.optInt("open")+" need acknowledgement · "+counts.optInt("overdue")+" overdue\n"+(counts.optInt("acknowledged")+counts.optInt("responding"))+" being reviewed · "+missing+" offline / unseen devices";
            runOnUiThread(()->{if(dashboardActive&&t.equals(token)&&u.equals(base)&&responseSummary!=null)responseSummary.setText(summary);});
        }catch(Exception e){runOnUiThread(()->{if(dashboardActive&&t.equals(token)&&responseSummary!=null)responseSummary.setText("Response queue unavailable · reconnect to verify active incidents");});}finally{responseBusy=false;}});
    }
    boolean reducedMotion(){return dangerActive||getSharedPreferences(PREFS,0).getBoolean("reduce_motion",false)||android.provider.Settings.Global.getFloat(getContentResolver(),"animator_duration_scale",1f)<=0;}
    void addServerBanner(LinearLayout parent){
        LinearLayout card=new LinearLayout(this);card.setGravity(Gravity.CENTER_VERTICAL);card.setPadding(dp(12),dp(15),dp(12),dp(15));
        card.setBackground(new GxNeonDrawable(gxMint,blue,dp(10),false));LinearLayout.LayoutParams cp=new LinearLayout.LayoutParams(-1,-2);cp.bottomMargin=dp(10);parent.addView(card,cp);
        GxIconView icon=new GxIconView(this,"server");card.addView(icon,new LinearLayout.LayoutParams(dp(48),dp(48)));
        LinearLayout texts=new LinearLayout(this);texts.setOrientation(LinearLayout.VERTICAL);texts.setPadding(dp(12),0,0,0);card.addView(texts,new LinearLayout.LayoutParams(0,-2,1));
        commandServerTitle=tv(previewMode?"PREVIEW MODE":"CHECKING SERVER",19,white);commandServerTitle.setTypeface(null,1);texts.addView(commandServerTitle);
        commandServerHint=tv(previewMode?"SAMPLE DATA · NOT CONNECTED":"Connecting to your Guardian X server…",10,blue);texts.addView(commandServerHint);
        TextView address=tv(base==null?"Server not configured":base,11,muted);address.setSingleLine(true);address.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);texts.addView(address);
    }
    void addDashboardMap(LinearLayout parent){
        LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);card.setPadding(dp(12),dp(12),dp(12),dp(12));card.setBackground(new GxNeonDrawable(blue,gxStroke,dp(10),false));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,dp(12),0,0);parent.addView(card,lp);
        TextView title=tv("LIVE SITE MAP",14,white);title.setTypeface(null,1);card.addView(title);
        TextView detail=tv("Uploaded floor plan · page 1",10,muted);card.addView(detail);
        TextView info=tv(previewMode?"PREVIEW · No live site map connected":"Loading available sites…",12,muted);info.setPadding(0,dp(14),0,dp(14));card.addView(info);
        if(previewMode || !isAdmin()){
            if(!previewMode)info.setText("Open your assigned sites for reviewed site information. Floor-plan editing is restricted to administrators.");
            Button open=btn(isAdmin()?"OPEN MAP STUDIO  →":"MY ASSIGNED SITES  →");card.addView(open);open.setOnClickListener(v->{if(isAdmin())showMapDeployment();else showAssignedSiteGuidance();});return;
        }
        Spinner selector=new Spinner(this);selector.setBackground(panel(gxStroke));card.addView(selector,new LinearLayout.LayoutParams(-1,dp(48)));
        ImageView image=new ImageView(this);image.setScaleType(ImageView.ScaleType.FIT_CENTER);image.setAdjustViewBounds(true);image.setContentDescription("Selected site floor plan, page one");image.setVisibility(View.GONE);card.addView(image,new LinearLayout.LayoutParams(-1,dp(220)));
        Button open=btn("MAP STUDIO · DEVICE POSITIONS  →");card.addView(open);open.setOnClickListener(v->showMapDeployment());
        final String requestBase=base,requestToken=token;
        io.execute(()->{try{
            JSONArray items=new JSONObject(http(requestBase+"/api/deployment/buildings","GET",null,requestToken)).optJSONArray("items");
            java.util.ArrayList<String> names=new java.util.ArrayList<>(),ids=new java.util.ArrayList<>();names.add("Select site floor plan");ids.add("");
            if(items!=null)for(int i=0;i<items.length();i++){JSONObject item=items.optJSONObject(i);if(item!=null){names.add(item.optString("name",item.optString("building_id")));ids.add(item.optString("building_id"));}}
            runOnUiThread(()->{if(!dashboardActive||!requestToken.equals(token)||!requestBase.equals(base))return;
                ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_spinner_item,names);adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);selector.setAdapter(adapter);
                info.setText(ids.size()>1?"Select a site to display its uploaded map.":"No uploaded site map available. Add one in Map Studio.");
                final int[] generation={0};selector.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){
                    public void onNothingSelected(android.widget.AdapterView<?> p){}
                    public void onItemSelected(android.widget.AdapterView<?> p,View view,int position,long rowId){
                        final int current=++generation[0];image.setVisibility(View.GONE);image.setImageDrawable(null);if(position==0)return;info.setText("Loading floor plan…");final String id=ids.get(position);
                        io.execute(()->{try{
                            byte[] bytes=httpBytes(requestBase+"/api/deployment/buildings/"+URLEncoder.encode(id,"UTF-8")+"/map-preview?page=1",requestToken);
                            BitmapFactory.Options bounds=new BitmapFactory.Options();bounds.inJustDecodeBounds=true;BitmapFactory.decodeByteArray(bytes,0,bytes.length,bounds);
                            BitmapFactory.Options options=new BitmapFactory.Options();options.inSampleSize=1;while(bounds.outWidth/options.inSampleSize>1600||bounds.outHeight/options.inSampleSize>1600)options.inSampleSize*=2;
                            Bitmap bitmap=BitmapFactory.decodeByteArray(bytes,0,bytes.length,options);if(bitmap==null)throw new IOException("Image could not be decoded");
                            runOnUiThread(()->{if(current!=generation[0]||!dashboardActive||!requestToken.equals(token)||!requestBase.equals(base)){bitmap.recycle();return;}image.setImageBitmap(bitmap);image.setVisibility(View.VISIBLE);info.setText("Uploaded plan · "+names.get(position)+" · page 1. Open Map Studio for positions and review.");});
                        }catch(Exception e){runOnUiThread(()->{if(current==generation[0]&&dashboardActive&&requestToken.equals(token))info.setText("Floor plan unavailable. Upload a map in Map Studio or check your connection.");});}});
                    }
                });
            });
        }catch(Exception e){runOnUiThread(()->{if(dashboardActive&&requestToken.equals(token))info.setText("Site list unavailable. Check your server connection.");});}});
    }
    void addTelemetryPanel(LinearLayout parent){
        LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);card.setPadding(dp(15),dp(14),dp(15),dp(14));card.setBackground(new GxNeonDrawable(blue,gxStroke,dp(10),false));
        LinearLayout.LayoutParams cp=new LinearLayout.LayoutParams(-1,-2);cp.setMargins(0,dp(12),0,0);parent.addView(card,cp);
        TextView label=tv("LIVE TELEMETRY",12,blue);label.setTypeface(null,1);card.addView(label);
        telemetryDetails=tv("Waiting for device telemetry…",13,muted);telemetryDetails.setPadding(0,dp(8),0,dp(8));card.addView(telemetryDetails);
        Button map=btn(isAdmin()?"OPEN SITE MAP STUDIO  →":"VIEW MY ASSIGNED SITES  →");card.addView(map,new LinearLayout.LayoutParams(-1,dp(48)));map.setOnClickListener(v->{if(isAdmin())showMapDeployment();else showAssignedSiteGuidance();});
    }
    void addMetric(LinearLayout row,String label,String value,boolean danger){
        LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.HORIZONTAL);card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(dp(10),dp(14),dp(8),dp(14));card.setMinimumHeight(dp(92));card.setBackground(new GxNeonDrawable(danger?red:blue,danger?blue:gxStroke,dp(9),false));
        String kind=label.equals("RISK")?"risk":label.equals("EVENT")?"event":label.equals("DEVICE")?"gsm":label.equals("SERVER")?"server":label.equals("SOURCE")?"source":"health";
        GxIconView icon=new GxIconView(this,kind);card.addView(icon,new LinearLayout.LayoutParams(dp(40),dp(40)));
        LinearLayout text=new LinearLayout(this);text.setOrientation(LinearLayout.VERTICAL);text.setPadding(dp(8),0,0,0);card.addView(text,new LinearLayout.LayoutParams(0,-2,1));
        TextView a=tv(label,10,danger?Color.rgb(255,157,180):blue);a.setLetterSpacing(.04f);
        TextView b=tv(value,compactPhone()?12:14,white);b.setTypeface(null,1);b.setIncludeFontPadding(false);text.addView(a);text.addView(b);metricViews.put(label,b);
        LinearLayout.LayoutParams mp=new LinearLayout.LayoutParams(0,-2,1);mp.setMargins(0,0,dp(6),dp(8));row.addView(card,mp);
    }

    void fetchStatus(){
        if(customerHome!=null){customerHome.refresh();return;}
        if(!dashboardActive || base==null || base.isEmpty() || token==null || token.isEmpty() || previewMode || statusRequestBusy)return;
        statusRequestBusy=true;final String u=base, t=token;
        io.execute(()->{try{
            String out=http(u+"/api/mobile/status","GET",null,t);
            JSONObject d=new JSONObject(out).optJSONObject("data");
            runOnUiThread(()->{if(dashboardActive && t.equals(token) && u.equals(base)){renderData(d);if(d!=null)checkBillingReminder();}});
        }catch(Exception e){runOnUiThread(()->{if(dashboardActive && t.equals(token))offline(e.getMessage());});}
        finally{statusRequestBusy=false;}});
    }
    void renderData(JSONObject d){
        if(d==null){offline("Server returned no telemetry payload");return;}
        boolean live=d.optBoolean("telemetry_live",false);
        String st=d.optString("status","WAITING_FOR_TELEMETRY");
        if(!live || "WAITING_FOR_TELEMETRY".equals(st) || "NO_SITE_ASSIGNED".equals(st)){
            status.setText("NO LIVE TELEMETRY"); riskValue.setText("--");setMetricText("RISK","--");if(telemetryDetails!=null)telemetryDetails.setText("Waiting for fresh device readings…"); deviceValueSafe("WAITING FOR DEVICE"); eventValueSafe("WAITING FOR TELEMETRY"); setMetricText("SOURCE",d.optString("data_source","NONE")); setMetricText("TELEMETRY","WAITING"); setServerOnline(true); clearDanger();
            if(alertBanner!=null){alertBanner.setText("✓ SERVER ONLINE · WAITING FOR LIVE DEVICE DATA");alertBanner.setTextColor(white);alertBanner.setBackground(panel(Color.rgb(23,49,98)));}
            return;
        }
        double risk=d.optDouble("risk_score",0); String ev=d.optString("event","NORMAL"); String dev=d.optString("device_id","--");
        String source=d.optString("data_source","DEVICE").toUpperCase(); double age=d.optDouble("telemetry_age_seconds",0);
        status.setText(st); riskValue.setText(Math.round(risk)+"%"); setMetricText("RISK",Math.round(risk)+"%");deviceValueSafe(dev); eventValueSafe(ev); setServerOnline(true);
        setMetricText("SOURCE",source); setMetricText("TELEMETRY",age<1?"LIVE":Math.round(age)+"s AGO");
        if(alertBanner!=null && !dangerActive && "DEMO".equals(source)){alertBanner.setText("SIMULATION · DEMO TELEMETRY ACTIVE");alertBanner.setTextColor(Color.rgb(255,214,138));}
        if(telemetryDetails!=null)telemetryDetails.setText((previewMode||"DEMO".equals(source)?"SIMULATION · ":"")+(d.has("temperature_sensor_ok")&&!d.isNull("temperature_sensor_ok")&&!d.optBoolean("temperature_sensor_ok")?"Temperature / humidity: SENSOR FAULT":"Temperature "+d.optString("temperature","--")+"°C  ·  Humidity "+d.optString("humidity","--")+"%")+"\nSmoke "+d.optString("smoke","--")+"%  ·  Flame "+(d.optBoolean("flame")?"DETECTED":"Not detected"));
        boolean danger=risk>=75||d.optBoolean("flame",false)||d.optBoolean("emergency_button",false)||d.optBoolean("local_emergency",false); if(danger)showDanger(ev,risk); else clearDanger();
        if(previewMode||"DEMO".equals(source)){commandServerHint.setText("SIMULATION DATA · NOT PHYSICAL TELEMETRY");if(alertBanner!=null)alertBanner.setText("SIMULATION · "+ev);}
        else commandServerHint.setText("CONNECTED · LIVE DEVICE DATA");
    }
    void deviceValueSafe(String s){deviceValue=(TextView) findMetricValue("DEVICE"); if(deviceValue!=null)deviceValue.setText(s);} void eventValueSafe(String s){eventValue=(TextView)findMetricValue("EVENT"); if(eventValue!=null)eventValue.setText(s);}
    void setMetricText(String label,String value){View v=findMetricValue(label);if(v instanceof TextView)((TextView)v).setText(value);}
    View findMetricValue(String label){return metricViews.get(label);}
    View findMetricValueRec(ViewGroup g,String label){ for(int i=0;i<g.getChildCount();i++){View v=g.getChildAt(i);if(v instanceof ViewGroup){View x=findMetricValueRec((ViewGroup)v,label);if(x!=null)return x;} if(v instanceof TextView && ((TextView)v).getText().toString().equals(label)){ViewGroup p=(ViewGroup)v.getParent();int idx=p.indexOfChild(v);if(idx+1<p.getChildCount())return p.getChildAt(idx+1);} }return null;}
    void setServerOnline(boolean on){ if(serverValue!=null)serverValue.setText(previewMode?"SAMPLE DATA · NOT CONNECTED":on?"Connected":"Connection unavailable");setMetricText("SERVER",previewMode?"PREVIEW":on?"ONLINE":"OFFLINE");if(commandServerTitle!=null)commandServerTitle.setText(previewMode?"PREVIEW MODE":on?"SERVER ONLINE":"SERVER OFFLINE");if(commandServerHint!=null)commandServerHint.setText(previewMode?"SAMPLE DATA · NOT CONNECTED":on?"CONNECTED · WAITING FOR LIVE DEVICE DATA":"CONNECTION LOST · RETRYING"); }
    void offline(String m){
        if(m!=null&&(m.startsWith("HTTP 401")||m.startsWith("HTTP 403"))){
            clearSavedSession();Toast.makeText(this,"Session expired. Sign in again.",Toast.LENGTH_LONG).show();showLogin();return;
        }
        if(!dashboardActive)return;
        setServerOnline(false); if(status!=null)status.setText("SERVER OFFLINE");
        if(riskValue!=null)riskValue.setText("--");setMetricText("RISK","--");setMetricText("DEVICE","UNAVAILABLE");setMetricText("EVENT","CONNECTION LOST");setMetricText("SOURCE","UNAVAILABLE");setMetricText("TELEMETRY","OFFLINE");if(telemetryDetails!=null)telemetryDetails.setText("Current readings unavailable. Reconnecting…");
        if(alertBanner!=null){alertBanner.setText("SERVER CONNECTION LOST · RETRYING");alertBanner.setTextColor(red);}
    }

    void showDanger(String ev,double risk){ closeBillingDialogs(); if(alertBanner==null)return; alertBanner.setText("⚠ THREAT DETECTED  ·  "+ev+"  ·  RISK "+Math.round(risk)+"%"); alertBanner.setTextColor(Color.WHITE); if(!dangerActive){dangerActive=true;  showEmergencyOverlay(ev,risk);} }
    void clearDanger(){dangerActive=false; if(dangerPulseAnimator!=null)dangerPulseAnimator.cancel();if(dangerFlashAnimator!=null)dangerFlashAnimator.cancel(); if(dangerDialog!=null&&dangerDialog.isShowing())dangerDialog.dismiss();if(alertBanner==null)return;alertBanner.setText("NO LIVE CRITICAL READING · CHECK RESPONSE QUEUE");alertBanner.setTextColor(white);alertBanner.setBackground(panel(Color.rgb(23,49,98)));root.setBackgroundColor(bg);getWindow().setStatusBarColor(bg);} 
    void flashScreen(){
        if(reducedMotion())return;
        if(dangerFlashAnimator!=null)dangerFlashAnimator.cancel();
        dangerFlashAnimator=ValueAnimator.ofObject(new ArgbEvaluator(),bg,Color.rgb(55,8,17),bg);
        dangerFlashAnimator.setDuration(500);
        dangerFlashAnimator.addUpdateListener(x->{int c=(Integer)x.getAnimatedValue();root.setBackgroundColor(c);});
        dangerFlashAnimator.start();
    }
    void pulse(View v,int a,int b){
        if(reducedMotion()){v.setBackground(panel(a));return;}
        if(dangerPulseAnimator!=null)dangerPulseAnimator.cancel();
        GradientDrawable background=panel(a);v.setBackground(background);
        dangerPulseAnimator=ValueAnimator.ofObject(new ArgbEvaluator(),a,b,a);
        dangerPulseAnimator.setDuration(600);dangerPulseAnimator.setRepeatCount(2);
        dangerPulseAnimator.addUpdateListener(x->{background.setStroke(dp(2),(Integer)x.getAnimatedValue());v.invalidate();});
        dangerPulseAnimator.start();
    }
    void showEmergencyOverlay(String event,double risk){
        if(dangerDialog!=null&&dangerDialog.isShowing())return;
        dangerDialog=new Dialog(this); dangerDialog.getWindow();
        LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);card.setGravity(Gravity.CENTER_HORIZONTAL);card.setPadding(28,24,28,24);
        GradientDrawable bgd=new GradientDrawable();bgd.setColor(Color.rgb(45,11,26));bgd.setCornerRadius(34);bgd.setStroke(3,red);card.setBackground(bgd);
        ImageView logo=new ImageView(this);logo.setImageResource(R.drawable.guardian_x_brand_v31);logo.setScaleType(ImageView.ScaleType.CENTER_INSIDE);card.addView(logo,new LinearLayout.LayoutParams(120,145));
        TextView brand=tv("GUARDIAN-X",18,Color.WHITE);brand.setGravity(Gravity.CENTER);brand.setTypeface(null,1);card.addView(brand);
        TextView a=tv("⚠ THREAT DETECTED",24,Color.WHITE);a.setGravity(Gravity.CENTER);a.setTypeface(null,1);card.addView(a);
        TextView b=tv(event,14,Color.rgb(255,155,165));b.setGravity(Gravity.CENTER);card.addView(b);
        TextView r=tv("RISK "+Math.round(risk)+"%",42,Color.WHITE);r.setGravity(Gravity.CENTER);r.setTypeface(null,1);r.setShadowLayer(18,0,0,red);card.addView(r);
        TextView c=tv("Follow the verified evacuation procedure. Local audio/GSM paths remain active.",12,muted);c.setGravity(Gravity.CENTER);c.setPadding(0,10,0,12);card.addView(c);
        Button ok=btn("REVIEW INCIDENTS");card.addView(ok,new LinearLayout.LayoutParams(-1,54));
        ok.setOnClickListener(v->{dangerDialog.dismiss();if(!previewMode)showIncidents();});
        dangerDialog.setContentView(card);Window w=dangerDialog.getWindow();if(w!=null){w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));w.setDimAmount(.75f);w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);w.setLayout(-1,-2);}
        dangerDialog.show();if(w!=null)w.setLayout((int)(getResources().getDisplayMetrics().widthPixels*.88f),WindowManager.LayoutParams.WRAP_CONTENT);
        if(!reducedMotion()){card.setScaleX(.97f);card.setScaleY(.97f);card.setAlpha(.3f);card.animate().scaleX(1f).scaleY(1f).alpha(1f).setDuration(200).start();}
    }

    void acknowledgeLatestIncident(){io.execute(()->{try{JSONObject j=new JSONObject(http(base+"/api/incidents?limit=1","GET",null,token));JSONArray a=j.optJSONArray("items");if(a!=null&&a.length()>0){String id=a.getJSONObject(0).optString("incident_id","");if(!id.isEmpty())http(base+"/api/incidents/"+URLEncoder.encode(id,"UTF-8")+"/acknowledge","POST","{}",token);}}catch(Exception ignored){}});}

    // Native PopupMenu uses an inconsistent grey Android theme and clips navigation
    // on compact phones. The custom command sheet matches Guardian X web styling.
    GradientDrawable sheetSurface(){
        GradientDrawable surface=new GradientDrawable(GradientDrawable.Orientation.TL_BR,
            new int[]{Color.rgb(13,28,59),Color.rgb(5,10,24)});
        surface.setCornerRadius(dp(24));
        surface.setStroke(dp(1),gxStroke);
        return surface;
    }
    GradientDrawable commandTileBackground(boolean danger){
        GradientDrawable shape=new GradientDrawable(GradientDrawable.Orientation.TL_BR,
            danger ? new int[]{Color.rgb(50,18,37),Color.rgb(27,15,33)}
                   : new int[]{Color.rgb(20,42,82),Color.rgb(11,25,52)});
        shape.setCornerRadius(dp(16));
        shape.setStroke(dp(1),danger?Color.rgb(124,42,66):gxStroke);
        return shape;
    }
    final class CommandSheet {
        final Dialog dialog;
        final LinearLayout body;
        final LinearLayout frame;
        CommandSheet(String kicker,String heading,String subtitle){
            dialog=new Dialog(MainActivity.this);
            dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
            frame=new LinearLayout(MainActivity.this);
            frame.setOrientation(LinearLayout.VERTICAL);
            frame.setPadding(dp(16),dp(10),dp(16),dp(14));
            frame.setBackground(sheetSurface());
            View handle=new View(MainActivity.this);
            GradientDrawable handleBg=new GradientDrawable();
            handleBg.setColor(Color.rgb(72,103,158));
            handleBg.setCornerRadius(dp(5));
            handle.setBackground(handleBg);
            LinearLayout.LayoutParams hp=new LinearLayout.LayoutParams(dp(46),dp(4));
            hp.gravity=Gravity.CENTER_HORIZONTAL;
            hp.bottomMargin=dp(14);
            frame.addView(handle,hp);
            LinearLayout header=new LinearLayout(MainActivity.this);
            header.setOrientation(LinearLayout.HORIZONTAL);
            header.setGravity(Gravity.CENTER_VERTICAL);
            LinearLayout titleStack=new LinearLayout(MainActivity.this);
            titleStack.setOrientation(LinearLayout.VERTICAL);
            header.addView(titleStack,new LinearLayout.LayoutParams(0,-2,1));
            TextView label=tv(kicker,10,blue);
            label.setTypeface(null,1);label.setLetterSpacing(.12f);
            titleStack.addView(label);
            TextView h=tv(heading,compactPhone()?21:23,white);
            h.setTypeface(null,1);
            h.setMaxLines(2);
            titleStack.addView(h);
            TextView close=tv("×",27,muted);
            close.setGravity(Gravity.CENTER);
            close.setContentDescription("Close");
            close.setClickable(true);close.setFocusable(true);
            header.addView(close,new LinearLayout.LayoutParams(dp(48),dp(48)));
            close.setOnClickListener(v->dialog.dismiss());
            frame.addView(header);
            TextView sub=tv(subtitle,12,muted);
            sub.setMaxLines(3);
            LinearLayout.LayoutParams subLp=new LinearLayout.LayoutParams(-1,-2);
            subLp.topMargin=dp(5);subLp.bottomMargin=dp(12);
            frame.addView(sub,subLp);
            View divider=new View(MainActivity.this);
            divider.setBackgroundColor(gxStroke);
            frame.addView(divider,new LinearLayout.LayoutParams(-1,dp(1)));
            ScrollView scroll=new ScrollView(MainActivity.this);
            scroll.setFillViewport(false);
            scroll.setSmoothScrollingEnabled(true);
            scroll.setVerticalScrollBarEnabled(false);
            body=new LinearLayout(MainActivity.this);
            body.setOrientation(LinearLayout.VERTICAL);
            body.setPadding(0,dp(15),0,dp(18));
            scroll.addView(body,new ScrollView.LayoutParams(-1,-2));
            frame.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
            TextView footer=tv("GUARDIAN-X  •  SECURE CONTROL CENTER",9,muted);
            footer.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams fp=new LinearLayout.LayoutParams(-1,-2);
            fp.topMargin=dp(8);
            frame.addView(footer,fp);
            dialog.setContentView(frame);
            dialog.setCancelable(true);
        }
        void present(){
            dialog.show();
            Window w=dialog.getWindow();
            if(w!=null){
                w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
                w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
                w.setDimAmount(.78f);
                w.setGravity(Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);
                int sw=getResources().getDisplayMetrics().widthPixels;
                int sh=getResources().getDisplayMetrics().heightPixels;
                int width=Math.min(sw-dp(16),dp(570));
                int height=Math.min(sh-dp(70),dp(755));
                w.setLayout(width,height);
            }
            float animatorScale=android.provider.Settings.Global.getFloat(
                getContentResolver(),"animator_duration_scale",1f);
            if(animatorScale>0){
                frame.setAlpha(.2f);
                frame.setTranslationY(dp(24));
                frame.animate().alpha(1f).translationY(0f)
                    .setDuration(Math.min(260,Math.max(100,(long)(210*animatorScale))))
                    .setInterpolator(new AccelerateDecelerateInterpolator()).start();
            }
        }
    }
    void addCommandSection(CommandSheet sheet,String title,String caption,String[][] options,Runnable[] handlers){
        if(options.length!=handlers.length)throw new IllegalArgumentException("Command layout mismatch");
        TextView h=tv(title,11,blue);
        h.setTypeface(null,1);h.setLetterSpacing(.10f);
        LinearLayout.LayoutParams hp=new LinearLayout.LayoutParams(-1,-2);
        hp.topMargin=dp(12);hp.bottomMargin=dp(3);
        sheet.body.addView(h,hp);
        if(caption!=null && !caption.isEmpty()){
            TextView desc=tv(caption,11,muted);
            desc.setMaxLines(3);
            LinearLayout.LayoutParams dp2=new LinearLayout.LayoutParams(-1,-2);
            dp2.bottomMargin=dp(9);
            sheet.body.addView(desc,dp2);
        }
        for(int i=0;i<options.length;i++){
            String[] option=options[i];
            Runnable action=handlers[i];
            boolean isDanger=option.length>3 && "danger".equals(option[3]);
            LinearLayout item=new LinearLayout(this);
            item.setOrientation(LinearLayout.HORIZONTAL);
            item.setGravity(Gravity.CENTER_VERTICAL);
            item.setPadding(dp(12),dp(12),dp(12),dp(12));
            item.setMinimumHeight(dp(70));
            item.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(Color.argb(80,74,137,255)),
                commandTileBackground(isDanger),null));
            LinearLayout.LayoutParams ip=new LinearLayout.LayoutParams(-1,-2);
            ip.bottomMargin=dp(9);
            sheet.body.addView(item,ip);
            GxIconView icon=new GxIconView(this,option[0]);
            item.addView(icon,new LinearLayout.LayoutParams(dp(42),dp(42)));
            LinearLayout words=new LinearLayout(this);
            words.setOrientation(LinearLayout.VERTICAL);
            words.setPadding(dp(12),0,dp(5),0);
            item.addView(words,new LinearLayout.LayoutParams(0,-2,1));
            TextView text=tv(option[1],compactPhone()?13:14,isDanger?Color.rgb(255,130,152):white);
            text.setTypeface(null,1);
            text.setMaxLines(2);
            text.setEllipsize(android.text.TextUtils.TruncateAt.END);
            words.addView(text);
            if(option.length>2 && !option[2].isEmpty()){
                TextView secondary=tv(option[2],compactPhone()?10:11,muted);
                secondary.setMaxLines(2);
                secondary.setEllipsize(android.text.TextUtils.TruncateAt.END);
                LinearLayout.LayoutParams textLp=new LinearLayout.LayoutParams(-1,-2);
                textLp.topMargin=dp(3);
                words.addView(secondary,textLp);
            }
            TextView arrow=tv("›",22,isDanger?red:blue);
            arrow.setGravity(Gravity.CENTER);
            item.addView(arrow,new LinearLayout.LayoutParams(dp(18),dp(36)));
            item.setContentDescription(option[1]+(option.length>2?". "+option[2]:""));
            item.setFocusable(true);
            item.setClickable(true);
            item.setOnClickListener(v->{sheet.dialog.dismiss();action.run();});
        }
    }
    void showMenu(View anchor){
        if(!isStaff()&&!previewMode){showCustomerSettings();return;}
        CommandSheet s=new CommandSheet("QUICK NAVIGATION","Command Menu",
            "Jump to the tools you need. Every section uses the same Guardian X design.");
        addCommandSection(s,"MONITORING","Live safety and incident evidence",new String[][]{
            {"live","Live Dashboard","Sensor values and safety risk"},
            {"health","System Diagnostics","Connectivity, data and device health"},
            {"incidents","Incidents & Evidence","Alerts, photos, reports and history"}},new Runnable[]{
            ()->scrollTop(),()->showDiagnostics(),()->showIncidents()});
        if(isAdmin())addCommandSection(s,"OPERATIONS","Available to authorized team members",new String[][]{
            {"demo","Demo / Test Mode","Controlled simulation, not a real alarm"}},
            new Runnable[]{()->showDemoStreamDialog()});
        addCommandSection(s,"DEVICE & ACCOUNT","Connection and account preferences",new String[][]{
            {"health","Rename Device","Update a device display name"},
            {"gsm","Server Connection","Local URL and connection tools"},
            {"account","Account & Subscription","Your profile and annual plan"},
            {"lock","Change Password","Update your sign-in credentials"}},
            new Runnable[]{()->showRenameDevice(),()->showConnection(),()->showAccount(),()->showChangePassword()});
        if(isAdmin())addCommandSection(s,"ADMINISTRATION","Visible to administrators only",new String[][]{
            {"users","Admin Control Center","Customers, teams, sites and AI settings"}},
            new Runnable[]{()->showAdminCenter()});
        addCommandSection(s,"SESSION","",new String[][]{
            {"lock","Sign Out","Exit the authenticated session","danger"}},
            new Runnable[]{()->logout()});
        s.present();
    }
    boolean isAdmin(){return previewMode ? previewAdmin : "admin".equalsIgnoreCase(getSharedPreferences(PREFS,0).getString(ROLE_KEY,"operator"));}
    boolean isStaff(){String r=getSharedPreferences(PREFS,0).getString(ROLE_KEY,"customer");return previewMode?previewAdmin:("admin".equalsIgnoreCase(r)||"operator".equalsIgnoreCase(r));}
    void showRenameDevice(){final LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(24,8,24,0);EditText id=field("Device ID","");EditText name=field("New device name","");box.addView(id);box.addView(name);new AlertDialog.Builder(this).setTitle("Rename GUARDIAN-X Device").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("SAVE",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();b.put("name",name.getText().toString().trim());String out=http(base+"/api/devices/"+URLEncoder.encode(id.getText().toString().trim(),"UTF-8")+"/rename","POST",b.toString(),token);runOnUiThread(()->Toast.makeText(this,"Device name saved.",Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();}
    void showAdminCenter(){
        if(!isAdmin()){
            Toast.makeText(this,"Admin role required.",Toast.LENGTH_LONG).show();
            return;
        }
        CommandSheet s=new CommandSheet("ADMINISTRATOR WORKSPACE","Control Center",
            "Manage customers, access, subscriptions, sites, devices and AI from one place.");
        addCommandSection(s,"BUSINESS OPERATIONS","Customers, roles and billing",new String[][]{
            {"users","Customer Management","Customer accounts and active plans"},
            {"account","Add Customer","Provision customer dashboard access"},
            {"users","Add Team Member","Create staff access with assigned role"},
            {"lock","Team Access","Permissions and role overview"},
            {"account","Subscription Management","Plans, expiry and billing"},
            {"account","Renew Annual Plan","Extend an authorized subscription"}},
            new Runnable[]{()->showAdminOverview(),()->createCustomer(),()->createTeamMember(),
                ()->showTeamAccess(),()->showSubscriptions(),()->renewAnnualSubscription()});
        addCommandSection(s,"CUSTOMER RECOVERY","Secure account assistance",new String[][]{
            {"lock","Reset Password","Verified customer credential reset"},
            {"notifications","Recovery Requests","Review pending help requests"}},
            new Runnable[]{()->resetCustomerPassword(),()->showPasswordRecoveryRequests()});
        addCommandSection(s,"SITES & DEVICES","Deployment configuration",new String[][]{
            {"deployment","Create Site / Building","Add a new customer location"},
            {"deployment","Map & Deployment","Floor plans and installation review"},
            {"health","Device Registry","Assigned devices and hardware identity"},
            {"users","Assign Device Owner","Link approved hardware to a customer"}},
            new Runnable[]{()->createSite(),()->showMapDeployment(),()->showDeviceRegistry(),
                ()->assignDeviceOwner()});
        addCommandSection(s,"AI & SYSTEM","Configuration and accountability",new String[][]{
            {"ai","Gemini / AI Configuration","Models and AI assistance preferences"},
            {"incidents","Admin Audit Log","Review operational changes"}},
            new Runnable[]{()->showGeminiConfig(),()->showAuditLog()});
        if(previewMode){
            TextView previewNote=tv("PREVIEW ONLY · Sign in as an administrator to save changes.",11,
                Color.rgb(255,202,135));
            LinearLayout.LayoutParams pp=new LinearLayout.LayoutParams(-1,-2);
            pp.topMargin=dp(10);
            s.body.addView(previewNote,pp);
        }
        s.present();
    }
    void showAdminOverview(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("ADMIN OVERVIEW · PREVIEW").setMessage("Preview only. Live customer counts, subscription status and controls appear after administrator sign-in.\n\nThe live panel includes customer name, Login ID, device IDs, plan, annual expiry, account status and direct management actions.").setPositiveButton("OK",null).show();return;}
        io.execute(()->{try{JSONObject j=new JSONObject(http(base+"/api/admin/overview","GET",null,token));JSONObject st=j.optJSONObject("summary");JSONArray users=j.optJSONArray("users");JSONArray packages=j.optJSONArray("packages");
            runOnUiThread(()->{
            LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(16,10,16,16);ScrollView sc=new ScrollView(this);sc.addView(box);
            if(st!=null){TextView summary=tv("TOTAL USERS  "+st.optInt("total_users")+"    ·    CUSTOMERS  "+st.optInt("customers")+"    ·    ANNUALISED PLAN VALUE  ₹"+st.optDouble("active_paid_annual_value",0)+"    ·    RECOVERY  "+st.optInt("open_password_reset_requests"),12,white);summary.setPadding(0,0,0,16);box.addView(summary);}
            if(users!=null)for(int i=0;i<users.length();i++){JSONObject u=users.optJSONObject(i);if(u==null || !"customer".equalsIgnoreCase(u.optString("role")))continue;box.addView(buildCustomerCard(u,packages));}
            if(box.getChildCount()==(st!=null?1:0)){TextView e=tv("No customer accounts found yet.",13,muted);box.addView(e);}
            new AlertDialog.Builder(this).setTitle("CUSTOMER MANAGEMENT").setView(sc).setNegativeButton("CLOSE",null).show();
            });
        }catch(Exception e){runOnUiThread(()->Toast.makeText(this,"Admin data failed: "+e.getMessage(),Toast.LENGTH_LONG).show());}});
    }
    View buildCustomerCard(JSONObject u,JSONArray packages){
        LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);card.setPadding(14,14,14,14);card.setBackground(panel(Color.rgb(13,34,51)));LinearLayout.LayoutParams cardLp=new LinearLayout.LayoutParams(-1,-2);cardLp.setMargins(0,0,0,12);card.setLayoutParams(cardLp);
        TextView title=tv(u.optString("display_name",u.optString("email")),16,white);title.setTypeface(null,1);card.addView(title);
        TextView meta=tv("Login ID: "+u.optString("customer_login_id",String.valueOf(u.optInt("id")))+"   ·   Account #"+u.optInt("id")+"   ·   "+(u.optBoolean("active",true)?"ACTIVE":"DISABLED"),11,muted);meta.setPadding(0,3,0,3);card.addView(meta);
        JSONObject sub=u.optJSONObject("subscription");String plan=sub==null?"NO SUBSCRIPTION":sub.optString("package_name","PLAN");String expiry=(sub!=null&&sub.has("expires_at")&&!sub.isNull("expires_at"))?new java.util.Date((long)(sub.optDouble("expires_at")*1000)).toString():"—";
        TextView subTv=tv("PLAN: "+plan+"   ·   BILLING: "+(sub!=null&&sub.optDouble("price_yearly",0)>0?(sub.optInt("duration_months",0)>0?sub.optInt("duration_months")+" MONTHS":"SEE BILLING"):"—")+"   ·   EXPIRY: "+expiry,11,sub!=null?Color.rgb(74,225,178):Color.rgb(255,190,110));card.addView(subTv);
        JSONArray devs=u.optJSONArray("devices");StringBuilder ds=new StringBuilder("DEVICES: ");if(devs!=null){for(int i=0;i<devs.length();i++){if(i>0)ds.append(", ");ds.append(devs.optJSONObject(i).optString("device_id","--"));}}else ds.append("NONE");TextView dv=tv(ds.toString(),11,muted);dv.setPadding(0,3,0,9);card.addView(dv);
        LinearLayout row=new LinearLayout(this);row.setOrientation(LinearLayout.HORIZONTAL);
        Button manage=btn("MANAGE");Button renew=btn(sub!=null&&sub.optDouble("price_yearly",0)>0?"RENEW PLAN":"ASSIGN PLAN");Button sign=btn("SIGN OUT");Button remove=btn(u.optBoolean("active",true)?"REMOVE":"RESTORE");
        Button[] bs={manage,renew,sign,remove};for(int i=0;i<bs.length;i++){bs[i].setTextSize(10);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,48,1);if(i>0)lp.setMargins(7,0,0,0);row.addView(bs[i],lp);}card.addView(row);
        manage.setOnClickListener(v->adminManageUser(u,packages));
        renew.setOnClickListener(v->{if(sub!=null&&sub.optDouble("price_yearly",0)>0)adminRenewUser(u.optInt("id"));else adminAssignUser(u.optInt("id"),packages);});
        sign.setOnClickListener(v->adminForceLogout(u.optInt("id")));
        remove.setOnClickListener(v->{if(u.optBoolean("active",true))adminDeleteUser(u.optInt("id"),u.optString("display_name"));else adminRestoreUser(u.optInt("id"));});
        return card;
    }
    void adminManageUser(JSONObject u,JSONArray packages){
        JSONObject sub=u.optJSONObject("subscription");StringBuilder msg=new StringBuilder();msg.append("Customer: ").append(u.optString("display_name")).append("\nLogin ID: ").append(u.optString("customer_login_id",String.valueOf(u.optInt("id")))).append("\nAccount #: ").append(u.optInt("id")).append("\nContact: ").append(u.optString("email")).append("\nStatus: ").append(u.optBoolean("active",true)?"ACTIVE":"DISABLED").append("\n\nPlan: ").append(sub==null?"NONE":sub.optString("package_name")).append("\nExpiry: ").append(sub!=null&&sub.has("expires_at")&&!sub.isNull("expires_at")?new java.util.Date((long)(sub.optDouble("expires_at")*1000)):"—").append("\n\nDevice IDs: ");JSONArray devs=u.optJSONArray("devices");if(devs!=null)for(int i=0;i<devs.length();i++){if(i>0)msg.append(", ");msg.append(devs.optJSONObject(i).optString("device_id","--"));}
        AlertDialog d=new AlertDialog.Builder(this).setTitle("MANAGE CUSTOMER").setMessage(msg.toString()).setNegativeButton("CLOSE",null).setPositiveButton("CHANGE PASSWORD",null).setNeutralButton("RENEW / ASSIGN",null).create();d.setOnShowListener(x->{d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{d.dismiss();resetCustomerPasswordForId(u.optInt("id"));});d.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(v->{d.dismiss();if(sub!=null&&sub.optDouble("price_yearly",0)>0)adminRenewUser(u.optInt("id"));else adminAssignUser(u.optInt("id"),packages);});});d.show();
    }
    void resetCustomerPasswordForId(int id){final EditText pw=field("New password (8+ characters)","");pw.setInputType(0x81);new AlertDialog.Builder(this).setTitle("Reset Customer Password").setView(pw).setNegativeButton("CANCEL",null).setPositiveButton("SAVE",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();b.put("password",pw.getText().toString());http(base+"/api/admin/users/"+id+"/password","POST",b.toString(),token);runOnUiThread(()->Toast.makeText(this,"Password reset and active sessions revoked.",Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();}
    void adminAssignUser(int id,JSONArray packages){openWebBilling();}
    void adminRenewUser(int id){openWebBilling();}
    void adminForceLogout(int id){new AlertDialog.Builder(this).setTitle("SIGN OUT CUSTOMER").setMessage("Revoke all active web/app sessions for this customer?").setNegativeButton("CANCEL",null).setPositiveButton("SIGN OUT",(d,w)->doForceLogout(id)).show();}
    void doForceLogout(int id){io.execute(()->{try{http(base+"/api/admin/users/"+id+"/force-logout","POST","{}",token);runOnUiThread(()->{Toast.makeText(this,"Customer sessions revoked.",Toast.LENGTH_LONG).show();showAdminOverview();});}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});}
    void adminDeleteUser(int id,String name){new AlertDialog.Builder(this).setTitle("REMOVE CUSTOMER").setMessage("Permanently remove "+name+" and revoke account access? Subscriptions, recovery requests and device ownership will be removed. Incident history remains separate.").setNegativeButton("CANCEL",null).setPositiveButton("REMOVE",(d,w)->io.execute(()->{try{http(base+"/api/admin/users/"+id,"DELETE",null,token);runOnUiThread(()->{Toast.makeText(this,"Customer removed.",Toast.LENGTH_LONG).show();showAdminOverview();});}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();}
    void adminRestoreUser(int id){io.execute(()->{try{JSONObject b=new JSONObject();b.put("active",true);http(base+"/api/admin/users/"+id+"/active","POST",b.toString(),token);runOnUiThread(()->{Toast.makeText(this,"Customer restored.",Toast.LENGTH_LONG).show();showAdminOverview();});}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});}
    void resetCustomerPassword(){if(previewMode){new AlertDialog.Builder(this).setTitle("GUARDIAN-X").setMessage("RESET CUSTOMER PASSWORD · PREVIEW\n\nThis screen accepts a customer User ID and a new password when signed in as an administrator.").setPositiveButton("OK",null).show();return;}final LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(20,0,20,0);EditText id=field("User ID","");EditText pw=field("New password (8+ characters)","");pw.setInputType(0x81);box.addView(id);box.addView(pw);new AlertDialog.Builder(this).setTitle("Reset Customer Password").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("SAVE",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();b.put("password",pw.getText().toString());http(base+"/api/admin/users/"+id.getText().toString().trim()+"/password","POST",b.toString(),token);runOnUiThread(()->Toast.makeText(this,"Password reset and account enabled.",Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();}
    void showRecoveryRequestDialog(){
        if(normalize(base)==null){showConnectionHelp();return;}
        final LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(20,0,20,0);
        EditText id=field("Customer Login ID (optional)","");EditText name=field("Customer name","");EditText site=field("Site / building name","");box.addView(id);box.addView(name);box.addView(site);
        new AlertDialog.Builder(this).setTitle("Recover GUARDIAN-X Access").setMessage("Forgot both ID and password? Add your name/site. A GUARDIAN-X administrator can verify the account and reset access.").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("SUBMIT",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();b.put("email","");b.put("customer_id",id.getText().toString().trim());b.put("display_name",name.getText().toString().trim());b.put("site_name",site.getText().toString().trim());String out=http(base+"/api/auth/password-reset-request","POST",b.toString(),null);JSONObject j=new JSONObject(out);runOnUiThread(()->Toast.makeText(this,j.optString("message","Recovery request recorded."),Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();
    }
    void showChangePassword(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("Change Password · Preview").setMessage("Customers and administrators can change their own password after sign-in. Forgot-password recovery is handled through the GUARDIAN-X recovery request queue.").setPositiveButton("OK",null).show();return;}
        final LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(20,0,20,0);EditText current=field("Current password","");EditText next=field("New password (8+ characters)","");current.setInputType(0x81);next.setInputType(0x81);box.addView(current);box.addView(next);
        new AlertDialog.Builder(this).setTitle("Change GUARDIAN-X Password").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("SAVE",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();b.put("current_password",current.getText().toString());b.put("new_password",next.getText().toString());http(base+"/api/auth/change-password","POST",b.toString(),token);runOnUiThread(()->Toast.makeText(this,"Password changed successfully.",Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();
    }
    void showPasswordRecoveryRequests(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("Password Recovery Requests · Preview").setMessage("OPEN REQUEST #101 · Customer/User ID pending\nOPEN REQUEST #102 · Password reset requested\n\nAdmin can verify the customer and complete the reset without editing code.").setPositiveButton("OK",null).show();return;}
        io.execute(()->{try{JSONObject j=new JSONObject(http(base+"/api/admin/password-reset-requests?limit=40","GET",null,token));JSONArray a=j.optJSONArray("items");StringBuilder m=new StringBuilder();if(a!=null)for(int i=0;i<a.length();i++){JSONObject x=a.getJSONObject(i);m.append("#").append(x.optInt("id")).append(" · User ").append(x.optString("user_id","UNRESOLVED")).append(" · ").append(x.optString("user_email",x.optString("identifier",""))).append(" · ").append(x.optString("display_name","")).append("\n");}String msg=m.length()==0?"No open recovery requests.":m.toString();runOnUiThread(()->new AlertDialog.Builder(this).setTitle("OPEN PASSWORD RECOVERY REQUESTS").setMessage(msg).setPositiveButton("COMPLETE RESET",(d,w)->completeRecoveryRequest()).setNegativeButton("CLOSE",null).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});
    }
    void completeRecoveryRequest(){
        final LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(20,0,20,0);EditText req=field("Request ID","");EditText uid=field("Verified Customer/User ID (if needed)","");EditText pw=field("Temporary/new password (8+)","");pw.setInputType(0x81);box.addView(req);box.addView(uid);box.addView(pw);
        new AlertDialog.Builder(this).setTitle("Complete Recovery").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("RESET",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();b.put("password",pw.getText().toString());if(!uid.getText().toString().trim().isEmpty())b.put("user_id",Integer.parseInt(uid.getText().toString().trim()));http(base+"/api/admin/password-reset-requests/"+req.getText().toString().trim()+"/complete","POST",b.toString(),token);runOnUiThread(()->Toast.makeText(this,"Recovery completed and account enabled.",Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();
    }
    void renewAnnualSubscription(){openWebBilling();}
    void createSite(){if(previewMode){new AlertDialog.Builder(this).setTitle("GUARDIAN-X").setMessage("CREATE SITE / BUILDING · PREVIEW\n\nSite name, site type and deployment status are managed here after administrator sign-in.").setPositiveButton("OK",null).show();return;}final LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(20,0,20,0);EditText name=field("Site / building name","");EditText type=field("Type: school / hospital / office / coaching / commercial / home / other","other");box.addView(name);box.addView(type);new AlertDialog.Builder(this).setTitle("Create GUARDIAN-X Site").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("CREATE",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();b.put("name",name.getText().toString().trim());b.put("site_type",type.getText().toString().trim());String out=http(base+"/api/admin/buildings","POST",b.toString(),token);JSONObject j=new JSONObject(out);String idv=j.optString("building_id");runOnUiThread(()->Toast.makeText(this,"Created "+idv+" · DRAFT",Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();}
    void showDeviceRegistry(){if(previewMode){new AlertDialog.Builder(this).setTitle("GUARDIAN-X").setMessage("DEVICE REGISTRY · PREVIEW\n\nGX-N01 · Main Corridor Node · Owner: Customer\nGX-N02 · Lab Node · Owner: Unassigned\n\nLive device registry data appears after admin sign-in.").setPositiveButton("OK",null).show();return;}io.execute(()->{try{JSONObject j=new JSONObject(http(base+"/api/devices/registry","GET",null,token));JSONArray a=j.optJSONArray("items");StringBuilder m=new StringBuilder();if(a!=null)for(int i=0;i<a.length();i++){JSONObject x=a.getJSONObject(i);m.append(x.optString("device_id")).append(" · ").append(x.optString("name")).append(" · Owner: ").append(x.optString("owner_user_id","unassigned")).append("\n");}String msg=m.length()==0?"No devices registered.":m.toString();runOnUiThread(()->new AlertDialog.Builder(this).setTitle("Device Registry").setMessage(msg).setPositiveButton("OK",null).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});}
    void showAuditLog(){if(previewMode){new AlertDialog.Builder(this).setTitle("GUARDIAN-X").setMessage("ADMIN AUDIT LOG · PREVIEW\n\nUSER_CREATED\nSUBSCRIPTION_ASSIGNED\nDEVICE_RENAMED\nROLE_CHANGED\n\nLive entries are available after administrator sign-in.").setPositiveButton("OK",null).show();return;}io.execute(()->{try{JSONObject j=new JSONObject(http(base+"/api/admin/audit?limit=40","GET",null,token));JSONArray a=j.optJSONArray("items");StringBuilder m=new StringBuilder();if(a!=null)for(int i=0;i<a.length();i++){JSONObject x=a.getJSONObject(i);m.append(new java.util.Date((long)(x.optDouble("created_at",0)*1000))).append("\n").append(x.optString("action")).append(" · ").append(x.optString("actor_email")).append(" · ").append(x.optString("target_id")).append("\n\n");}String msg=m.length()==0?"No audit events yet.":m.toString();runOnUiThread(()->new AlertDialog.Builder(this).setTitle("Admin Audit Log").setMessage(msg).setPositiveButton("OK",null).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});}
    void showGeminiConfig(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("AI Configuration · Preview")
            .setMessage("Admin controls the provider, model, fallback, budgets and map analysis. The app uses the live model catalog; model availability and billing must be verified at Google AI Studio.")
            .setPositiveButton("OK",null).show();return;}
        if(!isAdmin()){Toast.makeText(this,"Admin access required",Toast.LENGTH_LONG).show();return;}
        io.execute(()->{try{
            JSONObject st=new JSONObject(http(base+"/api/ai/status","GET",null,token));
            JSONObject catalog=new JSONObject(http(base+"/api/ai/models","GET",null,token));
            JSONArray models=catalog.optJSONArray("models");java.util.ArrayList<String> ids=new java.util.ArrayList<>();
            String current=st.optString("model","gemini-flash-latest");
            ids.add(current);
            if(models!=null)for(int i=0;i<models.length();i++){JSONObject m=models.optJSONObject(i);if(m!=null){String id=m.optString("name");if(!id.isEmpty()&&!ids.contains(id))ids.add(id);}}
            runOnUiThread(()->{
                LinearLayout fields=new LinearLayout(this);fields.setOrientation(LinearLayout.VERTICAL);fields.setPadding(dp(18),dp(8),dp(18),dp(8));
                TextView note=tv("Current model: "+current+" · "+(st.optBoolean("configured")?"Key configured":"No key")+"\nFree-tier eligibility and costs are NOT guaranteed by the model catalog.",12,muted);
                fields.addView(note);
                EditText key=field("New Gemini API key (blank keeps existing)","");key.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);fields.addView(key);
                TextView modelLabel=tv("Live text/vision model",12,blue);fields.addView(modelLabel);
                Spinner selector=new Spinner(this);android.widget.ArrayAdapter<String> adapter=new android.widget.ArrayAdapter<>(this,android.R.layout.simple_spinner_item,ids);adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);selector.setAdapter(adapter);fields.addView(selector);
                EditText fallback=field("Fallback model",st.optString("fallback_model",current));fields.addView(fallback);
                EditText budget=field("Daily AI request budget",String.valueOf(st.optInt("daily_local_budget",4)));budget.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);fields.addView(budget);
                CheckBox mapAi=new CheckBox(this);mapAi.setText("Allow optional AI-assisted map analysis");mapAi.setTextColor(white);mapAi.setChecked(st.optBoolean("enable_map_ai",false));fields.addView(mapAi);
                CheckBox unverified=new CheckBox(this);unverified.setText("Allow unverified model / possible billing");unverified.setTextColor(muted);unverified.setChecked(st.optBoolean("allow_unverified_models",false));fields.addView(unverified);
                ScrollView scroll=new ScrollView(this);scroll.addView(fields);
                new AlertDialog.Builder(this).setTitle("GUARDIAN-X · Gemini Controls").setView(scroll)
                 .setNegativeButton("CLOSE",null).setPositiveButton("SAVE",(d,w)->{
                    try{
                        int limit=Integer.parseInt(budget.getText().toString().trim());String model=ids.get(selector.getSelectedItemPosition());
                        JSONObject payload=new JSONObject();payload.put("provider","gemini");payload.put("model",model);
                        payload.put("fallback_model",fallback.getText().toString().trim());
                        payload.put("daily_limit",limit);payload.put("thinking_level",st.optString("thinking_level","low"));
                        payload.put("enable_map_ai",mapAi.isChecked());payload.put("enable_explanations",st.optBoolean("enable_explanations",true));
                        payload.put("free_tier_preferred",st.optBoolean("free_tier_preferred",true));
                        payload.put("allow_unverified_models",unverified.isChecked());
                        if(!key.getText().toString().trim().isEmpty())payload.put("api_key",key.getText().toString().trim());
                        io.execute(()->{try{http(base+"/api/ai/config","POST",payload.toString(),token);
                            runOnUiThread(()->Toast.makeText(this,"AI configuration saved; new requests use updated model",Toast.LENGTH_LONG).show());
                        }catch(Exception e){runOnUiThread(()->Toast.makeText(this,"AI settings rejected · "+e.getMessage(),Toast.LENGTH_LONG).show());}});
                    }catch(Exception e){Toast.makeText(this,"Invalid AI settings: "+e.getMessage(),Toast.LENGTH_LONG).show();}
                 }).show();
            });
        }catch(Exception e){runOnUiThread(()->Toast.makeText(this,"AI catalog unavailable · "+e.getMessage(),Toast.LENGTH_LONG).show());}});
    }
    void showMapDeployment(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("Map Studio · Preview")
            .setMessage("Administrator login unlocks phone file upload, map OCR/AI analysis, placement survey notes, readiness review and Voice Studio. Advanced multi-page route editing stays on desktop web for human verification.")
            .setPositiveButton("OK",null).show();return;}
        if(!isAdmin()){showAssignedSiteGuidance();return;}
        startActivity(new Intent(this,DeploymentStudioActivity.class).putExtra("tab","map"));
    }
    void showMapPlotter(String buildingId){io.execute(()->{try{String meta=http(base+"/api/deployment/buildings/"+URLEncoder.encode(buildingId,"UTF-8"),"GET",null,token);JSONObject item=new JSONObject(meta);JSONObject cfg=item.optJSONObject("config");JSONArray devs=cfg==null?new JSONArray():cfg.optJSONArray("devices");byte[] img=httpBytes(base+"/api/deployment/buildings/"+URLEncoder.encode(buildingId,"UTF-8")+"/map-preview?page=1",token);android.graphics.Bitmap bmp=android.graphics.BitmapFactory.decodeByteArray(img,0,img.length);runOnUiThread(()->{FrameLayout stage=new FrameLayout(this);stage.setBackgroundColor(Color.rgb(1,7,13));ImageView map=new ImageView(this);map.setImageBitmap(bmp);map.setScaleType(ImageView.ScaleType.FIT_CENTER);stage.addView(map,new FrameLayout.LayoutParams(-1,-1));LinearLayout overlay=new LinearLayout(this);overlay.setOrientation(LinearLayout.VERTICAL);overlay.setPadding(12,12,12,12);overlay.setBackground(panel(Color.rgb(12,30,48)));TextView title=tv("ADMIN MAP PLOTTER · "+buildingId,14,white);title.setTypeface(null,1);overlay.addView(title);TextView hint=tv("Drag node chips on the floor plan, then SAVE POSITIONS. Page 1 shown in this mobile plotter.",10,muted);overlay.addView(hint);FrameLayout.LayoutParams op=new FrameLayout.LayoutParams(-1,-2,Gravity.TOP);stage.addView(overlay,op);
            if(devs!=null){ for(int i=0;i<devs.length();i++){ try{ JSONObject node=devs.getJSONObject(i); TextView chip=tv("◆ "+node.optString("name",node.optString("device_id","NODE")),10,white); chip.setPadding(12,8,12,8); chip.setBackground(panel(red)); FrameLayout.LayoutParams cp=new FrameLayout.LayoutParams(-2,44); double nx=node.optJSONObject("position")!=null?node.optJSONObject("position").optDouble("x",.5):.5; double ny=node.optJSONObject("position")!=null?node.optJSONObject("position").optDouble("y",.5):.5; stage.addView(chip,cp); final double fx=nx, fy=ny;
                    chip.post(()->{int ww=Math.max(1,stage.getWidth()-chip.getWidth());int hh=Math.max(1,stage.getHeight()-chip.getHeight()-100);chip.setX((float)(Math.max(.01,Math.min(.98,fx))*ww));chip.setY(100+(float)(Math.max(.01,Math.min(.98,fy))*hh));});
                    final int idx=i; chip.setOnTouchListener(new View.OnTouchListener(){float dx,dy;public boolean onTouch(View v,android.view.MotionEvent e){switch(e.getActionMasked()){case MotionEvent.ACTION_DOWN:dx=e.getRawX()-v.getX();dy=e.getRawY()-v.getY();return true;case MotionEvent.ACTION_MOVE:v.setX(Math.max(0,Math.min(stage.getWidth()-v.getWidth(),e.getRawX()-dx)));v.setY(Math.max(100,Math.min(stage.getHeight()-v.getHeight(),e.getRawY()-dy)));return true;case MotionEvent.ACTION_UP:try{JSONObject n=devs.getJSONObject(idx);JSONObject pos=n.optJSONObject("position");if(pos==null){pos=new JSONObject();n.put("position",pos);}pos.put("x",Math.max(.01,Math.min(.99,v.getX()/Math.max(1f,stage.getWidth()))));pos.put("y",Math.max(.01,Math.min(.99,(v.getY()-100f)/Math.max(1f,stage.getHeight()-100f))));pos.put("page",1);}catch(Exception ignored){}return true;}return false;}}); }catch(Exception ignored){} } }
            new AlertDialog.Builder(this).setTitle("GUARDIAN-X · MAP PLOTTER").setView(stage).setNegativeButton("CLOSE",null).setPositiveButton("SAVE POSITIONS",(d,w)->saveNativeLayout(buildingId,devs,stage)).show();});}catch(Exception e){runOnUiThread(()->Toast.makeText(this,"Map could not load: "+e.getMessage(),Toast.LENGTH_LONG).show());}});}
    void saveNativeLayout(String buildingId,JSONArray devs,FrameLayout stage){io.execute(()->{try{JSONObject body=new JSONObject();body.put("devices",devs);http(base+"/api/deployment/buildings/"+URLEncoder.encode(buildingId,"UTF-8")+"/layout","POST",body.toString(),token);runOnUiThread(()->Toast.makeText(this,"Map positions saved as DRAFT. Complete human route verification and commissioning before publish.",Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});}
    byte[] httpBytes(String url,String bearer)throws Exception{HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setRequestMethod("GET");c.setConnectTimeout(6000);c.setReadTimeout(8000);c.setRequestProperty("Authorization","Bearer "+bearer);int code=c.getResponseCode();if(code<200||code>=300)throw new IOException("HTTP "+code);try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] buf=new byte[8192];int n;while((n=in.read(buf))>0)out.write(buf,0,n);return out.toByteArray();}}

    void createCustomer(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("ADD CUSTOMER · PREVIEW").setMessage("Admin creates the Customer Login ID, customer name and temporary password, then gives those credentials directly to the customer.").setPositiveButton("OK",null).show();return;}
        LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(20,0,20,0);
        EditText name=field("Customer name","");EditText cid=field("Customer Login ID","CUSTOMER-001");EditText pw=field("Temporary password (8+)","");EditText email=field("Contact email (optional)","");pw.setInputType(0x81);box.addView(name);box.addView(cid);box.addView(pw);box.addView(email);
        new AlertDialog.Builder(this).setTitle("Create GUARDIAN-X Customer").setMessage("Give the generated Login ID and password directly to the customer.").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("CREATE",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();b.put("display_name",name.getText().toString().trim());b.put("customer_id",cid.getText().toString().trim());b.put("password",pw.getText().toString());b.put("contact_email",email.getText().toString().trim());String out=http(base+"/api/admin/users","POST",b.toString(),token);JSONObject j=new JSONObject(out);runOnUiThread(()->new AlertDialog.Builder(this).setTitle("CUSTOMER CREATED").setMessage("Name: "+j.optString("display_name")+"\nLogin ID: "+j.optString("customer_id")+"\nPassword: "+pw.getText().toString()).setPositiveButton("DONE",null).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();
    }
    void createTeamMember(){if(previewMode){new AlertDialog.Builder(this).setTitle("ADD TEAM MEMBER · PREVIEW").setMessage("Admin creates a unique Team Login ID and password. Team members use ADMIN / TEAM LOGIN and receive operational access without business/admin controls.").setPositiveButton("OK",null).show();return;}
        LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(20,0,20,0);EditText name=field("Team member name","");EditText id=field("Team Login ID","");EditText pw=field("Temporary password (8+ characters)","");EditText email=field("Contact email (optional)","");box.addView(name);box.addView(id);box.addView(pw);box.addView(email);
        new AlertDialog.Builder(this).setTitle("Add Team Member").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("CREATE",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();b.put("display_name",name.getText().toString().trim());b.put("login_id",id.getText().toString().trim());b.put("password",pw.getText().toString());b.put("contact_email",email.getText().toString().trim());String out=http(base+"/api/admin/team","POST",b.toString(),token);JSONObject j=new JSONObject(out);runOnUiThread(()->Toast.makeText(this,"Team member created · "+j.optString("login_id"),Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();
    }
    void showTeamAccess(){if(previewMode){new AlertDialog.Builder(this).setTitle("GUARDIAN-X").setMessage("TEAM ACCESS · PREVIEW\n\nAdmin: admin@guardian-x\nOperations: operator@guardian-x\nCustomer: customer@guardian-x\n\nLive role changes are available after admin sign-in.").setPositiveButton("OK",null).show();return;}io.execute(()->{try{String out=http(base+"/api/admin/overview","GET",null,token);JSONObject j=new JSONObject(out);JSONArray a=j.optJSONArray("users");StringBuilder m=new StringBuilder();if(a!=null)for(int i=0;i<a.length();i++){JSONObject u=a.getJSONObject(i);m.append(u.optString("customer_login_id",String.valueOf(u.optInt("id")))).append(" · ").append(u.optString("display_name")).append(" · ").append(u.optString("role")).append("\n");}runOnUiThread(()->new AlertDialog.Builder(this).setTitle("Team Access").setMessage(m.length()==0?"No team members yet.":m.toString()).setPositiveButton("CHANGE ROLE",(d,w)->changeRoleDialog()).setNegativeButton("CLOSE",null).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});}
    void changeRoleDialog(){LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(20,0,20,0);EditText id=field("User ID","2");EditText role=field("Role: admin / operator(team) / customer","operator");box.addView(id);box.addView(role);new AlertDialog.Builder(this).setTitle("Change Team Role").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("SAVE",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();b.put("role",role.getText().toString().trim());b.put("active",true);http(base+"/api/admin/users/"+id.getText().toString().trim()+"/role","POST",b.toString(),token);runOnUiThread(()->Toast.makeText(this,"Role updated.",Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();}
    void showSubscriptions(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("Subscription Packages · Preview").setMessage("Plans can have 6, 9, 12 or custom month durations. Admin and team manage prices and terms in Web Billing. Existing subscriptions keep their agreed terms. No online payments are connected.").setPositiveButton("OK",null).show();return;}
        io.execute(()->{try{String out=http(base+"/api/admin/subscriptions","GET",null,token);JSONObject j=new JSONObject(out);JSONArray a=j.optJSONArray("items");StringBuilder m=new StringBuilder();if(a!=null)for(int i=0;i<a.length();i++){JSONObject x=a.getJSONObject(i);m.append(x.optInt("id")).append(" · ").append(x.optString("name")).append(" · ₹").append(x.optDouble("price_yearly",0)).append(" / ").append(x.optInt("duration_months",0)>0?x.optInt("duration_months")+" months":"custom term").append(" · ").append(x.optBoolean("active",true)?"ACTIVE":"DISABLED").append("\n");}String msg=m.length()==0?"No packages":m.toString();runOnUiThread(()->new AlertDialog.Builder(this).setTitle("Subscription Packages").setMessage(msg).setPositiveButton("CREATE PACKAGE",(d,w)->createSubscriptionPackageDialog()).setNegativeButton("CLOSE",null).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});
    }
    void createSubscriptionPackageDialog(){openWebBilling();}
    void assignDeviceOwner(){if(previewMode){new AlertDialog.Builder(this).setTitle("GUARDIAN-X").setMessage("ASSIGN DEVICE OWNER · PREVIEW\n\nEnter a device ID and customer User ID here to attach a node to a customer account.").setPositiveButton("OK",null).show();return;}
        LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(20,0,20,0);EditText dev=field("Device ID","GX-N01");EditText uid=field("Customer User ID (blank = unassign)","");box.addView(dev);box.addView(uid);
        new AlertDialog.Builder(this).setTitle("Assign Device Owner").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("SAVE",(d,w)->io.execute(()->{try{JSONObject b=new JSONObject();String u=uid.getText().toString().trim();b.put("user_id",u.isEmpty()?JSONObject.NULL:Integer.parseInt(u));http(base+"/api/admin/devices/"+URLEncoder.encode(dev.getText().toString().trim(),"UTF-8")+"/owner","PUT",b.toString(),token);runOnUiThread(()->Toast.makeText(this,u.isEmpty()?"Device ownership cleared.":"Device assigned.",Toast.LENGTH_LONG).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}})).show();
    }
    void showPushTest(){ new AlertDialog.Builder(this).setTitle("GUARDIAN-X · LOCAL ALERT TEST").setMessage("The app uses its authenticated local background monitor for Android emergency notifications.").setPositiveButton("OK",null).show();}

    void showDiagnostics(){if(previewMode){new AlertDialog.Builder(this).setTitle("GUARDIAN-X Diagnostics · Preview").setMessage("Local admin-provisioned login\nDemo source: SIMULATION\nBackground notifications: optional additional channel\nEmergency core: local gateway / audio / GSM remains independent").setPositiveButton("OK",null).show();return;}io.execute(()->{try{JSONObject d=new JSONObject(http(base+"/api/system/diagnostics","GET",null,token));String msg="Build: "+d.optString("build")+"\nAuthentication: "+d.optString("auth_mode")+"\nDatabase: "+d.optString("database")+"\nTelemetry: "+(d.optBoolean("telemetry_live")?"LIVE":"WAITING")+"\nSource: "+d.optString("data_source","NONE")+"\nLatest device: "+d.optString("latest_device","--")+"\nAndroid notifications: "+(Build.VERSION.SDK_INT<33||checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED?"GRANTED":"NOT GRANTED")+"\n\nMobile notifications are an additional channel; local gateway/GSM/audio remains the emergency path.";runOnUiThread(()->new AlertDialog.Builder(this).setTitle("GUARDIAN-X Diagnostics").setMessage(msg).setPositiveButton("OK",null).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});}
    void showDemoStreamDialog(){if(!isAdmin()){Toast.makeText(this,"Admin role required.",Toast.LENGTH_LONG).show();return;}String[] opts={"SAFE STREAM","RISING RISK","SMOKE","FIRE DRILL","SOS DRILL","STOP SIMULATION"};new AlertDialog.Builder(this).setTitle("GUARDIAN-X · DEMO STREAM").setMessage("Simulation is always labelled DEMO/SIMULATION and is intended only for presentations and software testing.").setItems(opts,(d,w)->{String scenario=w==0?"safe":w==1?"rising":w==2?"smoke":w==3?"fire":w==4?"panic":null;io.execute(()->{try{String url=scenario==null?base+"/api/demo/stream/stop":base+"/api/demo/stream/"+scenario+"/start";http(url,"POST","{}",token);runOnUiThread(()->{Toast.makeText(this,scenario==null?"Simulation stopped.":"Simulation started · "+scenario.toUpperCase(),Toast.LENGTH_LONG).show();fetchStatus();});}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});}).setNegativeButton("CLOSE",null).show();}

    void showLanguage(){new AlertDialog.Builder(this).setTitle("Language / भाषा").setSingleChoiceItems(new String[]{"English","हिन्दी"},GxLanguage.hindi(this)?1:0,(d,n)->{getSharedPreferences(PREFS,0).edit().putString("language",n==1?"hi":"en").apply();d.dismiss();showDashboard();}).setNegativeButton(GxLanguage.t(this,"Close"),null).show();}
    void showCustomerSettings(){
        String[] labels=GxLanguage.translated(this,new String[]{"Notifications", "Change password", "Reduce motion", "Account", "Sign out", "Language", "Increase contrast"});
        new AlertDialog.Builder(this).setTitle("Settings").setItems(labels,(d,which)->{
            if(which==0){Button b=btn("Notifications");toggleBackgroundMonitor(b);}
            if(which==1)showChangePassword();
            if(which==2){boolean reduce=!getSharedPreferences(PREFS,0).getBoolean("reduce_motion",false);getSharedPreferences(PREFS,0).edit().putBoolean("reduce_motion",reduce).apply();Toast.makeText(this,reduce?"Reduced motion on":"Reduced motion off",Toast.LENGTH_SHORT).show();}
            if(which==3)showAccount();if(which==4)logout();if(which==5)showLanguage();if(which==6){boolean high=!getSharedPreferences(PREFS,0).getBoolean("high_contrast",false);getSharedPreferences(PREFS,0).edit().putBoolean("high_contrast",high).apply();showDashboard();}
        }).setNegativeButton("Close",null).show();
    }
    void showConnection(){
        if(loginBusy)return;
        if(!BuildConfig.GUARDIAN_SERVER_URL.isEmpty()){showConnectionHelp();return;}
        if(!token.isEmpty()){new AlertDialog.Builder(this).setTitle("Installer setup").setMessage("Sign out before changing the connection. Your current account will not be sent to another server.").setPositiveButton("Sign out",(d,w)->logout()).setNegativeButton("Cancel",null).show();return;}
        LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(20,0,20,0);
        TextView hint=tv("Installer only: enter the Guardian X HTTPS address. This is saved on this phone. Customers do not need to repeat setup.",11,muted);hint.setPadding(0,0,0,8);box.addView(hint);
        EditText e=field("Server URL",base);box.addView(e);
        LinearLayout presets=new LinearLayout(this);presets.setOrientation(LinearLayout.HORIZONTAL);
        Button auto=btn("AUTO DISCOVER");Button local=btn("EMULATOR HOST");Button custom=btn("CUSTOM URL");
        if(BuildConfig.DEBUG)box.addView(tv("Local test tools",12,muted));
        presets.addView(auto,new LinearLayout.LayoutParams(0,dp(48),1));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,48,1);lp.setMargins(8,0,0,0);presets.addView(local,lp);lp=new LinearLayout.LayoutParams(0,48,1);lp.setMargins(8,0,0,0);presets.addView(custom,lp);if(BuildConfig.DEBUG)box.addView(presets);
        auto.setOnClickListener(v->autoDiscoverServer(e));local.setOnClickListener(v->e.setText(EMULATOR_URL));custom.setOnClickListener(v->{e.setText("");e.requestFocus();});
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Installer connection setup").setView(box).setNegativeButton("CANCEL",null).setPositiveButton("TEST & SAVE",null).setNeutralButton("TEST ONLY",null).create();
        dialog.setOnShowListener(x->{Button save=dialog.getButton(AlertDialog.BUTTON_POSITIVE);Button test=dialog.getButton(AlertDialog.BUTTON_NEUTRAL);save.setOnClickListener(v->{String u=normalize(e.getText().toString());if(u==null){e.setError("Enter a valid URL");return;}testAndSaveServer(u,dialog);});test.setOnClickListener(v->{String u=normalize(e.getText().toString());if(u==null){e.setError("Enter a valid URL");return;}testServerConnectionImpl(u);});});
        dialog.show();
    }
    void autoDiscoverServer(EditText target){
        Toast.makeText(this,"Finding GUARDIAN-X server on this Wi-Fi…",Toast.LENGTH_SHORT).show();
        io.execute(()->{
            try{
                final String saved=base==null?"":base.trim();
                if(!saved.isEmpty() && probeServer(saved)){
                    runOnUiThread(()->{target.setText(saved);Toast.makeText(this,"Saved GUARDIAN-X server is reachable.",Toast.LENGTH_LONG).show();});
                    return;
                }
                String ip=findLocalIPv4();
                if(ip==null) throw new IOException("Local IPv4 address unavailable. Use CUSTOM URL.");
                String[] oct=ip.split("\\.");
                if(oct.length!=4) throw new IOException("Could not determine local IPv4 subnet. Use CUSTOM URL.");
                String subnet=oct[0]+"."+oct[1]+"."+oct[2]+".";
                java.util.List<String> candidates=new java.util.ArrayList<>();
                for(int i=1;i<=254;i++) if(!String.valueOf(i).equals(oct[3])) candidates.add("http://"+subnet+i+":8000");
                ExecutorService scan=Executors.newFixedThreadPool(32); CompletionService<String> cs=new ExecutorCompletionService<>(scan);
                for(String candidate:candidates) cs.submit(()->probeServer(candidate)?candidate:null);
                String found=null; long deadline=System.currentTimeMillis()+8000;
                for(int i=0;i<candidates.size() && System.currentTimeMillis()<deadline;i++){
                    Future<String> f=cs.poll(Math.max(100,deadline-System.currentTimeMillis()),TimeUnit.MILLISECONDS);
                    if(f==null) break; String u=f.get(); if(u!=null){found=u;break;}
                }
                scan.shutdownNow(); final String result=found;
                runOnUiThread(()->{
                    if(result!=null){target.setText(result);Toast.makeText(this,"GUARDIAN-X server found on this network.",Toast.LENGTH_LONG).show();}
                    else Toast.makeText(this,"No GUARDIAN-X server found on this Wi-Fi. Use CUSTOM URL.",Toast.LENGTH_LONG).show();
                });
            }catch(Exception ex){runOnUiThread(()->Toast.makeText(this,"AUTO DISCOVER · "+ex.getMessage(),Toast.LENGTH_LONG).show());}
        });
    }
    String findLocalIPv4(){
        try{
            ConnectivityManager cm=(ConnectivityManager)getSystemService(CONNECTIVITY_SERVICE);
            Network n=cm==null?null:cm.getActiveNetwork();
            LinkProperties lp=cm==null||n==null?null:cm.getLinkProperties(n);
            if(lp!=null){
                for(LinkAddress la:lp.getLinkAddresses()){
                    InetAddress a=la.getAddress();
                    if(a instanceof Inet4Address && !a.isLoopbackAddress() && !a.isLinkLocalAddress()) return a.getHostAddress();
                }
            }
        }catch(Exception ignored){}
        try{
            java.util.Enumeration<NetworkInterface> ifaces=NetworkInterface.getNetworkInterfaces();
            while(ifaces!=null && ifaces.hasMoreElements()){
                NetworkInterface ni=ifaces.nextElement();
                if(!ni.isUp()||ni.isLoopback())continue;
                java.util.Enumeration<InetAddress> addrs=ni.getInetAddresses();
                while(addrs.hasMoreElements()){
                    InetAddress a=addrs.nextElement();
                    if(a instanceof Inet4Address && !a.isLoopbackAddress() && !a.isLinkLocalAddress()) return a.getHostAddress();
                }
            }
        }catch(Exception ignored){}
        return null;
    }
    boolean probeServer(String u){try{HttpURLConnection c=(HttpURLConnection)new URL(u+"/api/health").openConnection();c.setConnectTimeout(500);c.setReadTimeout(700);c.setRequestMethod("GET");int code=c.getResponseCode();return code>=200&&code<300;}catch(Exception e){return false;}}
    String intToIp(int value){return (value&0xff)+"."+((value>>8)&0xff)+"."+((value>>16)&0xff)+"."+((value>>24)&0xff);}
    void testAndSaveServer(String u,Dialog dialog){
        if(loginBusy||!token.isEmpty()||!BuildConfig.GUARDIAN_SERVER_URL.isEmpty())return;
        final int generation=loginGeneration;
        io.execute(()->{try{
            JSONObject j=new JSONObject(http(u+"/api/health","GET",null,null));
            if(!j.optString("service","").toLowerCase().contains("guardian"))throw new IOException("Not a Guardian X service");
            runOnUiThread(()->{
                if(isFinishing()||generation!=loginGeneration||!dialog.isShowing()||!token.isEmpty()||loginBusy)return;
                stopService(new Intent(this,AlertService.class));clearSavedSession();
                base=u;getSharedPreferences(PREFS,0).edit().putString(URL_KEY,u).apply();
                dialog.dismiss();showLogin();Toast.makeText(this,"Connection saved. You can now sign in.",Toast.LENGTH_LONG).show();
            });
        }catch(Exception e){runOnUiThread(()->Toast.makeText(this,"Connection failed. Confirm the address with your installer.",Toast.LENGTH_LONG).show());}});
    }
    // V38: native customer billing summary; staff management opens the same web workspace.
    String billingReminderToken=""; AlertDialog billingReminderDialog;
    java.util.List<Dialog> billingDialogs=new java.util.ArrayList<>();
    void closeBillingDialogs(){if(billingReminderDialog!=null)billingReminderDialog.dismiss();for(Dialog dialog:billingDialogs)dialog.dismiss();billingDialogs.clear();}
    void openWebBilling(){
        if(previewMode){Toast.makeText(this,"Sign in to manage real subscription terms.",Toast.LENGTH_LONG).show();return;}
        try{Uri uri=Uri.parse(base);if(!"https".equals(uri.getScheme())&&!"http".equals(uri.getScheme()))throw new Exception();
            // Never put a bearer token in a browser URL. The website uses its own sign-in session.
            startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(base.replaceAll("/+$","")+"/#billing")));
        }catch(Exception e){Toast.makeText(this,"Open your Guardian X website and choose Control Center → Billing.",Toast.LENGTH_LONG).show();}
    }
    void showNativeBilling(){
        if(previewMode){Toast.makeText(this,"Sign in to view subscriptions and days left.",Toast.LENGTH_LONG).show();return;}
        if(isStaff()){openWebBilling();return;}
        final String savedToken=token,savedBase=base;
        io.execute(()->{try{
            JSONObject data=new JSONObject(http(savedBase+"/api/billing/overview","GET",null,savedToken));JSONArray subs=data.optJSONArray("subscriptions");
            String[] labels=new String[subs==null?0:subs.length()];
            for(int i=0;i<labels.length;i++){JSONObject s=subs.getJSONObject(i);labels[i]=(s.isNull("site_name")?"Account subscription":s.optString("site_name","Account subscription"))+" · "+s.optString("state")+" · "+(s.isNull("days_left")?"No expiry":s.optInt("days_left")+" days left");}
            runOnUiThread(()->{if(isFinishing()||!activityVisible||!savedToken.equals(token)||!savedBase.equals(base))return;
                AlertDialog.Builder builder=new AlertDialog.Builder(this).setTitle("Billing & plans").setNeutralButton("SERVICE POLICY",(d,w)->startActivity(new Intent(this,SafetyActivity.class).putExtra("view","policy"))).setNegativeButton("CLOSE",null).setPositiveButton("FULL WEB BILLING",(d,w)->openWebBilling());
                if(labels.length==0)builder.setMessage("No subscription assigned. Contact your Guardian X team.");
                else builder.setItems(labels,(dialog,index)->{if(!savedToken.equals(token)||!savedBase.equals(base))return;JSONObject s=subs.optJSONObject(index);JSONObject term=s.optJSONObject("current_term");String state=s.optString("state");
                    String message=(term==null?"Plan":term.optString("plan_name"))+"\n"+state+" · "+(s.isNull("days_left")?"No expiry":s.optInt("days_left")+" days left")+"\nExpires: "+(s.isNull("expires_at")?"Not set":new java.util.Date((long)(s.optDouble("expires_at")*1000)))+"\n\nInvoice not issued in this system. Request one from your Guardian X team.\n\nOnline payment is not connected. A renewal request does not charge you or extend access.";
                    AlertDialog.Builder detail=new AlertDialog.Builder(this).setTitle("Subscription #"+s.optInt("id")).setMessage(message).setNegativeButton("CLOSE",null).setNeutralButton(GxLanguage.t(this,"Request invoice"),(d,w)->startActivity(new Intent(this,OperationsActivity.class).putExtra("view","support").putExtra("new_ticket",true).putExtra("issue_subject","Invoice request for subscription #"+s.optInt("id")).putExtra("issue_description","Please provide the invoice for my subscription #"+s.optInt("id")+".")));
                    if(!s.isNull("expires_at")&&s.isNull("renewal_request_id")&&("ACTIVE".equals(state)||"EXPIRING".equals(state)||"EXPIRED".equals(state)))detail.setPositiveButton("REQUEST RENEWAL",(d,w)->io.execute(()->{try{
                        if(!savedToken.equals(token)||!savedBase.equals(base))return;JSONObject body=new JSONObject();body.put("subscription_id",s.optInt("id"));http(savedBase+"/api/billing/renewal-requests","POST",body.toString(),savedToken);
                        runOnUiThread(()->{if(savedToken.equals(token)&&!isFinishing())Toast.makeText(this,"Renewal requested. No payment was taken.",Toast.LENGTH_LONG).show();});
                    }catch(Exception e){runOnUiThread(()->{if(savedToken.equals(token)&&!isFinishing())Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show();});}}));
                    else if(!s.isNull("renewal_request_id"))detail.setMessage(message+"\n\nRenewal request already open.");billingDialogs.add(detail.show());});billingDialogs.add(builder.show());
            });
        }catch(Exception e){runOnUiThread(()->{if(savedToken.equals(token)&&!isFinishing())Toast.makeText(this,"Billing unavailable. Retry from App Center.",Toast.LENGTH_LONG).show();});}});
    }
    void checkBillingReminder(){ /* V41 renewal notices are nonmodal, below safety actions. */ }

    void showAccount(){
        String n=getSharedPreferences(PREFS,0).getString(USER_KEY,previewAdmin?"Admin Preview":"Customer Preview");
        if(previewMode && !previewAdmin){new AlertDialog.Builder(this).setTitle("My GUARDIAN-X Account · Preview").setMessage("CUSTOMER ID: 1001\nPLAN: STANDARD\nSTATUS: ACTIVE\nBILLING: ANNUAL\nEXPIRES: 29 Sep 2027\n\nSITES: 1\nNODES: 5\n\nCustomers see only their assigned sites, devices, incidents and subscription information.").setPositiveButton("OK",null).show();return;}
        if(isAdmin()){String msg=n+"\n\nRole: ADMIN\nAccess: Full GUARDIAN-X administration\n\nUse ADMIN CONTROL CENTER for users, subscriptions, sites, devices, deployment, audit, recovery and notifications.";new AlertDialog.Builder(this).setTitle("GUARDIAN-X Admin Account").setMessage(msg).setPositiveButton("OK",null).show();return;}
        if(isStaff()){String msg=n+"\n\nRole: TEAM MEMBER\nAccess: Assigned customers only. Response updates and PDF exports require explicit grants.\n\nBilling plans can be managed in Web Billing; account administration remains Admin-only.";new AlertDialog.Builder(this).setTitle("GUARDIAN-X Team Account").setMessage(msg).setPositiveButton("OK",null).show();return;}
        io.execute(()->{try{JSONObject j=new JSONObject(http(base+"/api/customer/overview","GET",null,token));JSONArray a=j.optJSONArray("subscriptions");StringBuilder m=new StringBuilder();JSONObject user=j.optJSONObject("user");m.append(n).append("\nLogin ID: ").append(j.optString("customer_login_id",user==null?String.valueOf(j.optInt("customer_id",0)):user.optString("customer_login_id",String.valueOf(j.optInt("customer_id",0))))).append("\nAccount #: ").append(j.optInt("customer_id",0)).append("\n\n");if(a!=null&&a.length()>0){JSONObject x=a.getJSONObject(0);m.append("PLAN: ").append(x.optString("package_name")).append("\nSTATUS: ACTIVE");if(x.optDouble("price_yearly",0)>0)m.append("\nBILLING: ").append(x.optInt("duration_months",0)>0?x.optInt("duration_months")+" months":"See Billing");if(x.has("expires_at")&&!x.isNull("expires_at"))m.append("\nEXPIRES: ").append(new java.util.Date((long)(x.optDouble("expires_at")*1000)));JSONArray b=j.optJSONArray("buildings");JSONArray d=j.optJSONArray("devices");m.append("\n\nSITES: ").append(b==null?0:b.length()).append("\nNODES: ").append(d==null?0:d.length());}else m.append("PLAN: NOT ASSIGNED\n\nAsk the GUARDIAN-X administrator to assign a subscription and site.");String msg=m.toString();runOnUiThread(()->new AlertDialog.Builder(this).setTitle("My GUARDIAN-X Account").setMessage(msg).setPositiveButton("OK",null).show());}catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}});
    }
    void showIncidents(){
        openResponseCenter();
    }
    void showLegacyIncidentHistory(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("Incident History · Preview").setMessage("14:32 · FIRE RISK · GX-DEMO-01 · 92% · PDF READY\n14:18 · SMOKE ALERT · GX-DEMO-01 · 68% · PDF READY\n\nIn live mode, tapping an incident starts the premium PDF report generation/download.").setPositiveButton("OK",null).show();return;}
        io.execute(()->{try{JSONObject j=new JSONObject(http(base+"/api/incidents?limit=12","GET",null,token));JSONArray a=j.optJSONArray("items");StringBuilder m=new StringBuilder();
            if(a==null||a.length()==0)m.append("No incidents recorded for this account yet.");
            else for(int i=0;i<a.length();i++){JSONObject x=a.getJSONObject(i);long ts=(long)(x.optDouble("timestamp",0)*1000);m.append(new java.text.SimpleDateFormat("dd MMM · HH:mm",java.util.Locale.getDefault()).format(new java.util.Date(ts))).append(" · ").append(x.optString("event","INCIDENT")).append("\n").append(x.optString("device_id","--")).append(" · Risk ").append(Math.round(x.optDouble("risk_score",0))).append("% · ").append(x.optInt("acknowledged",0)==1?"ACKNOWLEDGED":"NEEDS ACK").append("\n\n");}
            String msg=m.toString();
            runOnUiThread(()->{
                if(a==null||a.length()==0){new AlertDialog.Builder(this).setTitle("GUARDIAN-X · INCIDENT HISTORY").setMessage(msg).setPositiveButton("OK",null).show();return;}
                String[] entries=new String[a.length()];String[] ids=new String[a.length()];
                for(int i=0;i<a.length();i++){JSONObject item=a.optJSONObject(i);if(item==null)continue;
                    ids[i]=item.optString("incident_id","");
                    entries[i]=item.optString("event","INCIDENT")+" · "+item.optString("device_id","--")+" · Risk "+Math.round(item.optDouble("risk_score",0))+"%"+
                        (item.optInt("photo_count",0)>0?" · PHOTO":" · CAMERA PENDING")+(item.optInt("acknowledged",0)==0?" · UNACKNOWLEDGED":" · REVIEWED")+"\nTap to generate premium PDF report";}
                new AlertDialog.Builder(this).setTitle("INCIDENT HISTORY · TAP TO GENERATE PDF").setItems(entries,(dialog,which)->downloadIncidentPdf(ids[which]))
                    .setPositiveButton("LATEST PDF",(dialog,which)->downloadLatestIncidentPdf())
                    .setNegativeButton("CLOSE",null).show();
            });
        }catch(Exception e){runOnUiThread(()->Toast.makeText(this,"Incidents unavailable · "+e.getMessage(),Toast.LENGTH_LONG).show());}});
    }
    // Notification deep-link and in-app incident timeline use the SAME authorized endpoint.
    void captureIncidentIntent(Intent i){if(i!=null&&"com.guardianx.mobile.OPEN_INCIDENT".equals(i.getAction())){
        pendingIncidentId=i.getStringExtra("incident_id");}}
    @Override protected void onNewIntent(Intent i){super.onNewIntent(i);setIntent(i);captureIncidentIntent(i);openPendingIncident();}
    void openPendingIncident(){if(pendingIncidentId!=null&&!pendingIncidentId.isEmpty()&&!token.isEmpty()&&!previewMode){
        String id=pendingIncidentId;pendingIncidentId="";showIncidentDetail(id);}}
    void showIncidentDetail(String incidentId){
        if(incidentId==null||incidentId.isEmpty()||previewMode)return;
        startActivity(new Intent(this,IncidentActivity.class).putExtra("incident_id",incidentId));
    }
    Bitmap fetchIncidentBitmap(String url)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setRequestProperty("Authorization","Bearer "+token);
        c.setConnectTimeout(4000);c.setReadTimeout(6500);if(c.getResponseCode()!=200){c.disconnect();return null;}
        try(InputStream in=c.getInputStream()){byte[] buffer=new byte[8192];ByteArrayOutputStream out=new ByteArrayOutputStream();int n;
            while((n=in.read(buffer))!=-1){out.write(buffer,0,n);if(out.size()>6500000)throw new IOException("Camera image too large");}
            byte[] bytes=out.toByteArray();BitmapFactory.Options opts=new BitmapFactory.Options();opts.inJustDecodeBounds=true;BitmapFactory.decodeByteArray(bytes,0,bytes.length,opts);
            opts.inSampleSize=Math.max(1,Math.max(opts.outWidth,opts.outHeight)/1200);opts.inJustDecodeBounds=false;return BitmapFactory.decodeByteArray(bytes,0,bytes.length,opts);
        }finally{c.disconnect();}
    }
    void acknowledgeIncident(String incidentId){io.execute(()->{try{http(base+"/api/incidents/"+URLEncoder.encode(incidentId,"UTF-8")+"/acknowledge","POST","{}",token);
        runOnUiThread(()->Toast.makeText(this,"Acknowledgement recorded. This does not close the incident or silence hardware.",Toast.LENGTH_LONG).show());}
        catch(Exception e){runOnUiThread(()->Toast.makeText(this,"Acknowledge failed: "+e.getMessage(),Toast.LENGTH_LONG).show());}});}

    void logout(){if(workspaceDialog!=null){workspaceDialog.dismiss();workspaceDialog=null;}stopService(new Intent(this,AlertService.class)); clearSavedSession();showLogin();}

    void maybePromptNotificationPermission(){
        if(previewMode) return;
        if(Build.VERSION.SDK_INT<33) return;
        if(checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED) return;
        boolean already=getSharedPreferences(PREFS,0).getBoolean(NOTIF_PROMPTED_KEY,false);
        if(already) return;
        getSharedPreferences(PREFS,0).edit().putBoolean(NOTIF_PROMPTED_KEY,true).apply();
        uiHandler.postDelayed(this::requestNotificationPermission,650);
    }

    void downloadLatestIncidentPdf(){
        if(previewMode){new AlertDialog.Builder(this).setTitle("PDF Report · Preview").setMessage("Live mode downloads the latest premium incident PDF from your Guardian X server.").setPositiveButton("OK",null).show();return;}
        io.execute(()->{
            try{
                JSONObject j=new JSONObject(http(base+"/api/incidents?limit=1","GET",null,token));
                JSONArray items=j.optJSONArray("items");
                if(items==null||items.length()==0) throw new Exception("No incident available for PDF generation yet.");
                String id=items.getJSONObject(0).optString("incident_id","");
                if(id.isEmpty()) throw new Exception("Incident id missing.");
                runOnUiThread(()->downloadIncidentPdf(id));
            }catch(Exception e){runOnUiThread(()->Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}
        });
    }

    void downloadIncidentPdf(String incidentId){
        if(incidentId==null||incidentId.trim().isEmpty()){
            Toast.makeText(this,"Incident id missing.",Toast.LENGTH_LONG).show();return;
        }
        if(previewMode){new AlertDialog.Builder(this).setTitle("PDF Report · Preview")
            .setMessage("Sign in to export the premium PDF report for a real incident.")
            .setPositiveButton("OK",null).show();return;}
        pendingPdfIncident=incidentId;
        Intent save=new Intent(Intent.ACTION_CREATE_DOCUMENT);
        save.addCategory(Intent.CATEGORY_OPENABLE);
        save.setType("application/pdf");
        save.putExtra(Intent.EXTRA_TITLE,incidentId.replaceAll("[^A-Za-z0-9_-]","_")+"_GUARDIAN-X_Report.pdf");
        try{startActivityForResult(save,SAVE_INCIDENT_PDF);}
        catch(Exception e){Toast.makeText(this,"No document picker available: "+e.getMessage(),Toast.LENGTH_LONG).show();}
    }
    @Override protected void onActivityResult(int requestCode,int resultCode,Intent data){
        super.onActivityResult(requestCode,resultCode,data);
        if(requestCode!=SAVE_INCIDENT_PDF||resultCode!=RESULT_OK||data==null||data.getData()==null)return;
        String incidentId=pendingPdfIncident;pendingPdfIncident="";
        final android.net.Uri destination=data.getData();
        if(incidentId==null||incidentId.isEmpty())return;
        final String activeBase=base, activeToken=token;
        Toast.makeText(this,"Generating authenticated PDF report...",Toast.LENGTH_SHORT).show();
        io.execute(()->{
            java.net.HttpURLConnection connection=null;
            try{
                String encoded=java.net.URLEncoder.encode(incidentId,"UTF-8");
                connection=(java.net.HttpURLConnection)new java.net.URL(activeBase+"/api/incidents/"+encoded+"/pdf").openConnection();
                connection.setRequestMethod("GET");connection.setConnectTimeout(10000);connection.setReadTimeout(120000);
                connection.setRequestProperty("Authorization","Bearer "+activeToken);
                int response=connection.getResponseCode();
                if(response!=200)throw new IOException("PDF server returned HTTP "+response+". Verify reportlab and incident access.");
                String kind=connection.getContentType();
                if(kind==null||!kind.toLowerCase(java.util.Locale.ROOT).contains("application/pdf"))
                    throw new IOException("Server response was not a PDF");
                try(InputStream source=connection.getInputStream();OutputStream dest=getContentResolver().openOutputStream(destination,"wt")){
                    if(dest==null)throw new IOException("Cannot write selected document");
                    byte[] buf=new byte[8192];int n;long total=0;
                    while((n=source.read(buf))!=-1){total+=n;if(total>32L*1024*1024)throw new IOException("PDF exceeded size limit");dest.write(buf,0,n);}
                    if(total<5)throw new IOException("PDF response was empty");
                }
                runOnUiThread(()->{
                    Toast.makeText(this,"Incident PDF saved · opening report",Toast.LENGTH_LONG).show();
                    Intent view=new Intent(Intent.ACTION_VIEW);
                    view.setDataAndType(destination,"application/pdf");
                    view.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    try{startActivity(view);}catch(Exception ignored){Toast.makeText(this,"PDF saved. Open it in your Files app.",Toast.LENGTH_LONG).show();}
                });
            }catch(Exception e){runOnUiThread(()->new AlertDialog.Builder(this)
                .setTitle("PDF export failed")
                .setMessage(e.getMessage()+"\n\nCheck that the server is online and reportlab is installed. If a zero-byte document was created, delete it from Files.")
                .setPositiveButton("OK",null).show());}
            finally{if(connection!=null)connection.disconnect();}
        });
    }

    void requestNotificationPermission(){if(Build.VERSION.SDK_INT>=33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},REQ_NOTIFICATIONS);}
    @Override public void onRequestPermissionsResult(int requestCode,String[] permissions,int[] grantResults){
        super.onRequestPermissionsResult(requestCode,permissions,grantResults);
        if(requestCode==REQ_NOTIFICATIONS){
            if(grantResults.length==0 || grantResults[0]!=PackageManager.PERMISSION_GRANTED){
                Toast.makeText(this,"Notification permission denied. Phone alerts cannot be guaranteed.",Toast.LENGTH_LONG).show();
            }else{
                Toast.makeText(this,"Notifications enabled for Guardian X incident alerts.",Toast.LENGTH_SHORT).show();
            }
        }
    }
    void startServiceNow(){Intent i=new Intent(this,AlertService.class);i.putExtra("server_url",base);i.putExtra("token",token);if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);}
    void registerAlertReceiver(){
        alertReceiver=new BroadcastReceiver(){@Override public void onReceive(Context c,Intent i){
            if("com.guardianx.mobile.ALERT".equals(i.getAction())){
                String msg=i.getStringExtra("message"); double r=i.getDoubleExtra("risk",0);
                runOnUiThread(()->{if(activityVisible&&dashboardActive)showDanger(msg,r);});
            } else if("com.guardianx.mobile.SESSION_EXPIRED".equals(i.getAction())){
                runOnUiThread(()->{Toast.makeText(MainActivity.this,"Session expired. Please sign in again.",Toast.LENGTH_LONG).show();logout();});
            }
        }};
        IntentFilter filter=new IntentFilter();filter.addAction("com.guardianx.mobile.ALERT");filter.addAction("com.guardianx.mobile.SESSION_EXPIRED");
        if(Build.VERSION.SDK_INT>=33) registerReceiver(alertReceiver,filter,Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(alertReceiver,filter);
    }
    void animateIn(View v){
        // Respect accessibility preference: reduce or disable nonessential motion.
        float scale=android.provider.Settings.Global.getFloat(getContentResolver(),"animator_duration_scale",1f);
        if(reducedMotion()){v.setAlpha(1f);v.setTranslationY(0);return;}
        v.setAlpha(0f);v.setTranslationY(dp(8));
        v.animate().alpha(1f).translationY(0f).setDuration(Math.min(260,Math.max(90,(long)(200*scale))))
            .setInterpolator(new AccelerateDecelerateInterpolator()).start();
    }
    String http(String url,String method,String body,String bearer)throws Exception{HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setInstanceFollowRedirects(false);c.setRequestMethod(method);c.setConnectTimeout(5000);c.setReadTimeout(5000);c.setRequestProperty("Accept","application/json");if(bearer!=null&&!bearer.isEmpty())c.setRequestProperty("Authorization","Bearer "+bearer);if(body!=null){c.setDoOutput(true);c.setRequestProperty("Content-Type","application/json");try(OutputStream os=c.getOutputStream()){os.write(body.getBytes(StandardCharsets.UTF_8));}}int code=c.getResponseCode();InputStream is=code>=200&&code<400?c.getInputStream():c.getErrorStream();StringBuilder sb=new StringBuilder();if(is!=null){try(BufferedReader br=new BufferedReader(new InputStreamReader(is))){String l;while((l=br.readLine())!=null)sb.append(l);}}if(code<200||code>=300)throw new IOException("HTTP "+code+" "+sb);return sb.toString();}
    @Override protected void onResume(){super.onResume();activityVisible=true;
        if(dashboardActive){uiHandler.removeCallbacks(refreshLoop);uiHandler.post(refreshLoop);}}
    @Override protected void onPause(){closeBillingDialogs();activityVisible=false;uiHandler.removeCallbacks(refreshLoop);if(content!=null){content.animate().cancel();content.setAlpha(1f);content.setTranslationY(0);for(int i=0;i<content.getChildCount();i++){View child=content.getChildAt(i);child.animate().cancel();child.setTranslationY(0);}}super.onPause();}
    @Override protected void onDestroy(){
        dashboardActive=false;loginGeneration++;if(customerHome!=null)customerHome.dispose();uiHandler.removeCallbacks(refreshLoop);
        if(dangerPulseAnimator!=null)dangerPulseAnimator.cancel();
        if(dangerFlashAnimator!=null)dangerFlashAnimator.cancel();
        if(alertReceiver!=null)unregisterReceiver(alertReceiver);
        io.shutdownNow();super.onDestroy();
    }
}
