"use strict";
const $ = (q,p=document)=>p.querySelector(q);
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const key="modu.workspace.extensions.v2", dialog=$("#dialog"), attachments=new Map();
let db=freshDatabase(),raw=null,storageWarning="",view="list",page="catalog",runtime="",kind="",status="",query="",toastTimer;
function personalDatabase(d){
 if(d.schema!==1||!d.spaces?.personal)throw Error("工作区格式无效。");
 return {schema:1,active:"personal",spaces:{personal:cleanSpace(d.spaces.personal)}};
}
const unpack=json=>personalDatabase(JSON.parse(json));
try{
 raw=localStorage.getItem(key);
 const saved=raw??localStorage.getItem("modu.workspace.desktop.v1")??localStorage.getItem("modu.workspace.v1");
 if(saved){
   const previous=JSON.parse(saved);db=personalDatabase(previous);
   if((raw===null||Object.hasOwn(previous.spaces,"demo"))&&localStorage.getItem(key)===raw){
     const migrated=JSON.stringify(db);localStorage.setItem(key,migrated);raw=migrated;
   }
 }
 view=localStorage.getItem("modu.layout")==="grid"?"grid":"list";
}catch{storageWarning="本地数据无法读取，请先导出可用清单。"}
const space=()=>db.spaces.personal;
const spaceName=()=>"个人工作区";
const rtName=id=>space().runtimes.find(r=>r.id===id)?.name||id;
const entry=id=>space().entries.find(e=>e.id===id);
function toast(msg){const t=$("#toast");t.textContent=msg;t.classList.add("show");clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.classList.remove("show"),3000)}
function change(mutate,message,scope=db.active){
 if(storageWarning)throw Error(storageWarning);
 if(localStorage.getItem(key)!==raw)throw Error("其他标签页已更新工作区，请刷新后重试。");
 const next=structuredClone(db);mutate(next.spaces[scope],next);
 if(message){next.spaces[scope].log.unshift({text:message,time:Date.now()});next.spaces[scope].log=next.spaces[scope].log.slice(0,200)}
 const nextRaw=JSON.stringify(next);try{localStorage.setItem(key,nextRaw)}catch{throw Error("本地保存失败，请检查浏览器存储空间或权限。")}
 raw=nextRaw;db=next;
}
window.addEventListener("storage",e=>{if(e.key!==key)return;try{db=e.newValue?unpack(e.newValue):freshDatabase();raw=e.newValue;storageWarning="";attachments.clear();dialog.close();resetFilters();render();toast("已载入其他标签页的更新")}catch{storageWarning="工作区数据无效，请检查备份。";render()}});
function resetFilters(){runtime="";kind="";query="";status=""}
function pageName(){return page==="catalog"?"扩展管理":page==="runtimes"?"运行环境":"操作记录"}
function navPage(p,rt=""){resetFilters();page=p;runtime=rt;document.body.classList.remove("nav-open");render();window.scrollTo(0,0)}
function rtIcon(r){
 if(r&&Object.hasOwn(runtimeLogos,r.id))return '<span class="rt-ico brand-icon"><img alt="" src="'+runtimeLogos[r.id]+'"></span>';
 return '<span class="rt-ico '+validColor(r?.color)+'">'+icon(r?.glyph||"terminal",16)+'</span>'}
