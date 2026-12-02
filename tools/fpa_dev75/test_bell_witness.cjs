const assert=require('node:assert/strict');
const {playwright,mount,origin,tag}=require('../fpa_dev63/test_ui.cjs');
const {captureHtml}=require('../visual_review/capture_state.cjs');
(async()=>{
 const browser=await playwright.chromium.launch({headless:true});
 try{
  const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
  await ctx.route('**/*',r=>r.request().url()===origin+'/fpa-fuelcheck-review'?r.fulfill({contentType:'text/html',body:captureHtml(tag)}):r.abort());
  const page=await ctx.newPage();await mount(page);
  await page.evaluate(()=>{panel.issueData={issues:[]};panel.renderIssueIndicator();});
  const visible=await page.locator(tag+' .issue-bell').isVisible();
  assert.equal(visible,process.env.FPA_EXPECT_BASELINE_DEFECT==='1');
  console.log(JSON.stringify({expected_baseline_defect:process.env.FPA_EXPECT_BASELINE_DEFECT==='1',zero_count_bell_visible:visible,outcome:'PASS'}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
