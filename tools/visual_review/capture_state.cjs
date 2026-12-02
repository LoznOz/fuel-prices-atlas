/* Capture conditions only: no FPA presentation CSS or focus-style overrides. */
const assert=require('node:assert/strict');
const palette={dark:{'primary-text-color':'#e1e1e1','secondary-text-color':'#9b9b9b','primary-background-color':'#111111','card-background-color':'#1c1c1c'},light:{'primary-text-color':'#212121','secondary-text-color':'#727272','primary-background-color':'#fafafa','card-background-color':'#ffffff'}};
const scenario={fuel:'premium_diesel',radius:50};
function captureHtml(tag,theme='dark'){
 const vars=Object.entries(palette[theme]).map(([k,v])=>'--'+k+':'+v).join(';');
 return `<!doctype html><html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>html{font-size:14px}html,body,${tag}{margin:0;height:100%;${vars}}</style><${tag}></${tag}>`;
}
async function restingCapture(page){
 const dialog=await page.evaluate(()=>!!panel.shadowRoot.querySelector('dialog[open]'));
 if(!dialog){
  // A real pointer click on the empty outer gutter enters resting/read state.
  // Keyboard-focused evidence is exercised separately; its CSS is never hidden.
  await page.mouse.click(1,page.viewportSize().height-2);
 }
 await page.mouse.move(-10,-10);
 await page.waitForFunction(()=>{
  if(!panel.ready||panel.busy)return false;
  const visible=n=>!!n.getClientRects().length;
  for(const group of panel.shadowRoot.querySelectorAll('.sliding-selection,.search-order')){
   if(!visible(group))continue;
   const selected=group.querySelector('[aria-pressed=true]');if(!selected||!visible(selected))continue;
   if(!group.classList.contains('sliding-selection'))continue;
   if(!group.classList.contains('highlight-ready'))return false;
   const pseudo=getComputedStyle(group,'::before'),matrix=new DOMMatrixReadOnly(pseudo.transform==='none'?undefined:pseudo.transform);
   if(Math.abs(matrix.m41-parseFloat(group.style.getPropertyValue('--segment-left')))>0.1)return false;
   if(Math.abs(parseFloat(pseudo.width)-parseFloat(group.style.getPropertyValue('--segment-width')))>0.1)return false;
  }
  return !panel.getAnimations({subtree:true}).some(a=>a.playState==='running');
 },null,{timeout:5000});
 await page.evaluate(async()=>{await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame);});
 const state=await page.evaluate(()=>{
  const visible=n=>!!n.getClientRects().length;
  const style=(n,pseudo)=>{const s=getComputedStyle(n,pseudo);return Object.fromEntries(['borderColor','borderWidth','outlineColor','outlineStyle','outlineWidth','backgroundColor','transform','width','height','zIndex','font'].map(k=>[k,s[k]]));};
  const section=panel.section==='home'?panel.overview:panel.pages[panel.section];
  const groups=[...panel.shadowRoot.querySelectorAll('.sliding-selection,.search-order')].filter(visible).map(g=>({className:g.className,left:g.style.getPropertyValue('--segment-left'),width:g.style.getPropertyValue('--segment-width'),before:style(g,'::before'),buttons:[...g.querySelectorAll('button')].map(b=>({label:b.textContent,pressed:b.getAttribute('aria-pressed'),focus:b.matches(':focus'),focusVisible:b.matches(':focus-visible'),hover:b.matches(':hover'),style:style(b)}))}));
  return {contract:'fpa.capture.resting.v2',section:panel.section,viewport:[innerWidth,innerHeight],devicePixelRatio,zoom:visualViewport.scale,groups,sectionStyle:style(section),focusVisible:[...panel.shadowRoot.querySelectorAll(':focus-visible')].map(n=>({tag:n.tagName,id:n.id,insideDialog:!!n.closest('dialog[open]')})),hoveredControls:[...panel.shadowRoot.querySelectorAll('button:hover,a:hover,summary:hover')].map(n=>n.textContent),animations:panel.getAnimations({subtree:true}).filter(a=>a.playState==='running').length,rootFontSize:getComputedStyle(document.documentElement).fontSize,stationTitleMaxLines:Math.max(0,...[...panel.shadowRoot.querySelectorAll('.atlas-card-heading .station')].filter(visible).map(n=>n.getBoundingClientRect().height/parseFloat(getComputedStyle(n).lineHeight))),theme:{background:getComputedStyle(panel).backgroundColor,text:getComputedStyle(panel).color},clock:'Date fixed; native animation/RAF/ResizeObserver running',syntheticScenario:'authored realistic names; Premium Diesel; 50 km; 29 minute cache age'};
 });
 assert.equal(state.hoveredControls.length,0,'resting capture cannot hover controls');
 assert.equal(state.animations,0,'resting capture cannot contain unsettled animations');
 assert(state.focusVisible.every(n=>n.insideDialog),'resting screen cannot retain artificial focus-visible');
 return state;
}
module.exports={captureHtml,restingCapture,scenario,palette};
