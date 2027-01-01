// Review-only pure geometry planner. Not imported by DEV. No data / network I/O.
// Heights must be measured against the complete, same-width, styled table.
export function planCapturePages(rowHeights, {width=1800, headerHeight, maxDimension=8192, maxPixels=16_000_000, maxPages=100}={}) {
  const positiveInt = (v,label) => {
    if (!Number.isSafeInteger(v) || v<=0) throw new RangeError(`INVALID_${label}`);
    return v;
  };
  positiveInt(width,'WIDTH'); positiveInt(maxDimension,'DIMENSION');positiveInt(maxPixels,'PIXELS');positiveInt(maxPages,'PAGES');
  if (width > maxDimension || maxPixels < width) throw new RangeError('WIDTH_EXCEEDS_CANVAS');
  if (!Array.isArray(rowHeights) || rowHeights.length>20000) throw new RangeError('INVALID_ROW_COUNT');
  const round = (v,label) => {
    if (!Number.isFinite(v)||v<=0||v>Number.MAX_SAFE_INTEGER) throw new RangeError(`INVALID_${label}`);
    return Math.ceil(v);
  };
  const header=round(headerHeight,'HEADER'), maxHeight=Math.min(maxDimension,Math.floor(maxPixels/width));
  if (header>=maxHeight) throw new RangeError('HEADER_EXCEEDS_CANVAS');
  const heights=rowHeights.map(v=>round(v,'ROW_HEIGHT'));
  if (heights.some(h=>h>maxHeight-header)) throw new RangeError('ROW_EXCEEDS_CANVAS');
  const pages=[];let start=0,height=header;
  const emit=end=>{
    if(pages.length>=maxPages)throw new RangeError('PAGE_LIMIT');
    pages.push(Object.freeze({start,end,rowCount:end-start,width,height,scale:1}));
    start=end;height=header;
  };
  for(let i=0;i<heights.length;i++){
    if(height+heights[i]>maxHeight)emit(i);
    height+=heights[i];
  }
  if(start<heights.length)emit(heights.length);
  return Object.freeze(pages);
}
// The caller must independently remeasure the actual laid-out page (including
// repeated title/header/borders). Do not draw/download a page if this fails.
export function validateRenderedPage(page,{width,height},{maxDimension=8192,maxPixels=16_000_000}={}){
  return Boolean(page && page.scale===1 && Number.isSafeInteger(width)&&Number.isSafeInteger(height)&&width===page.width&&height>0&&width<=maxDimension&&height<=maxDimension&&width*height<=maxPixels);
}
