"use strict";
let nativeToken="",syncBusy=false,lastSync=null;
function initNative(){
 if(typeof location==="undefined"||location.protocol!=="http:"||location.hostname!=="127.0.0.1")return;
 const token=new URLSearchParams(location.hash.slice(1)).get("modu");
 try{
 if(token){sessionStorage.setItem("modu.native-session",token);history.replaceState(null,"",location.pathname)}
 nativeToken=token||sessionStorage.getItem("modu.native-session")||"";
 }catch{nativeToken=token||""}
}
initNative();
const syncKey=(rt,type,key)=>JSON.stringify([rt,type,key]);
function nativeValue(b){
 function sorted(v){if(Array.isArray(v))return v.map(sorted);if(isObject(v))return Object.fromEntries(Object.keys(v).sort().map(k=>[k,sorted(v[k])]));return v}
 return JSON.stringify([b.enabled,sorted(b.config??null),b.key??null])
}
async function nativeRequest(route,body){
 let r;try{r=await fetch("/api/"+route,{method:"POST",headers:{"Content-Type":"application/json","X-Modu-Session":nativeToken},body:JSON.stringify({...body,scope:"desktop"}),cache:"no-store",redirect:"error"})}catch{throw Error("无法连接本机启动器，请检查其窗口是否仍在运行。")}
 const output=await r.json();if(!r.ok)throw Error(route==="detect"&&r.status===404?"请关闭旧版启动器，使用新版启动器重新打开 Modu。":output.error||"本机请求失败");if(route==="github-launch"&&output.scope==="desktop"&&Array.isArray(output.results))return output;
 if(route==="github-auth"&&output.scope==="desktop"&&isObject(output.sharedAuth))return output;
 if(output.scope!=="desktop"||!Array.isArray(output.runtimes)||!output.runtimes.every(r=>r.platform==="desktop"&&desktopRuntime(r)))throw Error("请关闭旧版启动器，使用本版启动器重新同步桌面应用。");return output;
}
let detectedEnvironments=null, detectionBusy=false, detectionError="", detectionTime="", detectionWarnings=[];
let inventoryReports=null, legacyLauncher=false, githubPlugin=null;
function inventoryComplete(rt=""){
 if(!detectedEnvironments||!inventoryReports||legacyLauncher||detectionBusy||detectionError)return false;
 const complete=id=>{
   const report=inventoryReports.get(id);
   return !!report&&["ready","absent"].includes(report.status)&&report.issues.length===0;
 };
 if(rt)return complete(rt);
 return [...detectedEnvironments.values()].every(row=>row.status==="absent"||(foundEnvironment(row.id)&&complete(row.id)));
}
function canCountListed(count,rt=""){
 if(detectionBusy||detectionError||!inventoryReports)return false;
 return inventoryComplete(rt)||count>0;
}
function recordInventory(reports){
 inventoryReports=new Map(reports.map(r=>[r.id,r]));
}
function launcherHint(){
 if(typeof location!=="undefined"&&location.hostname==="127.0.0.1")return "请使用启动器打开的标签页，当前页面未连接本机会话。";
 return "要读取本机扩展，请解压 Modu-Sync.zip。Windows 双击 Start-Modu.cmd，macOS 用 Python 3.11 或更高版本运行 modu_sync.py。";
}
const environmentLabels={installed:"已检测到应用",profile:"仅发现桌面配置",absent:"未检测到",unknown:"无法确认"};
function foundEnvironment(id){
 const status=detectedEnvironments?.get(id)?.status;
 return status==="installed"||status==="profile";
}
function listedEnvironments(){
 return [...(detectedEnvironments?.values()||[])].filter(row=>foundEnvironment(row.id))
   .map(row=>space().runtimes.find(r=>r.id===row.id)||row);
}
function environmentStatus(id){
 const row=detectedEnvironments?.get(id);
 const label=row?environmentLabels[row.status]:detectedEnvironments?"未配置检测路径":"尚未检测";
 const detail=row?.application||row?.profile;
 const hints={installed:row?.profile?"已发现同步所需的桌面配置。":"尚未定位到同步所需的桌面配置。",
              profile:"检测到桌面配置，安装状态待确认。",absent:"常见安装位置和桌面配置目录均未命中。",unknown:"部分检测位置不可访问。"};
 return '<div class="env-state"><strong class="'+(foundEnvironment(id)?"env-found":"")+'">'+esc(label)+'</strong>'+
   (row?'<small>'+esc(hints[row.status])+'</small>':"")+
   (detail?'<details><summary>检测依据</summary><code>'+esc(detail)+'</code>'+
    (row.application&&row.profile?'<code>'+esc(row.profile)+'</code>':"")+'</details>':"")+'</div>';
}
function environmentStrip(){
 const rows=[...(detectedEnvironments?.values()||[])];
 const found=rows.filter(r=>r.status==="installed").length, profiles=rows.filter(r=>r.status==="profile").length;
 const profileSummary=profiles>0?' · '+profiles+' 个仅有桌面配置':'';
 const summary=detectedEnvironments?'发现 '+found+' 个桌面应用'+profileSummary:'等待本机检测';
 const title=detectionBusy?"正在检测桌面应用和扩展…":detectionError?"本机检测未完成":nativeToken?summary:"未连接本机启动器";
 const note=[detectionError, ...(detectionWarnings||[]), detectionTime&&"上次检测 "+detectionTime].filter(Boolean).join(" · ");
 const action=detectionBusy?'<button class="outline" disabled>检测中</button>':button("detect",nativeToken?"重新检测":"如何检测","search");
 return '<section class="environment-strip'+(nativeToken&&detectedEnvironments&&!detectionBusy&&!detectionError?" connected":"")+'" id="environmentStrip" aria-label="本机环境"><div role="status"><strong>'+esc(title)+'</strong>'+
 (note?'<small>'+esc(note)+'</small>':!nativeToken?'<small>'+esc(launcherHint())+'</small>':"")+'</div><div class="buttons">'+
 (page!=="runtimes"?button("nav","查看环境","","ghost","runtimes"):"")+action+'</div></section>';
}
function updateDetectionView(){
 if(runtime&&!foundEnvironment(runtime))runtime="";
 render();
}
async function detectEnvironments(){
 if(!nativeToken){modal("检测本机环境",startHelp());return}
 if(detectionBusy)return;
 if(syncBusy){toast("同步完成后可重新检测。");return}
 detectionBusy=true;detectionError="";updateDetectionView();
 try{
   const result=await nativeRequest("detect",{inventory:true});
   if(!result.runtimes.every(r=>Object.hasOwn(environmentLabels,r.status)))throw Error("启动器返回了未知的检测状态，请更新后重试。");
   detectedEnvironments=new Map(result.runtimes.map(r=>[r.id,r]));
   githubPlugin=Array.isArray(result.githubPlugin?.targets)?result.githubPlugin:null;
   detectionWarnings=Array.isArray(result.warnings)?result.warnings:[];
   inventoryReports=null;
   let inventory=result.inventory;
   legacyLauncher=!Array.isArray(inventory);
   if(legacyLauncher){
     // Earlier launchers returned desktop detection and the extension catalog separately.
     // An empty preview reads the catalog without enabling distribution or applying changes.
     try{
       const preview=await nativeRequest("plan",{edits:[],blocked:[],share:false,skills:false});
       if(Array.isArray(preview.actions)&&preview.actions.length===0)inventory=preview.runtimes;
     }catch{/* Keep the desktop detections when the legacy catalog cannot be read. */}
     detectionWarnings.push("当前启动器版本较旧。请重新运行新版启动器以读取完整的用户插件清单。");
   }
   if(Array.isArray(inventory)){
     const reports=inventory.filter(r=>foundEnvironment(r.id)&&Array.isArray(r.rows)&&Array.isArray(r.issues));
     const workspace=structuredClone(space());
     settleNative(workspace,reports);
     db.spaces.personal=workspace;
     recordInventory(reports);
     if(reports.some(r=>r.id==="codex"&&r.status==="ready"&&r.pluginInventory&&!r.remotePluginInventory)){
       detectionWarnings.push("旧版启动器未扫描 Codex 远程插件，请用新版启动器重新打开。");
     }
     const unavailable=listedEnvironments().filter(r=>!reports.some(report=>report.id===r.id&&["ready","absent"].includes(report.status)));
     if(unavailable.length)detectionWarnings.push("未读取到扩展配置："+unavailable.map(r=>r.name).join("、"));
     for(const report of reports)for(const issue of report.issues)detectionWarnings.push(report.name+" · "+issue);
   }else{
     detectionWarnings.push("已发现桌面环境，尚未取得扩展清单。");
   }
   detectionTime=new Date().toLocaleTimeString("zh-CN",{hour12:false});
 }catch(err){githubPlugin=null;inventoryReports=null;detectedEnvironments=null;detectionTime="";detectionWarnings=[];detectionError=err.message}
 finally{detectionBusy=false;updateDetectionView()}
}
// Keep the original imported JSON for backup and file writeback. Adapt it when planning a host write.
function bulkSyncConfig(rt,config){
 const url=config.url||config.serverUrl;
 if(!url)return {config,portableInput:true};
 const native=remoteDefinition(rt,url);
 if(!native||typeof url!=="string"||config.command)return null;
 const wireKeys=["url","serverUrl","transport","type"];
 const shape=Object.keys(config).filter(k=>wireKeys.includes(k));
 const same=shape.length===Object.keys(native).length&&shape.every(k=>native[k]===config[k]);
 if(same)return {config,portableInput:false};
 const common=shape.length===Object.keys(config).length&&!(config.url&&config.serverUrl);
 const http=(!config.transport||config.transport==="streamable-http")&&(!config.type||["http","streamableHttp","remote"].includes(config.type));
 return common&&http?{config:native,portableInput:false}:null;
}
function editsForNative(s){
 const edits=[],blocked=[];
 for(const e of s.entries)for(const b of e.bindings){
   if(e.type!=="MCP"||hostItem(e)||hostItem(b))continue;
   if(!b.enabled&&b.key)blocked.push([b.runtime,b.key]);
   if(b.native){
     if(nativeValue(b)===b.native.base)continue;
     if(b.key!==b.native.key||!isObject(b.config))throw Error(e.name+" 的原生 MCP 键名或配置已移除，请恢复原键名后同步。");
   }else if(!b.key||!b.config||!b.enabled)continue;
   let input={config:b.config};
   if(b.configFormat==="bulk")input=bulkSyncConfig(b.runtime,b.config);
   else if(!b.native)input.portableInput=b.configFormat!=="native";
   if(!input)throw Error(e.name+" 的配置与 "+rtName(b.runtime)+" 不兼容。");
   edits.push({rt:b.runtime,type:"MCP",key:b.key,rev:b.native?.rev??"absent",enabled:b.enabled,...input});
 }
 return {edits,blocked};
}
function settleNative(s,reports,done=[],adopt=false){
 const completed=new Set(done.map(x=>syncKey(x.rt,x.type,x.key)));
 for(const report of reports){
   if(report.status==="absent")continue;
   if(!s.runtimes.some(r=>r.id===report.id))s.runtimes.push({id:report.id,name:report.name,platform:"desktop",kind:"standalone-agent",glyph:"terminal",color:"slate"});
   const seen=new Set();
   const excluded=new Set(report.excluded||[]);
   const protectedMcp=new Set(report.excludedMcp||[]);
   for(const e of s.entries)e.bindings=e.bindings.filter(b=>b.runtime!==report.id||!(hostItem(b)||
     (e.type==="MCP"?protectedMcp.has(b.key):excluded.has(b.native?.key)||excluded.has(b.path))));
   for(const row of report.rows){
     if(!TYPE_NAMES.includes(row.type)||hostItem(row))continue;
     const rt=report.id,code=syncKey(rt,row.type,row.key);seen.add(code);
     let e=s.entries.find(x=>x.type===row.type&&x.bindings.some(b=>b.runtime===rt&&(b.native?.key===row.key||(row.type==="MCP"?b.key===row.key:b.path===row.path))));
     let b=e?.bindings.find(i=>i.runtime===rt);
     const candidate={enabled:row.enabled,...(row.type==="MCP"?{key:row.key,config:row.config}:{path:row.path})};
     let differing=b&&nativeValue(b)!==nativeValue(candidate);
     if(b?.configFormat==="bulk"&&differing&&b.config){
       const input=bulkSyncConfig(rt,b.config);
       if(input&&!input.portableInput&&nativeValue({...b,config:input.config})===nativeValue(candidate))differing=false;
     }
     if(b&&!b.native&&row.type==="MCP"&&b.enabled===row.enabled&&b.config&&["open1","open2","toml","dsh"].includes(report.format)){
       const c=b.config;
       if(Object.keys(c).every(k=>["type","command","args"].includes(k))&&typeof c.command==="string"&&(!c.type||c.type==="stdio")){
         const base={command:c.command,args:c.args||[]};
         const converted=report.format.startsWith("open")?{type:"local",command:[c.command,...base.args]}:
           report.format==="dsh"?{transport:"stdio",...base}:base;
         if(nativeValue({...b,config:converted})===nativeValue(candidate))differing=false;
       }
     }
     // Recover native keys detached or renamed by the old editor.
     const validEdit=b&&(!b.native||(b.key===b.native.key&&isObject(b.config)));
     if(row.type==="MCP"&&validEdit&&differing&&!completed.has(code)&&!adopt&&(!b.native||nativeValue(b)!==b.native.base))continue;
     if(!e){
       // A display name cannot identify a package or endpoint across hosts.
       // Retain separate native records. The catalog groups verified equivalents.
       const [glyph,color]=artFor(row.type);
       e={id:uid(),name:row.name,type:row.type,description:"",glyph,color,version:"",created:Date.now(),bindings:[]};
       s.entries.push(e);
     }
     if(!b){b={runtime:rt};e.bindings.push(b)}
     // Local edits must not mutate the last observed native configuration.
     Object.assign(b,structuredClone(candidate));
     delete b.configFormat;
     if(row.enabledKnown===false||(legacyLauncher&&row.type==="Plugin"&&row.enabledKnown===undefined))b.enabledKnown=false;else delete b.enabledKnown;
     b.native={key:row.key,rev:row.rev,base:nativeValue(b),format:report.format||""};
   }
   // A failed read cannot establish deletion. Retain the last known inventory.
   if(report.issues.length)continue;
   for(const e of s.entries){
     e.bindings=e.bindings.filter(b=>{
       if(b.runtime!==report.id||!b.native)return true;
       const code=syncKey(b.runtime,e.type,b.native.key);if(seen.has(code))return true;
       if(e.type==="MCP"&&(!b.enabled&&completed.has(code)||b.native.rev==="absent"&&!adopt)){
         b.native.rev="absent";if(completed.has(code))b.native.base=nativeValue(b);return true;
       }
       return e.type==="MCP"&&!adopt&&nativeValue(b)!==b.native.base;
     });
   }
 }
 s.entries=s.entries.filter(e=>e.bindings.length);
}
function syncList(reports,actions,issues,complete){
 const all=reports.filter(r=>r.status==="ready"||foundEnvironment(r.id));
 if(!all.length)return '<p class="hint">未检测到可列出的桌面环境。</p>';
 return '<div class="sync-list">'+all.map(r=>{
 const count=actions.filter(a=>a.rt===r.id).length,errors=issues.filter(i=>i.rt===r.id).length+r.issues.length;
 const info=r.status==="absent"?"未发现用户配置":r.status==="unmapped"?"未设置本机配置路径":r.rows.length+" 个扩展"+(count?" · "+count+(complete?" 项已应用":" 项待应用"):"");
 return '<div class="sync-row"><span class="inline">'+rtIcon(r)+esc(r.name)+'</span><span class="small">'+esc(info)+(errors?" · "+errors+" 项需核对":"")+'</span></div>'}).join("")+'</div>';
}
function syncIssues(issues){
 if(!issues.length)return "";
 return '<details class="sync-details" open><summary>需核对或已跳过 · '+issues.length+' 项</summary><ul>'+issues.map(i=>'<li>'+esc((i.rt==="*"?"跨环境":rtName(i.rt))+" · "+(i.key?i.key+" · ":"")+i.text)+'</li>').join("")+'</ul></details>';
}
function nativePanel(result,applied=false,done=[]){
 const {runtimes,actions=[],issues=[]}=result;
 const allIssues=[...issues,...runtimes.flatMap(r=>r.issues.map(text=>({rt:r.id,text})))];
 const list=applied?done:actions,total=runtimes.reduce((n,r)=>n+r.rows.length,0),found=runtimes.filter(r=>r.status==="ready").length;
 const changed=list.length?'<details class="sync-details" open><summary>'+(applied?"已应用":"待应用")+' · '+list.length+' 项</summary><ul>'+list.map(a=>'<li>'+esc(rtName(a.rt)+" · "+(a.verb||a.type)+" · "+a.key)+'</li>').join("")+'</ul></details>':"";
 modal("同步所有运行环境",'<p class="hint">已读取 '+found+' 个本机运行环境，共 '+total+' 条扩展记录。清单已更新到个人工作区。</p>'+
 syncList(runtimes,list,issues,applied)+changed+syncIssues(allIssues)+deepseekHint(runtimes,list)+
 '<label class="sync-share"><input type="checkbox" id="syncShare" '+((lastSync?.share??sharedPreferences().mcp)?"checked":"")+'> 向缺少该服务的环境分发兼容 MCP</label><p class="small">仅分发运行命令与参数一致的标准输入输出服务。已停用、含环境变量或专属配置的服务保留各自设置。</p>'+
 quickOption()+
 ((lastSync?.issues||[]).some(i=>i.text==="本机与工作区同时发生变化")?button("sync-adopt","采用本机版本解决冲突","","ghost"):"")+
 '<div class="modal-actions">'+button("close","关闭","","ghost")+
 (applied?button("sync-all","再次同步","history","outline"):actions.length?button("sync-apply","应用全部 "+actions.length+" 项变更","check","primary"):"")+'</div>');
}
function deepseekHint(reports,actions){
 const d=reports.find(r=>r.id==="deepseek"&&r.status==="ready"&&r.file);
 if(!d||!(d.rows.some(r=>r.type==="MCP")||actions.some(a=>a.rt==="deepseek"&&a.type==="MCP")))return "";
 return '<p class="hint">DeepSeek Harness Desktop 通过官方 MCP Manager 加载服务。重开桌面应用后生效。<br><code>'+esc(d.file)+'</code></p>';
}
async function syncNative(share=false,quick=false){
 const desired=editsForNative(db.spaces.personal);
 const report=await nativeRequest("plan",{...desired,share});
 if(report.actions.some(a=>a.type!=="MCP"))throw Error("请更新本机启动器，仅应用 MCP 服务变更。");
 change((s,d)=>{settleNative(s,report.runtimes);d.active="personal"},"同步本机运行环境清单","personal");
 recordInventory(report.runtimes);
 lastSync={...report,share,raw};resetFilters();render();if(quick&&report.actions.length)await applyNative();else nativePanel(report);
}
async function adoptNativeChanges(){
 if(!lastSync||raw!==lastSync.raw)throw Error("工作区已变化，请重新核对。");
 const conflicts=lastSync.issues.filter(i=>i.text==="本机与工作区同时发生变化");
 change(s=>{
   for(const item of conflicts){
     const report=lastSync.runtimes.find(r=>r.id===item.rt);if(!report)continue;
     for(const e of s.entries){
       const b=e.bindings.find(b=>b.runtime===item.rt&&(b.native?.key===item.key||b.key===item.key));if(!b)continue;
       const row=report.rows.find(r=>r.type===e.type&&r.key===item.key);
       if(!row){e.bindings=e.bindings.filter(x=>x!==b);continue}
       b.enabled=row.enabled;if(row.config){b.key=row.key;b.config=row.config}
       b.native={key:row.key,rev:row.rev,base:nativeValue(b),format:report.format||""};
     }
   }
   s.entries=s.entries.filter(e=>e.bindings.length);
 },"采用本机版本解决 "+conflicts.length+" 项冲突","personal");
 const prefs=sharedPreferences();await runSync(false,prefs.mcp===true);
}
async function applyNative(){
 if(!lastSync||raw!==lastSync.raw)throw Error("工作区已变化，请重新同步后核对。");
 const issues=lastSync.issues;
 const result=await nativeRequest("apply",{token:lastSync.token});
 change(s=>settleNative(s,result.runtimes,result.done),"同步所有运行环境，已应用 "+result.done.length+" 项变更","personal");
 recordInventory(result.runtimes);
 lastSync=null;render();nativePanel({...result,issues:[...issues,...result.issues]},true,result.done);
}
function downloadLauncher(){
 const source=document.getElementById("native-helper")?.textContent;
 if(!source)throw Error("请使用完整的 Modu.html 获取本机启动器。");
 const a=document.createElement("a"),url=URL.createObjectURL(new Blob([source],{type:"text/plain;charset=utf-8"}));
 a.href=url;a.download="modu_sync.py";a.click();setTimeout(()=>URL.revokeObjectURL(url),1500);
}
function automaticSync(){try{return localStorage.getItem("modu.quick-sync.v1")==="yes"}catch{return false}}
function quickOption(){return '<label class="sync-share"><input type="checkbox" id="syncQuick" '+(automaticSync()?"checked":"")+'> 下次点击同步时，直接应用无冲突变更</label>'}
function startHelp(){return '<div class="notice"><b>自动发现本机 Runtime</b><p>Windows 可双击运行包中的 Start-Modu.cmd。也可以将启动器与 Modu.html 放在同一目录，用 Python 3.11 或更高版本运行 modu_sync.py。打开的管理台可直接读取本机配置。</p></div>'+button("sync-launcher","下载本机启动器","download","outline")}
async function browserPlans(quick=false){
 const plans=[],issues=[];
 for(const r of space().runtimes){
   const a=attachments.get(r.id);if(!a)continue;
   try{
     const current=await (await a.handle.getFile()).text(),p=writePlan(r.id,a);
     if(current!==a.rawText)throw Error("配置已在外部修改，请重新连接以核对。");
     const n=p.added.length+p.changed.length+p.removed.length;if(n)plans.push({rt:r.id,item:a,plan:p,n,detail:[...p.added.map(x=>"新增 "+x),...p.changed.map(x=>"修改 "+x),...p.removed.map(x=>"移除 "+x)]});
   }catch(e){issues.push({rt:r.id,text:e.message})}
 }
 lastSync={plans,issues,raw};
 if(quick&&plans.length){await applyBrowser();return}
 const known=space().runtimes.filter(r=>attachments.has(r.id));
 modal("同步所有运行环境",startHelp()+'<h3>本次浏览器已连接 '+known.length+' 个环境</h3>'+
 (known.length?'<p class="small">'+esc(known.map(r=>r.name).join("、"))+'</p>':"")+
 (plans.length?'<ul class="sync-plans">'+plans.flatMap(p=>p.detail.map(t=>'<li>'+esc(rtName(p.rt)+" · "+t)+'</li>')).join("")+'</ul>':known.length?'<p class="hint">已连接的配置没有待应用变更。</p>':"")+syncIssues(issues)+(known.length?quickOption():"")+
 '<div class="modal-actions">'+button("close","关闭","","ghost")+(plans.length?button("sync-apply","同步全部已连接环境","check","primary"):"")+'</div>');
}
async function applyBrowser(){
 if(!lastSync||lastSync.raw!==raw)throw Error("工作区已变化，请重新同步。");
 const issues=[...lastSync.issues],done=[];
 for(const p of lastSync.plans)try{
   const writer=await p.item.handle.createWritable();
   try{if((await (await p.item.handle.getFile()).text())!==p.item.rawText)throw Error("文件已变化，请重新连接。");await writer.write(p.plan.text);await writer.close()}
   catch(e){try{await writer.abort()}catch{}throw e}
   p.item.rawText=p.plan.text;p.item.keys=p.plan.keys;done.push(...p.detail.map(t=>rtName(p.rt)+" · "+t));
 }catch(e){issues.push({rt:p.rt,text:e.message})}
 change(()=>{},"同步已连接环境，已应用 "+done.length+" 项变更");render();lastSync=null;
 modal("同步结果",'<p class="hint">已应用 '+done.length+' 项变更。</p>'+syncIssues(issues)+'<div class="modal-actions">'+button("close","完成","","primary")+'</div>');
}
function sharedPreferences(){
 try{return JSON.parse(localStorage.getItem("modu.distribution.v1")||"{}")||{}}catch{return {}}
}
async function runSync(apply=false,share){
 if(detectionBusy){toast("正在读取扩展，检测完成后可同步。");return}
 const quick=!apply&&share===undefined&&automaticSync();
 const prefs=sharedPreferences();
 share=share??(prefs.mcp===true);
 if(nativeToken&&!apply)try{localStorage.setItem("modu.distribution.v1",JSON.stringify({mcp:share}))}catch{}
 if(syncBusy)return;syncBusy=true;
 modal("同步所有运行环境",'<p class="hint" role="status">'+(apply?"正在应用已确认的变更…":"正在核对运行环境…")+'</p>');
 try{if(nativeToken){if(apply)await applyNative();else await syncNative(share,quick)}else if(apply)await applyBrowser();else await browserPlans(quick)}
 catch(err){modal("同步未完成",'<p class="notice">'+esc(err.message)+'</p><div class="modal-actions">'+button("close","关闭","","ghost")+button("sync-all","重新核对","history","outline")+'</div>')}
 finally{syncBusy=false}
}
