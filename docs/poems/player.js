"use strict";
const $=id=>document.getElementById(id);
const video=$("film"), status=$("status"), play=$("play"), seek=$("seek"), opt=$("options");
const label={
  master:"Master volume",narration:"Narration",ambience:"Wind & room tone",movement:"Leaves, cloth & grit",
  wildlife:"Birds & wingbeats",water:"Water & spray",impacts:"Creaks & impacts"
};
const max={master:100,narration:150,ambience:200,movement:200,wildlife:200,water:200,impacts:200};
const defaults=Object.fromEntries(Object.keys(label).map(id=>[id,100]));
let levels={...defaults}, muted=false;
try{
  const saved=JSON.parse(localStorage.getItem("poem-mixer-v1")||"{}");
  for(const name of Object.keys(label)){
    if(Number.isFinite(saved[name]))levels[name]=Math.max(0,Math.min(max[name],saved[name]));
  }
}catch{}
const sliders={};
let context, master, compressor, pictureDelayNode, pictureDelay=0, activeSources=[], buffers={}, gains={}, anchor=null;
let manifest, selected, controller, generation=0, captions=false, pendingPlay=false, ready=false, fallback=false;
let stepTarget=null;
const speeds=[.25,.5,.75,1,1.25,1.5,1.75,2];
const mode=()=>fallback?"Approved stereo mix. Separate Foley controls are unavailable.":"Independent audio tracks ready.";
function persist(){try{localStorage.setItem("poem-mixer-v1",JSON.stringify(levels));}catch{}}

for(const [key,name] of Object.entries(label)){
  const row=document.createElement("div");
  row.className="mix-row";
  const l=document.createElement("label");
  l.htmlFor="mix-"+key;l.textContent=name;
  const i=document.createElement("input");
  i.id=l.htmlFor;i.type="range";i.min=0;i.max=max[key];i.value=levels[key];i.step=1;
  const value=document.createElement("output");
  value.htmlFor=i.id;value.textContent=levels[key]+"%";
  i.addEventListener("input",()=>setLevel(key,Number(i.value)));
  row.append(l,i,value);
  $("mixer").append(row);
  sliders[key]={i,value,row};
}

