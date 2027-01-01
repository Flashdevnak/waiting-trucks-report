import test from 'node:test';
import assert from 'node:assert/strict';
import {planCapturePages,validateRenderedPage} from './capture-page-plan.mjs';
const opts={headerHeight:100};
function verify(rows,pages,options=opts){
 assert.equal(pages.reduce((n,p)=>n+p.rowCount,0),rows.length);
 assert.deepEqual(pages.flatMap(p=>Array.from({length:p.rowCount},(_,i)=>p.start+i)),rows.map((_,i)=>i));
 for(const p of pages){
  assert.equal(p.height,Math.ceil(options.headerHeight)+rows.slice(p.start,p.end).reduce((n,h)=>n+Math.ceil(h),0));
  assert.equal(p.scale,1);assert.ok(p.rowCount>0);assert.ok(p.height<=8192);assert.ok(p.width*p.height<=16_000_000);
  assert.ok(validateRenderedPage(p,{width:p.width,height:p.height}));
 }
}
for(const count of [0,2,175,727,1579])test(`exact coverage / order ${count} synthetic rows`,()=>{const rows=Array.from({length:count},(_,i)=>[42.5,58,91.2][i%3]);const p=planCapturePages(rows,opts);verify(rows,p);if(count===2)assert.equal(p.length,1);console.log(`MS050_GEOMETRY ${count} rows ${p.length} pages`);});
test('exact height boundary stays on one page',()=>{const p=planCapturePages([8092],opts);verify([8092],p);assert.equal(p[0].height,8192)});
test('one extra fractional pixel splits before overflow',()=>{const r=[4000.1,4091.1];const p=planCapturePages(r,opts);verify(r,p);assert.equal(p.length,2)});
test('pixel budget tighter than dimension',()=>{const p=planCapturePages([4400,4400],{headerHeight:100,width:3000});assert.equal(p.length,2);assert.ok(p.every(x=>x.height*x.width<=16_000_000))});
test('one indivisible oversized row fails before output',()=>assert.throws(()=>planCapturePages([1,8093],opts),/ROW_EXCEEDS_CANVAS/));
test('header cannot consume whole page',()=>assert.throws(()=>planCapturePages([1],{headerHeight:8192}),/HEADER_EXCEEDS_CANVAS/));
test('reject malformed heights',()=>{for(const v of [0,-1,NaN,Infinity,'20',null,undefined])assert.throws(()=>planCapturePages([v],opts),/INVALID_ROW_HEIGHT/)});
test('reject invalid width/pixel parameters',()=>{for(const x of [{width:0},{width:8193},{maxPixels:10},{maxDimension:0},{maxPages:0}])assert.throws(()=>planCapturePages([1],{...opts,...x}),RangeError)});
test('page limit rejects partial plans',()=>assert.throws(()=>planCapturePages([8000,8000],{...opts,maxPages:1}),/PAGE_LIMIT/));
test('bounded row count',()=>assert.throws(()=>planCapturePages(Array(20001).fill(1),opts),/INVALID_ROW_COUNT/));
test('rendered layout growth requires remeasure / split',()=>{const [p]=planCapturePages([7000],opts);assert.equal(validateRenderedPage(p,{width:1800,height:8193}),false);assert.equal(validateRenderedPage(p,{width:1801,height:7100}),false);assert.equal(validateRenderedPage(p,{width:1800,height:7100.5}),false);assert.equal(validateRenderedPage(p,{width:1800,height:0}),false);assert.equal(validateRenderedPage(p,{width:1800,height:7200}),true)});
test('result immutable; input unchanged',()=>{const a=[42.2,60];const p=planCapturePages(a,opts);assert.deepEqual(a,[42.2,60]);assert.ok(Object.isFrozen(p)&&Object.isFrozen(p[0]));});