function rtTag(id){const r=space().runtimes.find(x=>x.id===id);return '<span class="rt-tag">'+rtIcon(r)+'<span>'+esc(r?.name||id)+'</span></span>'}
function button(act,text,glyph,cls="outline",id=""){return '<button type="button" class="'+cls+'" data-act="'+act+'" data-id="'+esc(id)+'">'+(glyph?icon(glyph,16):"")+esc(text)+'</button>'}
function smallBtn(act,label,glyph,id="",extra="",anchor=""){return '<button type="button" class="iconbtn '+extra+'" data-anchor="'+esc(anchor)+'" data-act="'+act+'" data-id="'+esc(id)+'" aria-label="'+esc(label)+'" title="'+esc(label)+'">'+icon(glyph,17)+'</button>'}
function pill(t){const cls=TYPE_NAMES.includes(t)?t.toLowerCase():"custom";return '<span class="type-pill type-'+cls+'">'+esc(typeLabels[t]||t)+'</span>'}
function runtimeNav(r,groups){
 const count=groups.filter(g=>g.owners.has(r.id)).length;
 return '<button class="nav runtime '+(runtime===r.id&&page==="catalog"?"current":"")+'" data-act="scope" data-id="'+esc(r.id)+'">'+rtIcon(r)+'<span class="runtime-label" title="'+esc(r.name)+'">'+esc(hostLabel(r))+'</span><small class="runtime-count" title="已列出扩展">'+(canCountListed(count,r.id)?count:"—")+'</small></button>';
}
function renderNav(groups=coverageRows()){
 const navRuntimes=listedEnvironments(),count=groups.length;
 $("#side").innerHTML='<div class="brand"><img src="./mark.svg" alt=""><div><strong>Modu</strong><small>Agent 扩展管理台</small></div></div><nav aria-label="主导航"><div class="group"><div class="group-title">工作台</div>'+
 [["catalog","tiles","扩展管理"],["runtimes","cpu","运行环境"],["log","history","操作记录"]].map(([p,g,label])=>'<button class="nav '+(p===page&&!runtime?"current":"")+'" data-act="nav" data-id="'+p+'">'+icon(g,18)+label+(p==="catalog"&&canCountListed(count)?'<span class="nav-count">'+count+'</span>':"")+'</button>').join("")+'</div><div class="group"><div class="group-title">本机检测到</div>'+
 navRuntimes.map(r=>runtimeNav(r,groups)).join("")+
 '</div></nav><div class="account"><span class="avatar">'+icon("workspace",19)+'</span><strong>个人工作区</strong></div>';
 $("#topbar").innerHTML='<div class="crumb">'+smallBtn("mobile","打开导航","menu","","mobile-nav")+icon("workspace",16)+'<span>'+spaceName()+'</span><span class="sep">/</span><b>'+pageName()+'</b></div><div class="header-right"><span class="saved">'+(storageWarning?"存储异常":"本地存储")+'</span><button class="plain" data-act="export">'+icon("download",15)+'<span>导出配置</span></button></div>';
}
function stats(groups=coverageRows()){
 const entries=groups.map(g=>g.e);
 const known=canCountListed(entries.length),partial=known&&!inventoryComplete();
 const enabled=groups.filter(g=>g.cells.some(c=>c.enabled===true)).length;
 const uncertain=groups.some(g=>g.cells.some(c=>c.installed&&c.enabled===null));
 const items=[
   ["box","lilac",partial?"已列出扩展":"扩展总数",known?entries.length:"—"],
   ["bolt","mint",partial||uncertain?"已确认启用":"已启用扩展",known?enabled:"—"],
   ["cpu","blue","已检测到环境",detectedEnvironments&&!detectionBusy&&!detectionError?listedEnvironments().length:"—"],
   ["shapes","amber",partial?"已列出类型":"扩展类型",known?new Set(entries.map(e=>e.type)).size:"—"]
 ];
 return '<div class="stats" id="workspaceStats">'+items.map(([g,c,label,n])=>'<div class="stat"><span class="stat-ico '+c+'">'+icon(g,22)+'</span><div><small>'+label+'</small><strong>'+n+'</strong></div></div>').join("")+'</div>';
}
function visibleEntries(){return space().entries.filter(e=>e.bindings.some(b=>foundEnvironment(b.runtime)))}
function bindingsFor(e,rt=runtime){return e.bindings.filter(b=>foundEnvironment(b.runtime)&&(!rt||b.runtime===rt))}
function managedEnvironments(){return space().runtimes.filter(r=>foundEnvironment(r.id))}
function stateOf(bs){
 if(bs.some(b=>b.enabledKnown===false))return "unknown";
 return bs.every(b=>b.enabled)?"on":bs.some(b=>b.enabled)?"mixed":"off";
}
const states={on:"已启用",mixed:"部分启用",off:"已停用"};
function toggleHtml(e,bs,rt=""){
 if(e.type==="Plugin"&&bs.some(b=>b.native||b.path)){
   const label={on:"已启用",off:"已停用",mixed:"部分启用",unknown:"启用状态待确认"}[stateOf(bs)];
   return '<span class="small" title="请打开对应桌面应用的插件管理器，安装或调整启用状态">'+label+' · 在宿主中管理</span>';
 }
 const state=stateOf(bs),next=state==="on"?"停用":"启用";
 return '<button class="toggle-group '+state+'" data-act="toggle" data-id="'+esc(e.id)+'" data-rt="'+esc(rt)+'" aria-label="'+esc(next+" "+e.name+(rt?" · "+rtName(rt):"（已检测到的关联环境）"))+'" aria-pressed="'+({on:"true",off:"false",mixed:"mixed"}[state])+'"><span class="toggle"></span>'+states[state]+'</button>';
}
function selectBox(id,label,options,value,g){
 return '<div class="select-wrap">'+icon(g,15)+'<select id="'+id+'" aria-label="'+label+'">'+options.map(([v,t])=>'<option value="'+esc(v)+'" '+(v===value?"selected":"")+'>'+esc(t)+'</option>').join("")+'</select><span class="chev">'+icon("down",13)+'</span></div>';
}
function hero(){
 return '<div class="catalog-heading"><h1>扩展管理</h1><div class="buttons">'+
    (managedEnvironments().length?button("add","添加扩展","plus"):button("add","恢复工作区备份","upload","ghost"))+
    button("sync-all","同步所有运行环境","sync","primary")+'</div></div>';
}
function listSkeleton(groups=coverageRows()){
 const types=TYPE_NAMES.filter(t=>groups.some(g=>g.e.type===t));
 const tab=(val,label,num)=>{
   const active=val===kind&&(val!==""||!runtime&&!status);
   return '<button class="tab '+(active?"current":"")+'" data-act="type" aria-pressed="'+!!active+'" data-id="'+esc(val)+'">'+esc(label)+(num===null?"":'<span>'+num+'</span>')+'</button>';
 };
 const layouts=[["list","宿主对照表"],["grid","卡片视图"]];
 const switcher='<div class="view-switch" role="group" aria-label="视图">'+layouts.map(([v,label])=>'<button aria-label="'+label+'" title="'+label+'" class="'+(view===v?"current":"")+'" data-act="view" aria-pressed="'+(view===v)+'" data-id="'+v+'">'+icon(v,16)+'</button>').join("")+'</div>';
 const states=[["","全部状态"],["installed","已安装 / 已配置"],["missing","未安装 / 未配置"],["pending","待同步"],["unknown","待核对 / 无法确认"],["on","已启用"],["off","已停用"]];
 return '<section class="catalog" aria-label="扩展清单"><div class="catalog-bar"><div class="tabrow">'+
   tab("","全部扩展",canCountListed(groups.length)?groups.length:null)+types.map(t=>tab(t,typeLabels[t],groups.filter(g=>g.e.type===t).length)).join("")+'</div>'+switcher+'</div>'+
   '<div class="filters"><label class="searchbox">'+icon("search",17)+'<input type="search" id="search" aria-label="搜索扩展" placeholder="搜索扩展或宿主" value="'+esc(query)+'"><kbd>/</kbd></label>'+
   selectBox("runtimeFilter","筛选运行环境",[["","全部运行环境"],...listedEnvironments().map(r=>[r.id,r.name])],runtime,"cpu")+
   selectBox("statusFilter","筛选安装和启用状态",states,status,"sliders")+'</div><div id="results"></div></section>';
}
function empty(g,title,desc,act,label){return '<div class="empty">'+icon(g,28)+'<h3>'+esc(title)+'</h3><p>'+esc(desc)+'</p>'+(act?button(act,label,"","outline"):"")+'</div>'}
function rowArt(e,size=24,identity=extensionIdentity(e)){
 if(!identity.icon&&e.type==="Plugin"&&e.bindings.some(b=>b.sourceMarket==="openai-curated-remote")){
   const tag=Array.from(identity.name.trim()).slice(0,2).join("");
   return '<span class="ext-ico '+["mint","blue","lilac","peach","blush"][tag.codePointAt(0)%5]+'" aria-hidden="true"><b>'+esc(tag)+'</b></span>';
 }
 return '<span class="ext-ico '+(identity.icon?"service-art":validColor(e.color))+'">'+(identity.icon||icon(e.glyph,size))+'</span>';
}
function entrySummary(e){
 if(e.description)return e.description;
 const endpoints=bindingsFor(e).map(b=>{
   const cfg=b.config;
   if(!cfg)return "";
   const program=Array.isArray(cfg.command)?cfg.command[0]:cfg.command;
   if(typeof program==="string"&&program)return "本地命令 · "+program;
   const address=cfg.url||cfg.serverUrl;
   if(typeof address==="string"){
     try{const endpoint=new URL(address);if(["https:","http:"].includes(endpoint.protocol))return "远程服务 · "+endpoint.host}catch{}
   }
   return "";
 }).filter(Boolean);
 return [...new Set(endpoints)].join("、")||"暂无描述";
}
function titleBtn(e,identity=extensionIdentity(e),anchor=""){
 return '<button class="namebtn" data-act="detail" data-anchor="'+esc(anchor)+'" title="'+esc(identity.name+(identity.name!==e.name?" · "+e.name:""))+'" data-id="'+esc(e.id)+'">'+esc(identity.name)+'</button>';
}
function results(groups=coverageRows()){
 const ls=groups.filter(matchCoverage).sort((a,b)=>b.installed-a.installed),hosts=listedEnvironments();
 const scope=[runtime&&rtName(runtime),status&&(runtime?"状态筛选":"至少一个宿主符合所选状态"),query.trim()&&"搜索结果"].filter(Boolean);
 const scoped=scope.length?'<div class="filter-summary"><span>'+esc(scope.join(" · "))+' · '+ls.length+' 项</span>'+button("reset","清除筛选","close","ghost")+'</div>':"";
 let html;
 if(!ls.length){
   html=!hosts.length?environmentEmpty():!groups.length&&!inventoryComplete(runtime)?empty("search","扩展清单尚未读完","请查看上方检测状态，或重新检测。"):
    groups.length?empty("search","没有匹配的扩展","可以调整关键词或清除当前筛选。"):empty("box","工作区还没有扩展","可通过「添加扩展」配置 MCP 服务或从文件导入。");
 }else html=view==="grid"?coverageCards(ls):coverageMatrix(ls,hosts);
 const caption=inventoryComplete(runtime)?"共 "+ls.length+" 个扩展":ls.length?"已列出 "+ls.length+" 个扩展":"";
 $("#results").innerHTML=scoped+coverageNote(ls)+html+(caption?'<p class="result-caption">'+caption+' · '+hosts.length+' 个桌面宿主</p>':"");
}
function heading(title,desc,action=""){return '<div class="page-heading"><div><h1>'+esc(title)+'</h1><p>'+esc(desc)+'</p></div>'+action+'</div>'}
function environmentEmpty(){
 if(detectionBusy)return empty("search","正在检测桌面 Agent","检测完成后会在这里显示结果。");
 if(!nativeToken)return empty("cpu","等待本机检测","连接启动器后会自动读取宿主插件和 MCP 服务。");
 if(detectionError)return empty("cpu","暂时无法显示环境","请重新检测本机环境。");
 return empty("cpu","未检测到桌面 Agent","安装桌面应用后，可点击「重新检测」。");
}
function runtimesPage(groups=coverageRows()){
 const s=space();
 const cards=listedEnvironments().map(r=>{
   const guide=Object.hasOwn(runtimeGuides,r.id)?runtimeGuides[r.id]:null;
   const ext=groups.filter(g=>g.owners.has(r.id));
   const on=ext.filter(g=>g.cells.some(c=>c.host.id===r.id&&c.enabled===true));
   const source=guide?'<p class="runtime-source">'+esc(guide[0])+' · <a target="_blank" rel="noopener noreferrer" href="'+esc(guide[1])+'">'+"官方文档"+'</a></p>':"";
   if(!s.runtimes.some(item=>item.id===r.id))return '<article class="runtime-card"><h3>'+rtIcon(r)+esc(r.name)+'</h3>'+environmentStatus(r.id)+'</article>';
   return '<article class="runtime-card"><h3>'+rtIcon(r)+esc(r.name)+'</h3>'+environmentStatus(r.id)+source+(r.id==="claude-desktop"?'<p class="small">账号插件需在 Claude 中核对。</p>'+claudeAccountLink():"")+(canCountListed(ext.length,r.id)?'<p>'+(inventoryComplete(r.id)?'':'已列出 ')+ext.length+' 个扩展 · '+on.length+' 个已启用</p>':'<p>扩展数待确认</p>')+'<div class="buttons">'+
     button("scope","查看扩展","grid","outline",r.id)+button("add","添加扩展","plus","ghost",r.id)+
     button("mcp-export","导出 MCP 清单","file","ghost",r.id)+'</div></article>';
 });
 return heading("运行环境","查看独立桌面 Agent 的本机检测结果和扩展。",'<div class="buttons">'+button("sync-all","同步所有运行环境","sync","primary")+'</div>')+environmentStrip()+(cards.length?'<div class="runtime-grid">'+cards.join("")+'</div>':environmentEmpty());
}
function logPage(){const ls=space().log;return heading("操作记录","查看当前工作区最近的配置变更。")+(ls.length?'<div class="log-list">'+ls.map(l=>'<div class="log-item">'+icon("history",16)+'<span>'+esc(l.text)+'</span><time>'+esc(new Date(l.time).toLocaleString("zh-CN",{hour12:false}))+'</time></div>').join("")+'</div>':empty("history","还没有操作记录","添加、导入或调整扩展后，变更会显示在这里。"))}
function render(){const groups=coverageRows();renderNav(groups);$("#main").innerHTML=(storageWarning?'<p class="notice">'+esc(storageWarning)+'</p>':"")+(page==="catalog"?hero()+environmentStrip()+stats(groups)+listSkeleton(groups):page==="runtimes"?runtimesPage(groups):logPage());if(page==="catalog")results(groups)}


