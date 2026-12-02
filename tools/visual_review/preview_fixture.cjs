/* Generate a development backend fixture, never frontend markup/styles. */
const fs=require('node:fs'),path=require('node:path');
const {initialiseFixture,fixture,version,tag,domain}=require('../fpa_dev63/test_ui.cjs');
function generate(out){
const args={fixture,version,tag,domain,map:false,baseline:false,wa:false,nt:null};
let code=`(${initialiseFixture.toString()})(${JSON.stringify(args)});`;
if(fs.existsSync(path.join(require('../fpa_dev63/test_ui.cjs').component,'provider_onboarding.json'))){
 const cp=require('node:child_process'),component=require('../fpa_dev63/test_ui.cjs').component;
 const config=JSON.parse(cp.execFileSync(process.env.FPA_PYTHON||'python',['-X','utf8','-B',path.join(__dirname,'../fpa_dev75/fixture.py'),component],{encoding:'utf8',maxBuffer:2000000}));
 config.version=version;
 code+=`\n(${require('../fpa_dev75/review_fixture.cjs').toString()})(${JSON.stringify(config)});`;
 code+=`\n(${require('../fpa_dev75/journey_picker.cjs').toString()})(${JSON.stringify(config)});`;
}
fs.writeFileSync(out,code);
}
module.exports=generate;
if(require.main===module)generate(process.argv[2]);
