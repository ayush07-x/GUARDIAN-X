package com.guardianx.mobile;

import android.app.Dialog;
import android.content.Intent;
import android.graphics.Color;
import android.view.*;
import android.widget.*;
import java.util.*;

/** Searchable staff tool directory. Opening a tool reuses its authenticated native workflow. */
final class WorkspaceSheet {
    private final MainActivity a;
    private final ArrayList<Tool> tools=new ArrayList<>();
    private LinearLayout list;
    private TextView count;
    private EditText search;
    private Spinner filter;
    private static final class Tool {
        final String group,icon,title,detail;final Runnable action;
        Tool(String g,String i,String t,String d,Runnable r){group=g;icon=i;title=t;detail=d;action=r;}
    }
    private WorkspaceSheet(MainActivity a){this.a=a;}
    static void show(MainActivity a){if(a.token.isEmpty()||"customer".equals(a.getSharedPreferences(MainActivity.PREFS,0).getString(MainActivity.ROLE_KEY,"")))return;new WorkspaceSheet(a).open();}
    private void add(String g,String icon,String title,String detail,Runnable action){tools.add(new Tool(g,icon,title,detail,action));}
    private void safety(String view){a.startActivity(new Intent(a,SafetyActivity.class).putExtra("view",view));}
    private void open(){
        if(a.workspaceDialog!=null)a.workspaceDialog.dismiss();a.workspaceDialog=new Dialog(a);
        String facilities="Facilities & deployment",response="Safety & response",business="Accounts & service",advanced="Advanced tools";
        if(a.isAdmin())add(facilities,"users","New customer","Create an account and link its facility",()->a.createCustomer());
        add(facilities,"home","Customers & sites","Assigned nodes, health and service history",()->a.openFleetCenter());
        if(a.isAdmin()){add(facilities,"device","Register devices","Assign nodes to the correct customer and facility",()->a.openFleetCenter());add(facilities,"map","Map Studio","Upload and review the facility floor plan",()->a.showMapDeployment());}
        add(facilities,"checks","Verified locations","Review confirmed floor, room and device positions",()->safety("map"));
        if(a.isAdmin())add(facilities,"device","Device registry","Physical device ownership and identity",()->a.showDeviceRegistry());
        add(response,"incidents","Incident center","Evidence, delivery stages and acknowledgements",()->a.openResponseCenter());
        add(response,"checks","Facility readiness","Contacts and practice drill records",()->a.startActivity(new Intent(a,OperationsActivity.class).putExtra("view","readiness")));
        add(response,"support","Support desk","Inspections, device issues and follow-ups",()->a.startActivity(new Intent(a,OperationsActivity.class).putExtra("view","support")));
        add(response,"notifications","Emergency contacts","Review recipients and escalation timing",()->safety("contacts"));
        add(response,"gsm","Calling & SMS","Actual submission and call attempts",()->a.showGsmStatus());
        if(a.isAdmin()){add(business,"billing","Billing & plans","Plans, renewal requests and grace periods",()->a.showNativeBilling());add(business,"users","Users & permissions","Customers and team access",()->a.showAdminCenter());add(business,"incidents","Emergency service policy","Renewal notices and reviewed handover",()->safety("policy"));}
        else {add(business,"account","My account","Review account details",()->a.showAccount());add(business,"lock","Change password","Secure your Guardian X account",()->a.showChangePassword());}
        add(advanced,"health","Diagnostics","Sensor, gateway and connection details",()->a.showDiagnostics());
        if(a.isAdmin()){add(advanced,"voice","Voice Studio","Prepare and review facility-approved audio",()->a.showVoiceStudio());add(advanced,"ai","AI configuration","Models and assistance settings",()->a.showGeminiConfig());add(advanced,"demo","Demo & simulation","Clearly labelled test scenarios",()->a.showDemoStreamDialog());}
        add(advanced,"notifications","Phone alerts","Notification and background monitor settings",()->a.showAlertSettings());
        LinearLayout page=new LinearLayout(a);page.setOrientation(1);page.setBackgroundColor(Color.rgb(12,16,26));page.setPadding(a.dp(16),a.dp(12),a.dp(16),a.dp(8));LinearLayout bar=new LinearLayout(a);bar.setGravity(Gravity.CENTER_VERTICAL);TextView title=a.tv("Workspace",23,a.white);title.setTypeface(null,1);bar.addView(title,new LinearLayout.LayoutParams(0,-2,1));Button close=a.btn("Close");close.setOnClickListener(v->a.workspaceDialog.dismiss());bar.addView(close);page.addView(bar);TextView sub=a.tv("Choose a task. Get straight to work.",13,a.muted);sub.setPadding(0,a.dp(8),0,a.dp(14));page.addView(sub);
        search=new EditText(a);search.setSingleLine(true);search.setTextSize(14);search.setTextColor(a.white);search.setHintTextColor(a.muted);search.setHint("Find a tool: maps, devices, billing…");search.setContentDescription("Search workspace tools");search.setPadding(a.dp(14),a.dp(8),a.dp(14),a.dp(8));search.setBackground(a.panel(a.gxStroke));page.addView(search,new LinearLayout.LayoutParams(-1,a.dp(48)));
        filter=new Spinner(a);filter.setContentDescription("Workspace tool group");filter.setAdapter(new ArrayAdapter<String>(a,android.R.layout.simple_spinner_dropdown_item,new String[]{"All tools",facilities,response,business,advanced}));page.addView(filter,new LinearLayout.LayoutParams(-1,a.dp(48)));count=a.tv("",12,a.muted);count.setPadding(0,0,0,a.dp(10));page.addView(count);ScrollView scroll=new ScrollView(a);scroll.setSmoothScrollingEnabled(!a.reducedMotion());list=new LinearLayout(a);list.setOrientation(1);scroll.addView(list);page.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        search.addTextChangedListener(new android.text.TextWatcher(){public void beforeTextChanged(CharSequence s,int start,int count,int after){}public void onTextChanged(CharSequence s,int start,int before,int count){render();}public void afterTextChanged(android.text.Editable e){}});filter.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){public void onNothingSelected(AdapterView<?> p){}public void onItemSelected(AdapterView<?> p,View v,int position,long id){render();}});render();a.workspaceDialog.setContentView(page);a.workspaceDialog.show();Window w=a.workspaceDialog.getWindow();if(w!=null){w.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.rgb(12,16,26)));w.setLayout(-1,-1);w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);}a.animateIn(list);
    }
    private void render(){
        list.removeAllViews();String q=search.getText().toString().trim().toLowerCase(Locale.ROOT),group=String.valueOf(filter.getSelectedItem());int found=0;
        if(a.isAdmin()&&q.isEmpty()&&group.equals("All tools")){TextView setup=a.tv("NEW FACILITY SETUP\nCreate account → Assign plan → Register devices → Verify locations",13,Color.rgb(241,184,201));setup.setPadding(a.dp(15),a.dp(15),a.dp(15),a.dp(15));setup.setBackground(a.gxCardBackground(true));a.margin(setup,0,0,0,a.dp(16));list.addView(setup);}
        for(String category:new String[]{"Facilities & deployment","Safety & response","Accounts & service","Advanced tools"}){if(!group.equals("All tools")&&!group.equals(category))continue;ArrayList<Tool> matches=new ArrayList<>();for(Tool t:tools)if(t.group.equals(category)&&(t.title+" "+t.detail+" "+t.group).toLowerCase(Locale.ROOT).contains(q))matches.add(t);if(matches.isEmpty())continue;
            LinearLayout section=new LinearLayout(a);section.setOrientation(1);section.setPadding(a.dp(16),a.dp(16),a.dp(16),a.dp(7));section.setBackground(a.gxCardBackground(false));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,0,0,a.dp(16));list.addView(section,lp);TextView heading=a.tv(category,20,a.white);heading.setTypeface(null,1);section.addView(heading);
            for(Tool t:matches){LinearLayout card=new LinearLayout(a);card.setGravity(Gravity.CENTER_VERTICAL);card.setPadding(a.dp(3),a.dp(15),a.dp(3),a.dp(15));card.setMinimumHeight(a.dp(90));card.addView(new GxIconView(a,t.icon),new LinearLayout.LayoutParams(a.dp(48),a.dp(52)));LinearLayout copy=new LinearLayout(a);copy.setOrientation(1);copy.setPadding(a.dp(14),0,a.dp(8),0);TextView label=a.tv(t.title,16,a.white);label.setTypeface(null,1);copy.addView(label);TextView desc=a.tv(t.detail,12,a.muted);desc.setPadding(0,a.dp(6),0,0);copy.addView(desc);card.addView(copy,new LinearLayout.LayoutParams(0,-2,1));card.addView(a.tv("↗",20,Color.rgb(238,157,180)));card.setContentDescription(t.title+". "+t.detail);card.setFocusable(true);card.setClickable(true);
                if(!a.reducedMotion()){android.animation.StateListAnimator touch=new android.animation.StateListAnimator();android.animation.AnimatorSet down=new android.animation.AnimatorSet();down.playTogether(android.animation.ObjectAnimator.ofFloat(card,"scaleX",.985f),android.animation.ObjectAnimator.ofFloat(card,"scaleY",.985f));down.setDuration(90);android.animation.AnimatorSet up=new android.animation.AnimatorSet();up.playTogether(android.animation.ObjectAnimator.ofFloat(card,"scaleX",1f),android.animation.ObjectAnimator.ofFloat(card,"scaleY",1f));up.setDuration(160);touch.addState(new int[]{android.R.attr.state_pressed},down);touch.addState(new int[]{},up);card.setStateListAnimator(touch);}
                card.setOnClickListener(v->{if(a.token.isEmpty())return;a.workspaceDialog.dismiss();t.action.run();});section.addView(card,new LinearLayout.LayoutParams(-1,-2));found++;
            }
        }count.setText(found+" tools in your workspace");if(found==0){TextView empty=a.tv("No matching tools. Try map, device or billing.",15,a.muted);empty.setPadding(a.dp(16),a.dp(24),a.dp(16),a.dp(24));list.addView(empty);}
    }
}
