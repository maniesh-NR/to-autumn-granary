"use strict";

// Interpolate two 24p frames in one WebGL draw. The video decoder remains
// synchronized to the original media clock; interpolation never seeks it.
(() => {
  const video=document.getElementById("film");
  const canvas=document.getElementById("interpolated-picture");
  const caption=document.getElementById("interpolated-caption");
  const pick=document.getElementById("frame-rate");
  const output=document.getElementById("frame-status");
  const periods=[24,30,48,50,60,72,75,90,96,100,120,144,165,180,200,240];
  let mode="auto";
  try{
    const saved=localStorage.getItem("poem-frame-rate");
    if([...pick.options].some(option=>option.value===saved))mode=saved;
  }catch{}
  pick.value=mode;
  let gl,program,textures,blend,fpsDisplay=null,callback=0,paint=0,measureId=0;
  let displayedSeconds=0,latest=null,earlier=null,nextDue=0,textureIndex=0;
  let renderer="",software=false,softwareKnown=false,unavailable=false,visible=false;
  let captureCount=0,drawCount=0;
  const sourceFps=24;
  const setVisible=(on,seconds=0)=>{
    canvas.hidden=!on;
    if(on!==visible||Math.abs(displayedSeconds-seconds)>.001){
      visible=on;
      displayedSeconds=seconds;
      video.dispatchEvent(new CustomEvent("picturedelay",{detail:seconds}));
    }
    showCaption();
  };
  function showCaption(){
    const tracks=Array.from(video.textTracks).filter(t=>t.mode==="showing");
    const current=tracks.flatMap(t=>Array.from(t.activeCues||[]))
      .map(cue=>cue.getCueAsHTML?.().textContent||cue.text).join("\n");
    caption.textContent=current;
    caption.hidden=!visible||!current;
  }
  const outputRate=()=>{
    if(mode==="native"||unavailable)return sourceFps;
    const asked=mode==="auto"?(fpsDisplay||sourceFps):Number(mode);
    return Math.min(240,asked,fpsDisplay||240);
  };
  const strategy=()=>outputRate()>sourceFps;
  function status(){
    const measured=fpsDisplay===null?"Display rate measuring…":`Browser refresh ≈ ${fpsDisplay} Hz.`;
    let current;
    if(unavailable)current="Native video. WebGL 2 interpolation unavailable.";
    else if(!strategy())current="Native 24 fps film.";
    else current=`Up to ${outputRate()} fps with frame blending.`;
    output.textContent=`${measured} ${current}${renderer?" Renderer: "+renderer:""}`;
  }
  function measure(){
    const id=++measureId;
    let previous, ticks=[];
    function sample(now){
      if(id!==measureId||document.hidden)return;
      if(previous!==undefined){
        const diff=now-previous;
        if(diff>=2&&diff<=100)ticks.push(diff);
      }
      previous=now;
      if(ticks.length<32){requestAnimationFrame(sample);return;}
      ticks.sort((a,b)=>a-b);
      const estimate=1000/ticks[Math.floor(ticks.length*.30)];
      const close=periods.reduce((a,b)=>Math.abs(a-estimate)<Math.abs(b-estimate)?a:b);
      fpsDisplay=Math.max(1,Math.min(240,Math.abs(close-estimate)/estimate<.045?close:Math.round(estimate)));
      status();
      if(!video.paused)start();
    }
    if(!document.hidden)requestAnimationFrame(sample);
  }
  function compile(type,source){
    const shader=gl.createShader(type);
    gl.shaderSource(shader,source);gl.compileShader(shader);
    if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader));
    return shader;
  }
  function enable(){
    if(gl)return true;
    if(unavailable||typeof video.requestVideoFrameCallback!=="function"){unavailable=true;return false;}
    try{
      gl=canvas.getContext("webgl2",{alpha:false,antialias:false,depth:false,stencil:false,
        powerPreference:"default",preserveDrawingBuffer:false});
      if(!gl)throw Error("WebGL 2 unavailable");
      const debug=gl.getExtension("WEBGL_debug_renderer_info");
      renderer=debug?gl.getParameter(debug.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER);
      software=/swiftshader|llvmpipe|softpipe|software|warp|lavapipe/i.test(renderer);
      softwareKnown=Boolean(debug)||software;
      program=gl.createProgram();
      const vertex=compile(gl.VERTEX_SHADER,`#version 300 es
        out vec2 uv;
        void main(){
          vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
          uv=vec2(p.x,1.0-p.y);
          gl_Position=vec4(p*2.0-1.0,0,1);
        }`);
      const fragment=compile(gl.FRAGMENT_SHADER,`#version 300 es
        precision mediump float;
        uniform sampler2D a,b;
        uniform float fraction;
        in vec2 uv;
        out vec4 color;
        void main(){ color=vec4(mix(texture(a,uv).rgb,texture(b,uv).rgb,fraction),1); }`);
      gl.attachShader(program,vertex);gl.attachShader(program,fragment);gl.linkProgram(program);
      if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
      gl.deleteShader(vertex);gl.deleteShader(fragment);
      gl.useProgram(program);
      gl.uniform1i(gl.getUniformLocation(program,"a"),0);
      gl.uniform1i(gl.getUniformLocation(program,"b"),1);
      blend=gl.getUniformLocation(program,"fraction");
      textures=[gl.createTexture(),gl.createTexture()];
      for(let i=0;i<textures.length;i++){
        gl.activeTexture(gl.TEXTURE0+i);gl.bindTexture(gl.TEXTURE_2D,textures[i]);
        gl.texStorage2D(gl.TEXTURE_2D,1,gl.RGBA8,1280,720);
        for(const key of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,key,gl.LINEAR);
        for(const key of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,key,gl.CLAMP_TO_EDGE);
      }
      gl.viewport(0,0,canvas.width,canvas.height);
      status();
      return true;
    }catch(error){
      unavailable=true;gl=null;status();console.warn("Native video fallback",error);return false;
    }
  }
  function clear(){
    if(callback){video.cancelVideoFrameCallback(callback);callback=0;}
    if(paint){cancelAnimationFrame(paint);paint=0;}
    latest=earlier=null;nextDue=0;
    setVisible(false);
  }
  function capture(now,meta){
    callback=0;
    if(!strategy()||video.paused||video.seeking||document.hidden)return;
    if(video.videoWidth!==1280||video.videoHeight!==720){unavailable=true;clear();status();return;}
    if(!latest||Math.abs(latest.time-meta.mediaTime)>.001){
      earlier=latest;
      textureIndex=1-textureIndex;
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D,textures[textureIndex]);
      try{gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,gl.RGBA,gl.UNSIGNED_BYTE,video);}
      catch(error){unavailable=true;clear();status();return;}
      latest={time:meta.mediaTime,texture:textures[textureIndex]};
      captureCount++;
    }
    callback=video.requestVideoFrameCallback(capture);
  }
  function draw(now){
    paint=0;
    if(!strategy()||video.paused||video.seeking||document.hidden){clear();return;}
    const hz=outputRate();
    const period=1000/hz;
    if(latest&&now+.55>=nextDue){
      const old=earlier||latest;
      const boundaries=window.currentFilmChapters||[];
      const cut=boundaries.some(t=>t>old.time+.002&&t<=latest.time+.002);
      const span=latest.time-old.time;
      const gap=span>1.6/sourceFps;
      const delayed=1/sourceFps;
      const weight=span>0?Math.min(1,Math.max(0,(video.currentTime-delayed-old.time)/span)):1;
      // Hard cuts and decoder gaps use one source image, with no cross-dissolve.
      const a=cut||gap?(weight>=1?latest.texture:old.texture):old.texture;
      const b=cut||gap?a:latest.texture;
      gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,a);
      gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,b);
      gl.uniform1f(blend,weight);gl.drawArrays(gl.TRIANGLES,0,3);
      drawCount++;
      setVisible(true,delayed/video.playbackRate);
      nextDue=nextDue===0||now-nextDue>period*2?now+period:nextDue+period;
    }
    paint=requestAnimationFrame(draw);
  }
  function start(){
    if(video.paused||video.seeking||document.hidden||mode==="native"||
       mode==="auto"&&(fpsDisplay===null||fpsDisplay<=sourceFps)){clear();return;}
    if(!enable()||!strategy()){clear();status();return;}
    if(!callback)callback=video.requestVideoFrameCallback(capture);
    if(!paint)paint=requestAnimationFrame(draw);
  }
  pick.addEventListener("change",()=>{
    mode=pick.value;
    try{localStorage.setItem("poem-frame-rate",mode);}catch{}
    clear();
    if(mode!=="native")enable();
    status();start();
  });
  for(const event of ["playing","seeked","ratechange"])video.addEventListener(event,start);
  for(const event of ["pause","seeking","waiting","ended","emptied","loadstart"])video.addEventListener(event,clear);
  video.textTracks.addEventListener("addtrack",e=>e.track.addEventListener("cuechange",showCaption));
  video.textTracks.addEventListener("change",showCaption);
  canvas.addEventListener("webglcontextlost",e=>{e.preventDefault();unavailable=true;clear();status();});
  canvas.addEventListener("click",()=>video.click());
  document.addEventListener("visibilitychange",()=>{if(document.hidden)clear();else{measure();start();}});
  for(const event of ["resize","focus"])window.addEventListener(event,measure);
  document.addEventListener("fullscreenchange",measure);
  document.getElementById("settings").addEventListener("click",()=>{if(mode!=="native")enable();status();});
  // A local diagnostic makes it possible to verify cadence and frame uploads
  // without exposing playback or modifying user settings from the test runner.
  window.poemVideoDiagnostics=()=>{
    const quality=video.getVideoPlaybackQuality?.();
    return {mode,refreshHz:fpsDisplay,targetFps:outputRate(),renderer,software,softwareKnown,
      captures:captureCount,draws:drawCount,active:visible,webglAvailable:gl!==undefined&&gl!==null,
      decodedFrames:quality?.totalVideoFrames??0,droppedDecodedFrames:quality?.droppedVideoFrames??0,
      unavailable,pictureDelaySeconds:displayedSeconds};
  };
  measure();status();
})();
