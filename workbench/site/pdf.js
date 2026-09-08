/* PDF.js 在隔离的阅读页面渲染一页，页码按原文 URL 记忆，更新文件后仍可续读。 */
import {getDocument, GlobalWorkerOptions} from './vendor/pdfjs/pdf.mjs';
GlobalWorkerOptions.workerSrc='./vendor/pdfjs/pdf.worker.mjs';
const byId=id=>document.getElementById(id), status=byId('status'), canvas=byId('canvas');
let documentPdf, pageNumber=1, rendering=false;
const url=new URL(new URLSearchParams(location.search).get('url'),location.origin);
if(url.origin!==location.origin)throw Error('阅读器只接受本项目提供的 PDF。');
byId('original').href=url.href;
const identity=new URL(url);identity.searchParams.delete('revision');
const key='gm-pdf-page:'+identity.href;
try{pageNumber=Number(localStorage.getItem(key))||1;}catch{/* 无存储权限时从第一页开始。 */}
async function draw(){
  if(rendering||!documentPdf)return;
  rendering=true;byId('page').disabled=byId('zoom').disabled=byId('previous').disabled=byId('next').disabled=true;
  try{
    pageNumber=Math.max(1,Math.min(documentPdf.numPages,Math.floor(pageNumber)||1));
    const page=await documentPdf.getPage(pageNumber),natural=page.getViewport({scale:1});
    const scale=byId('zoom').value==='fit'?Math.max(.3,(innerWidth-36)/natural.width):Number(byId('zoom').value);
    const viewport=page.getViewport({scale}),ratio=Math.min(devicePixelRatio||1,2);
    canvas.width=Math.ceil(viewport.width*ratio);canvas.height=Math.ceil(viewport.height*ratio);
    canvas.style.width=viewport.width+'px';canvas.style.height=viewport.height+'px';
    await page.render({canvasContext:canvas.getContext('2d'),viewport,transform:ratio===1?null:[ratio,0,0,ratio,0,0]}).promise;
    const text=await page.getTextContent();byId('text').textContent=text.items.map(item=>item.str+(item.hasEOL?'\n':' ')).join('');
    byId('page').value=pageNumber;canvas.setAttribute('aria-label',`PDF 第 ${pageNumber} 页`);
    status.textContent=`第 ${pageNumber} 页已载入`;try{localStorage.setItem(key,String(pageNumber));}catch{}
  }catch(error){status.textContent='PDF 阅读失败：'+error.message;}
  finally{rendering=false;byId('page').disabled=byId('zoom').disabled=false;byId('previous').disabled=pageNumber<=1;byId('next').disabled=pageNumber>=documentPdf.numPages;}
}
byId('previous').onclick=()=>{pageNumber--;draw();};byId('next').onclick=()=>{pageNumber++;draw();};
byId('page').onchange=()=>{pageNumber=Number(byId('page').value);draw();};byId('zoom').onchange=draw;
try{
  documentPdf=await getDocument({url:url.href,cMapUrl:'./vendor/pdfjs/cmaps/',cMapPacked:true,standardFontDataUrl:'./vendor/pdfjs/standard_fonts/',wasmUrl:'./vendor/pdfjs/wasm/',isEvalSupported:false}).promise;
  byId('total').textContent=documentPdf.numPages;byId('page').max=documentPdf.numPages;await draw();
}catch(error){status.textContent='无法读取 PDF：'+error.message+'。可通过下载原文查看。';}
