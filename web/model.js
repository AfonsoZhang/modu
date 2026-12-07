"use strict";
const TYPE_NAMES = ["MCP","Skill","Plugin","Hook","Command","Agent","Rule"];
const DEFAULT_RUNTIMES = [
 {id:"claude",name:"Claude Code",glyph:"claude",color:"orange"},
 {id:"codex",name:"Codex CLI",glyph:"codex",color:"slate"},
 {id:"gemini",name:"Gemini CLI",glyph:"gemini",color:"blue"},
 {id:"opencode",name:"OpenCode",glyph:"opencode",color:"plum"},
 ...[
   ["workbuddy","WorkBuddy","green"],["antigravity","Antigravity App / CLI","lilac"],
   ["cursor","Cursor","slate"],["copilot","GitHub Copilot CLI","plum"],["vscode","VS Code","blue"],
   ["cline","Cline","slate"],["kimi","Kimi CLI","ink"],["kimi-code","Kimi Code CLI","blue"],["qwen","Qwen Code","lilac"],
   ["kiro","Kiro","plum"],["windsurf","Windsurf","mint"],["openclaw","OpenClaw","peach"],["zcode","ZCode","blue"],
   ["hermes","Hermes Agent","amber"],["deepseek","DeepSeek Harness","blue"]
 ].map(([id,name,color])=>({id,name,color,glyph:"terminal"}))
];
// These URLs are publisher-controlled documentation and official extension pages.
const runtimeGuides = {
 claude:["MCP · Skill · 插件清单","https://code.claude.com/docs/en/discover-plugins"],
 codex:["MCP · Skill","https://developers.openai.com/codex/skills/"],
 gemini:["MCP · Skill · 扩展清单","https://geminicli.com/docs/extensions/"],
 opencode:["MCP · Skill","https://opencode.ai/docs/mcp-servers/"],
 workbuddy:["MCP · Skill","https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/MCP-Guide"],
 antigravity:["MCP · Skill · 插件清单","https://antigravity.google/docs/customization-discovery/"],
 cursor:["MCP · Skill","https://cursor.com/docs/context/mcp"],
 copilot:["MCP · Skill","https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers"],
 vscode:["MCP · 默认用户配置","https://code.visualstudio.com/docs/copilot/customization/mcp-servers"],
 cline:["MCP · 原生配置 / VS Code 插件","https://marketplace.visualstudio.com/items?itemName=saoudrizwan.claude-dev"],
 kimi:["MCP · Skill","https://moonshotai.github.io/kimi-cli/en/"],
 "kimi-code":["MCP · Skill","https://www.kimi.com/code/docs/en/kimi-code-cli/configuration/data-locations.html"],
 qwen:["MCP · Skill · 扩展清单","https://qwenlm.github.io/qwen-code-docs/en/users/extension/introduction/"],
 kiro:["MCP · Skill","https://kiro.dev/docs/cli/chat/configuration/"],
 windsurf:["MCP · Skill","https://docs.windsurf.com/windsurf/cascade/mcp"],
 openclaw:["Skill","https://docs.openclaw.ai/tools/skills"],
 zcode:["Skill","https://zcode.z.ai/en/docs/skill"],
 hermes:["Skill","https://hermes-agent.nousresearch.com/docs/user-guide/features/skills"],
 deepseek:["Skill · MCP（官方插件补丁）","https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/mcp/mcp-manager"]
};
const defaultArt = {MCP:["box","mint"],Skill:["wand","lilac"],Plugin:["puzzle","blue"],Hook:["branch","peach"],Command:["terminal","slate"],Agent:["cpu","lilac"],Rule:["shield","peach"]};
function artFor(type){return Object.hasOwn(defaultArt,type)?defaultArt[type]:["box","lilac"]}
const samples=[
 ["Filesystem","MCP","folder","mint","让 Agent 读取、搜索和管理指定目录中的本地文件。","claude,codex,gemini",true],
 ["GitHub","MCP","github","ink","在工作流中访问代码仓库、处理 Issue 和 Pull Request。","claude,codex",true],
 ["Skill Creator","Skill","wand","lilac","创建、迭代与评估可在不同运行环境中复用的技能。","claude,opencode",true],
 ["Context7","MCP","context","forest","检索库与框架的最新文档，为代码生成补充上下文。","codex,gemini",true],
 ["Playwright","MCP","play","blush","通过浏览器自动化执行页面交互、截图与端到端检查。","claude,opencode",true],
 ["Code Review","Skill","branch","blue","检查代码变更，整理潜在问题并生成审查反馈。","claude,codex",true],
 ["Pre-commit Check","Hook","shield","peach","在提交前运行项目检查，及时发现格式与质量问题。","claude",false],
 ["Git Toolkit","Plugin","puzzle","lilac","把常用的 Git 操作组合成可复用的工作流。","opencode",true],
 ["Project Brief","Command","terminal","slate","将项目目录和关键文件整理为一份开发简报。","gemini",false],
 ["Research Notes","Skill","book","blue","将研究笔记整理为带有来源的结构化记录。","claude,gemini",true],
 ["Session Summary","Hook","history","peach","在会话结束时整理本次操作与待办事项。","claude",false],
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
 const runtimes=input.runtimes.map(r=>{
   if(!r||typeof r.id!=="string"||!r.id||ids.has(r.id)||typeof r.name!=="string"||!r.name.trim())throw Error("运行环境信息无效。");
   ids.add(r.id);return {id:r.id,name:r.name,glyph:Object.hasOwn(glyphs,r.glyph)?r.glyph:"terminal",color:validColor(r.color)};
 });
 const unique=new Set();
 const entries=input.entries.map(e=>{
   if(!e||typeof e.id!=="string"||unique.has(e.id)||!e.id||typeof e.name!=="string"||!e.name.trim()||typeof e.type!=="string"||!e.type.trim()||!Array.isArray(e.bindings)||!e.bindings.length)throw Error("扩展信息无效。");
   unique.add(e.id);const used=new Set();
   const bindings=e.bindings.filter(b=>!hostItem(e)&&!hostItem(b)).map(b=>{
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
 if(["qwen-extension.json","gemini-extension.json"].includes(file)||(file==="plugin.json"&&parts.at(-3)==="plugins"))return {name:parent,type:"Plugin",path};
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