function modal(title,body){
 dialog.innerHTML='<div class="modal-inner"><div class="modal-title"><h2 id="dialogTitle">'+esc(title)+'</h2>'+smallBtn("close","关闭","close")+'</div>'+body+'<p id="error" class="modal-error" role="alert"></p></div>';
 dialog.setAttribute("aria-labelledby","dialogTitle");if(!dialog.open)dialog.showModal();
}
function problem(err){const msg=err instanceof Error?err.message:String(err);if(dialog.open&&$("#error"))$("#error").textContent=msg;else toast(msg)}
function finish(msg){dialog.close();render();toast(msg)}
function runtimeOptions(list,chosen){return list.map(r=>'<option value="'+esc(r.id)+'" '+(r.id===chosen?"selected":"")+'>'+esc(r.name)+'</option>').join("")}
function formActions(text){return '<div class="modal-actions">'+button("close","取消","","ghost")+'<button class="primary" type="submit">'+text+'</button></div>'}
function entryForm(e){
 return '<form id="editForm" data-id="'+esc(e.id)+'"><label class="field">扩展名称<input name="name" maxlength="150" required autocomplete="off" value="'+esc(e.name)+'"></label>'+
   '<label class="field">版本（可选）<input name="version" maxlength="50" placeholder="例如 1.0.0" value="'+esc(e.version)+'"></label>'+
   '<label class="field">描述<textarea name="description" maxlength="2000">'+esc(e.description)+'</textarea></label>'+
   '<div class="field">关联运行环境<div class="inline">'+bindingsFor(e,"").map(b=>rtTag(b.runtime)).join("")+'</div></div>'+
   '<p class="hint">这里只修改工作区信息。宿主安装状态由本机检测更新。</p>'+formActions("保存修改")+'</form>';
}
function editModal(e){
 if(e)modal("编辑扩展",bindingsFor(e,"").length?entryForm(e):environmentEmpty());
}
function saveEdit(form){
 const data=new FormData(form),id=form.dataset.id,name=data.get("name").trim();
 if(!name)throw Error("请填写名称。");
 if(!entry(id))throw Error("扩展已移除，请重新打开清单。");
 change(s=>{
   const record=s.entries.find(x=>x.id===id);
   record.name=name;record.description=data.get("description").trim();record.version=data.get("version").trim();
 },"编辑扩展 "+name);finish("已保存 "+name);
}
function details(id,rt="",anchor=""){
 const group=coverageRows().find(g=>anchor?g.owners.get(anchor)?.e.id===id:g.entries.some(e=>e.id===id));
 if(!group)return;
 const {identity,cells,installed}=group,e=entry(id);
 const sorted=rt?[...cells].sort((a,b)=>Number(b.host.id===rt)-Number(a.host.id===rt)):cells;
 const summary=identity.description||entrySummary(e);
 modal(identity.name,'<div class="inline" style="gap:10px">'+rowArt(group.e,24,identity)+pill(e.type)+(e.version?'<span class="small">v'+esc(e.version)+'</span>':"")+
   (identity.name!==e.name?'<span class="small">'+esc(e.name)+'</span>':"")+'</div>'+
   (summary!=="暂无描述"?'<p class="modal-description">'+esc(summary)+'</p>':"")+
   '<h3>桌面宿主 · '+(e.type==="Plugin"?"已安装 ":"已配置 ")+installed+'/'+cells.length+'</h3>'+
   sorted.map(c=>hostDetail(c,rt)).join("")+
   '<p class="hint">'+(e.type==="Plugin"?"安装与启停由宿主管理。操作后重新检测即可更新安装状态。":"配置变更先保存到工作区。同步后才会写入宿主。")+'</p>'+
   '<div class="modal-actions">'+button("remove","移出工作区","trash","ghost danger push-left",id)+button("edit","编辑信息","edit","outline",id)+
   (e.type==="Plugin"?button("refresh-detail","重新检测","sync","primary",id):button("preview","同步预览","sync","primary"))+'</div>');
}
function configModal(id,rt){const e=entry(id),b=e.bindings.find(b=>b.runtime===rt);
 modal("MCP 服务配置",'<p class="hint">'+esc(e.name)+' · '+esc(rtName(rt))+'</p><form id="configForm" data-id="'+esc(id)+'" data-rt="'+esc(rt)+'"><label class="field">服务键名<input name="key" required '+(b.native?"readonly":"")+' value="'+esc(b.key||e.name)+'"></label><label class="field">服务配置（JSON）<textarea name="json" rows="7" required spellcheck="false" placeholder=\'{"command": "…", "args": []}\'>'+esc(b.config?JSON.stringify(b.config,null,2):"")+'</textarea></label><p class="hint">配置保存在此浏览器。含凭据的字段也会包含在导出文件中。</p><div class="modal-actions">'+(b.config&&!b.native?'<button type="button" class="ghost danger push-left" data-act="detach" data-id="'+esc(id)+'" data-rt="'+esc(rt)+'">移除配置</button>':"")+button("detail","返回","","ghost",id)+'<button type="submit" class="primary">保存配置</button></div></form>')}
