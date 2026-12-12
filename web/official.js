"use strict";

// Display names never authorize an install. These keys come from the native
// plugin registries and the marketplace that actually supplied each package.
const extensionPackages = new Map([
 ["codex/plugins/engineering@claude-cowork","engineering"],
 ...["github","figma","gmail","google-drive","google-calendar","google-contacts"].flatMap(id=>
   ["openai-curated","openai-curated-remote"].map(market=>["codex/plugins/"+id+"@"+market,id])),
 ["workbuddy/plugins/document-skills@cb_teams_marketplace","document-skills"],
 ["workbuddy/plugins/playwright-cli@codebuddy-plugins-official","playwright-cli"],
 ["workbuddy/plugins/find-skills@codebuddy-plugins-official","find-skills"],
 ["workbuddy/plugins/agent-browser@codebuddy-plugins-official","agent-browser"],
 ["workbuddy/plugins/github@codebuddy-plugins-official","github"],
 ["workbuddy/plugins/github@workbuddy-connector-plugins-official","github"],
 ["workbuddy/plugins/tencent-docs@workbuddy-connector-plugins-official","tencent-docs"],
 ["workbuddy/plugins/tmeet@workbuddy-connector-plugins-official","tmeet"],
 ["workbuddy/plugins/feishu@workbuddy-connector-plugins-official","feishu"],
 ["antigravity/plugins/figma/plugin.json@antigravity-plugins-partners","figma"],
 ...["chrome-devtools-plugin","gdrive","gemini-api","gmail","science-overview","scientific-literature"]
  .map(id=>["antigravity/plugins/"+id+"/plugin.json@antigravity-plugins-official",id==="gdrive"?"google-drive":id])
]);

// All local illustrations are original Modu pictograms. Never use an image
// path, HTML fragment, brand label or installation URL supplied by a plugin.
const extensionDetails = new Map([
 ["github",["GitHub","浏览代码仓库，查看议题和拉取请求。","./extension-icons/github.svg"]],
 ["engineering",["Engineering","辅助代码审查、故障排查和技术方案设计。","./extension-icons/engineering.svg"]],
 ["document-skills",["文档处理","提取 PDF 内容，处理 Word 文档、表格和演示文稿。","./extension-icons/documents.svg"]],
 ["playwright-cli",["Playwright CLI","用 Playwright 测试网页交互、填写表单并截图。","./extension-icons/playwright.svg"]],
 ["find-skills",["Find Skills","从 Vercel Skills 和 ClawHub 搜索并安装技能。","./extension-icons/search.svg"]],
 ["agent-browser",["Agent Browser","自动操作浏览器，点击网页元素、填写表单和截图。","./extension-icons/browser.svg"]],
 ["tencent-docs",["腾讯文档","创建和编辑在线文档，与他人协作处理表格。","./extension-icons/tencent-docs.svg"]],
 ["tmeet",["腾讯会议","管理会议，查找录制、纪要和会后待办。","./extension-icons/meeting.svg"]],
 ["feishu",["飞书 / Lark","查阅飞书消息和文档，管理日程与任务。","./extension-icons/feishu.svg"]],
 ["chrome-devtools-plugin",["Chrome DevTools","调试网页，检查网络请求并分析加载性能。","./extension-icons/devtools.svg"]],
 ["figma",["Figma","读取设计稿、组件和样式，辅助实现界面。","./extension-icons/figma.svg"]],
 ["google-drive",["Google Drive","搜索云端硬盘，查找和读取文件。","./extension-icons/drive.svg"]],
 ["gemini-api",["Gemini API","辅助开发使用 Gemini 文本、图像和音视频能力的应用。","./extension-icons/gemini.svg"]],
 ["google-calendar",["Google Calendar","查看日历、管理日程与会议。","./extension-icons/calendar.svg"]],
 ["google-contacts",["Google Contacts","查询和管理 Google 联系人。","./extension-icons/contacts.svg"]],
 ["gmail",["Gmail","搜索和阅读邮件，起草回复。","./extension-icons/gmail.svg"]],
 ["science-overview",["科学工具导航","了解 Antigravity for Science 提供的科研工具。","./extension-icons/science.svg"]],
 ["scientific-literature",["科学文献检索","检索论文、临床试验、药品监管记录和历史文献。","./extension-icons/literature.svg"]]
]);

function extensionPackageId(binding){
 const key=binding.native?.key;
 if(!key||binding.path!==key)return "";
 let id=binding.runtime+"/"+key;
 if(binding.runtime==="codex"&&key.endsWith("@openai-curated-remote")){
   const report=typeof inventoryReports!=="undefined"&&inventoryReports?.get("codex");
   if(!report?.rows?.some(row=>row.type==="Plugin"&&row.key===key&&row.sourceMarket==="openai-curated-remote"))return "";
 }
 if(binding.runtime==="antigravity"){
   // Bare folder names can also belong to custom or manually unpacked plugins.
   const report=typeof inventoryReports!=="undefined"&&inventoryReports?.get(binding.runtime);
   const source=report?.rows?.find(row=>row.type==="Plugin"&&row.key===key)?.sourceMarket;
   if(!source)return "";
   id=id.replace(/\/\.(?:antigravity|codex|claude)-plugin\/plugin\.json$/,"/plugin.json")+"@"+source;
 }
 return extensionPackages.get(id)||"";
}

