const assert=require('node:assert/strict');
const {chromium,webkit}=require(process.env.FPA_PLAYWRIGHT||'playwright');
(async()=>{
 for(const [engine,type] of [['chromium',chromium],['webkit',webkit]]){
  const browser=await type.launch({headless:true});
  try{for(const [name,width,height]of [['phone',390,844],['tablet',768,1024],['desktop',1440,1000]]){
   const context=await browser.newContext({viewport:{width,height}});
   await context.route('**/*',route=>new URL(route.request().url()).origin==='http://127.0.0.1:8773'?route.continue():route.abort());
   if(engine==='chromium')await context.grantPermissions(['clipboard-read','clipboard-write'],{origin:'http://127.0.0.1:8773'});
   const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.goto('http://127.0.0.1:8773/help?revision=Dev73');
   const proposal=page.getByLabel('Proposed replacement wording — review proposal only',{exact:true});
   await proposal.waitFor();
   if(await proposal.inputValue())page.once('dialog',dialog=>dialog.accept());
   await page.getByRole('button',{name:'Use current text',exact:true}).click();
   assert((await proposal.inputValue()).includes('Current find Help'));
   await page.getByRole('button',{name:'Copy current text',exact:true}).click();
   if(engine==='chromium')assert.match(await page.evaluate(()=>navigator.clipboard.readText()),/Current find Help/);
   const wording='# '+engine+' '+name+' heading\n\nA revised paragraph.\n\n- First step\n- Second step';
   await proposal.fill(wording);
   if(engine==='chromium'){
    await proposal.focus();
    await proposal.evaluate(input=>input.setSelectionRange(0,5));
    await page.keyboard.press('Control+x');
    assert.equal(await proposal.inputValue(),wording.slice(5));
    await page.keyboard.press('Control+v');
    assert.equal(await proposal.inputValue(),wording);
   }
   assert.equal(await page.locator('.preview h1').textContent(),engine+' '+name+' heading');
   assert.equal(await page.locator('.preview li').count(),2);
   page.once('dialog',dialog=>dialog.dismiss());
   await page.getByRole('button',{name:'Use previous text',exact:true}).click();
   assert.equal(await proposal.inputValue(),wording);
   page.once('dialog',dialog=>dialog.dismiss());
   await page.getByRole('button',{name:'Next',exact:true}).click();
   assert.equal(await proposal.inputValue(),wording);
   await page.getByRole('button',{name:'Copy proposed wording',exact:true}).click();
   if(engine==='chromium')assert.equal((await page.evaluate(()=>navigator.clipboard.readText())).replace(/\r\n/g,'\n'),wording);
   await page.getByLabel('Help decision',{exact:true}).selectOption('Changes required');
   await page.getByLabel('Reviewer comments',{exact:true}).fill('Authored editorial test');
   await page.getByRole('button',{name:'Save Help review',exact:true}).click();
   await page.getByRole('status').filter({hasText:'Help review saved.'}).waitFor();
   await page.reload();await proposal.waitFor();assert.equal(await proposal.inputValue(),wording);
   const exported=await page.evaluate(async()=>await(await fetch('/help-feedback.json?revision=Dev73')).json());
   assert.equal(exported.decisions.at(-1).proposed,wording);
   assert.equal(exported.decisions.at(-1).comment,'Authored editorial test');
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   assert.deepEqual(errors,[]);
   await context.close();console.log('PASS Help copy/edit/save/export/guards '+engine+' '+name);
  }}finally{await browser.close();}
 }
})().catch(error=>{console.error(error);process.exitCode=1});