function supportsDirectoryScan(rt){
 return ["antigravity","opencode"].includes(rt)||!DEFAULT_RUNTIMES.some(r=>r.id===rt);
}
function targetUnavailable(rt){
 if(!foundEnvironment(rt))return "未检测到";
 const report=inventoryReports?.get(rt);
 if(!report)return "尚未读取扩展配置";
 if(report.readOnly)return report.readOnly;
 if(rt==="zcode"&&report.status==="ready"&&!report.file&&!report.format)return "请重启新版启动器以读取用户 MCP 配置";
 if(report.status==="absent")return "尚未定位到桌面配置";
 if(report.status!=="ready"||!report.format)return "启动器未能读取 MCP 配置";
 return "";
}
function manualTarget(rt){return !targetUnavailable(rt)}
function targetChecks(hosts,target,name,manual=false){
 return hosts.map(r=>{
   const reason=targetUnavailable(r.id);
   const detail=reason||((manual&&!remoteDefinition(r.id,""))?"仅本地命令":"");
   return '<label><input type="checkbox" name="'+name+'" value="'+esc(r.id)+'" '+(reason?'disabled':r.id===target?'checked':'')+'>'+rtIcon(r)+esc(r.name)+(detail?'（'+esc(detail)+'）':'')+'</label>';
 }).join("");
}
function remoteDefinition(rt,url){
 switch(rt){
 case "codex":return {url};
 case "opencode":return {type:"remote",url};
 case "zcode":return {type:"http",url};
 case "deepseek":return {transport:"streamable-http",url};
 case "antigravity":return {serverUrl:url};
 case "cline-desktop":case "workbuddy":return {type:"streamableHttp",url};
 default:return null;
 }
}
function manualMcpForm(hosts,target){
 const targets=hosts.filter(r=>manualTarget(r.id));
 const checks=targetChecks(hosts,target,"runtime",true);
 if(!targets.length)return '<div class="field">已检测到的运行环境<div class="checks">'+checks+'</div></div><p class="hint">当前没有可写入 MCP 配置的环境。</p>';
 const remoteOption=targets.some(r=>remoteDefinition(r.id,""))?'<option value="http">远程地址（Streamable HTTP）</option>':'';
 return '<form id="manualMcpForm"><label class="field">MCP 服务名<input name="key" maxlength="150" required autocomplete="off" placeholder="例如 filesystem"></label>'+
  '<label class="field">连接方式<select name="transport" id="manualTransport"><option value="stdio">本地命令（stdio）</option>'+remoteOption+'</select></label>'+
  '<div id="manualLocal"><label class="field">启动程序<input name="command" required spellcheck="false" placeholder="例如 node 或可执行文件路径"></label>'+
  '<label class="field">启动参数（每行一个，可选）<textarea name="args" rows="2" spellcheck="false" placeholder="例如 /path/to/server.js"></textarea></label></div>'+
  '<label id="manualRemote" class="field" hidden>服务地址<input name="url" type="url" disabled placeholder="https://example.com/mcp" spellcheck="false"></label>'+
  '<div class="field">目标运行环境<div class="checks">'+checks+'</div></div>'+
  '<p class="hint">保存后点击「同步所有运行环境」写入配置。GitHub 可从「GitHub 官方扩展」选择安装方式。</p>'+formActions("保存 MCP 配置")+'</form>';
}
function switchManualTransport(form){
 const remote=form.elements.transport.value==="http";
 $("#manualLocal").hidden=remote;$("#manualRemote").hidden=!remote;
 form.elements.command.disabled=remote;form.elements.args.disabled=remote;
 form.elements.url.disabled=!remote;form.elements.url.required=remote;
 for(const input of form.querySelectorAll('input[name="runtime"]'))input.disabled=!manualTarget(input.value)||(remote&&!remoteDefinition(input.value,""));
 $("#error").textContent="";
}
function saveManualMcp(form){
 const fields=new FormData(form),name=fields.get("key").trim(),targets=fields.getAll("runtime");
 if(!name||!targets.length||targets.some(rt=>!manualTarget(rt)))throw Error("请填写服务名，并选择可写入 MCP 配置的目标环境。");
 if(targets.includes("deepseek")&&!/^[A-Za-z0-9_-]{1,32}$/.test(name))throw Error("DeepSeek 服务名限 1–32 个字母、数字、下划线或连字符。");
 const remote=fields.get("transport")==="http";
 let url,local;
 if(remote){
   url=(fields.get("url")||"").trim();
   let endpoint;try{endpoint=new URL(url)}catch{}
   if(!endpoint||!/^https?:$/.test(endpoint.protocol)||!endpoint.hostname)throw Error("请输入完整的 HTTP 或 HTTPS 服务地址。");
 }else{
   const command=(fields.get("command")||"").trim();
   if(!command)throw Error("请填写 MCP 服务的启动程序。");
   const args=(fields.get("args")||"").split(/\r?\n/).filter(arg=>arg.trim());
   local={command,args};
   if(hostMcp(local))throw Error("此命令属于宿主预制服务。");
 }
 const bindings=targets.map(rt=>{
   if(inventoryReports?.get(rt)?.excludedMcp?.includes(name))throw Error(rtName(rt)+" 已保留这个服务名。");
   const config=remote?remoteDefinition(rt,url):local;
   if(!config)throw Error(rtName(rt)+" 仅支持手动添加本地命令。");
   return {runtime:rt,enabled:true,key:name,config,...(remote?{configFormat:"native"}:{})};
 });
 saveMcpBindings(name,bindings);
}
function saveMcpBindings(name,bindings){
 change(s=>mergeMcpBindings(s,name,bindings),"添加 MCP 服务 "+name);
 finish("已保存 "+name+"，可同步到所选环境。");
}
function mergeMcpBindings(s,name,bindings){
 const targets=bindings.map(binding=>binding.runtime);
   for(const rt of targets){
     if(s.entries.some(e=>e.type==="MCP"&&e.bindings.some(b=>b.runtime===rt&&b.key===name)))throw Error(rtName(rt)+" 已有同名 MCP 服务。请在扩展详情中编辑配置。");
   }
   // Reuse a previous manual listing or the same service in another runtime.
   const existing=s.entries.find(e=>e.type==="MCP"&&e.name===name&&e.bindings.every(b=>
     !targets.includes(b.runtime)||(!b.key&&!b.native)));
   if(existing){
     for(const binding of bindings){
       const previous=existing.bindings.find(b=>b.runtime===binding.runtime);
       if(previous)Object.assign(previous,binding);
       else existing.bindings.push(binding);
     }
   }else{
     const [glyph,color]=artFor("MCP");
     s.entries.unshift({id:uid(),name,type:"MCP",description:"",version:"",glyph,color,created:Date.now(),bindings});
   }
}
function fileImportPanel(hosts,target){
 const targets=hosts.filter(r=>manualTarget(r.id));
 const selected=targets.some(r=>r.id===target);
 const checks=targetChecks(hosts,target,"importTarget");
 return '<div class="field" role="group" aria-label="导入到运行环境"><span>导入到运行环境</span><div class="checks">'+
   '<label><input type="checkbox" id="importAll" '+(!targets.length?'disabled':selected&&targets.length===1?'checked':'')+'>全选</label>'+checks+'</div></div>'+
   (targets.length&&window.showOpenFilePicker?'<label class="small"><input type="checkbox" id="linkImport" '+(selected?'':'disabled')+'> 保留原文件连接，供稍后预览并写回</label>'+
     '<label class="field" id="writebackField" hidden>写回原文件时使用的环境<select id="writebackRt"></select></label>':'')+
   '<button type="button" class="file-btn" data-act="pick-json">'+icon("file",22)+'<span><b>导入 JSON 文件</b><small>MCP 配置或 Modu 工作区备份</small></span></button>'+
   '<button type="button" class="file-btn" data-act="pick-dir" '+(selected&&supportsDirectoryScan(target)?'':'hidden')+'>'+icon("folder",22)+'<span><b>扫描扩展目录</b><small>识别所选环境的用户插件清单</small></span></button>'+
   '<p class="hint">MCP 配置先导入工作区，点击同步后写入宿主。备份按原有环境恢复，可能包含凭据。</p>'+
   '<input hidden id="jsonFile" type="file" accept=".json,application/json"><input hidden id="dirFiles" type="file" webkitdirectory multiple>';
}
function importTargets(){
 return Array.from(document.querySelectorAll('input[name="importTarget"]:checked')).filter(input=>!input.disabled).map(input=>input.value);
}
function updateImportControls(source){
 const inputs=Array.from(document.querySelectorAll('input[name="importTarget"]')).filter(input=>!input.disabled);
 const all=$("#importAll");
 if(source===all)for(const input of inputs)input.checked=all.checked;
 const chosen=inputs.filter(input=>input.checked).map(input=>input.value);
 all.checked=inputs.length>0&&chosen.length===inputs.length;all.indeterminate=chosen.length>0&&!all.checked;
 $('[data-act="pick-dir"]').hidden=chosen.length!==1||!supportsDirectoryScan(chosen[0]);
 const link=$("#linkImport");
 if(link){
   link.disabled=!chosen.length;
   if(link.disabled)link.checked=false;
   const select=$("#writebackRt"),previous=select.value;
   select.innerHTML=runtimeOptions(chosen.map(id=>({id,name:rtName(id)})),previous);
   $("#writebackField").hidden=!link.checked||chosen.length<2;
 }
 $("#error").textContent="";
}
async function chooseImportFile(){
 const link=$("#linkImport");
 if(!link?.checked){$("#jsonFile").click();return}
 const targets=importTargets(),owner=targets.length===1?targets[0]:$("#writebackRt").value;
 let handle;
 try{
   [handle]=await window.showOpenFilePicker({multiple:false,types:[{description:"JSON 配置",accept:{"application/json":[".json"]}}]});
 }catch(err){
   if(err.name==="AbortError")return;
   if(err.name==="SecurityError"||err.name==="NotAllowedError"){
     link.checked=false;updateImportControls(link);
     throw Error("浏览器未允许保留文件连接。可再次点击「导入 JSON 文件」进行普通导入。");
   }
   throw err;
 }
 await importFile(await handle.getFile(),targets,{handle,owner});
}
const githubHosts={
 codex:{market:"openai-curated",url:"codex://plugins/install/github?marketplace=openai-curated",link:"打开官方安装页",
   hint:"API Key 登录模式支持共享 PAT。使用 ChatGPT 登录时，请在 Codex 中授权 GitHub 连接器。"},
 workbuddy:{market:"codebuddy-plugins-official",url:"workbuddy://plugin-market/github%40codebuddy-plugins-official",link:"打开官方安装页",
   hint:"选择 codebuddy-plugins-official 中的 GitHub 插件。旧版可在插件市场中搜索 GitHub。"},
 antigravity:{url:"antigravity://customizations/marketplaces",link:"打开官方插件市场",
   hint:"在 Marketplace 中搜索 GitHub，点击 Add，按宿主提示授权。"}
};
function githubPreset(rt){
 const report=inventoryReports?.get(rt);
 return report?.excludedMcp?.some(key=>key.toLowerCase()==="github")||
   report?.excluded?.some(path=>path.toLowerCase().startsWith("plugins/github/"));
}
function githubRoutes(){
 const targets=new Map((githubPlugin?.targets||[]).map(t=>[t.id,t]));
 return listedEnvironments().flatMap(rt=>{
   if(githubPreset(rt.id))return [];
   if(rt.id==="codex"||rt.id==="workbuddy"){
     const target=targets.get(rt.id);
     return target?[{rt,host:githubHosts[rt.id],canLaunch:target.canLaunch}]:[];
   }
   if(rt.id==="antigravity"&&detectedEnvironments.get(rt.id)?.status==="installed")return [{rt,host:githubHosts.antigravity}];
   return [{rt}];
 });
}
function githubMcpStatus(rt){
 const unavailable=targetUnavailable(rt);
 if(unavailable)return unavailable;
 const namedGithub=b=>typeof b.key==="string"&&b.key.toLowerCase()==="github";
 if(inventoryReports?.get(rt)?.rows?.some(row=>row.type==="MCP"&&namedGithub(row)))return "已有同名 MCP，可在扩展库查看配置";
 if(space().entries.some(e=>e.type==="MCP"&&e.bindings.some(b=>b.runtime===rt&&namedGithub(b))))return "工作区已有同名 MCP，可查看同步计划";
 if(!Object.hasOwn(githubPlugin||{},"localServer"))return "请重启新版 Modu 启动器以检测 GitHub MCP";
 if(githubPlugin?.localServer?.kind!=="binary")return "独立本地服务需要 GitHub 官方程序，可使用上方统一授权直连";
 return "";
}
function stageGithubMcp(form){
 const selected=Array.from(form.querySelectorAll('input[name="githubMcpHost"]:checked'),el=>el.value);
 const allowed=new Set(githubRoutes().filter(r=>!r.host).map(r=>r.rt.id));
 if(!selected.length)throw Error("请选择要配置 GitHub MCP 的桌面宿主。");
 for(const rt of selected){
   if(!allowed.has(rt))throw Error("目标不支持此安装方式。");
   const reason=githubMcpStatus(rt);if(reason)throw Error(rtName(rt)+"："+reason);
 }
 const {command,args}=githubPlugin.localServer;
 saveMcpBindings("github",selected.map(runtime=>({runtime,key:"github",enabled:true,config:{command,args:[...args]}})));
}
function githubSharedTargets(){
 return listedEnvironments().filter(rt=>DEFAULT_RUNTIMES.some(r=>r.id===rt.id)&&!githubPreset(rt.id)&&
   !inventoryReports?.get(rt.id)?.excludedMcp?.includes("modu-github"));
}
function githubCommand(config){
 if(!config)return [];
 return Array.isArray(config.command)?config.command:[config.command,...(Array.isArray(config.args)?config.args:[])];
}
function legacyGithubBinding(b){
 if(b.key!=="github"||!b.config)return false;
 if(Object.keys(b.config).some(k=>!["command","args","type","transport"].includes(k)))return false;
 const [file,...args]=githubCommand(b.config);
 return /(?:^|[\\/])docker(?:\.exe)?$/i.test(file||"")&&
   JSON.stringify(args)===JSON.stringify(["run","--rm","-i","ghcr.io/github/github-mcp-server"]);
}
function githubBinding(rt,predicate,s=space()){
 for(const e of s.entries){
   if(e.type!=="MCP")continue;
   const b=e.bindings.find(b=>b.runtime===rt&&predicate(b));if(b)return b;
 }
 return null;
}
function githubSharedReason(rt){
 const reason=targetUnavailable(rt);if(reason)return reason;
 const shared=b=>["github","modu-github"].includes(b.key)&&extensionMcpId(b)==="github"&&
    githubCommand(b.config).at(-1)==="--github-stdio";
 const rows=(inventoryReports?.get(rt)?.rows||[]).filter(r=>r.type==="MCP");
 if(rows.some(shared))return "已使用统一授权配置";
 if(rows.some(r=>r.key==="modu-github"))return "同名服务已占用，请先核对配置";
 if(githubBinding(rt,shared))return "统一授权配置待同步";
 if(githubBinding(rt,b=>b.key==="modu-github"))return "工作区有同名服务";
 return "";
}
function sharedGithubPanel(target){
 const auth=githubPlugin.sharedAuth;
 if(!auth.supported)return '<h3>GitHub 统一授权</h3><p class="hint">需要 Git for Windows 的 wincred，或 macOS Git 的 osxkeychain，才能保存共享授权。</p>';
 const hosts=githubSharedTargets(),reasons=new Map(hosts.map(rt=>[rt.id,githubSharedReason(rt.id)]));
 const enabled=auth.login&&auth.server;
 const rows=hosts.map(rt=>'<label><input type="checkbox" name="sharedHost" value="'+esc(rt.id)+'" '+
   (!enabled||reasons.get(rt.id)?'disabled':rt.id===target?'checked':'')+'>'+rtIcon(rt)+esc(rt.name)+
   (reasons.get(rt.id)?' · '+esc(reasons.get(rt.id)):githubBinding(rt.id,legacyGithubBinding)?' · 将旧容器配置改为直连':'')+'</label>').join("");
 const inputs='<form id="githubAuthForm" data-target="'+esc(target)+'">'+
   (auth.gh?button("github-use-account","使用本机 GitHub 登录","","outline",target):"")+
   '<label class="field">GitHub 个人访问令牌（PAT）<input type="password" name="pat" required autocomplete="off" spellcheck="false"></label>'+
   '<button type="submit" class="outline">验证并保存 PAT</button> <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener noreferrer">创建令牌</a></form>';
 return '<h3>GitHub 统一授权</h3>'+
   (auth.issue?'<p class="hint">'+esc(auth.issue)+'</p>':'')+
   (auth.login?'<p role="status">已连接 <strong>'+esc(auth.login)+'</strong> · '+(auth.mode==="gh"?'本机 GitHub 登录':'系统凭证库中的 PAT')+'</p>'+
     '<details><summary>更换或断开账号</summary>'+inputs+button("github-disconnect","移除 Modu 授权","","ghost",target)+
     '<p class="small">重启已运行的 MCP 服务，使更改生效。</p></details>':inputs)+
   '<form id="githubSharedForm"><h3>共用此授权的宿主</h3><div class="checks">'+rows+'</div>'+
   '<p class="hint">所选宿主通过同一账号直连 <code>https://api.githubcopilot.com/mcp/</code>。</p>'+
   (enabled&&hosts.some(rt=>!reasons.get(rt.id))?button("github-select-hosts","选择全部可用宿主","","ghost")+
    '<button type="submit" class="primary">将所选宿主加入同步</button>':'')+
   '<p class="small">同步后，宿主使用独立的 modu-github 服务。配置仅包含启动命令，Modu 运行包需保留在原位置。</p></form>';
}
async function updateGithubAuth(mode,target,trigger,field){
 if(trigger.disabled)return;
 const pat=field?.value.trim()||"";if(field)field.value="";
 if(mode==="pat"&&!pat)throw Error("请填写 GitHub PAT。");
 trigger.disabled=true;
 try{
   const reply=await nativeRequest("github-auth",mode==="pat"?{mode,pat}:{mode});
   githubPlugin.sharedAuth=reply.sharedAuth;
   if(dialog.open&&$("#panel-official"))$("#panel-official").innerHTML=githubPluginPanel(target);
 }finally{trigger.disabled=false}
}
function stageSharedGithub(form){
 const auth=githubPlugin?.sharedAuth;
 if(!auth?.login||!auth.server)throw Error("请先在 Modu 中连接 GitHub。");
 const selected=Array.from(form.querySelectorAll('input[name="sharedHost"]:checked'),el=>el.value);
 const allowed=new Set(githubSharedTargets().map(r=>r.id));
 if(!selected.length||selected.some(rt=>!allowed.has(rt)||githubSharedReason(rt)))throw Error("请选择可写入统一授权配置的桌面宿主。");
 change(s=>{
   const fresh=[];
   for(const runtime of selected){
     const old=githubBinding(runtime,legacyGithubBinding,s);
     if(old){old.config=structuredClone(auth.config);old.configFormat="bulk"}
     else fresh.push({runtime,key:"modu-github",enabled:true,config:structuredClone(auth.config)});
   }
   if(fresh.length)mergeMcpBindings(s,"modu-github",fresh);
 },"配置 GitHub 统一授权");
 finish("已加入同步。请核对并应用所选宿主的 GitHub 直连配置。");
}
function githubPluginPanel(target){
 if(!githubPlugin)return '<p class="hint">请重新运行新版 Modu 启动器后检测桌面应用。</p>';
 const routes=githubRoutes();
 if(!routes.length&&!(githubPlugin.sharedAuth&&githubSharedTargets().length))return '<p class="hint">暂无可安装 GitHub 扩展的桌面宿主。</p>';
 const rows=routes.filter(r=>r.host).map(({rt,host})=>{
   const report=inventoryReports?.get(rt.id);
   const installed=report?.rows?.some(r=>r.type==="Plugin"&&
     extensionPackageId({...r,runtime:rt.id,native:{key:r.key}})==="github");
   return '<div class="official-host"><div class="bind-row"><strong class="inline">'+rtIcon(rt)+esc(rt.name)+'</strong>'+
     '<a href="'+host.url+'" class="textbutton">'+host.link+'</a></div>'+
     (installed?'<span class="small">已检测到安装记录</span>':'')+'<p class="hint">'+host.hint+
     (rt.id==="workbuddy"?' <a href="workbuddy://plugin-market">浏览市场</a>':'')+'</p></div>';
 }).join("");
 const local=routes.filter(r=>!r.host);
 const checks=local.map(({rt})=>{
   const reason=githubMcpStatus(rt.id);
   return '<label><input type="checkbox" name="githubMcpHost" value="'+esc(rt.id)+'" '+
     (reason?'disabled':rt.id===target?'checked':'')+'>'+rtIcon(rt)+esc(rt.name)+(reason?' · '+esc(reason):'')+'</label>';
 }).join("");
 const server=githubPlugin.localServer;
 const localInfo=!Object.hasOwn(githubPlugin,"localServer")?"请重启新版启动器获取统一授权入口。":
   server?.kind==="binary"?"使用本机 GitHub MCP Server（官方 1.5.0 及以上支持 OAuth）。":
   '独立本地服务需要 <a href="https://github.com/github/github-mcp-server/releases" target="_blank" rel="noopener noreferrer">GitHub 官方程序</a>。';
 const mcp=local.length&&(!githubPlugin.sharedAuth||server?.kind==="binary")?'<form id="githubMcpForm"><h3>GitHub 官方 MCP</h3><p class="hint">'+localInfo+
   ' 各服务进程独立授权。</p><div class="checks">'+checks+'</div>'+
   (local.some(({rt})=>!githubMcpStatus(rt.id))?'<button type="submit" class="outline">将配置加入工作区</button><p class="small">随后点击「同步所有运行环境」写入所选宿主。</p>':'')+'</form>':'';
 const choices=routes.filter(t=>t.canLaunch).map(({rt})=>'<label><input type="checkbox" name="githubHost" value="'+esc(rt.id)+'" '+
   (rt.id===target?"checked":"")+'>'+esc(rt.name)+'</label>').join("");
 if(githubPlugin.sharedAuth){
   const auth=githubPlugin.sharedAuth;
   const launch=auth.mode==="pat"&&choices?'<form id="githubCredentialForm" data-shared="true"><h3>官方插件使用已保存的 PAT</h3>'+
     '<p class="hint">先完全退出目标应用。启动后，所选应用及其子进程可以读取这份 PAT。</p><div class="checks">'+choices+
     '</div><button type="submit" class="outline">用已保存的 PAT 启动</button><p role="status"></p></form>':'';
   return sharedGithubPanel(target)+(rows||mcp?'<details><summary>其他安装方式与宿主插件</summary>'+rows+launch+mcp+'</details>':'')+
     button("github-refresh","重新检测安装记录","search","outline");
 }
 return (rows?'<h3>GitHub 宿主插件</h3>'+rows:'')+mcp+button("github-refresh","重新检测安装记录","search","outline")+
  (choices?'<form id="githubCredentialForm"><h3>使用同一 GitHub 凭证</h3><p class="hint">先完全退出所选应用，再用同一个个人访问令牌（PAT）启动。令牌会提供给所选应用及其子进程。</p>'+
   '<div class="checks">'+choices+'</div><label class="field">GitHub PAT<input type="password" name="pat" autocomplete="off" spellcheck="false" '+
   (githubPlugin.hasCredential?'placeholder="留空使用启动器的 MODU_GITHUB_PAT"':'required placeholder="github_pat_… 或 ghp_…"')+'></label>'+
   '<p class="small">手动输入仅用于本次启动。以后要复用，可为 Modu 启动器设置 MODU_GITHUB_PAT。</p>'+
   '<button type="submit" class="primary">用此凭证启动所选宿主</button><p role="status" id="githubResult"></p></form>':'');
}
async function launchGithub(form){
 const hosts=Array.from(form.querySelectorAll('input[name="githubHost"]:checked'),el=>el.value);
 if(!hosts.length)throw Error("请选择要接收此 GitHub PAT 的宿主。");
 const shared=form.dataset?.shared==="true",field=form.elements.pat,pat=field?.value.trim()||"",submit=form.querySelector('[type="submit"]');
 if(!shared&&!pat&&!githubPlugin?.hasCredential)throw Error("请填写 GitHub PAT。");
 if(submit.disabled)return;
 submit.disabled=true;if(field)field.value="";
 try{
   const reply=await nativeRequest("github-launch",shared?{hosts,useShared:true}:{hosts,pat});
   const status=form.querySelector('[role="status"]');
   status.textContent=reply.results.map(r=>rtName(r.id)+(r.started?"：已请求启动":"：启动失败，请检查应用位置")).join("。");
 }finally{submit.disabled=false}
}
function addModal(chosen=""){
 const hosts=listedEnvironments();
 if(!hosts.length){
   modal("恢复工作区备份",environmentEmpty()+button("pick-json","选择备份文件","upload")+'<input hidden id="jsonFile" type="file" accept=".json,application/json">');
   return;
 }
 const target=hosts.find(r=>r.id===(chosen||runtime))?.id||hosts[0].id;
 const method=(id,label,active)=>'<button type="button" id="method-'+id+'" class="tab'+(active?' current':'')+'" data-act="add-method" data-id="'+id+'" aria-pressed="'+active+'" aria-controls="panel-'+id+'">'+label+'</button>';
 const offerOfficial=githubPlugin?githubRoutes().length>0||Boolean(githubPlugin.sharedAuth&&githubSharedTargets().length):hosts.length>0;
 modal("添加扩展",'<div class="tabrow" role="group" aria-label="添加方式">'+method("manual","手动配置 MCP",true)+method("file","从文件导入",false)+(offerOfficial?method("official","GitHub 官方扩展",false):"")+'</div>'+
  '<section id="panel-manual" aria-labelledby="method-manual">'+manualMcpForm(hosts,target)+'</section>'+
  '<section id="panel-file" aria-labelledby="method-file" hidden>'+fileImportPanel(hosts,target)+'</section>'+(offerOfficial?'<section id="panel-official" aria-labelledby="method-official" hidden>'+githubPluginPanel(chosen||runtime)+'</section>':""));
 const all=$("#importAll");
 if(all)all.indeterminate=!all.checked&&manualTarget(target);
}
function setAddMethod(method){
 for(const id of ["manual","file","official"]){
   const selected=id===method,button=$("#method-"+id);if(!button)continue;
   button.setAttribute("aria-pressed",String(selected));
   button.classList.toggle("current",selected);
   $("#panel-"+id).hidden=!selected;
 }
 $("#error").textContent="";
}
function parseJson(str){try{return JSON.parse(str.replace(/^\uFEFF/,""))}catch{throw Error("JSON 格式无效，请检查引号、逗号与括号。")}}
let pendingRestore=null;
async function importFile(file,targets,connection=null){
 if(!file)return;if(file.size>12*1024*1024)throw Error("文件过大，请选择小于 12 MB 的配置文件。");
 const rawText=await file.text(),data=parseJson(rawText);
 if(data?.format==="modu.workspace"){
 if(data.version!==1)throw Error("不支持此备份版本。");
 pendingRestore=cleanSpace(data.workspace);
 modal("恢复工作区备份",'<p class="modal-description">备份含 '+pendingRestore.entries.length+' 个扩展、'+pendingRestore.runtimes.length+' 个运行环境。恢复后将替换个人工作区中的 '+db.spaces.personal.entries.length+' 个扩展。</p><div class="modal-actions">'+button("close","取消","","ghost")+button("restore","替换并恢复","","primary")+'</div>');return;
 }
 if(!targets.length||targets.some(rt=>!manualTarget(rt)))throw Error("请选择至少一个支持 MCP 的已检测运行环境。");
 if(connection&&!targets.includes(connection.owner))throw Error("请选择用于写回原文件的环境。");
 const items=parseServers(data),imported=new Set();
 const skipped=new Set(),ownKeys=[],updatedTargets=new Set();
 change(s=>{
   for(const rt of targets){
     const reserved=inventoryReports?.get(rt)?.excludedMcp||[];
     for(const item of items){
       if(reserved.includes(item.key)){skipped.add(rtName(rt)+" · "+item.key+"（宿主保留）");continue}
       const remote=Object.hasOwn(item.config,"url")||Object.hasOwn(item.config,"serverUrl");
       if(remote){
         let endpoint;
         try{endpoint=new URL(item.config.url??item.config.serverUrl)}catch{}
         if(!endpoint||!/^https?:$/.test(endpoint.protocol)||!endpoint.hostname){
           skipped.add(rtName(rt)+" · "+item.key+"（需要完整的 HTTP 或 HTTPS 地址）");continue;
         }
         if(!bulkSyncConfig(rt,item.config)){
           skipped.add(rtName(rt)+" · "+item.key+"（远程配置不兼容）");continue;
         }
       }
       mergeDetected(s,rt,item,remote||targets.length>1||rt==="zcode"?"bulk":null);
       imported.add(item.key);updatedTargets.add(rt);
       if(rt===connection?.owner)ownKeys.push(item.key);
     }
   }
 },"从 "+file.name+" 导入 MCP 配置到 "+targets.map(rtName).join("、"),"personal");
 for(const rt of updatedTargets)attachments.delete(rt);
 if(connection&&(ownKeys.length||!items.length))attachments.set(connection.owner,{handle:connection.handle,rawText,name:file.name,keys:ownKeys});
 resetFilters();page="catalog";runtime=targets.length===1?targets[0]:"";
 const summary="已导入 "+imported.size+" 个 MCP 服务，所选环境 "+targets.length+" 个";
 finish(summary);
 if(skipped.size)modal("导入结果",'<p>'+esc(summary)+'</p><h3>已跳过</h3><ul>'+[...skipped].map(label=>'<li>'+esc(label)+'</li>').join("")+'</ul>'+button("close","完成","","primary"));
}
async function scan(files,rt){
 if(!foundEnvironment(rt))throw Error("请先检测到目标桌面环境。");
 if(!supportsDirectoryScan(rt))throw Error("该环境不支持目录扫描。请通过宿主安装扩展后重新检测。");
 const items=[];
 for(const file of files){
   const path=file.webkitRelativePath||file.name;
   const item=directoryItem(path);
   if(!item)continue;
   if(file.size>1024*1024)throw Error("插件清单过大。");
   const manifest=parseJson(await file.text());
   if(!isObject(manifest)||hostMetadata(manifest))continue;
   items.push({...item,enabledKnown:false});
 }
 if(!items.length)throw Error("此目录没有可导入的用户插件清单。请选择含 plugin.json 的插件目录。");
 change((s,d)=>{for(const item of items)mergeDetected(s,rt,item);d.active="personal"},"从目录识别 "+items.length+" 个扩展文件","personal");resetFilters();runtime=rt;page="catalog";finish("已识别 "+items.length+" 个扩展文件");
}
function download(name,data){
 const blob=new Blob([JSON.stringify(data,null,2)+"\n"],{type:"application/json"}),href=URL.createObjectURL(blob),a=document.createElement("a");a.href=href;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(href),1500)
}
function exportModal(){modal("导出配置",'<p class="hint">选择要导出的内容。文件可能包含 MCP 服务凭据，请妥善保存。</p><button class="choice" data-act="backup">'+icon("layers",22)+'<span><b>导出工作区备份</b><small>'+spaceName()+' · 全部扩展、环境、关联状态与配置</small></span></button><h3>按运行环境导出 MCP</h3>'+managedEnvironments().map(r=>'<button class="choice" data-act="mcp-export" data-id="'+esc(r.id)+'">'+rtIcon(r)+'<span><b>'+esc(r.name)+'</b><small>'+Object.keys(mcpEntries(space(),r.id)).length+' 项已启用且已配置的服务</small></span></button>').join(""))}
function mcpModal(rt){
 const active=mcpEntries(space(),rt),names=Object.keys(active),attached=attachments.get(rt);
 modal(rtName(rt)+" · MCP 配置",'<p class="hint">导出 mcpServers 格式的 JSON，包含已启用且已填写配置的服务。</p><div class="notice">'+(names.length?esc(names.join("、")):"当前没有已启用且已配置的 MCP 服务。")+'</div>'+
 (attached?'<p class="small">当前连接文件 · '+esc(attached.name)+'</p>':"")+
 '<div class="modal-actions">'+(attached?button("preview-write","预览写回","link","outline",rt):"")+
 '<button type="button" class="primary" data-act="download-mcp" data-id="'+esc(rt)+'">'+icon("download",16)+'下载 JSON</button></div>');}
