const {readFileSync}=require("node:fs"),vm=require("node:vm"),{webcrypto}=require("node:crypto"),assert=require("node:assert/strict"),path=require("node:path");
const frames=new Map(),data=new Map(),listeners={};
function node(k){if(!frames.has(k))frames.set(k,{innerHTML:"",classList:{add(){},remove(){}},addEventListener(){},setAttribute(){},showModal(){this.open=true},close(){this.open=false}});return frames.get(k)}
let report;const calls=[];
const c=vm.createContext({structuredClone,crypto:webcrypto,console,setTimeout,clearTimeout,document:{body:node("body"),querySelector:node,addEventListener:(k,cb)=>listeners[k]=cb},localStorage:{getItem:k=>data.get(k)||null,setItem:(k,v)=>data.set(k,v)},window:{addEventListener(){},scrollTo(){}},fetch:async(url,init)=>{calls.push([url,JSON.parse(init.body)]);return {ok:true,json:async()=>({scope:"desktop",...structuredClone(report)})}}});
const run=js=>vm.runInContext(js,c);
const html=readFileSync(path.join(__dirname,"../dist/Modu.html"),"utf8");
const script=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];run(script);
(async()=>{
assert.match(node("#main").innerHTML,/同步所有运行环境/);
assert.match(run("stats()"),/扩展总数<\/small><strong>—/);
assert.doesNotMatch(node("#side").innerHTML,/nav-count/);
assert.doesNotMatch(node("#results").innerHTML,/共 0 个扩展/);
assert.match(node("#main").innerHTML,/恢复工作区备份/);
await run('action({dataset:{act:"add"}})');
assert.match(node("#dialog").innerHTML,/选择备份文件/);
assert.doesNotMatch(node("#dialog").innerHTML,/editForm|add-method/);
await run("runSync()");assert.match(node("#dialog").innerHTML,/下载本机启动器/);
await run('action({dataset:{act:"detect"}})');assert.match(node("#dialog").innerHTML,/Start-Modu.cmd/);
assert.equal(calls.length,0);
run('nativeToken="test"');
const row={type:"MCP",name:"filesystem",key:"filesystem",enabled:true,config:{command:"node"},rev:"first"};
const runtime={id:"workbuddy",name:"WorkBuddy",platform:"desktop",status:"ready",issues:[],rows:[row],format:"json"};
report={token:"first-token",actions:[],issues:[],runtimes:[runtime]};
await run("runSync()");assert.equal(run("db.active"),"personal");assert.equal(run("space().entries.length"),1);assert.doesNotMatch(node("#dialog").innerHTML,/syncSkills|Skill 包/);
assert.equal(run("space().entries[0].bindings[0].native.rev"),"first");
run('change(s=>{s.entries[0].bindings[0].enabled=false},"testing")');
report={...report,actions:[{rt:"workbuddy",type:"MCP",key:"filesystem",verb:"停用"}]};
await run("runSync()");assert.equal(calls.at(-1)[1].edits[0].rev,"first");assert.equal(calls.at(-1)[1].blocked.length,1);assert.equal(run("space().entries[0].bindings[0].enabled"),false);assert.match(node("#dialog").innerHTML,/应用全部 1/);
report={done:[{rt:"workbuddy",type:"MCP",key:"filesystem"}],runtimes:[{...runtime,rows:[]}],issues:[]};
await run("runSync(true)");assert.equal(calls.at(-1)[0],"/api/apply");assert.equal(run("space().entries[0].bindings[0].native.rev"),"absent");
run('change(s=>{s.entries[0].bindings[0].enabled=true},"testing")');report={token:"second",actions:[],issues:[],runtimes:[{...runtime,rows:[]}]};await run("runSync(false,true)");
assert.equal(calls.at(-1)[1].edits[0].rev,"absent");assert.equal(calls.at(-1)[1].skills,undefined);await run("runSync()");assert.equal(calls.at(-1)[1].share,true);
report={...report,runtimes:[{...runtime,rows:[{...row,rev:"remote2",config:{command:"changed"}}]}],issues:[{rt:"workbuddy",key:"filesystem",text:"本机与工作区同时发生变化"}]};await run("runSync()");assert.equal(run("space().entries[0].bindings[0].config.command"),"node");assert.match(node("#dialog").innerHTML,/采用本机版本/);await run("adoptNativeChanges()");assert.equal(run("space().entries[0].bindings[0].config.command"),"changed");
assert.equal(run('unpack(localStorage.getItem(key)).spaces.personal.entries[0].bindings[0].native.rev'),"remote2");
run('localStorage.setItem("modu.quick-sync.v1","yes");change(s=>{s.entries[0].bindings[0].enabled=false},"local")');
const start=calls.length;
c.fetch=async (url,init)=>{calls.push([url,JSON.parse(init.body)]);return {ok:true,json:async()=>url.endsWith("/plan")?{scope:"desktop",token:"fast",runtimes:[{...runtime,rows:[{...row,rev:"remote2",config:{command:"changed"}}]}],issues:[],actions:[{rt:"workbuddy",key:"filesystem",type:"MCP",verb:"停用"}]}:{scope:"desktop",runtimes:[{...runtime,rows:[]}],done:[{rt:"workbuddy",key:"filesystem",type:"MCP"}],issues:[]}}};
await run("runSync()");assert.deepEqual(calls.slice(start).map(x=>x[0]),["/api/plan","/api/apply"]);assert.equal(run("space().entries[0].bindings[0].native.rev"),"absent");
const before=calls.length;
c.fetch=async(url)=>{calls.push([url]);return {ok:true,json:async()=>({token:"stale",runtimes:[{id:"vscode"}],actions:[{}]})}};
await run("runSync()");
assert.deepEqual(calls.slice(before).map(x=>x[0]),["/api/plan"]);
assert.match(node("#dialog").innerHTML,/新版|本版启动器/);
// A fresh page, opened by the launcher, must detect automatically with no sync or workspace write.
const bootData=new Map([["modu.quick-sync.v1","yes"]]),bootCalls=[];
const oldPersonal={runtimes:[{id:"workbuddy",name:"WorkBuddy"}],entries:[{id:"keep",name:"Personal",type:"MCP",bindings:[{runtime:"workbuddy",enabled:true}]}],log:[]};
oldPersonal.entries.push({id:"archived",name:"Old Skill",type:"Skill",bindings:[{runtime:"workbuddy",enabled:true}]});
const storageKey="modu.workspace.extensions.v2";
bootData.set("modu.distribution.v1",JSON.stringify({skills:true}));
bootData.set("modu.workspace.desktop.v1",JSON.stringify({schema:1,active:"demo",spaces:{demo:{entries:["obsolete"]},personal:oldPersonal}}));
const boot=vm.createContext({...c,document:c.document,location:{protocol:"http:",hostname:"127.0.0.1",hash:"#modu=test",pathname:"/"},URLSearchParams,
  history:{replaceState(){}},sessionStorage:{getItem(){},setItem(){}},localStorage:{getItem:k=>bootData.get(k)??null,setItem:(k,v)=>bootData.set(k,v)},
  fetch:async (url,init)=>{bootCalls.push(url);assert.equal(JSON.parse(init.body).inventory,true);return {ok:true,json:async()=>({scope:"desktop",warnings:[],inventory:[runtime],runtimes:[
    {id:"workbuddy",platform:"desktop",name:"WorkBuddy",status:"installed",application:"work.exe",profile:null},
    {id:"cline-desktop",platform:"desktop",name:"Cline Desktop",status:"absent",application:null,profile:null}
  ]})}}});
vm.runInContext(script,boot);
await new Promise(resolve=>setImmediate(resolve));
assert.deepEqual(bootCalls,["/api/detect"]);
assert.deepEqual(Object.keys(JSON.parse(bootData.get(storageKey)).spaces),["personal"]);
assert.equal(JSON.parse(bootData.get(storageKey)).spaces.personal.entries[0].id,"keep");
assert.equal(JSON.parse(bootData.get(storageKey)).spaces.personal.entries.length,1);
assert.equal(JSON.parse(bootData.get("modu.workspace.desktop.v1")).spaces.personal.entries.length,2);
assert.match(node("#results").innerHTML,/filesystem/);
assert.equal(vm.runInContext('space().entries.filter(e=>e.name==="filesystem").length',boot),1);
assert.match(vm.runInContext('environmentStrip()',boot), /<strong>发现 1 个桌面应用<\/strong>/);
assert.ok(!node("#side").innerHTML.includes("Cline Desktop"));
const inBoot=js=>vm.runInContext(js,boot);
for(const html of [inBoot('runtimesPage()'),node("#side").innerHTML,inBoot('listSkeleton()')]){
 assert.match(html,/WorkBuddy/);assert.doesNotMatch(html,/Cline Desktop|OpenCode Desktop/);
}
assert.match(inBoot('rtIcon({id:"workbuddy"})'),/data:image\/png;base64,/);
for(const id of inBoot('DEFAULT_RUNTIMES.map(r=>r.id)')){
 const markup=inBoot('rtIcon({id:'+JSON.stringify(id)+'})');
 assert.match(markup,/<img alt="" src="data:image\/(?:svg\+xml|png);base64,/);
}
assert.match(inBoot('rtIcon({id:"custom"})'),/<svg/);
assert.doesNotMatch(inBoot('syncList([{id:"cline-desktop",name:"Cline Desktop",status:"absent",issues:[],rows:[]}],[],[],false)'),/Cline Desktop/);
inBoot('change(s=>s.entries[0].bindings.push({runtime:"cline-desktop",enabled:true}));render();details("keep")');
assert.doesNotMatch(node("#results").innerHTML+node("#dialog").innerHTML,/Cline Desktop/);
await inBoot('action({dataset:{act:"toggle",id:"keep"}})');
assert.equal(inBoot('entry("keep").bindings.find(b=>b.runtime==="cline-desktop").enabled'),true);
for(const cmd of ['editModal(entry("keep"))','addModal()','exportModal()']){
 inBoot(cmd);assert.match(node("#dialog").innerHTML,/WorkBuddy/);assert.doesNotMatch(node("#dialog").innerHTML,/Cline Desktop/);
}
inBoot('detectedEnvironments=new Map([["workbuddy",{id:"workbuddy",status:"profile"}],["cline-desktop",{id:"cline-desktop",status:"unknown"}]]);render()');
assert.equal(inBoot('listedEnvironments().length'),1);
assert.match(inBoot('environmentStrip()'), /发现 0 个桌面应用 · 1 个仅有桌面配置<\/strong>/);
inBoot('runtime="workbuddy";detectedEnvironments=new Map();updateDetectionView()');
assert.equal(inBoot('runtime'),"");assert.match(inBoot('runtimesPage()'),/未检测到桌面 Agent/);
assert.doesNotMatch(node("#results").innerHTML,/Personal/);assert.equal(inBoot('entry("keep").bindings.length'),2);
inBoot('change(s=>{s.entries.find(e=>e.name==="filesystem").bindings[0].enabled=false},"pending edit")');
await vm.runInContext('detectEnvironments()',boot);
assert.equal(inBoot('space().entries.find(e=>e.name==="filesystem").bindings[0].enabled'),false);
assert.equal(inBoot('space().entries.filter(e=>e.name==="filesystem").length'),1);
assert.deepEqual(bootCalls,["/api/detect","/api/detect"]);
assert.match(inBoot("stats()"),/扩展总数<\/small><strong>2/);
const installed={id:"workbuddy",platform:"desktop",name:"WorkBuddy",status:"installed"};
async function checkScan(payload,count){
 boot.fetch=async()=>({ok:true,json:async()=>({scope:"desktop",runtimes:[installed],...payload})});
 await inBoot("detectEnvironments()");
 assert.ok(inBoot("stats()").includes("扩展总数</small><strong>"+count+"</strong>"));
}
const legacyCalls=[];
boot.fetch=async(url,init)=>{
 legacyCalls.push([url,JSON.parse(init.body)]);
 return {ok:true,json:async()=>url.endsWith("/detect")?{scope:"desktop",runtimes:[installed]}:
   {scope:"desktop",runtimes:[{...runtime,rows:[{...row,key:"legacy",name:"legacy"}]}],actions:[]}};
};
await inBoot("detectEnvironments()");
assert.deepEqual(legacyCalls.map(c=>c[0]),["/api/detect","/api/plan"]);
assert.deepEqual(legacyCalls[1][1],{edits:[],blocked:[],share:false,skills:false,scope:"desktop"});
assert.match(node("#results").innerHTML,/legacy/);
// The catalog also contains the personal entry and the pending local edit.
assert.match(inBoot("stats()"),/已列出扩展<\/small><strong>3/);
assert.match(node("#results").innerHTML,/已列出 3 个扩展/);
assert.match(inBoot("stats()"),/已列出类型<\/small><strong>1/);
assert.match(inBoot("runtimesPage()"),/已列出 3 个扩展/);
assert.equal(inBoot("inventoryComplete()"),false);
await checkScan({},"—");
assert.doesNotMatch(node("#results").innerHTML,/共 0 个扩展/);
inBoot('db=freshDatabase()');
await checkScan({inventory:[{...runtime,issues:["配置不可读"],rows:[]}]},"—");
boot.fetch=async()=>({ok:true,json:async()=>({scope:"desktop",runtimes:[installed],inventory:[{...runtime,issues:["插件索引不可读"],rows:[row]}]})});
await inBoot("detectEnvironments()");
assert.match(inBoot("stats()"),/已列出扩展<\/small><strong>1/);
assert.match(inBoot("stats()"),/已确认启用<\/small><strong>1/);
assert.match(inBoot("stats()"),/已列出类型<\/small><strong>1/);
inBoot('db=freshDatabase()');
await checkScan({inventory:[{...runtime,rows:[]}]},"0");
await checkScan({inventory:[{...runtime,status:"absent",rows:[]}]},"0");
assert.match(node("#results").innerHTML,/共 0 个扩展/);
inBoot("detectionBusy=true");
assert.match(inBoot("stats()"),/扩展总数<\/small><strong>—/);
inBoot("detectionBusy=false");
boot.fetch=async()=>{throw Error("offline")};
await inBoot("detectEnvironments()");
assert.match(inBoot("stats()"),/扩展总数<\/small><strong>—/);
console.log("PASS one-click plan and apply; bundled app startup, launcher fallback, scan, native metadata persistence, scoped changes, apply, disabled tombstones, remembered sharing, conflicts and explicit adoption.");
})().catch(e=>{console.error(e);process.exitCode=1});
