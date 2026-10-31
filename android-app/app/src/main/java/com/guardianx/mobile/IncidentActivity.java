package com.guardianx.mobile;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.*;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.*;
import java.util.concurrent.*;

/** Authenticated incident screen shared by notification taps and incident history. */
public class IncidentActivity extends Activity {
    static final int SAVE_PDF=3510;
    final int bg=Color.rgb(4,12,27),panel=Color.rgb(11,27,49),ink=Color.rgb(239,246,255),muted=Color.rgb(156,179,205),blue=Color.rgb(61,185,255),red=Color.rgb(255,71,102);
    final Handler handler=new Handler(Looper.getMainLooper());final ExecutorService io=Executors.newSingleThreadExecutor();
    String id,base,token,signature="";boolean visible=false,busy=false;LinearLayout body;TextView connection;
    final Runnable refresh=new Runnable(){public void run(){if(visible){load();handler.postDelayed(this,5000);}}};
    int dp(int v){return Math.round(v*getResources().getDisplayMetrics().density);}
    TextView text(String value,int size,int color){TextView v=new GxLanguage.Text(this);v.setText(value);v.setTextColor(color);v.setTextSize(size);v.setPadding(0,dp(5),0,dp(5));v.setTextIsSelectable(true);return v;}
    GradientDrawable shape(int color){GradientDrawable g=new GradientDrawable();g.setColor(color);g.setCornerRadius(dp(16));g.setStroke(dp(1),Color.rgb(28,57,85));return g;}
    Button button(String label,Runnable action){Button b=new GxLanguage.Button(this);b.setText(label);b.setAllCaps(false);b.setTextColor(ink);b.setBackground(shape(panel));b.setMinHeight(dp(48));b.setOnClickListener(v->action.run());return b;}
    @Override public void onCreate(Bundle saved){super.onCreate(saved);getWindow().setStatusBarColor(bg);getWindow().setNavigationBarColor(bg);
        id=getIntent().getStringExtra("incident_id");base=GuardianPush.prefs(this).getString(MainActivity.URL_KEY,"");token=GuardianPush.prefs(this).getString(MainActivity.TOKEN_KEY,"");
        if(id==null||token.isEmpty()){finish();return;}
        LinearLayout root=new LinearLayout(this);root.setOrientation(1);root.setBackgroundColor(bg);root.setPadding(dp(20),dp(16),dp(20),dp(12));
        if(Build.VERSION.SDK_INT>=30)root.setOnApplyWindowInsetsListener((v,insets)->{Insets bars=insets.getInsets(WindowInsets.Type.systemBars());v.setPadding(dp(20)+bars.left,dp(16)+bars.top,dp(20)+bars.right,dp(12)+bars.bottom);return insets;});
        LinearLayout brand=new LinearLayout(this);brand.setGravity(Gravity.CENTER_VERTICAL);ImageView logo=new ImageView(this);logo.setImageResource(R.drawable.guardian_x_brand_v31);logo.setScaleType(ImageView.ScaleType.FIT_CENTER);brand.addView(logo,new LinearLayout.LayoutParams(dp(46),dp(55)));
        LinearLayout names=new LinearLayout(this);names.setOrientation(1);names.setPadding(dp(12),0,0,0);names.addView(text("GUARDIAN-X",21,ink));names.addView(text("Verified Detect Guide",11,blue));brand.addView(names,new LinearLayout.LayoutParams(0,-2,1));brand.addView(button("Close",()->finish()));root.addView(brand);
        connection=text("Loading authorised incident…",11,muted);root.addView(connection);
        ScrollView scroll=new ScrollView(this);scroll.setFillViewport(true);body=new LinearLayout(this);body.setOrientation(1);scroll.addView(body);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));setContentView(root);
    }
    boolean current(){return !isFinishing()&&!isDestroyed()&&token.equals(GuardianPush.prefs(this).getString(MainActivity.TOKEN_KEY,""))&&base.equals(GuardianPush.prefs(this).getString(MainActivity.URL_KEY,""));}
    String endpoint(){try{return base+"/api/incidents/"+URLEncoder.encode(id,"UTF-8");}catch(Exception e){throw new IllegalStateException(e);}}
    byte[] get(String url,int limit)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setConnectTimeout(4000);c.setReadTimeout(6000);c.setInstanceFollowRedirects(false);c.setRequestProperty("Authorization","Bearer "+token);
        try{int code=c.getResponseCode();if(code==401||code==403)throw new SecurityException("Sign-in or incident access has changed");if(code!=200)throw new IOException("Server HTTP "+code);
            try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1){if(out.size()+n>limit)throw new IOException("Response exceeds safe size");out.write(buf,0,n);}return out.toByteArray();}
        }finally{c.disconnect();}
    }
    void load(){if(busy||!current())return;busy=true;
        io.execute(()->{try{JSONObject item=new JSONObject(new String(get(endpoint(),2000000),StandardCharsets.UTF_8));String next=item.toString();
            if(!next.equals(signature)){
                JSONArray media=item.optJSONArray("media");ArrayList<Bitmap> photos=new ArrayList<>();
                if(media!=null)for(int n=0;n<media.length();n++){Bitmap bmp=null;try{byte[] bytes=get(endpoint()+"/media/"+media.getJSONObject(n).getInt("id"),6500000);
                    BitmapFactory.Options opts=new BitmapFactory.Options();opts.inJustDecodeBounds=true;BitmapFactory.decodeByteArray(bytes,0,bytes.length,opts);opts.inSampleSize=Math.max(1,Math.max(opts.outWidth,opts.outHeight)/1400);opts.inJustDecodeBounds=false;bmp=BitmapFactory.decodeByteArray(bytes,0,bytes.length,opts);
                }catch(SecurityException denied){throw denied;}catch(Exception unavailable){}photos.add(bmp);}
                boolean allLoaded=true;for(Bitmap b:photos)if(b==null)allLoaded=false;final boolean complete=allLoaded;
                runOnUiThread(()->{if(current()){signature=complete?next:"";render(item,photos);}});
            }
            runOnUiThread(()->{if(current())connection.setText("Connected · incident record refreshes automatically");});
        }catch(SecurityException denied){runOnUiThread(()->{if(current()){body.removeAllViews();connection.setText(denied.getMessage());handler.removeCallbacks(refresh);}});}
        catch(Exception unavailable){runOnUiThread(()->{if(current())connection.setText("Connection interrupted · retrying; saved record remains visible");});}
        finally{runOnUiThread(()->busy=false);}});
    }
    String date(double value){return value>0?new SimpleDateFormat("dd MMM yyyy · HH:mm:ss z",Locale.getDefault()).format(new Date((long)(value*1000))):"Not recorded";}
    LinearLayout card(){LinearLayout c=new LinearLayout(this);c.setOrientation(1);c.setPadding(dp(16),dp(12),dp(16),dp(16));c.setBackground(shape(panel));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,dp(10),0,dp(6));body.addView(c,lp);return c;}
    void render(JSONObject item,ArrayList<Bitmap> photos){
        body.removeAllViews();JSONObject context=item.optJSONObject("context"),access=item.optJSONObject("permissions");
        body.addView(text("INCIDENT / "+item.optString("response_state","OPEN"),11,red));TextView title=text(item.optString("event","Incident"),26,ink);title.setTypeface(null,1);body.addView(title);
        if("DEMO".equals(item.optString("data_source")))body.addView(text("SIMULATION · not a physical incident",13,red));
        if(access!=null&&access.optBoolean("can_update",false)&&item.optInt("acknowledged",0)==0)body.addView(button("Acknowledge incident",()->io.execute(()->{try{GuardianPush.request(endpoint()+"/acknowledge",token,"{}");runOnUiThread(()->{if(current()){signature="";load();}});}catch(Exception e){runOnUiThread(()->Toast.makeText(this,"Acknowledgement failed",Toast.LENGTH_LONG).show());}})));
        body.addView(button("Contact Safety Officer",()->CustomerContact.show(this,id)));
        SafetyActivity.incident(this,item);
        LinearLayout facts=card();facts.addView(text(context==null?"Site not assigned":context.optString("site","Site not assigned"),18,ink));
        facts.addView(text("Customer: "+(context==null?"Unassigned":context.optString("customer","")),13,muted));
        facts.addView(text("Room / node: "+(context==null?"":context.optString("device_name",""))+" · "+item.optString("device_id"),14,ink));
        facts.addView(text("Gateway: "+item.optString("gateway_id","Not recorded")+"\nServer received: "+date(item.optDouble("timestamp",0))+"\nIncident: "+id,12,muted));
        facts.addView(text("Recorded response: "+item.optString("action","Follow site procedure"),14,blue));
        LinearLayout evidence=card();evidence.addView(text("Incident photograph",18,ink));JSONArray media=item.optJSONArray("media");
        if(media==null||media.length()==0)evidence.addView(text(item.optBoolean("camera_expected",false)?"Awaiting camera upload. The alarm does not wait for this photo. This screen will update when it arrives.":"No photograph is attached to this incident.",14,muted));
        else for(int n=0;n<media.length();n++){
            JSONObject photo=media.optJSONObject(n);Bitmap bitmap=photos.get(n);
            if(bitmap!=null){ImageView image=new ImageView(this);image.setImageBitmap(bitmap);image.setAdjustViewBounds(true);image.setScaleType(ImageView.ScaleType.FIT_CENTER);evidence.addView(image,new LinearLayout.LayoutParams(-1,-2));}
            else evidence.addView(text("Photo download interrupted · retrying",13,red));
            evidence.addView(text(("SERVER_RECEIVED".equals(photo.optString("capture_time_source"))?"Uploaded (camera clock unavailable): ":"Captured: ")+date(photo.optDouble("captured_at",0))+"\n"+photo.optString("source","CAMERA"),11,muted));
        }
        body.addView(button("Refresh incident",()->{signature="";load();}));
        if(access!=null&&access.optBoolean("can_export",false))body.addView(button("Download branded PDF report",()->{
            Intent save=new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/pdf").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,id.replaceAll("[^A-Za-z0-9_-]","_")+"_GuardianX_Report.pdf");startActivityForResult(save,SAVE_PDF);
        }));
        body.addView(text("Acknowledgement records your response. Hardware alarm reset requires an on-site check.",11,muted));
    }
    @Override protected void onActivityResult(int request,int result,Intent data){super.onActivityResult(request,result,data);if(request!=SAVE_PDF||result!=RESULT_OK||data==null||data.getData()==null)return;Uri destination=data.getData();
        io.execute(()->{try{byte[] pdf=get(endpoint()+"/pdf",30000000);if(pdf.length<5||!new String(pdf,0,5,StandardCharsets.US_ASCII).equals("%PDF-"))throw new IOException("Invalid PDF response");
            if(!current())return;try(OutputStream out=getContentResolver().openOutputStream(destination,"wt")){if(out==null)throw new IOException("Cannot open destination");out.write(pdf);}
            runOnUiThread(()->{if(current())Toast.makeText(this,"Incident PDF saved with available photographs",Toast.LENGTH_LONG).show();});
        }catch(Exception e){runOnUiThread(()->{if(current())Toast.makeText(this,"PDF download failed: "+e.getMessage(),Toast.LENGTH_LONG).show();});}});
    }
    @Override protected void onResume(){super.onResume();if(!current()){if(body!=null)body.removeAllViews();finish();return;}visible=true;handler.post(refresh);}
    @Override protected void onPause(){visible=false;handler.removeCallbacks(refresh);super.onPause();}
    @Override protected void onDestroy(){handler.removeCallbacksAndMessages(null);io.shutdownNow();super.onDestroy();}
}
