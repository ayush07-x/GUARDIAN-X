package com.guardianx.mobile;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Rect;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.view.View;

/** Premium Guardian X icons with a mild 3D/glossy treatment for Android cards and menus. */
public class GxIconView extends View {
    private final String type;
    private static final java.util.Map<Integer,Bitmap> polishedIcons=new java.util.HashMap<>();
    private Bitmap polished;
    private int polishedResource(){switch(type){
      case "home":case "live":return R.drawable.gx42_home;
      case "incidents":case "risk":return R.drawable.gx42_incidents;
      case "support":return R.drawable.gx42_support;
      case "billing":return R.drawable.gx42_billing;
      case "settings":return R.drawable.gx42_settings;
      case "deployment":case "evacuation":case "map":return R.drawable.gx42_map;
      case "device":case "gsm":case "server":case "source":return R.drawable.gx42_device;
      case "users":case "account":return R.drawable.gx42_users;
      case "chart":return R.drawable.gx42_chart;
      case "temperature":case "humidity":return R.drawable.gx42_temperature;
      case "flame":return R.drawable.gx42_flame;
      case "smoke":return R.drawable.gx42_smoke;
      case "checks":case "event":return R.drawable.gx42_checks;
      case "voice":return R.drawable.gx42_voice;
      case "ai":return R.drawable.gx42_ai;
      case "workspace":return R.drawable.gx42_workspace;
      case "lock":return R.drawable.gx42_lock;
      case "health":return R.drawable.gx42_health;
      case "notifications":return R.drawable.gx42_notifications;
      case "demo":return R.drawable.gx42_demo;
      default:return 0;
    }}
    private static Bitmap atlas;
    private static Bitmap materialAtlas;
    private static Bitmap brand;
    private static boolean atlasLoaded;
    private final Paint bitmapPaint=new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Rect sourceRect=new Rect();
    private final RectF destinationRect=new RectF();
    private final Path atlasClip=new Path();
    private static synchronized Bitmap loadAtlas(Context context){
        if(!atlasLoaded){
            atlasLoaded=true;
            BitmapFactory.Options materialOptions=new BitmapFactory.Options();materialOptions.inScaled=false;
            materialAtlas=BitmapFactory.decodeResource(context.getResources(),R.drawable.guardian_x_icons_v34,materialOptions);
            brand=BitmapFactory.decodeResource(context.getResources(),R.drawable.guardian_x_brand_v31,materialOptions);
            BitmapFactory.Options options=new BitmapFactory.Options();options.inScaled=false;
            try{atlas=BitmapFactory.decodeResource(context.getResources(),R.drawable.guardian_x_icons_v32,options);}catch(RuntimeException ignored){atlas=null;}
        }
        return atlas;
    }
    private int atlasCell(){
        switch(type){
            case "live":return 0;
            case "health":case "gsm":return 1;
            case "risk":case "incidents":return 2;
            case "deployment":case "evacuation":return 3;
            case "voice":return 5;
            case "chart":return 6;
            case "users":case "account":return 7;
            case "settings":return 8;
            case "server":return 9;
            case "ai":return 10;
            case "notifications":return 11;
            case "lock":return 12;
            case "source":return 13;
            case "event":return 14;
            case "demo":return 15;
            default:return -1;
        }
    }
    private final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint fill=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint gloss=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint shadow=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF tile=new RectF();
    public GxIconView(Context context,String name){super(context);type=name;setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);int r=polishedResource();if(r!=0){synchronized(polishedIcons){polished=polishedIcons.get(r);if(polished==null){BitmapFactory.Options o=new BitmapFactory.Options();o.inScaled=false;polished=BitmapFactory.decodeResource(context.getResources(),r,o);polishedIcons.put(r,polished);}}}else loadAtlas(context);}
    private void line(Canvas c,float x,float y,float x2,float y2){c.drawLine(x,y,x2,y2,p);}
    private void rect(Canvas c,float l,float t,float r,float b,float rad){c.drawRoundRect(l,t,r,b,rad,rad,p);}
    private void fillRect(Canvas c,float l,float t,float r,float b,float rad){c.drawRoundRect(l,t,r,b,rad,rad,fill);}
    private void path(Canvas c,float... xy){Path path=new Path();path.moveTo(xy[0],xy[1]);for(int i=2;i+1<xy.length;i+=2)path.lineTo(xy[i],xy[i+1]);c.drawPath(path,p);}
    private void fillPath(Canvas c,float... xy){Path path=new Path();path.moveTo(xy[0],xy[1]);for(int i=2;i+1<xy.length;i+=2)path.lineTo(xy[i],xy[i+1]);c.drawPath(path,fill);}
    private int accent(){return type.equals("incidents") || type.equals("notifications") ? Color.rgb(255,54,90) : Color.rgb(59,130,255);}
    @Override protected void onDraw(Canvas real){
        super.onDraw(real);
        if(polished!=null){float scale=Math.min(getWidth()/(float)polished.getWidth(),getHeight()/(float)polished.getHeight()),w=polished.getWidth()*scale,h=polished.getHeight()*scale;destinationRect.set((getWidth()-w)/2,(getHeight()-h)/2,(getWidth()+w)/2,(getHeight()+h)/2);real.drawBitmap(polished,null,destinationRect,bitmapPaint);return;}
        boolean shield=type.equals("risk")||type.equals("incidents");
        int material=type.equals("deployment")||type.equals("evacuation")?1:type.equals("health")||type.equals("server")?2:type.equals("support")||type.equals("users")||type.equals("account")?3:-1;
        if(shield&&brand!=null){
            float scale=Math.min(getWidth()/(float)brand.getWidth(),getHeight()/(float)brand.getHeight());
            float w=brand.getWidth()*scale,h=brand.getHeight()*scale;
            destinationRect.set((getWidth()-w)/2,(getHeight()-h)/2,(getWidth()+w)/2,(getHeight()+h)/2);
            real.drawBitmap(brand,null,destinationRect,bitmapPaint);return;
        }
        if(material>=0&&materialAtlas!=null){
            int column=material%2,row=material/2;
            sourceRect.set(column*materialAtlas.getWidth()/2,row*materialAtlas.getHeight()/2,(column+1)*materialAtlas.getWidth()/2,(row+1)*materialAtlas.getHeight()/2);
            float side=Math.min(getWidth(),getHeight());destinationRect.set((getWidth()-side)/2,(getHeight()-side)/2,(getWidth()+side)/2,(getHeight()+side)/2);
            real.drawBitmap(materialAtlas,sourceRect,destinationRect,bitmapPaint);return;
        }
        int cell=atlasCell();
        if(atlas!=null && cell>=0){
            int column=cell%4,row=cell/4;
            sourceRect.set(Math.round(column*atlas.getWidth()/4f),Math.round(row*atlas.getHeight()/4f),Math.round((column+1)*atlas.getWidth()/4f),Math.round((row+1)*atlas.getHeight()/4f));
            destinationRect.set(0,0,getWidth(),getHeight());
            atlasClip.reset();atlasClip.addRoundRect(destinationRect,getWidth()*.22f,getHeight()*.22f,Path.Direction.CW);
            int state=real.save();real.clipPath(atlasClip);real.drawBitmap(atlas,sourceRect,destinationRect,bitmapPaint);real.restoreToCount(state);return;
        }
        int save=real.save();
        real.scale(getWidth()/42f,getHeight()/42f);
        tile.set(1,1,41,41);
        shadow.setColor(Color.argb(110,0,0,0));
        shadow.setShadowLayer(6f,0f,2f,Color.argb(120,0,0,0));
        real.drawRoundRect(tile,11,11,shadow);
        fill.setShader(new LinearGradient(0,0,42,42,new int[]{Color.rgb(28,60,112),Color.rgb(13,28,59)},null,Shader.TileMode.CLAMP));
        real.drawRoundRect(tile,11,11,fill);
        gloss.setShader(new LinearGradient(0,0,0,20,new int[]{Color.argb(110,255,255,255),Color.argb(0,255,255,255)},null,Shader.TileMode.CLAMP));
        real.drawRoundRect(new RectF(2,2,40,19),10,10,gloss);
        p.setShader(new RadialGradient(12,10,18,Color.argb(90,255,255,255),Color.TRANSPARENT,Shader.TileMode.CLAMP));
        real.drawRoundRect(tile,11,11,p);
        p.setShader(null);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(1.1f);
        p.setColor(Color.rgb(69,108,180));
        real.drawRoundRect(new RectF(1.5f,1.5f,40.5f,40.5f),10.5f,10.5f,p);
        int ac=accent();
        fill.setShader(null);
        fill.setStyle(Paint.Style.FILL);
        fill.setColor(ac);
        fill.setShadowLayer(7f,0f,1.5f,Color.argb(150,ac==Color.rgb(255,54,90)?160:66,18,30));
        p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(2.1f);p.setStrokeCap(Paint.Cap.ROUND);p.setStrokeJoin(Paint.Join.ROUND);p.setColor(Color.WHITE);p.setShadowLayer(4f,0f,0f,ac);
        switch(type){
            case "voice": path(real,9,17,15,17,23,10,23,32,15,25,9,25,9,17);real.drawArc(19,11,33,31,-65,130,false,p);real.drawArc(20,6,40,36,-65,130,false,p);break;
            case "risk": fill.setColor(Color.rgb(255,54,90));fillPath(real,21,8,32,13,30,27,21,35,12,27,10,13,21,8);path(real,21,8,32,13,30,27,21,35,12,27,10,13,21,8);line(real,21,16,21,24);real.drawCircle(21,28,1,p);break;
            case "event": rect(real,9,12,33,33,3);line(real,9,18,33,18);line(real,15,8,15,15);line(real,27,8,27,15);line(real,15,24,18,24);line(real,24,24,27,24);line(real,15,29,18,29);break;
            case "server": p.setColor(Color.rgb(0,238,191));real.drawOval(10,8,32,17,p);real.drawArc(10,15,32,24,0,180,false,p);real.drawArc(10,23,32,32,0,180,false,p);line(real,10,12,10,28);line(real,32,12,32,28);break;
            case "source": line(real,21,18,21,33);line(real,16,33,26,33);real.drawCircle(21,14,2,p);real.drawArc(13,6,29,22,-65,130,false,p);real.drawArc(13,6,29,22,115,130,false,p);real.drawArc(7,0,35,28,-65,130,false,p);real.drawArc(7,0,35,28,115,130,false,p);break;

            case "live": fillPath(real,10,20,21,10,32,20); fillRect(real,12,19,30,32,2); p.setColor(Color.rgb(234,243,255)); path(real,10,20,21,10,32,20); rect(real,12,19,30,32,2); line(real,19,32,19,24); break;
            case "health": fill.setColor(Color.rgb(85,210,255)); real.drawCircle(21,21,11.5f,fill); p.setColor(Color.WHITE); real.drawCircle(21,21,12,p); path(real,11,22,17,22,20,15,23,28,27,20,32,20); break;
            case "incidents": fill.setColor(Color.rgb(255,54,90)); fillRect(real,13,10,29,32,2); p.setColor(Color.WHITE); rect(real,13,10,29,32,2); path(real,24,10,24,15,29,15); line(real,17,20,25,20); line(real,17,25,25,25); break;
            case "gsm": fill.setColor(Color.rgb(59,130,255)); fillRect(real,14,8,28,34,3); p.setColor(Color.WHITE); rect(real,14,8,28,34,3); line(real,17,14,25,14); line(real,17,19,25,19); real.drawCircle(21,28,1.7f,p); break;
            case "evacuation": fill.setColor(Color.rgb(59,130,255)); fillPath(real,10,32,21,10,32,32); p.setColor(Color.WHITE); path(real,10,32,21,10,32,32); line(real,21,10,21,32); line(real,13,32,29,32); break;
            case "notifications": fill.setColor(Color.rgb(255,54,90)); fillPath(real,13,27,29,27,26,23,26,18); fillPath(real,13,27,16,23,16,18); p.setColor(Color.WHITE); path(real,13,27,29,27,26,23,26,18); path(real,13,27,16,23,16,18); real.drawArc(16,10,26,22,185,170,false,p); real.drawArc(18,29,24,32,0,180,false,p); break;
            case "demo": fill.setColor(Color.rgb(59,130,255)); real.drawCircle(21,21,12,fill); p.setColor(Color.WHITE); real.drawCircle(21,21,12,p); path(real,18,15,28,21,18,27,18,15); break;
            case "deployment": p.setColor(Color.rgb(0,238,210));real.drawCircle(21,17,8,p);path(real,14,22,21,35,28,22);real.drawCircle(21,17,2,p);break;
            case "ai": p.setColor(Color.rgb(59,130,255));rect(real,12,12,30,30,2);rect(real,17,17,25,25,1);for(int n=16;n<=26;n+=5){line(real,n,7,n,12);line(real,n,30,n,35);line(real,7,n,12,n);line(real,30,n,35,n);}break;
            case "users": fill.setColor(Color.rgb(59,130,255)); real.drawCircle(17,16,5,fill); real.drawCircle(28,17,3,fill); p.setColor(Color.WHITE); real.drawCircle(17,16,5,p); real.drawCircle(28,17,3,p); real.drawArc(8,23,26,35,180,180,false,p); real.drawArc(24,23,35,33,185,140,false,p); break;
            case "account": fill.setColor(Color.rgb(59,130,255)); real.drawCircle(21,16,6,fill); p.setColor(Color.WHITE); real.drawCircle(21,16,6,p); real.drawArc(9,23,33,36,180,180,false,p); break;
            case "lock": fill.setColor(Color.rgb(59,130,255)); fillRect(real,13,20,29,33,2); p.setColor(Color.WHITE); rect(real,13,20,29,33,2); real.drawArc(16,9,26,25,180,180,false,p); break;
            default: fill.setColor(Color.rgb(59,130,255)); real.drawCircle(21,21,10,fill); p.setColor(Color.WHITE); real.drawCircle(21,21,10,p); break;
        }
        real.restoreToCount(save);
    }
}
