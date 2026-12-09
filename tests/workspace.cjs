const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),{webcrypto}=require("node:crypto"),path=require("node:path");
const dist=path.resolve(__dirname,"../web"),events={},elements=new Map(),storage=new Map();
function el(k){if(!elements.has(k))elements.set(k,{innerHTML:"",textContent:"",classList:{add(){},remove(){}},addEventListener(){},setAttribute(){},showModal(){this.open=true},close(){this.open=false}});return elements.get(k)}
const ctx={console,assert,JSON,structuredClone,crypto:webcrypto,setTimeout,clearTimeout,URL,Blob,document:{querySelector:el,addEventListener:(k,fn)=>events[k]=fn,body:el("body")},localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},window:{addEventListener(){},scrollTo(){}}};vm.createContext(ctx);
for(const file of ["icons.js","model.js","sync.js","app.js"])vm.runInContext(fs.readFileSync(path.join(dist,file),"utf8"),ctx,{filename:file});
const run=s=>vm.runInContext(s,ctx);
(async()=>{
assert.equal(run("db.active"),"personal");assert.equal(run("space().entries.length"),0);
assert.deepEqual([...run("Object.keys(db.spaces)")],["personal"]);
assert.ok(!el("#side").innerHTML.includes('data-act="spaces"'));
run('change(s=>{for(const [id,name] of [["mine","Filesystem"],["git","GitHub"]])s.entries.push({id,name,type:"MCP",description:"",bindings:[{runtime:"workbuddy",enabled:true},{runtime:"codex",enabled:true}]})},"test");render()');
const oldStore=run('JSON.stringify({...db,active:"demo",spaces:{...db.spaces,demo:{}}})');
assert.equal(run('unpack('+JSON.stringify(oldStore)+').spaces.personal.entries[0].id'),"mine");
assert.equal(run('unpack('+JSON.stringify(oldStore)+').active'),"personal");
const migrated=run('cleanSpace({runtimes:DEFAULT_RUNTIMES.slice(0,4),entries:[]}).runtimes.map(r=>r.id)');
assert.equal(migrated.length,run("DEFAULT_RUNTIMES.length"));assert.ok(migrated.includes("deepseek"));assert.ok(!migrated.includes("codebuddy"));
assert.ok(!run('runtimesPage()').includes('Cline Desktop'));
run('detectedEnvironments=new Map(["workbuddy","codex","antigravity"].map(id=>[id,{id,status:"installed"}]));render()');
assert.equal((run("hero()").match(/data-act="add"/g)||[]).length,1);
assert.doesNotMatch(run("hero()")+run("runtimesPage()"),/data-act="import"/);
assert.match(run("runtimesPage()"),/data-act="add" data-id="workbuddy"/);
await run('action({dataset:{act:"add",id:"workbuddy"}})');
const addDialog=el("#dialog").innerHTML;
assert.match(addDialog,/name="runtime" value="workbuddy" checked/);
assert.match(addDialog,/<option value="workbuddy" selected/);
assert.match(addDialog,/data-act="pick-dir" hidden/);
assert.match(addDialog,/id="panel-file"[^>]+hidden/);
assert.match(addDialog,/手动配置 MCP[\s\S]*从文件导入/);
run('runtime="antigravity";addModal();runtime=""');
assert.match(el("#dialog").innerHTML,/name="runtime" value="antigravity" checked/);
assert.match(el("#dialog").innerHTML,/<option value="antigravity" selected/);
assert.doesNotMatch(el("#dialog").innerHTML,/data-act="pick-dir" hidden/);
await run('action({dataset:{act:"edit",id:"mine"}})');
assert.match(el("#dialog").innerHTML,/编辑扩展/);
assert.doesNotMatch(el("#dialog").innerHTML,/data-act="add-method"/);
// Exercise form submission, persisted bindings and the payload used by native sync.
ctx.FormData=class { constructor(form){return form.fields} };
const manualForm=(values,targets)=>{
 const fields=new URLSearchParams(values);
 for(const rt of targets)fields.append("runtime",rt);
 return {id:"manualMcpForm",fields};
};
function submitManual(values,targets){
 events.submit({target:manualForm(values,targets),preventDefault(){}});
}
function rejectManual(values,targets,pattern){
 const before=run("JSON.stringify(space())");
 ctx.rejected=manualForm(values,targets);
 assert.throws(()=>run("saveManualMcp(rejected)"),pattern);
 assert.equal(run("JSON.stringify(space())"),before);
}
assert.match(addDialog,/name="command" required/);
assert.match(addDialog,/name="url" type="url"/);
assert.doesNotMatch(addDialog,/name="description"|name="type"|name="version"/);
const local={transport:"stdio",key:"Filesystem",command:"node",args:"/path with spaces/fs.js\r\n--read-only"};
submitManual(local,["workbuddy","codex"]);
assert.equal(run('entry("mine").bindings[0].config.args[0]'),"/path with spaces/fs.js");
assert.equal(run('space().entries.filter(e=>e.name==="Filesystem").length'),1);
assert.deepEqual(JSON.parse(run('JSON.stringify(editsForNative(space()).edits)')).map(e=>[e.rt,e.config.command,e.config.args,e.portableInput]),[
 ["workbuddy","node",["/path with spaces/fs.js","--read-only"],true],["codex","node",["/path with spaces/fs.js","--read-only"],true]
]);
rejectManual(local,["antigravity","codex"],/同名/);
rejectManual({...local,key:"blank",command:" "},["codex"],/启动程序/);
rejectManual({...local,key:"preset",command:"/resources/plugins/workbuddy-builtin/bin"},["codex"],/预制/);
run('for(const id of ["deepseek","opencode","cline-desktop","claude-desktop","zcode"])detectedEnvironments.set(id,{id,status:"installed"})');
const http={transport:"http",key:"remote-test",url:"https://example.test/mcp"};
rejectManual(http,["claude-desktop"],/仅支持/);
rejectManual(http,["zcode"],/目标环境/);
rejectManual({...http,url:"file:///tmp/test"},["codex"],/HTTP/);
rejectManual({...http,key:"bad name"},["deepseek"],/DeepSeek/);
rejectManual(http,[],/目标环境/);
run('inventoryReports=new Map([["codex",{status:"ready",format:"toml",excludedMcp:["reserved"]}]])');
rejectManual({...http,key:"reserved"},["codex"],/保留/);
const remoteHosts=["codex","opencode","deepseek","workbuddy","cline-desktop","antigravity"];
submitManual(http,remoteHosts);
const edits=JSON.parse(run('JSON.stringify(editsForNative(unpack(localStorage.getItem(key)).spaces.personal).edits)')).filter(e=>e.key===http.key);
assert.deepEqual(edits.map(e=>e.config),[{url:http.url},{type:"remote",url:http.url},{transport:"streamable-http",url:http.url},{type:"streamableHttp",url:http.url},{type:"streamableHttp",url:http.url},{serverUrl:http.url}]);
assert.ok(edits.every(e=>e.portableInput===false&&e.rev==="absent"));
assert.equal(run('entrySummary(space().entries.find(e=>e.name==="remote-test"))'),"远程服务 · example.test");
assert.equal(run('entrySummary(entry("mine"))'),"本地命令 · node");
run('inventoryReports=null');
const legacy=run('cleanSpace({runtimes:[{id:"cline",name:"Cline"},{id:"codex",name:"Codex CLI"},{id:"workbuddy",name:"WorkBuddy"}],entries:[{id:"one",name:"mixed",type:"MCP",bindings:["cline","codex","workbuddy"].map(runtime=>({runtime,enabled:true}))}]})');
assert.deepEqual(Array.from(legacy.entries[0].bindings,b=>b.runtime),["workbuddy"]);
assert.equal(run('desktopRuntime({id:"editor",name:"Editor",platform:"desktop",kind:"ide"})'),false);
assert.equal(run('desktopRuntime({id:"manual",name:"Cursor",platform:"desktop",kind:"standalone-agent"})'),false);
assert.ok(!legacy.runtimes.some(r=>r.id==="cline"||r.name==="Codex CLI"));
await run('action({dataset:{act:"toggle",id:"mine",rt:"workbuddy"}})');assert.equal(run('stateOf(entry("mine").bindings)'),"mixed");assert.equal(run('entry("mine").bindings.find(b=>b.runtime==="codex").enabled'),true);
run('query="github";results()');assert.ok(el("#results").innerHTML.includes("GitHub"));assert.ok(!el("#results").innerHTML.includes("Filesystem"));
await run('action({dataset:{act:"view",id:"list"}})');assert.ok(el("#results").innerHTML.includes("<table>"));
run('change(s=>{s.entries=[]},"test")');
await run('importFile({name:"settings.json",size:99,text:async()=>JSON.stringify({other:{keep:true},mcpServers:{fs:{command:"local-server",args:["x"]}}})},"workbuddy",{name:"settings.json"})');
assert.equal(run("db.active"),"personal");assert.equal(run("space().entries.length"),1);assert.equal(run('mcpEntries(space(),"workbuddy").fs.command'),"local-server");
run('change(s=>{s.entries[0].bindings[0].enabled=false},"test")');assert.equal(run('Object.keys(mcpEntries(space(),"workbuddy")).length'),0);assert.equal(run('writePlan("workbuddy",attachments.get("workbuddy")).removed[0]'),"fs");assert.equal(run('JSON.parse(writePlan("workbuddy",attachments.get("workbuddy")).text).other.keep'),true);
const backup=run("JSON.stringify(cleanSpace(space()))");assert.equal(run("JSON.stringify(cleanSpace(JSON.parse("+JSON.stringify(backup)+")))"),backup);
assert.throws(()=>run('cleanSpace({runtimes:[],entries:[{id:"x",name:"test",type:"MCP",bindings:[{runtime:"missing",enabled:true}]}]})'));
await run('scan([{webkitRelativePath:"plugins/notes/plugin.json",size:2,text:async()=>"{}"},{webkitRelativePath:"plugins/notes/skills/example/SKILL.md"},{webkitRelativePath:"plugins/preset/plugin.json",text:async()=>JSON.stringify({isBuiltin:true})}],"antigravity")');
assert.equal(run('space().entries[0].name'),"notes");
assert.equal(run('space().entries[0].type'),"Plugin");
assert.equal(run('space().entries[0].bindings[0].enabledKnown'),false);
for(const path of ["skills/personal/SKILL.md","commands/test.md","hooks/hooks.json","agents/test.md","rules/test.md","plugins/cache/openai-bundled/p/1/.codex-plugin/plugin.json"])
 assert.equal(run("directoryItem("+JSON.stringify(path)+")"),null);
assert.equal(run('parseServers({mcpServers:{preset:{command:"host",source:"builtin"},mine:{command:"my-server"}}}).length'),1);
assert.equal(run('editsForNative({entries:[{type:"MCP",bindings:[{runtime:"workbuddy",enabled:true,key:"host",config:{command:"/app/resources/plugins/workbuddy-builtin/server"}}]}]}).edits.length'),0);
assert.ok(run('JSON.parse(writePlan("workbuddy",{rawText:JSON.stringify({mcpServers:{fs:{command:"host",isBuiltin:true}}}),keys:["fs"]}).text).mcpServers.fs.isBuiltin'));
const kinds=["Skill","Hook","Command","Agent","Rule","Custom","Plugin","MCP"];
ctx.legacyEntries=kinds.map(type=>({id:type,name:type,type,bindings:[{runtime:"workbuddy",enabled:true}]}));
assert.deepEqual(Array.from(run('cleanSpace({runtimes:DEFAULT_RUNTIMES,entries:legacyEntries}).entries'),e=>e.type),["Plugin","MCP"]);
assert.deepEqual([...run('artFor("constructor")')],["box","lilac"]);
run('render();details(space().entries[0].id)');
assert.match(el("#dialog").innerHTML,/notes/);
assert.match(el("#dialog").innerHTML,/启用状态待确认/);
assert.ok(run('unpack(localStorage.getItem(key)).spaces.personal.entries.length')>0);
console.log("PASS workspace migration, extension scope, filtering, persistence, MCP export/diff and plugin manifests");
})().catch(e=>{console.error(e);process.exitCode=1});
