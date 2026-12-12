const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {webcrypto} = require("node:crypto");
const path = require("node:path");
const vm = require("node:vm");

const frame = () => ({classList:{add(){},remove(){}},addEventListener(){},setAttribute(){},showModal(){},close(){}});
const ctx = vm.createContext({
  structuredClone,crypto:webcrypto,URL,setTimeout,clearTimeout,
  window:{addEventListener(){},scrollTo(){}},document:{querySelector:frame,addEventListener(){},body:frame()},
  localStorage:{getItem(){return null},setItem(){throw Error("Inventory must be read-only")}}
});
for(const file of ["icons.js","model.js","sync.js","official.js","coverage.js","app.js"]){
  vm.runInContext(readFileSync(path.join(__dirname,"../web",file),"utf8"),ctx,{filename:file});
}
const run = code => vm.runInContext(code,ctx);
const space = run("space");
const plugin = (name,key,sourceMarket) => ({type:"Plugin",name,key:"plugins/"+key,path:"plugins/"+key,sourceMarket,rev:"1",enabled:true});
const mcp = (name,config) => ({type:"MCP",name,key:name,config,rev:"1",enabled:true});
const github = "https://api.githubcopilot.com/mcp/";
const figma = "https://mcp.figma.com/mcp";
function scan(byHost){
  ctx.reports=Object.entries(byHost).map(([id,rows])=>({id,rows,issues:[],format:"json",status:"ready",pluginInventory:true,remotePluginInventory:id==="codex"}));
  run(`db=freshDatabase();resetFilters();
    detectedEnvironments=new Map(reports.map(({id})=>[id,{id,status:"installed"}]));
    settleNative(space(),reports);recordInventory(reports);`);
  return ctx.coverageRows();
}

// Same display name, unrelated packages. Older workspaces may already be merged.
let rows=scan({codex:[plugin("figma","figma@openai-curated")],workbuddy:[plugin("figma","figma@another-market")],zcode:[]});
assert.equal(space().entries.length,2);
assert.equal(rows.length,2);
assert.equal(rows[0].installed,1);
assert.equal(rows[0].identity.service,"figma");
assert.equal(rows[1].identity.service,"");
run("space().entries[0].bindings.push(...space().entries.pop().bindings)");
const original=JSON.stringify(space());
rows=ctx.coverageRows();
assert.equal(rows.length,2);
assert.equal(rows[0].e.id,rows[1].e.id);
assert.notEqual(rows[0].anchor,rows[1].anchor);
for(const g of rows)for(const c of g.cells)assert.equal(g.owners.get(c.anchor).e.id,c.e.id);
ctx.details(rows[1].e.id,"zcode",rows[1].anchor);
assert.match(run("dialog.innerHTML"),/figma@another-market/);
assert.doesNotMatch(run("dialog.innerHTML"),/figma@openai-curated/);
assert.equal(JSON.stringify(space()),original);

// Market evidence, including aliases, wins over spelling. Ignore archived hosts.
rows=scan({codex:[plugin("Gmail","gmail@openai-curated-remote","openai-curated-remote")],antigravity:[plugin("gmail","gmail/plugin.json","antigravity-plugins-official")]});
assert.equal(rows.length,1);
assert.equal(rows[0].installed,2);
space().entries[0].bindings.push({runtime:"opencode",enabled:false,path:"plugins/unrelated"});
assert.equal(ctx.coverageRows()[0].identity.service,"gmail");
delete ctx.reports[0].rows[0].sourceMarket;
assert.equal(ctx.coverageRows().length,2);

// Remote Codex apps have no config.toml registration. Require a fresh host record.
const remote="openai-curated-remote";
rows=scan({codex:[plugin("Gmail","gmail@"+remote,remote),plugin("Google Drive","google-drive@"+remote,remote)],
  antigravity:[plugin("gmail","gmail/.antigravity-plugin/plugin.json","antigravity-plugins-official"),
               plugin("gdrive","gdrive/plugin.json","antigravity-plugins-official")],workbuddy:[]});
assert.equal(rows.length,2);
for(const g of rows){
  assert.equal(g.installed,2);
  assert.equal(g.cells[1].offer,undefined);
  assert.equal(g.cells[0].state,"installed");
  assert.equal(g.cells[2].state,"missing");
  assert.equal(ctx.editsForNative(space()).edits.length,0);
}
assert.equal(rows[0].identity.service,"gmail");
assert.match(ctx.hostDetail(rows[0].cells[0],""),/远程安装标记/);
assert.match(ctx.coverageMatrix(rows,ctx.listedEnvironments()),/data-anchor="codex"/);
run('query="gmail"');
assert.deepEqual([...rows.filter(ctx.matchCoverage)].map(g=>g.identity.name),["Gmail"]);
run('resetFilters()');
const remoteRow=ctx.reports[0].rows.shift();
run('settleNative(space(),reports)');
rows=ctx.coverageRows();
assert.equal(rows.find(g=>g.identity.service==="gmail").installed,1);
assert.equal(ctx.extensionPackageId({...remoteRow,runtime:"codex",native:{key:remoteRow.key}}),"");

delete ctx.reports[0].remotePluginInventory;
assert.equal(ctx.coverageRows().find(g=>g.identity.service==="gmail").cells[0].state,"unknown");

// Match plain MCP definitions across encodings without folding unrelated endpoints.
rows=scan({codex:[mcp("repo",{command:"node",args:["a"]})],opencode:[mcp("repo",{type:"local",command:["node","a"]})],
  workbuddy:[mcp("repo",{command:"node",args:["b"]})],zcode:[mcp("repo",{url:"https://example.org/other"})]});
assert.deepEqual(Array.from(rows,g=>g.installed),[2,1,1]);
rows=scan({codex:[mcp("github",{url:github})],workbuddy:[mcp("github",{url:"https://unrelated.example/mcp"})]});
assert.equal(rows.length,2);
assert.equal(rows[0].cells[1].installed,false);
assert.equal(rows[1].identity.service,"");

// An unsynced endpoint change must not relabel the observed GitHub installation.
space().entries[0].bindings[0].config.url=figma;
const live=ctx.coverageRows()[0].cells[0];
assert.ok(live.installed&&live.pending);
assert.equal(live.row.config.url,github);
assert.equal(live.b.config.url,figma);
assert.equal(live.service,"github");
assert.equal(ctx.editsForNative(space()).edits[0].config.url,figma);

// Distinct integration types get a cross-reference, never a phantom installation.
rows=scan({codex:[plugin("figma","figma@openai-curated")],antigravity:[mcp("design",{serverUrl:figma})]});
assert.equal(rows.length,2);
assert.equal(rows[0].cells[1].alternative,"MCP");
assert.equal(rows[1].cells[0].alternative,"Plugin");
assert.equal(rows[0].cells[1].installed,false);
assert.ok(!rows[0].cells[1].offer&&!rows[1].cells[0].offer);
rows=scan({codex:[mcp("code",{url:github})],workbuddy:[plugin("github","github@codebuddy-plugins-official")]});
assert.equal(rows[0].cells[1].alternative,"Plugin");
assert.equal(rows[0].cells[1].offer.action,"github");
console.log("PASS native identities, aliases, historical collisions, stale hosts, pending edits and alternate integrations");
