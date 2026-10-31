package com.guardianx.mobile;
import android.content.Context;
import android.widget.TextView;
import org.json.JSONObject;
/** Preference-based translation of application labels; backend explanations are bilingual. */
final class GxLanguage {
 private static JSONObject labels;
 static boolean hindi(Context c){return "hi".equals(c.getSharedPreferences(MainActivity.PREFS,0).getString("language","en"));}
 static String t(Context c,String s){if(s==null||!hindi(c))return s;try{if(labels==null){try(java.io.InputStream in=c.getAssets().open("labels-hi-v43.json")){java.io.ByteArrayOutputStream out=new java.io.ByteArrayOutputStream();byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1)out.write(b,0,n);labels=new JSONObject(out.toString("UTF-8"));}}return labels.optString(s,s);}catch(Exception e){return s;}}
 static String age(Context c,double seconds){int n=(int)Math.max(0,seconds);if(n<60)return hindi(c)?n+" सेकंड पहले":n+" seconds ago";if(n<3600)return hindi(c)?n/60+" मिनट पहले":n/60+" minutes ago";return hindi(c)?n/3600+" घंटे पहले":n/3600+" hours ago";}
 static String[] translated(Context c,String[] values){String[] out=values.clone();for(int i=0;i<out.length;i++)out[i]=t(c,out[i]);return out;}
 static final class Text extends TextView {Text(Context c){super(c);}@Override public void setText(CharSequence s,BufferType b){super.setText(t(getContext(),s==null?null:s.toString()),b);}}
 static final class Button extends android.widget.Button {Button(Context c){super(c);}@Override public void setText(CharSequence s,BufferType b){super.setText(t(getContext(),s==null?null:s.toString()),b);}}
}
