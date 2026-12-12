"use strict";

// The catalog is a projection. Missing cells never create bindings or sync targets.
function hostLabel(r){
 return r.id==="deepseek"?"DeepSeek":r.name.replace(/ (Desktop|App)$/,"");
}
function coverageRows(){
 const groups=[],byService=new Map();
 for(const e of visibleEntries()){
   const identity=extensionIdentity(e),key=identity.service&&e.type+"/"+identity.service;
   const bindings=bindingsFor(e,"");
   let group=key&&byService.get(key);
   // Never fold multiple installations in the same host into a single cell.
   if(!group||bindings.some(b=>group.owners.has(b.runtime))){
     group={e,identity,owners:new Map(),entries:[]};
     groups.push(group);
     if(key&&!byService.has(key))byService.set(key,group);
   }
   group.entries.push(e);
   for(const b of bindings)group.owners.set(b.runtime,{e,b});
 }
 const hosts=listedEnvironments();
 return groups.map(group=>{
   const cells=hosts.map(host=>hostCell(group,host));
   return {...group,cells,installed:cells.filter(c=>c.installed).length};
 });
}
function claudeAccountLink(){
 return '<a class="offer-link" href="https://claude.ai/customize" target="_blank" rel="noopener noreferrer">在 Claude 核对'+icon("external",13)+'</a>';
}
function coverageNote(groups){
 if(!groups.some(g=>g.cells.some(c=>c.account)))return "";
 return '<div class="scope-note">'+rtIcon(desktopPresets.get("claude-desktop"))+
   '<span>Claude 插件跟随登录账号，本机只能核对 MCP 配置。<b>待核对</b>不计入未安装。</span>'+claudeAccountLink()+'</div>';
}
function hostCell(group,host){
 const rt=host.id,{e,b}=group.owners.get(rt)||{e:group.e};
 const report=inventoryReports?.get(rt),plugin=e.type==="Plugin";
 const row=b&&report?.rows?.find(x=>x.type===e.type&&
   (b.native?x.key===b.native.key:plugin?b.path&&x.path===b.path:b.key&&x.key===b.key));
 const pending=!plugin&&b?.config&&(b.native?nativeValue(b)!==b.native.base:b.enabled);
 const result={host,e,b,installed:false,enabled:null,pending:!!pending};
 if(row&&!hostItem(row)){
   const enabled=row.enabledKnown===false||typeof row.enabled!=="boolean"||legacyLauncher&&plugin&&row.enabledKnown===undefined?null:row.enabled;
   const label=plugin?"已安装":"已配置";
   const detail=enabled===null?"启用状态待确认":enabled?"已启用":"已停用";
   return {...result,installed:true,enabled,label,state:enabled===false?"disabled":"installed",
     note:detail+(pending?" · 有修改待同步":"")};
 }
 const complete=inventoryComplete(rt)&&report.status==="ready";
 const reserved=plugin?report?.excluded?.some(path=>path.split(/[\\/]/).includes(e.name)):
   report?.excludedMcp?.some(key=>group.entries.some(x=>x.name===key||x.bindings.some(i=>i.key===key)));
 const canRead=complete&&!reserved&&(plugin?report.pluginInventory===true:!!report.format);
 let cell;
 if(pending)cell={state:"pending",label:"待同步",note:"仅保存在工作区，尚未写入宿主。"};
 else if(plugin&&rt==="claude-desktop"&&!canRead&&!reserved){
   cell={state:"unknown",account:true,label:"待核对",note:"Claude 插件保存在登录账号中，本地缓存不能确认当前安装状态。"};
 }
 else if(!canRead)cell={state:"unknown",label:"无法确认",note:reserved?"此项由宿主管理。":
   !complete?"本次未取得完整清单，请重新检测。":plugin?"只能读取此宿主的 MCP 配置，请在宿主内核对插件。":"暂时无法核对本机配置。"};
 else cell={state:"missing",label:plugin?"未安装":"未配置",note:plugin?"未在该宿主的用户插件清单中找到。":"未在该宿主的 MCP 配置中找到。"};
 if(b?.path&&!b.native&&!row)cell={state:"unknown",label:"无法确认",note:"已导入目录记录，安装及启用状态待确认。"};
 if(!reserved&&!pending&&!b?.config)cell.offer=officialOffer(e,rt);
 return {...result,...cell};
}
function cellLabel(c){
 const mark=c.state==="installed"?icon("check",14):c.state==="disabled"?'<i aria-hidden="true">Ⅱ</i>':c.state==="pending"?icon("sync",12):"";
 return '<span class="availability '+c.state+(c.account?" account-check":"")+'">'+mark+c.label+(c.pending&&c.installed?'<i class="pending-mark" aria-hidden="true"></i>':"")+'</span>';
}
function cellButton(c,card=false){
 const hint=c.host.name+" · "+c.label+" · "+c.note+(c.offer?" 可查看官方安装入口。":"");
 return '<button type="button" class="host-cell'+(card?" card-cell":"")+'" data-act="detail" data-id="'+esc(c.e.id)+'" data-rt="'+esc(c.host.id)+'" data-state="'+c.state+'" title="'+esc(hint)+'" aria-label="'+esc(hint)+'">'+
   (card?rtIcon(c.host)+'<span class="host-text">'+esc(hostLabel(c.host))+'</span>':"")+cellLabel(c)+'</button>';
}
function matchCoverage(group){
 const scoped=group.cells.filter(c=>!runtime||c.host.id===runtime);
 const q=query.trim().toLocaleLowerCase();
 if(kind&&group.e.type!==kind)return false;
 if(q&&![group.identity.name,group.identity.description,group.e.type,typeLabels[group.e.type],
    ...group.entries.flatMap(e=>[e.name,e.description]),...group.cells.filter(c=>c.b).map(c=>c.host.name)]
    .join(" ").toLocaleLowerCase().includes(q))return false;
 if(status==="missing")return scoped.some(c=>c.state==="missing");
 if(status==="unknown")return scoped.some(c=>c.state==="unknown");
 if(status==="pending")return scoped.some(c=>c.pending);
 if(status==="installed")return scoped.some(c=>c.installed);
 if(status==="on")return scoped.some(c=>c.enabled===true);
 if(status==="off")return scoped.some(c=>c.enabled===false);
 return scoped.some(c=>c.b);
}
function coverageLine(group){
 const {e,identity,installed,cells}=group;
 const label=e.type==="Plugin"?"已安装":"已配置";
 return '<div class="extension-title">'+rowArt(e,20,identity)+'<div>'+titleBtn(e,identity)+
   '<small>'+esc(typeLabels[e.type])+' · '+label+' '+installed+'/'+cells.length+'</small></div></div>';
}
function coverageMatrix(groups,hosts){
 const head=hosts.map(h=>'<th scope="col" title="'+esc(h.name)+'"><div>'+rtIcon(h)+'<span>'+esc(hostLabel(h))+'</span></div></th>').join("");
 const body=groups.map(g=>'<tr><th scope="row">'+coverageLine(g)+'</th>'+
    g.cells.map(c=>'<td>'+cellButton(c)+'</td>').join("")+'<td>'+smallBtn("detail","管理 "+g.identity.name,"dots",g.e.id)+'</td></tr>').join("");
 return '<div class="table-wrap matrix" tabindex="0" role="region" aria-label="各桌面宿主的安装状态"><table><thead><tr><th scope="col">扩展名称</th>'+
   head+'<th scope="col">管理</th></tr></thead><tbody>'+body+'</tbody></table></div>';
}
function coverageCards(groups){
 return '<div class="cards coverage-cards">'+groups.map(g=>'<article class="card"><div class="card-heading">'+coverageLine(g)+
   smallBtn("detail","管理 "+g.identity.name,"dots",g.e.id)+'</div><div class="card-hosts">'+g.cells.map(c=>cellButton(c,true)).join("")+'</div></article>').join("")+'</div>';
}
function hostAction(c){
 const rt=c.host.id,offer=c.offer;
 if(c.account&&!offer)return claudeAccountLink();
 if(offer){
   if(offer.action==="github")return button("connect-github",offer.label,"github","outline",rt);
   return '<a class="offer-link" target="_blank" rel="noopener noreferrer" href="'+esc(offer.url)+'">'+esc(offer.label)+icon("external",14)+'</a>';
 }
 if(c.e.type==="MCP"&&c.b)return '<button class="textbutton" data-act="config" data-id="'+esc(c.e.id)+'" data-rt="'+esc(rt)+'">'+icon("file",14)+(c.b.config?"编辑配置":"设置配置")+'</button>';
 if(c.e.type==="MCP"&&c.state==="missing"&&manualTarget(rt))return '<button class="outline" data-act="configure-service" data-id="'+esc(c.e.id)+'" data-rt="'+esc(rt)+'">配置 MCP</button>';
 return "";
}
function hostDetail(c,selected){
 const {e,b,host}=c,rt=host.id;
 const action=hostAction(c),toggle=b&&e.type==="MCP"&&b.config?toggleHtml(e,[b],rt):"";
 return '<div class="host-detail'+(selected===rt?" selected":"")+'"><div class="host-detail-top">'+rtIcon(host)+'<strong>'+esc(host.name)+'</strong>'+cellLabel(c)+'</div>'+
  '<div class="host-detail-bottom"><small>'+esc([c.note,c.offer?.hint].filter(Boolean).join(" "))+'</small>'+toggle+(c.account&&c.offer?claudeAccountLink():"")+action+'</div>'+
  (b?.path?'<details><summary>查看路径</summary><code>'+esc(b.path)+'</code></details>':"")+'</div>';
}
