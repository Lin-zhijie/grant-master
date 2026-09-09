/* 连续 PDF 阅读：保留每页占位，只渲染视窗附近页面，滚动不切换文档。 */
import {getDocument,GlobalWorkerOptions} from './vendor/pdfjs/pdf.mjs';
GlobalWorkerOptions.workerSrc='./vendor/pdfjs/pdf.worker.mjs';
const el=id=>document.getElementById(id),status=el('status'),pages=el('pages');
const url=new URL(new URLSearchParams(location.search).get('url'),location.origin);
if(url.origin!==location.origin)throw Error('阅读器只接受本项目提供的 PDF。');
el('original').href=url.href;
const identity=new URL(url);identity.searchParams.delete('revision');const key='gm-pdf-page:'+identity.href;
let pdf,observer,generation=0,queue=[],running=false,current=1;
try{current=Number(localStorage.getItem(key))||1;}catch{}
function select(number){current=Math.max(1,Math.min(pdf.numPages,Number(number)||1));el('page').value=current;el('previous').disabled=current===1;el('next').disabled=current===pdf.numPages;try{localStorage.setItem(key,String(current));}catch{}}
function jump(number){select(number);const box=pages.children[current-1];if(box)window.scrollTo({top:box.offsetTop-document.querySelector('header').offsetHeight-14});}
function scaleFor(page){return el('zoom').value==='fit'?Math.max(.2,(innerWidth-40)/page.getViewport({scale:1}).width):Number(el('zoom').value);}
async function drain(){
  if(running)return;running=true;
  try{while(queue.length){
    const {box,version}=queue.shift();if(version!==generation||!box.isConnected||box.dataset.ready==='yes')continue;
    const page=await pdf.getPage(Number(box.dataset.page));if(version!==generation)continue;
    const viewport=page.getViewport({scale:scaleFor(page)}),ratio=Math.min(devicePixelRatio||1,2),canvas=document.createElement('canvas');
    box.style.width=viewport.width+'px';box.style.minHeight=viewport.height+'px';canvas.width=Math.ceil(viewport.width*ratio);canvas.height=Math.ceil(viewport.height*ratio);canvas.style.width=viewport.width+'px';canvas.style.height=viewport.height+'px';canvas.setAttribute('aria-label',`PDF 第 ${box.dataset.page} 页`);
    await page.render({canvasContext:canvas.getContext('2d'),viewport,transform:ratio===1?null:[ratio,0,0,ratio,0,0]}).promise;
    if(version!==generation)continue;
    const content=await page.getTextContent();if(version!==generation)continue;
    const detail=document.createElement('details'),summary=document.createElement('summary'),text=document.createElement('p');summary.textContent=`第 ${box.dataset.page} 页文本（辅助阅读）`;text.className='page-text';text.textContent=content.items.map(x=>x.str+(x.hasEOL?'\n':' ')).join('');detail.append(summary,text);box.replaceChildren(canvas,detail);box.dataset.ready='yes';status.textContent=`连续阅读 · 共 ${pdf.numPages} 页`;
  }}catch(error){status.textContent='页面载入失败：'+error.message;}finally{running=false;}
}
async function layout(){
  const version=++generation;observer?.disconnect();queue=[];const first=await pdf.getPage(1);if(version!==generation)return;
  const viewport=first.getViewport({scale:scaleFor(first)});pages.replaceChildren();
  for(let n=1;n<=pdf.numPages;n++){const box=document.createElement('section');box.className='pdf-page';box.dataset.page=n;box.style.width=viewport.width+'px';box.style.minHeight=viewport.height+'px';box.textContent=`第 ${n} 页`;pages.append(box);}
  observer=new IntersectionObserver(entries=>{for(const entry of entries)if(entry.isIntersecting){queue.push({box:entry.target,version});}drain();},{rootMargin:'700px'});
  for(const box of pages.children)observer.observe(box);jump(current);
}
let scrollTimer;
addEventListener('scroll',()=>{clearTimeout(scrollTimer);scrollTimer=setTimeout(()=>{
  if(!pdf)return;
  let nearest,dist=Infinity;
  for(const box of pages.children){const rect=box.getBoundingClientRect(),d=Math.abs(rect.top-80);if(d<dist){dist=d;nearest=box;}
    // 限制长文档的位图驻留；保留占位高度，回滚时由观察器重新渲染。
    if(box.dataset.ready==='yes'&&(rect.bottom < -2500||rect.top > innerHeight+2500)){box.replaceChildren();delete box.dataset.ready;}
  }
  if(nearest)select(nearest.dataset.page);
},100);},{passive:true});
el('previous').onclick=()=>jump(current-1);el('next').onclick=()=>jump(current+1);el('page').onchange=()=>jump(el('page').value);el('zoom').onchange=layout;
let resizeTimer;addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(pdf&&el('zoom').value==='fit')layout();},150);});
try{pdf=await getDocument({url:url.href,cMapUrl:'./vendor/pdfjs/cmaps/',cMapPacked:true,standardFontDataUrl:'./vendor/pdfjs/standard_fonts/',wasmUrl:'./vendor/pdfjs/wasm/',isEvalSupported:false}).promise;el('total').textContent=pdf.numPages;el('page').max=pdf.numPages;await layout();}catch(error){status.textContent='无法读取 PDF：'+error.message+'。可下载原文查看。';}