function setLevel(key,value){
  const next=Math.max(0,Math.min(max[key],value));
  levels[key]=next;
  sliders[key].i.value=next;
  sliders[key].value.textContent=next+"%";
  updateGains();persist();
}
function updateGains(){
  if(master)master.gain.setTargetAtTime(muted?0:levels.master/100,context.currentTime,.025);
  for(const [key,node] of Object.entries(gains)){
    node.gain.setTargetAtTime(levels[key]/100,context.currentTime,.025);
  }
  video.muted=!fallback||muted;
  if(fallback)video.volume=levels.master/100;
  $("mute").setAttribute("aria-pressed",muted);
  $("mute").textContent=muted?"Unmute":"Mute";
}
function setMixerAvailability(){
  const stems=manifest?.[selected]?.stems||{};
  for(const [name,{i,row}] of Object.entries(sliders)){
    const included=name==="master"||Object.hasOwn(stems,name);
    i.disabled=!included||(name!=="master"&&(!ready||fallback));
    row.hidden=!included;
  }
  $("mix-note").textContent=fallback?mode():"Adjust the layers independently. Levels are saved in this browser.";
}
function stopAudio(){
  for(const node of activeSources){
    try{node.stop();}catch{}
    node.disconnect();
  }
  activeSources=[];
  anchor=null;
}
function startAudio(){
  stopAudio();
  if(!ready||fallback||!context||context.state!=="running"||video.paused||video.seeking||video.ended)return;
  const offset=video.currentTime, time=context.currentTime+.016;
  for(const [name,buffer] of Object.entries(buffers)){
    if(offset>=buffer.duration)continue;
    const source=context.createBufferSource();
    source.buffer=buffer;
    source.playbackRate.setValueAtTime(video.playbackRate,time);
    source.connect(gains[name]);
    source.start(time,offset);
    activeSources.push(source);
  }
  anchor={video:offset,audio:time,rate:video.playbackRate};
}
function loadCaptions(){
  for(const track of video.textTracks)track.mode=captions?"showing":"disabled";
  $("captions").setAttribute("aria-pressed",captions);
}
function choose(key){
  if(!manifest?.[key]||selected===key)return;
  generation++;
  controller?.abort();
  if(pendingPlay)pendingPlay=false;
  video.pause();stopAudio();
  for(const node of Object.values(gains))node.disconnect();
  gains={};buffers={};ready=false;fallback=false;
  selected=key;
  window.currentFilmChapters=manifest[key].chapterStarts;
  stepTarget=null;
  for(const button of document.querySelectorAll("[data-film]"))button.setAttribute("aria-pressed",button.dataset.film===key);
  video.replaceChildren();
  const track=document.createElement("track");
  track.kind="subtitles";track.label="English";track.srclang="en";
  track.src=manifest[key].captions;
  track.addEventListener("load",loadCaptions);
  video.append(track);
  video.muted=true;video.src=manifest[key].video;
  play.disabled=false;play.textContent="Play";play.setAttribute("aria-label","Play");
  seek.value=0;seek.max=0;setMixerAvailability();loadCaptions();showClock();
  status.textContent="Press Play to load the sound mix.";
}
async function prepare(version){
  if(ready)return;
  controller=new AbortController();
  const signal=controller.signal;
  try{
    if(!context){
      const AC=window.AudioContext||window.webkitAudioContext;
      if(!AC)throw Error("Web Audio unavailable");
      context=new AC({sampleRate:48000});
      master=context.createGain();compressor=context.createDynamicsCompressor();
      compressor.threshold.value=-1;compressor.knee.value=0;compressor.ratio.value=20;
      compressor.attack.value=.003;compressor.release.value=.13;
      pictureDelayNode=context.createDelay(.5);
      pictureDelayNode.delayTime.value=pictureDelay;
      master.connect(compressor).connect(pictureDelayNode).connect(context.destination);
    }
    await context.resume();
    const entries=Object.entries(manifest[selected].stems);
    const loaded=await Promise.all(entries.map(async ([name,path])=>{
      const response=await fetch(path,{signal});
      if(!response.ok)throw Error("Audio track failed to load");
      return [name,await context.decodeAudioData(await response.arrayBuffer())];
    }));
    if(version!==generation)return;
    buffers=Object.fromEntries(loaded);
    for(const name of Object.keys(buffers)){
      gains[name]=context.createGain();
      gains[name].gain.value=levels[name]/100;
      gains[name].connect(master);
    }
  }catch(error){
    if(version!==generation||error.name==="AbortError")return;
    fallback=true;
    console.warn("Using approved stereo mix",error);
  }
  if(version!==generation)return;
  ready=true;updateGains();setMixerAvailability();
}
async function toggle(){
  if(pendingPlay||!selected)return;
  if(!video.paused){video.pause();return;}
  stepTarget=null;
  if(video.ended)video.currentTime=0;
  const version=generation;
  pendingPlay=true;play.disabled=true;
  status.textContent=ready?"Starting playback…":"Loading the independent audio tracks…";
  try{
    await prepare(version);
    if(version!==generation)return;
    if(context&&context.state!=="running"&&!fallback){await context.resume();}
    if(version!==generation)return;
    await video.play();
  }catch(error){
    if(version===generation)status.textContent="Playback could not start. Press Play to try again.";
  }finally{
    if(version===generation){pendingPlay=false;play.disabled=false;}
  }
}
function time(seconds){
  const n=Math.floor(Number.isFinite(seconds)?seconds:0);
  return Math.floor(n/60)+":"+String(n%60).padStart(2,"0");
}
function showClock(){
  if(Number.isFinite(video.duration)){
    seek.max=video.duration;
    seek.value=video.currentTime;
  }
  $("clock").textContent=time(video.currentTime)+" / "+time(video.duration);
  seek.setAttribute("aria-valuetext",time(video.currentTime));
}
function jump(target,frame=null){
  if(!Number.isFinite(video.duration))return;
  stepTarget=frame;
  video.currentTime=Math.max(0,Math.min(video.duration,target));
}
function stepFrame(delta){
  if(!video.paused||!selected||!Number.isFinite(video.duration))return;
  const {fps,frames}=manifest[selected];
  const current=stepTarget??Math.min(frames-1,Math.floor(video.currentTime*fps+0.0002));
  const frame=Math.max(0,Math.min(frames-1,current+delta));
  if(frame!==current)jump((frame+.5)/fps,frame);
}
function seekPercent(percent){jump(video.duration*percent/100);}
function changeSpeed(delta){
  const at=speeds.indexOf(video.playbackRate);
  video.playbackRate=speeds[Math.max(0,Math.min(speeds.length-1,(at<0?3:at)+delta))];
}
function chapter(delta){
  if(!selected)return;
  const starts=manifest[selected].chapterStarts;
  const time=video.currentTime;
  const found=delta>0?starts.find(start=>start>time+.08):starts.findLast(start=>start<time-.08);
  jump(found??(delta>0?video.duration:0));
}
function nextFilm(delta){
  if(!selected)return;
  const films=Object.keys(manifest);
  const next=films[films.indexOf(selected)+delta];
  if(!next)return;
  choose(next);
  void toggle();
}
function stopPlayback(){
  video.pause();jump(0);
}
function shortcutsHelp(){
  opt.hidden=false;
  $("settings").setAttribute("aria-expanded","true");
  const details=opt.querySelector("details");
  details.open=true;
  details.querySelector("summary").focus();
}
function toggleMini(){
  const minimized=$("player").classList.toggle("mini-player");
  $("miniplayer").textContent=minimized?"Restore player":"Miniplayer";
  $("miniplayer").setAttribute("aria-pressed",minimized);
}
function bindMediaKeys(){
  if(!navigator.mediaSession)return;
  const actions={
    play:()=>{if(video.paused)void toggle();},
    pause:()=>video.pause(),
    stop:stopPlayback,
    nexttrack:()=>nextFilm(1),previoustrack:()=>nextFilm(-1)
  };
  for(const [name,action] of Object.entries(actions)){
    try{navigator.mediaSession.setActionHandler(name,action);}catch{}
  }
}

