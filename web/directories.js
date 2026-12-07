"use strict";
const directories=new Map(), disabledSuffix=".modu-disabled";
async function suppliedSkillFile(item,getFile){
 if(item.type!=="Skill")return false;
 const folder=item.path.replaceAll("\\","/").split("/").at(-2)?.toLowerCase();
 if(!Object.hasOwn(hostSkillSignatures,folder))return false;
 const file=await getFile();
 if(file.size>16*1024*1024)return false;
 const bytes=new Uint8Array(await file.arrayBuffer());
 const normalized=bytes.filter((b,i)=>b!==13||bytes[i+1]!==10);
 const digest=await crypto.subtle.digest("SHA-256",normalized);
 const hex=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
 return hostSkillSignatures[folder].includes(hex);
}
async function directoryExclusions(root,rt){
 if(rt==="workbuddy"&&root.name.toLowerCase()===".workbuddy"){
   const index=await getHandleIfPresent(root,".skill-list-cache.json");if(!index)return null;
   const {results}=JSON.parse(await (await index.getFile()).text());
   if(!Array.isArray(results))throw Error("无法读取 WorkBuddy 的扩展来源。");
   const paths=results.filter(hostMetadata).map(row=>String(row.filePath||"").replaceAll("\\","/").toLowerCase());
   return p=>paths.some(path=>path.endsWith("/"+p.toLowerCase())||path===p.toLowerCase());
 }
 return rt==="workbuddy"?null:()=>false;
}
async function discoverDirectory(rt){
 let root;try{root=await window.showDirectoryPicker({mode:"read"})}catch(err){if(err.name==="AbortError")return;if(err.name==="SecurityError")throw Error("当前窗口无法连接目录。可使用「扫描扩展目录」导入清单。");throw err}
 const records=new Map(),items=[],excluded=await directoryExclusions(root,rt);
 if(!excluded)throw Error("请选择含来源索引的 .workbuddy 根目录，或使用本机启动器核对宿主预置扩展。");
 async function walk(dir,path){
 for await(const [name,handle] of dir.entries()){
   if(handle.kind==="directory"){
     if(!hostPath(path+"/"+name)&&!["node_modules",".git",".venv","dist","vendor","__pycache__"].includes(name))await walk(handle,path+"/"+name);
     continue;
   }
   const disabled=name.endsWith(disabledSuffix),base=disabled?name.slice(0,-disabledSuffix.length):name;
   const item=directoryItem(path+"/"+base);
   if(!item||excluded?.(item.path)||await suppliedSkillFile(item,()=>handle.getFile()))continue;
   if(records.has(item.path))throw Error("同时发现启用和停用文件："+item.path+"。请先核对目录。");
   item.enabled=!disabled;
   if(excluded&&["Skill","Command","Agent","Rule"].includes(item.type))records.set(item.path,{parent:dir,base,enabled:!disabled});
   items.push(item);
 }
 }
 await walk(root,root.name);
 if(!items.length)throw Error("目录中没有可识别的扩展定义文件。");
 change((s,d)=>{for(const item of items)mergeDetected(s,rt,item);d.active="personal"},"连接扩展目录 "+root.name,"personal");
 directories.set(rt,{root,records});resetFilters();runtime=rt;page="catalog";finish(excluded?"已连接 "+root.name+" · "+items.length+" 个扩展文件":"已读取目录。使用本机启动器可核对宿主预置来源并同步。");
}
function directoryPlan(rt){
 const dir=directories.get(rt);if(!dir)throw Error("请先连接扩展目录。");
 const result=[];
 for(const e of space().entries){
 const b=e.bindings.find(b=>b.runtime===rt);if(!b?.path||hostItem(e)||hostItem(b))continue;const record=dir.records.get(b.path);
 if(record&&record.enabled!==b.enabled)result.push({name:e.name,path:b.path,record,enabled:b.enabled});
 }
 return result;
}
function directoryPreview(rt){
 const dir=directories.get(rt),plan=directoryPlan(rt);
 modal("应用目录变更",'<p class="hint">目录 '+esc(dir.root.name)+'。停用时为定义文件添加 .modu-disabled 后缀，启用时恢复原名。支持 Skill、Command、Agent 和 Rule 的 Markdown 文件。</p>'+
 (plan.length?plan.map(i=>'<p class="notice">'+(i.enabled?"启用 ":"停用 ")+esc(i.name)+'<br><span class="path">'+esc(i.path)+'</span></p>').join(""):'<p class="notice">目录中的定义文件与当前工作区状态一致。</p>')+
 '<div class="modal-actions">'+button("close","关闭","","ghost")+(plan.length?button("write-dir","应用 "+plan.length+" 项变更","check","primary",rt):"")+'</div>');
}
async function getHandleIfPresent(dir,name){
 try{return await dir.getFileHandle(name)}catch(err){if(err.name==="NotFoundError")return null;throw err}
}
async function renameDefinition(record,enabled){
 const {parent,base}=record,oldName=base+(record.enabled?"":disabledSuffix),newName=base+(enabled?"":disabledSuffix);
 const source=await getHandleIfPresent(parent,oldName);if(!source)throw Error(oldName+" 已被移动，请重新连接目录。");
 if(base.toLowerCase()==="skill.md"&&await suppliedSkillFile({type:"Skill",path:parent.name+"/"+base},()=>source.getFile()))throw Error("宿主自带 Skill 由原应用管理。");
 if(await getHandleIfPresent(parent,newName))throw Error(newName+" 已存在，请核对冲突文件。");
 if(typeof source.move==="function"){try{await source.move(newName);return}catch(err){if(!["NotSupportedError","InvalidStateError"].includes(err.name))throw err}}
 const original=await source.getFile(),bytes=await original.arrayBuffer();
 const dest=await parent.getFileHandle(newName,{create:true}),writer=await dest.createWritable();
 try{await writer.write(bytes);await writer.close()}catch(err){try{await writer.abort()}catch{}throw err}
 const same=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 const initial=new Uint8Array(bytes),copy=new Uint8Array(await (await dest.getFile()).arrayBuffer()),latest=new Uint8Array(await (await source.getFile()).arrayBuffer());
 if(!same(initial,copy)||!same(initial,latest))throw Error("校验时文件发生变化，已保留两份文件供核对。");
 await parent.removeEntry(oldName);
}
async function applyDirectory(rt){
 const dir=directories.get(rt),plan=directoryPlan(rt);if(!plan.length)return directoryPreview(rt);
 if(await dir.root.requestPermission({mode:"readwrite"})!=="granted")throw Error("浏览器未授予目录写入权限。");
 const excluded=await directoryExclusions(dir.root,rt);
 let count=0;
 try{for(const item of plan){if(!excluded||excluded(item.path))continue;await renameDefinition(item.record,item.enabled);item.record.enabled=item.enabled;count++}}
 catch(err){if(count)change(()=>{},"目录已应用 "+count+" 项，随后中断");directoryPreview(rt);throw Error("已完成 "+count+" 项。"+err.message)}
 change(()=>{},"向 "+dir.root.name+" 应用 "+count+" 项启停变更");finish("已应用 "+count+" 项目录变更");
}
