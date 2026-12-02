const assert=require('node:assert/strict');

const categories=[
 'Favourites','Navigation preferences','Appearance & display','Manage sources',
 'Backup & restore','Advanced & diagnostics',
];

async function assertSettingsOverview(page,root){
 assert.equal(await page.evaluate(()=>panel.section),'settings','Settings overview must be the active page');
 assert.equal(await page.evaluate(()=>!!panel.activeSettingsCategory),false,'No category may remain selected');
 assert.deepEqual(await root.locator('#settings>.settings-category>summary').allTextContents(),categories.map(title=>title==='Advanced & diagnostics'&&Number(/\.dev(\d+)/.exec(require('./test_ui.cjs').version)?.[1])>=76?'Diagnostics & support':title));
 assert.equal(await root.locator('#settings>.settings-category:visible').count(),6,'All six Settings categories must be visible');
 assert.equal(await root.locator('#settings>.settings-return:visible').count(),0,'Category Back control must be hidden at overview');
}

module.exports={assertSettingsOverview};