function extensionMcpId(binding){
 const c=binding.config;
 if(!c)return "";
 if(c.command){
   if(c.url||c.serverUrl)return "";
   const argv=Array.isArray(c.command)?c.command:[c.command,...(Array.isArray(c.args)?c.args:[])];
   // https://github.com/larksuite/lark-openapi-mcp
   if(/^(?:npx|npx\.cmd)$/i.test(argv[0])&&argv[1]==="-y"&&argv[2]==="@larksuiteoapi/lark-mcp"&&argv[3]==="mcp")return "feishu";
   if(!["github","modu-github"].includes(binding.key))return "";
   const github=typeof githubPlugin!=="undefined"&&githubPlugin;
   const binary=github?.localServer;
   if(binary?.kind==="binary"&&argv[0]===binary.command&&argv.length===2&&argv[1]==="stdio")return "github";
   const helper=github?.sharedAuth?.config;
   return helper?.command&&Array.isArray(helper.args)&&helper.command===argv[0]&&helper.args.length===argv.length-1&&
     helper.args.every((arg,i)=>arg===argv[i+1])?"github":"";
 }
 const url=c.url??c.serverUrl;
 if(typeof url!=="string"||(c.serverUrl&&c.serverUrl!==url))return "";
 // Match complete endpoints. In particular, never classify arbitrary proxies
 // with a matching path, query parameter or a service name in their hostname.
 if(/^https:\/\/api\.githubcopilot\.com\/mcp\/?$/.test(url))return "github";
 if(/^https:\/\/mcp\.figma\.com\/mcp\/?$/.test(url))return "figma";
 // https://developers.google.com/workspace/guides/configure-mcp-servers
 if(/^https:\/\/gmailmcp\.googleapis\.com\/mcp\/v1(?:self)?\/?$/.test(url))return "gmail";
 if(/^https:\/\/calendarmcp\.googleapis\.com\/mcp\/v1(?:self)?\/?$/.test(url))return "google-calendar";
 if(/^https:\/\/people\.googleapis\.com\/mcp\/v1(?:self)?\/?$/.test(url))return "google-contacts";
 if(/^https:\/\/drivemcp\.googleapis\.com\/mcp\/v1(?:self)?\/?$/.test(url))return "google-drive";
 return "";
}

function extensionService(entry){
 const identify=entry.type==="MCP"?extensionMcpId:entry.type==="Plugin"?extensionPackageId:null;
 if(!identify||!entry.bindings?.length)return "";
 const ids=new Set(entry.bindings.map(identify));
 return ids.size===1?ids.values().next().value:"";
}

function extensionIdentity(entry){
 const service=extensionService(entry);
 const details=extensionDetails.get(service);
 if(!details)return {service:"",name:entry.name,description:entry.description||"",icon:""};
 const [name,description,image]=details;
 const icon='<img src="'+image+'" width="26" height="26" alt="">';
 return {service,name,description:entry.description||description,icon};
}

// These are alternative packages of the same service. Install/authorization
// is always completed by the destination host. The source config stays local.
// https://antigravity.google/docs/marketplace/
// https://learn.chatgpt.com/docs/app/commands
// https://claude.com/marketplace
function officialOffer(entry,runtimeId){
 const service=extensionService(entry);
 if(!service||entry.bindings.some(b=>b.runtime===runtimeId))return null;
 const report=typeof inventoryReports!=="undefined"&&inventoryReports?.get(runtimeId);
 const slug=runtimeId==="antigravity"&&service==="google-drive"?"gdrive":service;
 if(report?.excluded?.some(key=>key==="plugins/"+slug||key.startsWith("plugins/"+slug+"/")||key.startsWith("plugins/"+slug+"@"))||
   report?.excludedMcp?.some(key=>key===slug||key===service||(service==="github"&&key==="modu-github")))return null;
 if(service==="github"){
   if(!desktopPresets.has(runtimeId))return null;
   return {label:"统一授权",url:"",action:"github",hint:"打开 GitHub 面板，选择宿主插件或使用统一授权直连官方 MCP。"};
 }
 if(service==="engineering"&&runtimeId==="claude-desktop"){
   return {label:"打开插件页",url:"https://claude.com/marketplace/plugins/engineering",hint:"在 Claude Marketplace 中选择安装到 Cowork。"};
 }
 if(service==="feishu"&&runtimeId==="workbuddy"){
   return {label:"打开连接器",url:"workbuddy://connectors?keyword="+encodeURIComponent("飞书"),hint:"在 WorkBuddy 连接器中选择飞书。请在宿主内确认登录，原 MCP 凭证不会被复制。"};
 }
 if(!["figma","gmail","google-drive"].includes(service))return null;
 switch(runtimeId){
   case "codex":
     return {label:"打开官方插件",url:"codex://plugins/install/"+slug+"?marketplace=openai-curated",hint:"在 Codex 的 OpenAI 插件市场完成安装和授权。"};
   case "antigravity":
     return {label:"打开官方插件",url:"antigravity://plugin/"+slug+(service==="figma"?"?marketplace=antigravity-plugins-partners":""),hint:"在 Antigravity 插件市场完成安装和授权。"};
   case "claude-desktop":
     return {label:"打开连接器",url:"https://claude.com/marketplace/connectors/"+slug,hint:"在 Claude Marketplace 打开连接器，按提示授权。"};
   default:return null;
 }
}
