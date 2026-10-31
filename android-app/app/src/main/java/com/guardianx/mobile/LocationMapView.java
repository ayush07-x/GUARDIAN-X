package com.guardianx.mobile;
import android.content.Context;import android.graphics.*;import android.view.View;
/** Exact image aspect ratio and installer-confirmed point. Never draws routes. */
public final class LocationMapView extends View{
 final Bitmap bitmap;final float x,y;final Paint p=new Paint(3);
 LocationMapView(Context c,Bitmap b,double x,double y,String label){super(c);bitmap=b;this.x=(float)x;this.y=(float)y;setContentDescription("Verified device location: "+label);}
 @Override protected void onMeasure(int w,int h){int width=MeasureSpec.getSize(w);setMeasuredDimension(width,Math.max(1,Math.round(width*(float)bitmap.getHeight()/bitmap.getWidth())));}
 @Override protected void onDraw(Canvas c){super.onDraw(c);c.drawBitmap(bitmap,null,new RectF(0,0,getWidth(),getHeight()),p);float cx=x*getWidth(),cy=y*getHeight(),r=12*getResources().getDisplayMetrics().density;p.setColor(Color.WHITE);c.drawCircle(cx,cy,r+3,p);p.setColor(Color.rgb(186,25,48));c.drawCircle(cx,cy,r,p);p.setColor(Color.WHITE);p.setTextAlign(Paint.Align.CENTER);p.setTypeface(Typeface.DEFAULT_BOLD);p.setTextSize(r*1.4f);c.drawText("!",cx,cy+r*.5f,p);}
}