function writePlan(rt,a){
 const obj=parseJson(a.rawText),before=obj.mcpServers,current=mcpEntries(space(),rt),next=new Map(Object.entries(before));
 const reserved=new Set(inventoryReports?.get(rt)?.excludedMcp||[]),managed=new Set(a.keys),keys=[];
 for(const k of managed)if(!reserved.has(k)&&!hostMcp(before[k]))next.delete(k);
 for(const [k,v] of Object.entries(current)){
   // Entries skipped during import stay outside the write-back set, even on name collisions.
   if(reserved.has(k)||hostMcp(before[k])||(Object.hasOwn(before,k)&&!managed.has(k)))continue;
   keys.push(k);
   const mapped=Object.hasOwn(before,k)&&isObject(before[k])?bulkSyncConfig(rt,before[k]):null;
   next.set(k,mapped&&!mapped.portableInput&&nativeValue({config:mapped.config})===nativeValue({config:v})?before[k]:v);
 }
 const after=Object.fromEntries(next),added=[],changed=[],removed=[];
 for(const k of Object.keys(after)){if(!Object.hasOwn(before,k))added.push(k);else if(JSON.stringify(before[k])!==JSON.stringify(after[k]))changed.push(k)}
 for(const k of Object.keys(before))if(!Object.hasOwn(after,k))removed.push(k);
 return {added,changed,removed,text:JSON.stringify({...obj,mcpServers:after},null,2)+"\n",keys};
}
function previewWrite(rt){
 const a=attachments.get(rt);if(!a)throw Error("请在「添加扩展」中选择「从文件导入」，重新连接原始文件。");const p=writePlan(rt,a),diff=[["新增",p.added],["修改",p.changed],["移除",p.removed]].filter(([,v])=>v.length);
 modal("写回 "+a.name,'<p class="hint">将更新所选文件的 mcpServers。停用的服务会从文件中移除，其配置保留在工作区。</p>'+
 (diff.length?diff.map(([k,v])=>'<p class="notice">'+k+' '+v.length+' 项 · '+esc(v.join("、"))+'</p>').join(""):'<p class="notice">所选文件与当前工作区一致。</p>')+
 '<div class="modal-actions">'+button("close","关闭","","ghost")+(diff.length?button("write","确认写回","check","primary",rt):"")+'</div>');}