function toggleMute(){muted=!muted;updateGains();}
function toggleCaptions(){captions=!captions;loadCaptions();}
async function full(){
  try{
    if(document.fullscreenElement)await document.exitFullscreen();
    else await $("player").requestFullscreen();
  }catch{status.textContent="Fullscreen is unavailable in this browser or window.";}
}
document.addEventListener("fullscreenchange",()=>{
  const entered=Boolean(document.fullscreenElement);
  $("fullscreen").textContent=entered?"Exit fullscreen":"Fullscreen";
  $("fullscreen").setAttribute("aria-pressed",entered);
});
video.addEventListener("picturedelay",event=>{
  pictureDelay=event.detail;
  if(pictureDelayNode)pictureDelayNode.delayTime.setValueAtTime(pictureDelay,context.currentTime);
});
video.addEventListener("loadedmetadata",()=>{showClock();loadCaptions();});
video.addEventListener("timeupdate",()=>{
  showClock();
  if(anchor&&context&&context.currentTime>anchor.audio+.5&&!video.paused&&!video.seeking&&
     Math.abs(anchor.video+(context.currentTime-anchor.audio)*anchor.rate-video.currentTime)>.12)startAudio();
});
video.addEventListener("playing",()=>{
  play.textContent="Pause";play.setAttribute("aria-label","Pause");status.textContent=mode();startAudio();
});
for(const event of ["pause","waiting","seeking","ended"]){
  video.addEventListener(event,()=>{
    stopAudio();
    if(event==="pause"||event==="ended"){play.textContent="Play";play.setAttribute("aria-label","Play");}
    if(event==="ended")status.textContent="Film finished.";
  });
}
video.addEventListener("seeked",()=>{showClock();if(video.readyState>=3&&!video.paused)startAudio();});
video.addEventListener("ratechange",()=>{
  $("speed").textContent=video.playbackRate+"×";
  if(!video.paused)startAudio();
});
video.addEventListener("error",()=>{if(selected)status.textContent="The film could not load.";});
play.onclick=toggle;video.onclick=toggle;
seek.oninput=()=>jump(Number(seek.value));
$("mute").onclick=toggleMute;
$("captions").onclick=toggleCaptions;
$("fullscreen").onclick=full;
$("miniplayer").onclick=toggleMini;
bindMediaKeys();
$("settings").onclick=()=>{
  opt.hidden=!opt.hidden;
  $("settings").setAttribute("aria-expanded",!opt.hidden);
};
$("reset").onclick=()=>{for(const [key,value] of Object.entries(defaults))setLevel(key,value);};
document.querySelectorAll("[data-film]").forEach(button=>button.onclick=()=>choose(button.dataset.film));
document.addEventListener("keydown",e=>{
  if(e.metaKey||e.defaultPrevented||
     (e.target!==seek&&e.target.closest("input,select,textarea,[contenteditable]")))return;
  if(e.key===" "&&e.target.closest("button,summary"))return;
  const key=e.key.toLowerCase();
  const chapterModifier=e.ctrlKey&&!e.altKey||e.altKey&&!e.ctrlKey&&/Mac/.test(navigator.platform);
  if((e.ctrlKey||e.altKey)&&!(chapterModifier&&["arrowleft","arrowright"].includes(key)))return;
  const actions={
    " ":toggle,k:toggle,mediaplaypause:toggle,mediastop:stopPlayback,
    mediatracknext:()=>nextFilm(1),mediatrackprevious:()=>nextFilm(-1),
    arrowleft:()=>chapterModifier?chapter(-1):jump(video.currentTime-5),
    arrowright:()=>chapterModifier?chapter(1):jump(video.currentTime+5),
    j:()=>jump(video.currentTime-10),l:()=>jump(video.currentTime+10),
    arrowup:()=>setLevel("master",levels.master+5),arrowdown:()=>setLevel("master",levels.master-5),
    m:toggleMute,c:toggleCaptions,f:full,home:()=>jump(0),end:()=>jump(video.duration),
    ",":()=>stepFrame(-1),".":()=>stepFrame(1),"<":()=>changeSpeed(-1),">":()=>changeSpeed(1),
    "?":shortcutsHelp,i:toggleMini
  };
  const action=/^[0-9]$/.test(key)?()=>seekPercent(Number(key)*10):
    e.shiftKey&&key==="n"?()=>nextFilm(1):e.shiftKey&&key==="p"?()=>nextFilm(-1):actions[key];
  if(action){e.preventDefault();action();}
});
play.disabled=true;
setMixerAvailability();
fetch("assets/manifest.json").then(r=>{if(!r.ok)throw Error("Missing film manifest");return r.json();})
  .then(m=>{manifest=m;choose("autumn");})
  .catch(()=>{status.textContent="Open the player through its local launcher to load the film files.";});
