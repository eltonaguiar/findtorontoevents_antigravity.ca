  // --- live search box: filters the library table as you type ---
  const qEl=document.getElementById('hubsearch');
  if(qEl){ qEl.addEventListener('input',function(){ q=qEl.value.trim().toLowerCase(); rows().forEach(show); updCount(); }); }
  updCount();

  // --- CSV export of the current (filtered) view ---
  const expBtn=document.getElementById('csvexp');
  if(expBtn){ expBtn.addEventListener('click',function(){
    const idx={cls:0,agent:1,name:2,side:3,hz:4,status:5,ev:6,n:7,gross:8,mean:9,t:10,pf:11,wr:12,src:13,code:14,fals:15,why:16,dd:17};
    const cols=['cls','agent','name','side','hz','status','n','gross','mean','t','pf','wr','src','code','fals','why'];
    const esc=v=>{ v=String(v===undefined||v===null?'':v); return '"'+v.replace(/"/g,'""')+'"'; };
    const lines=[cols.map(esc).join(',')];
    rows().forEach(r=>{
      if(r.style.display==='none') return;
      const cells=r.querySelectorAll('td');
      const vals=cols.map(c=>esc(cells[idx[c]]?cells[idx[c]].textContent.trim():''));
      lines.push(vals.join(','));
    });
    const blob=new Blob([lines.join('\n')],{type:'text/csv;charset=utf-8;'});
    const a=document.createElement('a'); const d=new Date(); const pad=n=>String(n).padStart(2,'0');
    a.href=URL.createObjectURL(blob);
    a.download='strategies_hub_filtered_'+d.getFullYear()+pad(d.getMonth()+1)+pad(d.getDate())+'_'+pad(d.getHours())+pad(d.getMinutes())+'.csv';
    document.body.appendChild(a); a.click(); a.remove();
  }); }
