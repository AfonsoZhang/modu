const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const web=path.join(__dirname,"../web");
const inventoryReports=new Map();
const ctx=vm.createContext({inventoryReports});
for(const file of ["model.js","official.js"])vm.runInContext(fs.readFileSync(path.join(web,file),"utf8"),ctx,{filename:file});
const {extensionIdentity:identity,officialOffer:offer}=ctx;
function plugin(runtime,key,name="custom"){
 const source="plugins/"+key;
 return {name,type:"Plugin",bindings:[{runtime,path:source,native:{key:source}}]};
}
function mcp(config,key="github"){
 return {name:key,type:"MCP",bindings:[{runtime:"opencode",config,key}]};
}

// Equivalence is based on package origin, never on the display name.
const figma=plugin("antigravity","figma/plugin.json","figma");
const report={rows:[{type:"Plugin",key:figma.bindings[0].path}]};
inventoryReports.set("antigravity",report);
assert.equal(identity(figma).service,"");
report.rows[0].sourceMarket="antigravity-plugins-official";
assert.equal(identity(figma).service,"");
report.rows[0].sourceMarket="antigravity-plugins-partners";
assert.equal(identity(figma).name,"Figma");
assert.equal(offer(figma,"codex").url,"codex://plugins/install/figma?marketplace=openai-curated");
assert.equal(offer(figma,"claude-desktop").url,"https://claude.com/marketplace/connectors/figma");
assert.equal(offer(figma,"antigravity"),null);
assert.equal(offer(figma,"deepseek"),null);
assert.equal(offer(plugin("codex","figma@user","Figma"),"antigravity"),null);
const fromCodex=plugin("codex","figma@openai-curated","figma");
assert.equal(offer(fromCodex,"antigravity").url,"antigravity://plugin/figma?marketplace=antigravity-plugins-partners");
report.excluded=["plugins/figma/plugin.json"];
assert.equal(offer(fromCodex,"antigravity"),null);
delete report.excluded;
delete fromCodex.bindings[0].native;
assert.equal(identity(fromCodex).service,"");
assert.equal(offer(plugin("codex","google-drive@openai-curated"),"antigravity").url,"antigravity://plugin/gdrive");
assert.equal(offer(plugin("codex","engineering@claude-cowork"),"claude-desktop").url,"https://claude.com/marketplace/plugins/engineering");
assert.equal(offer(plugin("workbuddy","feishu@workbuddy-connector-plugins-official"),"codex"),null);

const github=mcp({url:"https://api.githubcopilot.com/mcp/"},"github-repo");
assert.equal(identity(github).name,"GitHub");
assert.equal(offer(github,"codex").action,"github");
assert.equal(offer(github,"cursor"),null);
assert.equal(offer(github,"opencode"),null);
const shared=mcp({command:["C:\\Python\\python.exe","-I","C:\\Modu\\modu_sync.py","--github-stdio"]},"modu-github");
assert.equal(identity(shared).service,"");
ctx.githubPlugin={sharedAuth:{config:{command:"C:\\Python\\python.exe",args:["-I","C:\\Modu\\modu_sync.py","--github-stdio"]}}};
assert.equal(identity(shared).service,"github");
assert.equal(identity(mcp({command:"C:\\Python\\python.exe",args:["-I","C:\\other\\modu_sync.py","--github-stdio"]})).service,"");
assert.equal(identity(mcp({command:"python3",args:["-I","/tmp/other.py","--github-stdio"]})).service,"");
for(const url of ["http://api.githubcopilot.com/mcp","https://api.githubcopilot.com.example.org/mcp",
 "https://api.githubcopilot.com@example.org/mcp","https://example.org/?https://api.githubcopilot.com/mcp"]){
 const fake=mcp({url});
 assert.equal(identity(fake).service,"");
 assert.equal(offer(fake,"codex"),null);
}
const mixed={...github,bindings:[...github.bindings,{runtime:"codex",config:{url:"https://example.org/"}}]};
assert.equal(identity(mixed).service,"");
assert.equal(offer(mixed,"workbuddy"),null);
assert.equal(identity(mcp({serverUrl:"https://drivemcp.googleapis.com/mcp/v1"})).service,"google-drive");
assert.equal(identity(mcp({url:"https://gmailmcp.googleapis.com/mcp/v1self"})).service,"gmail");
const lark=mcp({command:"npx",args:["-y","@larksuiteoapi/lark-mcp","mcp"]},"lark");
assert.equal(identity(lark).service,"feishu");
assert.match(offer(lark,"workbuddy").url,/^workbuddy:\/\/connectors\?keyword=/);

for(const [, [, , src]] of vm.runInContext("extensionDetails",ctx)){
 assert.match(src,/^\.\/extension-icons\/[a-z-]+\.svg$/);
 const svg=fs.readFileSync(path.join(web,src),"utf8");
 assert.doesNotMatch(svg,/<script|\bon\w+\s*=|href\s*=|@import|<foreignObject|url\((?!#)/i);
}
console.log("Official extension identities, links and icons passed.");
