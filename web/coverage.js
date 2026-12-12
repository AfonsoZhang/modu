"use strict";

// The catalog is a projection. Missing cells never create bindings or sync targets.
function hostLabel(r){
 return r.id==="deepseek"?"DeepSeek":r.name.replace(/ (Desktop|App)$/,"");
}
function coverageKey(e,b,service){
 if(service)return JSON.stringify([e.type,service]);
 // Compare the service key and the transport, including command arguments.
 // Never put the resulting private lookup key into the DOM or the workspace.
 if(e.type==="MCP"&&b.key&&b.config){
   const c=b.config,url=c.url||c.serverUrl;
   if(!c.command&&typeof url==="string"&&url)return JSON.stringify(["url",b.key,url]);
   const argv=Array.isArray(c.command)?c.command:[c.command,...(Array.isArray(c.args)?c.args:[])];
   if(!url&&argv[0]&&argv.every(a=>typeof a==="string"))return JSON.stringify(["stdio",b.key,c.cwd,argv]);
 }
 // No known marketplace or comparable transport. Keep the source distinct.
 return JSON.stringify(["source",e.id,b.runtime]);
}
function coverageRows(){
 const groups=[],byKey=new Map(),observed=new Map(),services=new Set();
 for(const [rt,report] of inventoryReports||[]){
   for(const row of report.rows||[]){
     if(!hostItem(row))observed.set(syncKey(rt,row.type,row.key),row);
   }
 }
 for(const original of visibleEntries())for(const b of bindingsFor(original,"")){
   const rt=b.runtime,type=original.type;
   const row=observed.get(syncKey(rt,type,b.native?.key??(type==="MCP"?b.key:b.path)));
   // A local edit and the installed service can have the same key but different
   // identities. Use the scanned row for identification and b only for edits.
   const source=row?{...row,runtime:rt,native:{key:row.key}}:{...b,native:undefined};
   const e={...original,bindings:[source]};
   const identity=extensionIdentity(e),key=coverageKey(e,source,identity.service);
   const matching=byKey.get(key)||[];
   let group=matching.find(g=>!g.owners.has(rt));
   if(!group){
     group={e,identity,owners:new Map(),entries:[],anchor:rt};
     groups.push(group);matching.push(group);byKey.set(key,matching);
   }
   group.entries.push(e);
   group.owners.set(rt,{e,b,row});
   if(row&&identity.service)services.add(syncKey(rt,type,identity.service));
 }
 const hosts=listedEnvironments();
 return groups.map(group=>{
   const cells=hosts.map(host=>hostCell(group,host,services));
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
function hostCell(group,host,services){
 const rt=host.id,{e,b,row}=group.owners.get(rt)||{e:group.e};
 const report=inventoryReports?.get(rt),plugin=e.type==="Plugin";
 const other=plugin?"MCP":"Plugin",id=group.identity.service;
 const alternative=!row&&id&&services.has(syncKey(rt,other,id))?other:"";
 const pending=!plugin&&b?.config&&(b.native?nativeValue(b)!==b.native.base:b.enabled);
 const result={host,e,b,row,anchor:b?rt:group.anchor,service:row?id:"",alternative,installed:false,enabled:null,pending:!!pending};
 if(row){
   const enabled=row.enabledKnown===false||typeof row.enabled!=="boolean"||legacyLauncher&&plugin&&row.enabledKnown===undefined?null:row.enabled;
   const label=plugin?"已安装":"已配置";
   const detail=enabled===null?"启用状态待确认":enabled?"已启用":"已停用";
   return {...result,installed:true,enabled,label,state:enabled===false?"disabled":"installed",
     note:detail+(pending?" · 有修改待同步":"")};
 }
 const complete=inventoryComplete(rt)&&report.status==="ready";
 const reserved=plugin?report?.excluded?.some(path=>[e.name,id,id==="google-drive"?"gdrive":""].some(name=>
   name&&path.split(/[\\/]/).some(part=>part===name||part.startsWith(name+"@")))):
   report?.excludedMcp?.some(key=>group.entries.some(x=>x.name===key||x.bindings.some(i=>i.key===key)));
 const oldCodex=plugin&&rt==="codex"&&report?.pluginInventory===true&&!report.remotePluginInventory;
 const canRead=complete&&!reserved&&!oldCodex&&(plugin?report.pluginInventory===true:!!report.format);
 let cell;
 if(pending)cell={state:"pending",label:"待同步",note:"仅保存在工作区，尚未写入宿主。"};
 else if(plugin&&rt==="claude-desktop"&&!canRead&&!reserved){
   cell={state:"unknown",account:true,label:"待核对",note:"Claude 插件保存在登录账号中，本地缓存不能确认当前安装状态。"};
 }
 else if(oldCodex)cell={state:"unknown",label:"待核对",note:"请重启新版启动器来核对 Codex 远程插件。"};
 else if(!canRead)cell={state:"unknown",label:"无法确认",note:reserved?"此项由宿主管理。":
   !complete?"本次未取得完整清单，请重新检测。":plugin?"只能读取此宿主的 MCP 配置，请在宿主内核对插件。":"暂时无法核对本机配置。"};
 else cell={state:"missing",label:plugin?"未安装":"未配置",note:plugin?"未在该宿主的用户插件清单中找到。":"未在该宿主的 MCP 配置中找到。"};
 if(b?.path&&!b.native&&!row)cell={state:"unknown",label:"无法确认",note:"已导入目录记录，安装及启用状态待确认。"};
 if(alternative)cell.note+=alternative==="Plugin"?" 已有同款宿主插件。":" 已配置同款独立 MCP。";
 if(!reserved&&!pending&&!b?.config&&(!alternative||id==="github"))cell.offer=officialOffer(e,rt);
 return {...result,...cell};
}
function cellLabel(c){
 const mark=c.state==="installed"?icon("check",14):c.state==="disabled"?'<i aria-hidden="true">Ⅱ</i>':c.state==="pending"?icon("sync",12):"";
 return '<span class="availability '+c.state+(c.account?" account-check":"")+'">'+mark+c.label+(c.pending&&c.installed?'<i class="pending-mark" aria-hidden="true"></i>':"")+'</span>';
}
function cellButton(c,card=false){
 const hint=c.host.name+" · "+c.label+" · "+c.note+(c.offer?" 可查看官方安装入口。":"");
 return '<button type="button" class="host-cell'+(card?" card-cell":"")+'" data-act="detail" data-id="'+esc(c.e.id)+'" data-anchor="'+esc(c.anchor)+'" data-rt="'+esc(c.host.id)+'" data-state="'+c.state+'" title="'+esc(hint)+'" aria-label="'+esc(hint)+'">'+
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
 return '<div class="extension-title">'+rowArt(e,20,identity)+'<div>'+titleBtn(e,identity,group.anchor)+
   '<small>'+esc(typeLabels[e.type])+' · '+label+' '+installed+'/'+cells.length+'</small></div></div>';
}
function coverageMatrix(groups,hosts){
 const head=hosts.map(h=>'<th scope="col" title="'+esc(h.name)+'"><div>'+rtIcon(h)+'<span>'+esc(hostLabel(h))+'</span></div></th>').join("");
 const body=groups.map(g=>'<tr><th scope="row">'+coverageLine(g)+'</th>'+
    g.cells.map(c=>'<td>'+cellButton(c)+'</td>').join("")+'<td>'+smallBtn("detail","管理 "+g.identity.name,"dots",g.e.id,"",g.anchor)+'</td></tr>').join("");
 return '<div class="table-wrap matrix" tabindex="0" role="region" aria-label="各桌面宿主的安装状态"><table><thead><tr><th scope="col">扩展名称</th>'+
   head+'<th scope="col">管理</th></tr></thead><tbody>'+body+'</tbody></table></div>';
}
function coverageCards(groups){
 return '<div class="cards coverage-cards">'+groups.map(g=>'<article class="card"><div class="card-heading">'+coverageLine(g)+
   smallBtn("detail","管理 "+g.identity.name,"dots",g.e.id,"",g.anchor)+'</div><div class="card-hosts">'+g.cells.map(c=>cellButton(c,true)).join("")+'</div></article>').join("")+'</div>';
}
function hostAction(c){
 const rt=c.host.id,offer=c.offer;
 if(c.account&&!offer)return claudeAccountLink();
 if(offer){
   if(offer.action==="github")return button("connect-github",offer.label,"github","outline",rt);
   return '<a class="offer-link" target="_blank" rel="noopener noreferrer" href="'+esc(offer.url)+'">'+esc(offer.label)+icon("external",14)+'</a>';
 }
 if(c.e.type==="MCP"&&c.b)return '<button class="textbutton" data-act="config" data-id="'+esc(c.e.id)+'" data-rt="'+esc(rt)+'">'+icon("file",14)+(c.b.config?"编辑配置":"设置配置")+'</button>';
 if(!c.alternative&&c.e.type==="MCP"&&c.state==="missing"&&manualTarget(rt))return '<button class="outline" data-act="configure-service" data-id="'+esc(c.e.id)+'" data-rt="'+esc(rt)+'">配置 MCP</button>';
 return "";
}
function detectionEvidence(c){
 const row=c.row;
 if(!row)return "";
 if(row.type==="MCP")return "本机 MCP 配置";
 if(c.host.id==="codex")return row.sourceMarket==="openai-curated-remote"?"远程安装标记与版本清单匹配":"本机插件注册项与安装清单匹配";
 if(c.host.id==="workbuddy")return row.accountOverride?"账号开关与全局设置不一致":"用户安装记录与插件清单匹配";
 if(c.host.id==="antigravity")return row.sourceMarket?"插件清单与市场来源匹配":"本地插件清单";
 return "本机安装记录";
}
function hostDetail(c,selected){
 const {e,b,host}=c,rt=host.id;
 const action=hostAction(c),toggle=b&&e.type==="MCP"&&b.config?toggleHtml(e,[b],rt):"";
 return '<div class="host-detail'+(selected===rt?" selected":"")+'"><div class="host-detail-top">'+rtIcon(host)+'<strong>'+esc(host.name)+'</strong>'+cellLabel(c)+'</div>'+
  '<div class="host-detail-bottom"><small>'+esc([detectionEvidence(c),c.note,c.offer?.hint].filter(Boolean).join(" · "))+'</small>'+toggle+(c.account&&c.offer?claudeAccountLink():"")+action+'</div>'+
  (b?.path?'<details><summary>插件标识</summary><code>'+esc(b.path)+'</code></details>':"")+'</div>';
}