async function applyFile(rt){
 const a=attachments.get(rt);if(!a)throw Error("连接已失效，请重新连接文件。");const plan=writePlan(rt,a);
 const writer=await a.handle.createWritable();
 try{if((await (await a.handle.getFile()).text())!==a.rawText)throw Error("原文件已被其他程序修改。请重新导入后核对变更。");
 await writer.write(plan.text);await writer.close()}catch(err){try{await writer.abort()}catch{}throw err}
 a.rawText=plan.text;a.keys=plan.keys;
 change(()=>{},"写回 MCP 配置 "+a.name);finish("已写回 "+a.name);
}


async function action(el){
 const act=el.dataset.act,id=el.dataset.id,rt=el.dataset.rt||"";
 switch(act){
 case "detect":await detectEnvironments();break;
 case "sync-all":await runSync();break;
 case "preview":await runSync(false,sharedPreferences().mcp===true);break;
 case "sync-apply":await runSync(true);break;
 case "sync-launcher":downloadLauncher();break;
 case "sync-adopt":await adoptNativeChanges();break;
 case "mobile":document.body.classList.add("nav-open");break;
 case "nav":navPage(id);break;
 case "scope":navPage("catalog",id);break;
 case "close":dialog.close();break;
 case "reset":resetFilters();render();break;
 case "view":view=id;try{localStorage.setItem("modu.layout",view)}catch{}render();break;
 case "type":if(id)kind=id;else resetFilters();render();break;
 case "add":addModal(id);break;
 case "add-method":setAddMethod(id);break;
 case "github-use-account":await updateGithubAuth("gh",id,el);break;
 case "github-disconnect":await updateGithubAuth("disconnect",id,el);break;
 case "github-select-hosts":
   for(const input of el.form.querySelectorAll('input[name="sharedHost"]:not(:disabled)'))input.checked=true;
   break;
 case "github-refresh":
   el.disabled=true;
   try{await detectEnvironments();if(detectionError)throw Error(detectionError);if(dialog.open&&$("#method-official")){addModal();if($("#method-official"))setAddMethod("official")}}
   finally{el.disabled=false}break;
 case "edit":editModal(entry(id));break;
 case "detail":details(id,rt,el.dataset.anchor);break;
 case "connect-github":addModal(id);if($("#method-official"))setAddMethod("official");break;
 case "configure-service":{
   const e=entry(id);if(!e||!manualTarget(rt))break;
   addModal(rt);
   const keyInput=$("#manualMcpForm input[name=key]");
   if(keyInput)keyInput.value=e.bindings.find(b=>b.key)?.key||e.name;
   break}
 case "refresh-detail":
   el.disabled=true;
   try{await detectEnvironments();if(!detectionError&&entry(id)&&bindingsFor(entry(id),"").length)details(id);else dialog.close()}
   finally{el.disabled=false}break;
 case "config":configModal(id,rt);break;
 case "detach":{
 const e=entry(id);modal("移除 MCP 配置",'<p class="modal-description">从工作区移除 '+esc(e.name)+' 在 '+esc(rtName(rt))+' 的服务键及配置。保留该扩展记录。</p><div class="modal-actions">'+button("detail","取消","","ghost",id)+'<button class="primary" data-act="detach-ok" data-id="'+esc(id)+'" data-rt="'+esc(rt)+'">确认移除</button></div>');break}
 case "detach-ok":change(s=>{const b=s.entries.find(e=>e.id===id).bindings.find(b=>b.runtime===rt);if(b.native)throw Error("请通过停用并同步移除宿主配置。");delete b.key;delete b.config;delete b.configFormat},"移除 "+entry(id).name+" 的 MCP 配置");details(id,rt,rt);render();break;
 case "remove":modal("移除扩展",'<p class="modal-description">将从当前工作区移除「'+esc(entry(id).name)+'」及其关联配置。不会卸载宿主中的扩展。下次检测时，仍已安装的扩展会重新出现。</p><div class="modal-actions">'+button("detail","取消","","ghost",id)+button("remove-ok","确认移除","trash","primary",id)+'</div>');break;
 case "remove-ok":{const name=entry(id).name;change(s=>{s.entries=s.entries.filter(e=>e.id!==id)},"移除扩展 "+name);finish("已移除 "+name);break}
 case "toggle":{const e=entry(id),bs=bindingsFor(e,rt);if(!bs.length||(e.type==="Plugin"&&bs.some(b=>b.native||b.path)))break;const next=!bs.every(b=>b.enabled);
 change(s=>{const x=s.entries.find(e=>e.id===id);for(const b of bindingsFor(x,rt))b.enabled=next},(next?"启用 ":"停用 ")+e.name+" · "+(rt?rtName(rt):"已检测到的关联环境"));
 render();if(dialog.open)details(id,rt,rt);else toast("已"+(next?"启用 ":"停用 ")+e.name);break}
 case "pick-json":await chooseImportFile();break;
 case "pick-dir":$("#dirFiles").click();break;
 case "restore":{const imported=pendingRestore;if(!imported)throw Error("请重新选择备份。");change((s,d)=>{d.spaces.personal=imported;d.active="personal"},"恢复工作区备份","personal");pendingRestore=null;attachments.clear();page="catalog";resetFilters();finish("工作区已恢复");break}
 case "export":exportModal();break;
 case "backup":download("modu-"+db.active+"-workspace.json",{format:"modu.workspace",version:1,workspace:space()});dialog.close();toast("已生成工作区备份");break;
 case "mcp-export":mcpModal(id);break;
 case "download-mcp":download("modu-mcp-"+id+".json",{mcpServers:mcpEntries(space(),id)});dialog.close();toast("已导出 MCP 配置");break;
 case "preview-write":previewWrite(id);break;
 case "write":el.disabled=true;try{await applyFile(id)}finally{el.disabled=false}break;
 }
}
document.addEventListener("click",e=>{const el=e.target.closest("[data-act]");if(el){action(el).catch(problem);return}if(e.target===$("#shade"))document.body.classList.remove("nav-open");if(e.target===dialog){const b=dialog.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)dialog.close()}});
document.addEventListener("input",e=>{if(e.target.id==="search"){query=e.target.value;results()}});
document.addEventListener("change",async e=>{try{
 if(e.target.id==="manualTransport")switchManualTransport(e.target.form);
 if(e.target.id==="syncQuick"){localStorage.setItem("modu.quick-sync.v1",e.target.checked?"yes":"no");return}
 if(e.target.id==="syncShare"){await runSync(false,e.target.checked);return}
 if(e.target.name==="importTarget"||["importAll","linkImport"].includes(e.target.id))updateImportControls(e.target);
 if(e.target.id==="runtimeFilter"){runtime=e.target.value;kind="";render()}
 if(e.target.id==="statusFilter"){status=e.target.value;render()}
 if(e.target.id==="jsonFile")await importFile(e.target.files[0],importTargets());
 if(e.target.id==="dirFiles"&&e.target.files.length){
   const targets=importTargets();
   if(targets.length!==1)throw Error("请选择插件目录所属的一个运行环境。");
   await scan(e.target.files,targets[0]);
 }
 }catch(err){problem(err)}finally{if(e.target.type==="file")e.target.value=""}});
