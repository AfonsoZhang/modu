"use strict";
const TYPE_NAMES = ["MCP","Skill","Plugin","Hook","Command","Agent","Rule"];
const DEFAULT_RUNTIMES = [
 ["codex","Codex Desktop","codex","slate"],["workbuddy","WorkBuddy","terminal","green"],
 ["deepseek","DeepSeek Harness Desktop","terminal","blue"],["opencode","OpenCode Desktop","opencode","plum"],
 ["antigravity","Antigravity App","terminal","lilac"],["claude-desktop","Claude Desktop","claude","orange"],
 ["cline-desktop","Cline Desktop","terminal","slate"],["zcode","ZCode","terminal","blue"]
].map(([id,name,glyph,color])=>({id,name,glyph,color,platform:"desktop",kind:"standalone-agent"}));
const desktopPresets=new Map(DEFAULT_RUNTIMES.map(r=>[r.id,r]));
const retiredIds=new Set(["claude","gemini","copilot","vscode","cline","kimi","kimi-code","qwen","openclaw","hermes","codebuddy","cursor","windsurf","kiro","zed","jetbrains","antigravity-ide"]);
const ideNames=new Set(["vscode","visualstudiocode","visualstudio","cursor","kiro","windsurf","zed","jetbrains","intellijidea","antigravityide"]);
function isIdeName(name){return ideNames.has(String(name).toLowerCase().replace(/[^a-z0-9]/g,""))}
function desktopRuntime(r){return desktopPresets.has(r.id)||(!retiredIds.has(r.id)&&!isIdeName(r.name)&&r.platform==="desktop"&&r.kind==="standalone-agent")}
const runtimeGuides = {
 codex:["MCP · Skill","https://developers.openai.com/codex/app/"],
 opencode:["MCP · Skill","https://opencode.ai/docs/mcp-servers/"],
 workbuddy:["MCP · Skill","https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/MCP-Guide"],
 antigravity:["MCP · Skill · 插件清单","https://antigravity.google/docs/customization-discovery/"],
 "claude-desktop":["MCP","https://modelcontextprotocol.io/docs/develop/connect-local-servers"],
 "cline-desktop":["MCP","https://docs.cline.bot/getting-started/installing-cline"],
 zcode:["Skill","https://zcode.z.ai/en/docs/skill"],
 deepseek:["Skill · MCP（官方桌面插件）","https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/mcp/mcp-manager"]
};
const defaultArt = {MCP:["box","mint"],Skill:["wand","lilac"],Plugin:["puzzle","blue"],Hook:["branch","peach"],Command:["terminal","slate"],Agent:["cpu","lilac"],Rule:["shield","peach"]};
function artFor(type){return Object.hasOwn(defaultArt,type)?defaultArt[type]:["box","lilac"]}
const samples=[
 ["Filesystem","MCP","folder","mint","让 Agent 读取、搜索和管理指定目录中的本地文件。","workbuddy,codex,antigravity",true],
 ["GitHub","MCP","github","ink","在工作流中访问代码仓库、处理 Issue 和 Pull Request。","workbuddy,codex",true],
 ["Release Notes","Skill","wand","lilac","将项目更新整理成可发布的版本说明。","workbuddy,opencode",true],
 ["Context7","MCP","context","forest","检索库与框架的最新文档，为代码生成补充上下文。","codex,antigravity",true],
 ["Playwright","MCP","play","blush","通过浏览器自动化执行页面交互、截图与端到端检查。","workbuddy,opencode",true],
 ["Code Review","Skill","branch","blue","检查代码变更，整理潜在问题并生成审查反馈。","workbuddy,codex",true],
 ["Pre-commit Check","Hook","shield","peach","在提交前运行项目检查，及时发现格式与质量问题。","workbuddy",false],
 ["Git Toolkit","Plugin","puzzle","lilac","把常用的 Git 操作组合成可复用的工作流。","opencode",true],
 ["Project Brief","Command","terminal","slate","将项目目录和关键文件整理为一份开发简报。","antigravity",false],
 ["Research Notes","Skill","book","blue","将研究笔记整理为带有来源的结构化记录。","workbuddy,antigravity",true],
 ["Session Summary","Hook","history","peach","在会话结束时整理本次操作与待办事项。","workbuddy",false],
 ["Markdown Tools","Plugin","file","mint","统一文档的标题、链接与 Markdown 格式。","opencode,codex",true]
];
function uid(){return crypto.randomUUID()}
function blankSpace(){return {runtimes:structuredClone(DEFAULT_RUNTIMES),entries:[],log:[]}}
function freshDatabase(){
 const demo=blankSpace();
 demo.entries=samples.map(([name,type,glyph,color,description,ids,enabled],index)=>({id:"sample-"+index,name,type,glyph,color,description,version:"",bindings:ids.split(",").map(runtime=>({runtime,enabled})),created:index}));
 return {schema:1,active:"personal",spaces:{demo,personal:blankSpace()}};
}
function isObject(value){return value!==null&&typeof value==="object"&&!Array.isArray(value)}
function hostPath(path){
 const normalized=String(path||"").replaceAll("\\","/");
 return /(?:^|\/)(?:(?:[\w-]*skills\/)?\.system|(?:plugins\/cache|cache|plugins)\/(?:openai-bundled|openai-primary-runtime)|(?:resources\/)?plugins\/workbuddy-builtin)(?:\/|$)/i.test(normalized);
}
function hostMetadata(item){
 if(!item)return false;
 const origins=["builtin","built-in","bundled","openclaw-bundled","preinstalled"];
 return ["isBuiltin","isBuiltIn","bundled","isBundled"].some(key=>item[key]===true)||[item.source,item.origin].some(origin=>origins.includes(origin));
}
function hostMcp(config){
 if(!isObject(config))return false;
 const cmd=Array.isArray(config.command)?config.command:[config.command];
 return hostMetadata(config)||cmd.concat(Array.isArray(config.args)?config.args:[]).some(arg=>typeof arg==="string"&&hostPath(arg));
}
function hostItem(item){
 return !!item&&(hostMetadata(item)||hostMcp(item.config)||hostPath(item.path)||(!item.key&&hostPath(item.native?.key)));
}
function cleanSpace(input){
 if(!isObject(input)||!Array.isArray(input.runtimes)||!Array.isArray(input.entries))throw Error("文件缺少运行环境或扩展清单。");
 const ids=new Set();
 const excludedIds=new Set();
 const runtimes=input.runtimes.flatMap(r=>{
   if(!r||typeof r.id!=="string"||!r.id||ids.has(r.id)||typeof r.name!=="string"||!r.name.trim())throw Error("运行环境信息无效。");
   ids.add(r.id);
   if(!desktopRuntime(r)){excludedIds.add(r.id);return []}
   return [desktopPresets.get(r.id)||{id:r.id,name:r.name,glyph:Object.hasOwn(glyphs,r.glyph)?r.glyph:"terminal",color:validColor(r.color),platform:"desktop",kind:"standalone-agent"}];
 });
 const legacyMixed=new Set(input.runtimes.filter(r=>r.platform!=="desktop"&&["codex","opencode","antigravity","deepseek"].includes(r.id)).map(r=>r.id));
 const unique=new Set();
 const entries=input.entries.map(e=>{
   if(!e||typeof e.id!=="string"||unique.has(e.id)||!e.id||typeof e.name!=="string"||!e.name.trim()||typeof e.type!=="string"||!e.type.trim()||!Array.isArray(e.bindings)||!e.bindings.length)throw Error("扩展信息无效。");
   unique.add(e.id);const used=new Set();
   const bindings=e.bindings.filter(b=>!excludedIds.has(b?.runtime)&&!legacyMixed.has(b?.runtime)&&!hostItem(e)&&!hostItem(b)).map(b=>{
     if(!b||!ids.has(b.runtime)||used.has(b.runtime)||typeof b.enabled!=="boolean")throw Error("扩展关联了无效的运行环境。");
     used.add(b.runtime);const binding={runtime:b.runtime,enabled:b.enabled};
     if(b.key!==undefined||b.config!==undefined){
       if(e.type!=="MCP"||typeof b.key!=="string"||!b.key.trim()||!isObject(b.config))throw Error("MCP 配置格式无效。");
       binding.key=b.key;binding.config=b.config;
     }
     if(typeof b.path==="string")binding.path=b.path;
     if(isObject(b.native)&&["key","rev","base","format"].every(k=>typeof b.native[k]==="string"))binding.native={key:b.native.key,rev:b.native.rev,base:b.native.base,format:b.native.format};
     return binding;
   });
   return {id:e.id,name:e.name,type:e.type,description:String(e.description||""),version:String(e.version||""),glyph:Object.hasOwn(glyphs,e.glyph)?e.glyph:"box",color:validColor(e.color),bindings,created:Number(e.created)||0};
 }).filter(e=>e.bindings.length);
 const keys=new Set();
 for(const e of entries)for(const b of e.bindings)if(b.key){const k=JSON.stringify([b.runtime,b.key]);if(keys.has(k))throw Error("同一运行环境含有重名的 MCP 配置。");keys.add(k)}
 const log=(Array.isArray(input.log)?input.log:[]).filter(l=>isObject(l)&&typeof l.text==="string"&&typeof l.time==="number").slice(0,200);
 for(const preset of DEFAULT_RUNTIMES)if(!ids.has(preset.id))runtimes.push(structuredClone(preset));
 return {runtimes,entries,log};
}
function validColor(color){return ["mint","ink","lilac","forest","blush","blue","peach","slate","plum","orange","green","amber"].includes(color)?color:"lilac"}
function mergeDetected(s,rt,item){
 if(hostItem(item))return;
 let e=s.entries.find(e=>e.type===item.type&&e.bindings.some(b=>b.runtime===rt&&(item.key?b.key===item.key:(item.path&&b.path===item.path))));
 if(!e)e=s.entries.find(e=>e.type===item.type&&e.name===item.name&&!e.bindings.some(b=>b.runtime===rt));
 if(!e){const [glyph,color]=artFor(item.type);e={id:uid(),name:item.name,type:item.type,description:item.description||"",version:"",glyph,color,bindings:[],created:Date.now()};s.entries.unshift(e)}
 const binding=e.bindings.find(b=>b.runtime===rt)||{runtime:rt,enabled:item.enabled!==false};
 if(item.key){binding.key=item.key;binding.config=item.config;binding.enabled=true}
 if(item.path)binding.path=item.path;
 if(!e.bindings.includes(binding))e.bindings.push(binding);
}
function parseServers(data){
 if(!isObject(data)||!isObject(data.mcpServers))throw Error("请选择含 mcpServers 对象的 JSON 配置，或 Modu 工作区备份。");
 return Object.entries(data.mcpServers).filter(([,config])=>!hostMcp(config)).map(([key,config])=>{
 if(!key.trim()||!isObject(config))throw Error("MCP 服务条目无效。");
 return {name:key,type:"MCP",key,config,description:typeof config.description==="string"?config.description:"从本地 MCP 配置导入。"};
 });
}
function directoryItem(path){
 if(hostPath(path))return null;
 const parts=path.replaceAll("\\","/").split("/"),file=parts.at(-1),parent=parts.at(-2)||"",p=parts.map(v=>v.toLowerCase());
 if(p.some(v=>["node_modules",".git",".venv","dist","vendor"].includes(v)))return null;
 if(file.toLowerCase()==="skill.md")return {name:parent||"Skill",type:"Skill",path};
 if(file==="plugin.json"&&[".claude-plugin",".codex-plugin",".antigravity-plugin"].includes(parent))return {name:parts.at(-3)||parent,type:"Plugin",path};
 if(file==="plugin.json"&&parts.at(-3)==="plugins")return {name:parent,type:"Plugin",path};
 if(file==="hooks.json"&&parent==="hooks")return {name:(parts.at(-3)||parent)+" Hooks",type:"Hook",path};
 const match=[["commands","Command"],["agents","Agent"],["rules","Rule"]].find(([dir])=>p.slice(0,-1).includes(dir));
 if(match&&/\.md$/i.test(file))return {name:file.slice(0,-3),type:match[1],path};
 return null;
}
function mcpEntries(s,rt){
 const entries=[];
 for(const e of s.entries){const b=e.bindings.find(b=>b.runtime===rt);if(e.type==="MCP"&&b?.enabled&&b.key&&b.config&&!hostItem(e)&&!hostItem(b))entries.push([b.key,b.config])}
 return Object.fromEntries(entries);
}
