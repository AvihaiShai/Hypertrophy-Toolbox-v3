// Shared ordinary-rendering measurements for the remaining #736 groups.
const {chromium,expect}=require('@playwright/test');
const Axe=require('@axe-core/playwright').default;
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');

async function settleOrdinary(page) {
  await page.evaluate(async()=>{
    await document.fonts.ready;
    // Observe the ordinary resting state without changing any animation or transition.
    for(let pass=0;pass<4;pass++){
      await new Promise(resolve=>requestAnimationFrame(resolve));
      const active=document.getAnimations().filter(animation=>animation.playState==='running'
        && Number.isFinite(animation.effect?.getComputedTiming().endTime));
      if(!active.length)break;
      await Promise.all(active.map(animation=>animation.finished.catch(()=>{})));
    }
  });
}

async function captureGroup(group,run) {
  const [base,output]=process.argv.slice(2);
  const id=await(await fetch(base+'/__ordinary_fixture')).json();
  assert.equal(id.database,path.join(output,'runtime','data','database.db'));
  assert.equal(id.runtime,path.join(output,'runtime'));
  assert.equal(id.root,path.resolve(__dirname,'../..'));
  assert.equal(id.group,group);
  const source=JSON.parse(fs.readFileSync(path.join(output,'source.json'),'utf8'));
  assert.equal(id.head,source.head);
  assert.equal(id.app_source,source.app_source);
  assert.equal(new URL(base).hostname,'127.0.0.1');
  assert.ok(!['','5000','5060','5061'].includes(new URL(base).port));
  const browser=await chromium.launch(),records=[];
  async function scenario(width,theme,scale,actions) {
    const context=await browser.newContext({viewport:{width,height:width===768?1024:width>=1360?900:844},
      deviceScaleFactor:1,locale:'en-US',timezoneId:'Asia/Jerusalem'});
    try {
      await context.addCookies([{name:'ui-scale-level',value:String(scale),url:base}]);
      await context.addInitScript(({theme,scale})=>{
        localStorage.setItem('darkMode',String(theme==='dark'));localStorage.setItem('ui-scale-level',String(scale));
      },{theme,scale});
      const page=await context.newPage(),errors=[];
      page.on('pageerror',e=>errors.push({type:'page',text:e.message}));
      page.on('console',m=>{if(m.type()==='error')errors.push({type:'console',text:m.text()});});
      const capture=async(state,measure,{axe=false,allowError=()=>false,bands=true}={})=>{
        const key=[state,width,theme,'scale'+scale].join('-');
        assert.ok(!records.some(c=>c.key===key));
        await settleOrdinary(page);
        if (group==='step4-home') {
          // Focus/activation can start a native smooth scroll which is absent from getAnimations().
          const settled=await page.evaluate(async()=>{
            let y=scrollY, stable=0;
            for(let i=0;i<70 && stable<5;i++){
              await new Promise(done=>setTimeout(done,40));
              stable=Math.abs(scrollY-y)<0.5 ? stable+1 : 0;
              y=scrollY;
            }
            return stable>=5;
          });
          assert.ok(settled,key+' viewport did not reach its natural scroll destination');
        }
        await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
        await expect(page.locator('html')).toHaveAttribute('data-scale',String(scale));
        const record={key,width,theme,scale,errors:errors.splice(0),result:await page.evaluate(measure)};
        const homeGeometry = () => page.evaluate(() => {
          const bounds = selector => {
            const target=document.querySelector(selector);
            if (!target) return null;
            const {x,y,width,height}=target.getBoundingClientRect();
            return [x,y,width,height];
          };
          return {view:[innerWidth,innerHeight,scrollX,scrollY],bar:bounds('.navbar'),
            dialog:bounds('#eraseDataModal .modal-dialog'),confirm:bounds('#confirmEraseBtn'),
            trigger:bounds('#eraseDataBtn'), focus:document.activeElement.id || document.activeElement.tagName};
        });
        if (group==='step4-home') {
          record.viewportBefore=await homeGeometry();
          await page.screenshot({path:path.join(output,key+'-viewport.png')});
          record.viewportAfter=await homeGeometry();
          assert.deepEqual(record.viewportAfter,record.viewportBefore,key+' moved during the ordinary viewport acquisition');
          await page.screenshot({path:path.join(output,key+'.png'),fullPage:true});
        }
        if(axe) {
          const scan=new Axe({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']);
          if(typeof axe==='string') scan.include(axe);
          record.axe=(await scan.analyze()).violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}));
        }
        if (group!=='step4-home') {
          await page.screenshot({path:path.join(output,key+'-viewport.png')});
          await page.screenshot({path:path.join(output,key+'.png'),fullPage:true});
        } else if (axe) {
          record.afterAxe=await homeGeometry();
          const [, , x,y]=record.viewportBefore.view;
          if (record.afterAxe.view[2]!==x || record.afterAxe.view[3]!==y) {
            await page.evaluate(([left,top])=>scrollTo({left,top,behavior:'instant'}),[x,y]);
          }
        }
        if(group==='step4-profile' && bands) await require('./step4-profile/ordinary-bands.cjs').captureProfileBands(page,output,key);
        records.push(record);fs.writeFileSync(path.join(output,'metrics.json'),JSON.stringify(records,null,2));
        assert.deepEqual(record.errors.filter(e=>!allowError(e)),[],key);
      };
      await actions({page,capture,base,width,theme,scale});
    }finally{await context.close();}
  }
  async function api(url,method='GET',data) {
    const response=await fetch(base+url,{method,headers:{'Content-Type':'application/json','X-Requested-With':'XMLHttpRequest'},
      body:data===undefined?undefined:JSON.stringify(data)});
    assert.ok(response.ok,url+' '+response.status);
    const envelope=await response.json();assert.ok(envelope.ok===true || envelope.status==='success');return envelope.data;
  }
  try {await run({base,output,scenario,api});}finally{await browser.close();}
  fs.writeFileSync(path.join(output,'complete.json'),JSON.stringify({states:records.map(r=>r.key),
    browser:browser.version(),head:source.head},null,2));
  console.log('Captured',records.length,'ordinary states',output);
}

module.exports={captureGroup,expect,assert,settleOrdinary};
