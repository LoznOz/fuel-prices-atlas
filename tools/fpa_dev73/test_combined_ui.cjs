/* Actual combined Stats renderer with synthetic observations and no external I/O. */
const assert=require('node:assert/strict');
module.exports=async function verifyCombined(page,root,{out,theme,device}){
 const evidence=await page.evaluate(()=>{
  const base=panel.rows[0];if(!base)throw Error('Missing authored base price');
  panel.showSection('stats');
  const box=panel.el('div','',panel.pages.stats);box.className='combined-test-result';
  const future=new Date(Date.now()+3600000).toISOString();
  const nsw={...base,provider:'NSW',station_name:'Authored NSW winner',price_exact:'2.199',display_until:future};
  const wa={...base,provider:'WA',station_name:'Authored WA winner',price_exact:'1.999',effective_from:new Date(Date.now()-3600000).toISOString(),display_until:future};
  const vic={...base,provider:'VIC',station_name:'Authored VIC winner',price_exact:'3.445',freshness:{publication_delayed:true},temporal:{publication_delay_hours:24},display_until:future};
  const stats={selection:{fuel:'premium_diesel',jurisdiction:'AU'},jurisdictions:['NSW','VIC','WA'],
   temporal_groups:{current:{count:1,lowest:nsw,highest:nsw},daily_locked:{count:1,lowest:wa,highest:wa},delayed_24h:{count:1,lowest:vic,highest:vic}},
   combined:{lowest:wa,highest:vic},combined_until:future};
  const old=panel.statisticsPreview;
  panel.renderStatisticsGroups(box,stats);
  const normal=box.innerText;
  // Negative witness: a distinguishable cached winner proves the renderer reads
  // the shared cached result rather than performing an independent full sort.
  panel.renderStatisticsGroups(box,{...stats,combined:{lowest:{...wa,station_name:'Authored cached winner'},highest:vic}});
  const cached=box.innerText;
  panel.renderStatisticsGroups(box,{...stats,combined:{lowest:{...wa,station_name:'Expired cached winner'},highest:vic},combined_until:new Date(Date.now()-1000).toISOString()});
  const expired=box.innerText;
  panel.renderStatisticsGroups(box,stats);
  panel.statisticsPreview=old;
  return {normal,cached,expired};
 });
 assert.match(evidence.normal,/Authored WA winner/);assert.match(evidence.normal,/Authored VIC winner/);
 assert.match(evidence.cached,/Authored cached winner/);
 assert.doesNotMatch(evidence.expired,/Expired cached winner/);assert.match(evidence.expired,/Authored WA winner/);
 if(out&&device==='phone')await root.locator('.combined-test-result').screenshot({path:require('node:path').join(out,'combined-'+theme+'-'+device+'.png')});
 await page.evaluate(()=>{panel.shadowRoot.querySelector('.combined-test-result')?.remove();panel.showSection('home');});
};
