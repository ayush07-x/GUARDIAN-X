/* Admin onboarding is a form, with customer and facility saved in one transaction. */
(() => {
  'use strict';
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;return n;};
  const button=(text,fn)=>{const b=el('button',text);b.type='button';b.onclick=fn;return b;};
  const dialog=el('dialog');dialog.id='gx39Onboarding';dialog.className='gx39-admin-dialog';document.body.append(dialog);
  let generation=0,saving=false;
  const kinds={school:'School',office:'Office',hospital:'Hospital',coaching:'Coaching centre',other:'Other facility'};
  function close(){generation++;dialog.close();dialog.replaceChildren();saving=false;}
  dialog.addEventListener('cancel',close);
  function field(form,title,type,value=''){const label=el('label',title),input=el(type==='select'?'select':'input');if(type!=='select')input.type=type;input.value=value;label.append(input);form.append(label);return input;}
  function options(select,rows){select.replaceChildren();for(const [value,label]of rows){const o=el('option',label);o.value=value;select.append(o);}}
  async function open(existing=false){
    if(currentUser?.role!=='admin')return;const g=++generation,token=authToken;saving=false;dialog.replaceChildren();
    const head=el('header');head.append(el('h2',existing?'Link a customer facility':'Create customer account'),button('Close',close));dialog.append(head,el('p','Save the customer’s actual facility here. Activate a subscription in Billing, then register its nodes. This step does not activate monitoring or charge a payment.'));
    const status=el('p','Loading facilities…');status.className='gx39-admin-message';status.setAttribute('role','status');dialog.append(status);dialog.showModal?.();
    try {
      const data=await getJSON('/api/admin/customer-facilities');if(g!==generation||token!==authToken||currentUser?.role!=='admin')return;status.textContent='';
      const form=el('form');form.onsubmit=e=>e.preventDefault();dialog.append(form);let person,name,login,password,email;
      if(existing){person=field(form,'Customer','select');options(person,data.customers.map(c=>[c.id,c.display_name+' · '+(c.customer_login_id||c.id)]));person.required=true;}
      else {name=field(form,'Customer / contact name','text');name.required=true;name.maxLength=80;login=field(form,'Customer Login ID','text');login.required=true;login.minLength=3;login.maxLength=40;login.pattern='[A-Za-z0-9_-]{3,40}';password=field(form,'Temporary password · at least 8 characters','password');password.required=true;password.minLength=8;password.maxLength=128;password.autocomplete='new-password';email=field(form,'Contact email · optional','email');email.maxLength=160;}
      const mode=field(form,'Facility setup','select');options(mode,[['new','Create a new facility'],['existing','Select an existing facility']]);
      const site=field(form,'Existing facility','select'),siteName=field(form,'Facility name · as shown to this customer','text');siteName.minLength=2;siteName.maxLength=100;siteName.placeholder='e.g. Sunrise Public School';
      const type=field(form,'Facility type','select');options(type,Object.entries(kinds));
      function filterSites(){const customerId=existing?Number(person.value):0;options(site,data.sites.filter(s=>!s.customer_ids.length||s.customer_ids.every(id=>id===customerId)).map(s=>[s.building_id,s.name+' · '+(kinds[s.site_type]||'Facility')]));}
      function modeChanged(){const use=mode.value==='existing';site.parentElement.hidden=!use;site.required=use;site.disabled=!use;siteName.parentElement.hidden=type.parentElement.hidden=use;siteName.required=!use;siteName.disabled=type.disabled=use;}
      filterSites();modeChanged();mode.onchange=modeChanged;if(person)person.onchange=filterSites;
      const submit=button(existing?'Save facility link':'Create account & facility',async()=>{
        if(saving||!form.reportValidity())return;if(mode.value==='existing'&&!site.value){status.textContent='No available facility. Create a new one.';return;}
        const facility=mode.value==='existing'?{building_id:site.value}:{name:siteName.value.trim(),site_type:type.value};
        const payload=existing?facility:{display_name:name.value.trim(),customer_id:login.value.trim(),password:password.value,contact_email:email.value.trim(),facility};
        saving=true;submit.disabled=true;status.textContent='Saving…';
        try{const result=await getJSON(existing?'/api/admin/customers/'+person.value+'/facility':'/api/admin/users',{method:'POST',body:JSON.stringify(payload)});if(g!==generation||token!==authToken)return;
          if(password)password.value='';form.remove();status.classList.remove('gx39-error');status.textContent=(existing?'Facility linked.':'Customer created · Login ID '+result.customer_id)+'\nFacility: '+result.facility.name+'\nNext: assign the customer a plan in Billing, then register their devices.';
          dialog.append(button('Open Billing & plans',()=>{close();gxBilling.open();}));window.gxOperations?.refresh();if(typeof loadAdminOverview==='function')loadAdminOverview();
        }catch(e){if(g===generation&&token===authToken){status.classList.add('gx39-error');status.textContent=e.message;submit.disabled=false;}}
        finally{if(g===generation)saving=false;}
      });submit.className='gx39-submit';submit.disabled=existing&&!data.customers.length;form.append(submit);
    }catch(e){if(g===generation&&token===authToken)status.textContent=e.message;}
  }
  const tools=document.querySelector('#gx34Schools .gx34-tools');
  for(const [label,existing]of [['New customer +',false],['Link facility',true]]){const b=button(label,()=>open(existing));b.className='admin-only';b.classList.toggle('hidden',currentUser?.role!=='admin');tools.prepend(b);}
  openAdminUserDialog=()=>open(false);
  const previous=applyRoleUI;applyRoleUI=function(){close();previous();};
  window.gxCustomerAdmin={open,close};
})();