document.addEventListener("submit",e=>{
 e.preventDefault();const form=e.target;
 try{
 if(form.id==="githubCredentialForm"){launchGithub(form).catch(problem);return}
 if(form.id==="githubAuthForm"){updateGithubAuth("pat",form.dataset.target,form.querySelector('[type="submit"]'),form.elements.pat).catch(problem);return}
 if(form.id==="githubSharedForm"){stageSharedGithub(form);return}
 if(form.id==="githubMcpForm"){stageGithubMcp(form);return}
 if(form.id==="manualMcpForm")saveManualMcp(form);
 if(form.id==="editForm")saveEdit(form);
 if(form.id==="configForm"){
 const {id,rt}=form.dataset,fields=new FormData(form),config=parseJson(fields.get("json")),keyName=fields.get("key").trim();
 const current=entry(id)?.bindings.find(b=>b.runtime===rt);
 if(!current||current.native&&keyName!==current.native.key)throw Error("无法修改原生服务键名。");
 if(hostMcp(config)||inventoryReports?.get(rt)?.excludedMcp?.includes(keyName))throw Error("此配置由宿主管理。");
 if(!isObject(config)||!keyName)throw Error("请输入服务键名及 JSON 对象配置。");
 if(space().entries.some(e=>e.id!==id&&e.bindings.some(b=>b.runtime===rt&&b.key===keyName)))throw Error("当前环境已使用此键名。");
 change(s=>{const b=s.entries.find(x=>x.id===id).bindings.find(x=>x.runtime===rt);b.key=keyName;b.config=config},"编辑 "+entry(id).name+" 的 MCP 配置");details(id,rt,rt);render();
 }
 }catch(err){problem(err)}
});
document.addEventListener("keydown",e=>{if(e.key==="Escape")document.body.classList.remove("nav-open");if(e.key==="/"&&!dialog.open&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!["INPUT","TEXTAREA","SELECT"].includes(document.activeElement.tagName)&&$("#search")){e.preventDefault();$("#search").focus()}});
dialog.addEventListener("close",()=>{if(!dialog.open)pendingRestore=null});
render();
if(nativeToken)void detectEnvironments();
