"use strict";

const fs=require("node:fs");
const http=require("node:http");
const path=require("node:path");
const {pipeline}=require("node:stream");
const {chromium}=require("playwright");
const site=path.resolve(process.argv[2]);
const out=path.resolve(process.argv[3]);
const mime={".html":"text/html; charset=utf-8",".png":"image/png",".wav":"audio/wav",".json":"application/json"};
const server=http.createServer((req,res)=>{
  const url=new URL(req.url,"http://localhost");
  const route=url.pathname==="/"?"/index.html":url.pathname;
  if(!/^\/(?:index\.html|assets\/[A-Za-z0-9_.-]+)$/.test(route)){
    res.writeHead(404).end();return;
  }
  const file=site+route;
  if(!fs.existsSync(file)){res.writeHead(404).end();return;}
  res.writeHead(200,{"Content-Type":mime[path.extname(file)],"Content-Length":fs.statSync(file).size});
  pipeline(fs.createReadStream(file),res,()=>{});
});
async function main(){
  fs.mkdirSync(out,{recursive:true});
  await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
  let browser;
  const errors=[];
  try{
    browser=await chromium.launch({args:["--use-angle=swiftshader","--enable-unsafe-swiftshader",
      "--autoplay-policy=no-user-gesture-required"]});
    const page=await browser.newPage({viewport:{width:1360,height:920}});
    page.on("console",m=>{if(m.type()==="error")errors.push(m.text());});
    page.on("pageerror",e=>errors.push(String(e)));
    page.on("requestfailed",r=>errors.push(r.url()+" "+r.failure()?.errorText));
    await page.goto(`http://127.0.0.1:${server.address().port}/?automation`);
    await page.waitForFunction(()=>Boolean(window.granary),null,{timeout:25000});
    for(const frame of [0,127,253]){
      const url=await page.evaluate(frame=>window.granary.capture(frame),frame);
      fs.writeFileSync(path.join(out,`live-${String(frame).padStart(3,"0")}.png`),
        Buffer.from(url.split(",")[1],"base64"));
    }
    const report=await page.evaluate(()=>window.granary.test());
    report.browserVersion=browser.version();
    report.browserErrors=errors;
    if(!report.gpuTimerAvailable) report.gpuTimerNote="GPU duration unavailable. Fence observations include polling delay.";
    fs.writeFileSync(path.join(out,"playback.json"),JSON.stringify(report,null,2)+"\n");
    await page.screenshot({path:path.join(out,"playback-summary.png")});
    if(errors.length || report.finishReason!=="audio ended" ||
       report.renderedFrames+report.skippedFrames!==254 ||
       Math.abs(report.finalMediaClockSeconds-254/24)>.02){
      throw Error("Playback correctness check failed");
    }
    console.log(JSON.stringify(report));
  }catch(e){
    fs.writeFileSync(path.join(out,"browser-error.txt"),String(e.stack||e)+"\n"+errors.join("\n"));
    throw e;
  }finally{
    try{if(browser)await browser.close();}
    finally{server.close();}
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
