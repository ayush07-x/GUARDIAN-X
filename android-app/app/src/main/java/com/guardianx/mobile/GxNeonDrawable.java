package com.guardianx.mobile;

import android.graphics.*;
import android.graphics.drawable.Drawable;

/** Resolution-independent command-panel art; no bitmap backgrounds or animation loop. */
public final class GxNeonDrawable extends Drawable {
    private final int left,right;
    private final float radius;
    private final boolean landscape,filled;
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    private int opacity=255;
    public GxNeonDrawable(int left,int right,float radius,boolean landscape){this(left,right,radius,landscape,false);}
    public GxNeonDrawable(int left,int right,float radius,boolean landscape,boolean filled){this.left=left;this.right=right;this.radius=radius;this.landscape=landscape;this.filled=filled;}
    @Override public void draw(Canvas c){
        Rect r=getBounds();float w=r.width(),h=r.height();if(w<=0||h<=0)return;
        int saved=c.save();c.translate(r.left,r.top);
        RectF box=new RectF(1,1,w-1,h-1);Path clip=new Path();clip.addRoundRect(box,radius,radius,Path.Direction.CW);c.clipPath(clip);
        paint.setAlpha(opacity);paint.setStyle(Paint.Style.FILL);
        paint.setShader(new LinearGradient(0,0,w,h,filled?new int[]{0xff00bfff,0xff0639be,0xffec1954}:landscape?new int[]{0xff24395b,0xff20283e,0xff542837}:new int[]{0xff242b3d,0xff1b2131,0xff2b2233},null,Shader.TileMode.CLAMP));c.drawRect(0,0,w,h,paint);
        // A single bevel and a restrained accent keep text and live state dominant.
        if(landscape){
            paint.setShader(new LinearGradient(0,0,w,0,0x1838b9ef,0x08ed3b70,Shader.TileMode.CLAMP));
            paint.setAlpha(opacity);c.drawRect(0,0,w,h,paint);
        }
        paint.setStyle(Paint.Style.STROKE);
        paint.setShader(new LinearGradient(0,0,w,h,left,right,Shader.TileMode.CLAMP));
        paint.setAlpha(filled?opacity:opacity*2/5);paint.setStrokeWidth(1.3f);c.drawRoundRect(box,radius,radius,paint);
        paint.setShader(null);paint.setColor(0x30d4ecff);paint.setAlpha(opacity/7);paint.setStrokeWidth(1);
        c.drawLine(radius,2,w-radius,2,paint);c.restoreToCount(saved);
    }
    @Override public void setAlpha(int alpha){opacity=alpha;invalidateSelf();}
    @Override public void setColorFilter(ColorFilter filter){paint.setColorFilter(filter);invalidateSelf();}
    @Override public int getOpacity(){return PixelFormat.TRANSLUCENT;}
}
