const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),{webcrypto}=require("node:crypto"),path=require("node:path");
const dist=path.resolve(__dirname,"../web"),events={},elements=new Map(),storage=new Map();
function el(k){if(!elements.has(k))elements.set(k,{innerHTML:"",textContent:"",classList:{add(){},remove(){}},addEventListener(){},setAttribute(){},showModal(){this.open=true},close(){this.open=false}});return elements.get(k)}
const ctx={console,assert,JSON,structuredClone,crypto:webcrypto,setTimeout,clearTimeout,URL,Blob,document:{querySelector:el,addEventListener:(k,fn)=>events[k]=fn,body:el("body")},localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},window:{addEventListener(){},scrollTo(){}}};vm.createContext(ctx);
for(const file of ["icons.js","model.js","directories.js","sync.js","app.js"])vm.runInContext(fs.readFileSync(path.join(dist,file),"utf8"),ctx,{filename:file});
const run=s=>vm.runInContext(s,ctx);
(async()=>{
assert.equal(run("db.active"),"personal");assert.equal(run("space().entries.length"),0);
await run('action({dataset:{act:"switch",id:"demo"}})');
assert.ok(el("#results").innerHTML.includes("Filesystem"));assert.equal(run("space().entries.length"),12);
const migrated=run('cleanSpace({runtimes:DEFAULT_RUNTIMES.slice(0,4),entries:[]}).runtimes.map(r=>r.id)');
assert.equal(migrated.length,19);assert.ok(migrated.includes("deepseek"));assert.ok(!migrated.includes("codebuddy"));
assert.ok(run('runtimesPage()').includes("官方插件补丁"));assert.ok(run('runtimesPage()').includes('saoudrizwan.claude-dev'));
await run('action({dataset:{act:"toggle",id:"sample-0",rt:"claude"}})');assert.equal(run('stateOf(entry("sample-0").bindings)'),"mixed");assert.equal(run('entry("sample-0").bindings.find(b=>b.runtime==="codex").enabled'),true);
run('query="github";results()');assert.ok(el("#results").innerHTML.includes("GitHub"));assert.ok(!el("#results").innerHTML.includes("Filesystem"));
await run('action({dataset:{act:"view",id:"list"}})');assert.ok(el("#results").innerHTML.includes("<table>"));
await run('importFile({name:"settings.json",size:99,text:async()=>JSON.stringify({other:{keep:true},mcpServers:{fs:{command:"local-server",args:["x"]}}})},"claude",{name:"settings.json"})');
assert.equal(run("db.active"),"personal");assert.equal(run("space().entries.length"),1);assert.equal(run('mcpEntries(space(),"claude").fs.command'),"local-server");
run('change(s=>{s.entries[0].bindings[0].enabled=false},"test")');assert.equal(run('Object.keys(mcpEntries(space(),"claude")).length'),0);assert.equal(run('writePlan("claude",attachments.get("claude")).removed[0]'),"fs");assert.equal(run('JSON.parse(writePlan("claude",attachments.get("claude")).text).other.keep'),true);
const backup=run("JSON.stringify(cleanSpace(space()))");assert.equal(run("JSON.stringify(cleanSpace(JSON.parse("+JSON.stringify(backup)+")))"),backup);
assert.throws(()=>run('cleanSpace({runtimes:[],entries:[{id:"x",name:"test",type:"Skill",bindings:[{runtime:"missing",enabled:true}]}]})'));
await run('scan([{webkitRelativePath:"skills/notes/SKILL.md",size:30,text:async()=>"---\\nname: Test Notes\\ndescription: tracks notes\\n---\\nbody"}],"codex")');assert.equal(run('space().entries[0].name'),"Test Notes");
assert.equal(run('directoryItem("folder/node_modules/notes/SKILL.md")'),null);
for(const p of ["skills/.system/notes/SKILL.md","plugins/cache/openai-bundled/pkg/1/skills/notes/SKILL.md","resources/plugins/workbuddy-builtin/skills/notes/SKILL.md"])
 assert.equal(run("directoryItem("+JSON.stringify(p)+")"),null);
assert.ok(run('directoryItem("plugins/cache/my-market/notes/1/skills/notes/SKILL.md")'));
assert.equal(run('cleanSpace({runtimes:DEFAULT_RUNTIMES,entries:[{id:"one",name:"notes",type:"Skill",bindings:[{runtime:"codex",enabled:true,path:"skills/.system/notes/SKILL.md"},{runtime:"claude",enabled:true,path:"skills/notes/SKILL.md"}]}]}).entries[0].bindings.length'),1);
assert.deepEqual([...run('artFor("constructor")')],["box","lilac"]);
run('change(s=>mergeDetected(s,"gemini",{name:"Test Notes",type:"Skill",path:"other/notes/SKILL.md"}),"test")');assert.equal(run('space().entries[0].bindings.length'),2);
run('space().entries[0].bindings[0].enabled=false;directories.set("codex",{root:{name:"skills"},records:new Map([["skills/notes/SKILL.md",{enabled:true}]])})');assert.equal(run('directoryPlan("codex").length'),1);
const dir={files:new Map([["SKILL.md","sample skill"]]),async getFileHandle(name,opts){if(!this.files.has(name)){if(!opts?.create)throw Object.assign(new Error(),{name:"NotFoundError"});this.files.set(name,"")}const self=this;return{getFile:async()=>new Blob([self.files.get(name)]),createWritable:async()=>({write:async b=>self.files.set(name,Buffer.from(b)),close:async()=>{}})}},async removeEntry(name){this.files.delete(name)}};ctx.dir=dir;
await run('renameDefinition({parent:dir,base:"SKILL.md",enabled:true},false)');assert.ok(dir.files.has("SKILL.md.modu-disabled"));assert.ok(!dir.files.has("SKILL.md"));
await run('renameDefinition({parent:dir,base:"SKILL.md",enabled:false},true)');assert.equal(dir.files.get("SKILL.md").toString(),"sample skill");dir.files.set("SKILL.md.modu-disabled","other");await assert.rejects(run('renameDefinition({parent:dir,base:"SKILL.md",enabled:true},false)'));
run('render();details(space().entries[0].id)');assert.ok(el("#dialog").innerHTML.includes("Test Notes"));assert.ok(run('unpack(localStorage.getItem(key)).spaces.personal.entries.length')>0);
console.log("PASS startup, filtering, view, runtime-specific toggles, persistence, import, backup validation, MCP export/diff, skill scan, deduplication, directory plan, reversible rename, collision handling, details");
})().catch(e=>{console.error(e);process.exitCode=1});
