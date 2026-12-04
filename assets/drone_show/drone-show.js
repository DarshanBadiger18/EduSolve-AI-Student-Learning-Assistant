(() => {
"use strict";
const canvas = document.getElementById("stage"), ctx = canvas.getContext("2d", { alpha:false });
const welcome = document.getElementById("welcome"), fileInput = document.getElementById("fileInput");
const controls = document.querySelector(".controls"), soundButton = document.getElementById("soundButton");
const soundIcon = document.getElementById("soundIcon");
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const smooth=x=>{x=clamp(x,0,1);return x*x*x*(x*(x*6-15)+10)};
let W=innerWidth,H=innerHeight,DPR=1,skyline=null,photo=new Image(),hasPhoto=false,name=localStorage.getItem("edusolveDroneName_v2") ?? "";
let drones=[],fireworks=[],rockets=[],start=performance.now(),elapsed=0,last=0,uiTimer=0,audio=null,soundOn=localStorage.getItem("droneSound")==="true";
const palette=[[0,30],[45,55],[120,160],[190,210],[280,320],[330,350]];
document.getElementById("welcomeName").value=name;
function resize(){W=innerWidth;H=innerHeight;DPR=Math.min(2,devicePixelRatio||1);canvas.width=Math.round(W*DPR);canvas.height=Math.round(H*DPR);canvas.style.width=W+"px";canvas.style.height=H+"px";ctx.setTransform(DPR,0,0,DPR,0,0);makeSkyline();buildDrones();}
addEventListener("resize",resize);
function makeSkyline(){
 const c=document.createElement("canvas");c.width=Math.ceil(W);c.height=Math.ceil(H);const g=c.getContext("2d"),horizon=H*.965;
 const glow=g.createLinearGradient(0,H*.8,0,horizon);glow.addColorStop(0,"rgba(70,35,90,0)");glow.addColorStop(1,"rgba(90,45,80,.45)");g.fillStyle=glow;g.fillRect(0,H*.8,W,H*.2);
 let x=0;while(x<W){let bw=(18+Math.random()*55)*clamp(W/1100,.45,1),bh=H*(.03+Math.random()**2*(W>H?.10:.07));g.fillStyle="#030306";g.fillRect(x,horizon-bh,bw,bh);
 if(Math.random()<.12){g.fillRect(x+bw*.5-1,horizon-bh-H*.025,2,H*.025)}
 for(let wy=horizon-bh+5;wy<horizon-4;wy+=7)for(let wx=x+4;wx<x+bw-3;wx+=6)if(Math.random()<.06){g.fillStyle=`rgba(255,${190+Math.random()*50|0},120,${.25+Math.random()*.35})`;g.fillRect(wx,wy,2,2)}
 x+=bw+1;
 }g.fillStyle="#000";g.fillRect(0,horizon,W,H-horizon);skyline=c;
}
function loadPhoto(src){photo=new Image();photo.onload=()=>{hasPhoto=true;welcome.hidden=true;start=performance.now();buildDrones()};photo.onerror=()=>{hasPhoto=false;welcome.hidden=false};photo.src=src}
if(window.PHOTO_SRC)loadPhoto(window.PHOTO_SRC);else welcome.hidden=false;
function buildDrones(){
 drones=[];if(!hasPhoto||!photo.naturalWidth)return;
 const iw=360,ih=Math.round(iw*photo.naturalHeight/photo.naturalWidth),oc=document.createElement("canvas");oc.width=iw;oc.height=ih;const o=oc.getContext("2d",{willReadFrequently:true});o.drawImage(photo,0,0,iw,ih);
 const data=o.getImageData(0,0,iw,ih).data,step=3.2;let points=[];
 // The supplied picture is a detailed idol portrait. Keep the central subject and
 // use luminance/colour contrast to avoid most of the dark outer stage.
 for(let y=3;y<ih-2;y+=step)for(let x=2;x<iw-2;x+=step){
  const nx=(x-iw*.5)/(iw*.49),ny=(y-ih*.49)/(ih*.51);if(nx*nx+ny*ny>1.08)continue;
  const k=(Math.floor(y)*iw+Math.floor(x))*4,r=data[k],g=data[k+1],b=data[k+2],lum=.299*r+.587*g+.114*b;
  if(lum<24 && Math.abs(nx)>.25)continue;
  // Keep the face, crown, ears, trunk and garlands as a coherent portrait.
  const edge=clamp((1.08-nx*nx-ny*ny)*4,0,1);
  const color=boost(r,g,b,lum);
  points.push({u:x/iw,v:y/ih,c:color,face:ny>-.15&&ny<.43&&Math.abs(nx)<.43,edge});
 }
 // Limit point count for smooth performance while retaining the photo's detail.
 const stride=Math.max(1,Math.ceil(points.length/9000));points=points.filter((_,i)=>i%stride===0);
 const layout=portraitLayout(iw,ih);
 for(const p of points){const x=layout.x+p.u*layout.w,y=layout.y+p.v*layout.h;drones.push({x,y,c:p.c,tx:x,ty:y,face:p.face,phase:Math.random()*.22,launchX:0,launchY:0,gx:0,gy:0})}
 // Assign ordered launch positions and a globe point to every drone.
 const sorted=[...drones].sort((a,b)=>a.tx-b.tx),n=sorted.length,cols=Math.ceil(Math.sqrt(n)),rows=10;
 sorted.forEach((d,i)=>{const col=i%cols,row=Math.floor(i/cols);d.launchX=W*(.06+col/Math.max(1,cols-1)*.88);d.launchY=H*(.975+row*.0016);
  const yy=1-2*(i+.5)/n,rr=Math.sqrt(1-yy*yy),ang=i*Math.PI*(3-Math.sqrt(5));d.gx=Math.cos(ang)*rr;d.gy=yy;d.gz=Math.sin(ang)*rr;
 });
}
function boost(r,g,b,l){let m=(r+g+b)/3;let a=[m+(r-m)*1.35+18,m+(g-m)*1.35+12,m+(b-m)*1.35+15];let mx=Math.max(...a);return a.map(v=>clamp(v/mx*255*(.62+.38*clamp(l/220,0,1)),0,255))}
function portraitLayout(iw,ih){const horizon=H*.965,textH=name?Math.min(H*.09,W*.14):0,gap=name?H*.02:0,room=horizon-H*(W>H?.14:.18),scale=Math.min(W*.9/iw,(room-textH-gap)/ih),w=iw*scale,h=ih*scale,spare=room-h-gap-textH;return{x:(W-w)/2,y:Math.max(H*.14,W>H?spare-H*.04:spare*.45),w,h,scale,textH,gap}}
function drawSky(){const grad=ctx.createLinearGradient(0,0,0,H*.965);grad.addColorStop(0,"#010207");grad.addColorStop(1,"#0a0b1a");ctx.fillStyle=grad;ctx.fillRect(0,0,W,H);if(skyline)ctx.drawImage(skyline,0,0)}
function globePoint(d,t){const l=portraitLayout(360,Math.round(360*photo.naturalHeight/photo.naturalWidth)),blockH=l.h+l.gap+l.textH,cx=W/2,cy=l.y+blockH*.47,rad=Math.min(l.w,blockH)*.4,rot=2*Math.PI*(smooth((t-1.5)/6.5)+smooth((t-19.6)/6.5)),x=d.gx*Math.cos(rot)-d.gz*Math.sin(rot),z=d.gx*Math.sin(rot)+d.gz*Math.cos(rot),pers=1/(1.6-z*.5);return{x:cx+x*rad*1.25*pers,y:cy+d.gy*rad*1.25*pers,brightness:.35+.65*(z+1)/2}}
function nameDots(t){if(!name)return;const text=name.toUpperCase().slice(0,24),l=portraitLayout(360,Math.round(360*photo.naturalHeight/photo.naturalWidth)),unit=l.textH/6;if(!unit)return;const glyph={A:[[0,6,2,0,4,6],[.7,4,3.3,4]],E:[[4,0,0,0,0,6,4,6],[0,3,3,3]],I:[[1,0,3,0],[2,0,2,6],[1,6,3,6]],O:[[1,0,3,0,4,1,4,5,3,6,1,6,0,5,0,1,1,0]],R:[[0,6,0,0,3,0,4,1,4,2,3,3,0,3],[2,3,4,6]],S:[[4,1,3,0,1,0,0,1,0,2,1,3,3,3,4,4,4,5,3,6,1,6,0,5]],T:[[0,0,4,0],[2,0,2,6]],N:[[0,6,0,0,4,6,4,0]],U:[[0,0,0,5,1,6,3,6,4,5,4,0]],M:[[0,6,0,0,2,3,4,0,4,6]],Y:[[0,0,2,3,4,0],[2,3,2,6]],' ':[],'-':[[1,3,3,3]],'1':[[1,1,2,0,2,6]],D:[[0,0,0,6,2.7,6,4,4.8,4,1.2,2.7,0,0,0]],L:[[0,0,0,6,4,6]],V:[[0,0,2,6,4,0]]};
 const width=text.length*5.6*unit,scale=Math.min(1,W*.82/Math.max(1,width)),u=unit*scale,total=text.length*5.6*u,x0=(W-total)/2,y0=l.y+l.h+l.gap;
 ctx.fillStyle="#ffc48c";for(let i=0;i<text.length;i++){let lines=glyph[text[i]]||glyph.O;for(const line of lines){for(let j=0;j<line.length-2;j+=2){const x1=x0+(i*5.6+line[j])*u,y1=y0+line[j+1]*u,x2=x0+(i*5.6+line[j+2])*u,y2=y0+line[j+3]*u,dist=Math.hypot(x2-x1,y2-y1),count=Math.max(1,Math.ceil(dist/(u*.78)));for(let q=0;q<=count;q++){let f=q/count;dot(x1+(x2-x1)*f,y1+(y2-y1)*f,"#ffc48c",Math.max(1.2,u*.14))}}}}}
function dot(x,y,color,r){ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill();ctx.fillStyle="rgba(255,255,255,.7)";ctx.beginPath();ctx.arc(x,y,r*.58,0,Math.PI*2);ctx.fill()}
function drawDrones(t){
 if(!drones.length)return;const phase=t%27,layout=portraitLayout(360,Math.round(360*photo.naturalHeight/photo.naturalWidth));
 for(const d of drones){let x,y,a=1,glow=1;
  if(phase<1.2){x=d.launchX;y=d.launchY;a=.5*smooth((phase-d.phase*2.5)/.5)}
  else if(phase<4.8){let q=smooth((phase-1.2)/3.6),g=globePoint(d,phase);x=d.launchX+(g.x-d.launchX)*q;y=d.launchY+(g.y-d.launchY)*q;glow=g.brightness}
  else if(phase<8.3){let q=smooth((phase-4.8)/3.5),g=globePoint(d,phase);x=g.x+(d.tx-g.x)*q;y=g.y+(d.ty-g.y)*q;glow=1}
  else if(phase<19.3){x=d.tx;y=d.ty}
  else if(phase<22.8){let q=smooth((phase-19.3)/3.5),g=globePoint(d,phase);x=d.tx+(g.x-d.tx)*q;y=d.ty+(g.y-d.ty)*q}
  else{let q=smooth((phase-22.8)/3.4);x=d.gx*layout.w*.5+W/2+(d.launchX-(d.gx*layout.w*.5+W/2))*q;y=d.gy*layout.h*.5+H*.48+(d.launchY-(d.gy*layout.h*.5+H*.48))*q;a=1-smooth((phase-26)/1)}
  if(phase>=8.3&&phase<19.3){const breath=1+.007*Math.sin(2*Math.PI*phase/4.8);x=W/2+(x-W/2)*breath;y=layout.y+layout.h+(y-layout.y-layout.h)*breath-H*.003}
  if(a<=.01)continue;ctx.globalAlpha=a;dot(x,y,`rgb(${d.c[0]|0},${d.c[1]|0},${d.c[2]|0})`,Math.max(1.4,Math.min(2.3,layout.w/360*.72))*glow);ctx.globalAlpha=1;
 }
 if(phase>=8.3&&phase<19.3)nameDots(phase);
}
function launchFirework(){if(!hasPhoto)return;const l=portraitLayout(360,Math.round(360*photo.naturalHeight/photo.naturalWidth)),box={x:l.x-l.w*.1,y:l.y-l.h*.1,w:l.w*1.2,h:l.h*1.2};let x,y;for(let i=0;i<30;i++){x=W*(.04+Math.random()*.92);y=H*(.08+Math.random()*.70);if(x<box.x||x>box.x+box.w||y<box.y||y>box.y+box.h)break}rockets.push({x,y: H*.97,tx:x,ty:y,age:0,duration:.9+Math.random()*.6})}
function burst(x,y){const sparks=[],count=110+Math.random()*80|0,hueRange=palette[Math.random()*palette.length|0];for(let i=0;i<count;i++){const a=Math.random()*Math.PI*2,ring=Math.random()<.3,willow=!ring&&Math.random()<.18,speed=Math.min(W,H)*(.2+Math.random()*.12)*(ring?1:.45+Math.random()*.55);sparks.push({x,y,vx:Math.cos(a)*speed,vy:Math.sin(a)*speed,life:0,max:willow?2.6+Math.random():1.3+Math.random()*.9,drag:willow?1.6:1.1,color:willow?"#ffc878":`hsl(${hueRange[0]+Math.random()*(hueRange[1]-hueRange[0])} 100% 64%)`})}fireworks.push({x,y,age:0,sparks})}
let nextLaunch=0;
function updateFireworks(dt,t){if(t>nextLaunch){launchFirework();nextLaunch=t+(t>6&&t<20?.3+Math.random()*.5:.9+Math.random()*1.3)}for(let i=rockets.length-1;i>=0;i--){let r=rockets[i];r.age+=dt;let q=clamp(r.age/r.duration,0,1),e=1-(1-q)*(1-q);if(q>=1){burst(r.tx,r.ty);rockets.splice(i,1)}}
 for(let f=fireworks.length-1;f>=0;f--){let b=fireworks[f];b.age+=dt;for(let s of b.sparks){s.life+=dt;s.vx*=Math.exp(-s.drag*dt);s.vy=s.vy*Math.exp(-s.drag*dt)+H*.09*dt;if(s.life>s.max)s.dead=true;s.x+=s.vx*dt;s.y+=s.vy*dt}b.sparks=b.sparks.filter(s=>!s.dead);if(!b.sparks.length)fireworks.splice(f,1)}}
function drawFireworks(){ctx.save();ctx.globalCompositeOperation="lighter";for(const r of rockets){const q=clamp(r.age/r.duration,0,1),y=r.y+(r.ty-r.y)*(1-(1-q)*(1-q));ctx.strokeStyle="rgba(255,220,180,.8)";ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(r.tx,y+14);ctx.lineTo(r.tx,y);ctx.stroke()}
 for(const b of fireworks){const flash=clamp(1-b.age/.6,0,1);const grad=ctx.createRadialGradient(b.x,b.y,0,b.x,b.y,Math.min(W,H)*.32);grad.addColorStop(0,`rgba(255,220,170,${.22*flash})`);grad.addColorStop(1,"rgba(255,180,100,0)");ctx.fillStyle=grad;ctx.fillRect(b.x-Math.min(W,H)*.32,b.y-Math.min(W,H)*.32,Math.min(W,H)*.64,Math.min(W,H)*.64);
 for(const s of b.sparks){let a=Math.pow(clamp(1-s.life/s.max,0,1),1.5);if(s.life>s.max*.6)a*=.6+.4*Math.sin(40*s.life);ctx.globalAlpha=a;ctx.strokeStyle=s.color;ctx.lineWidth=1.8;ctx.beginPath();ctx.moveTo(s.x-s.vx*.07,s.y-s.vy*.07);ctx.lineTo(s.x,s.y);ctx.stroke()}}
 ctx.restore();ctx.globalAlpha=1}
function frame(now){const dt=Math.min(.04,(now-last)/1000||0);last=now;elapsed=(now-start)/1000;drawSky();updateFireworks(dt,elapsed%27);drawFireworks();drawDrones(elapsed%27);requestAnimationFrame(frame)}
function initAudio(){if(audio){audio.resume();return}const AC=window.AudioContext||window.webkitAudioContext;if(!AC)return;audio=new AC();const master=audio.createGain();master.gain.value=.7;const comp=audio.createDynamicsCompressor();comp.threshold.value=-16;comp.ratio.value=6;master.connect(comp);comp.connect(audio.destination)}
function toggleSound(){soundOn=!soundOn;localStorage.setItem("droneSound",String(soundOn));if(soundOn)initAudio();soundIcon.innerHTML=soundOn?'<path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z"/>' : '<path d="M16.5 12c0-1.77-1.02-3.29-2.5-4.03v2.21l2.45 2.45c.03-.2.05-.41.05-.63zm2.5 0c0 .94-.2 1.82-.54 2.64l1.51 1.51C20.63 14.91 21 13.5 21 12c0-4.28-2.99-7.86-7-8.77v2.06c2.89.86 5 3.54 5 6.71zM4.27 3L3 4.27 7.73 9H3v6h4l5 5v-6.73l4.25 4.25c-.67.52-1.42.93-2.25 1.18v2.06c1.38-.31 2.63-.95 3.69-1.81L19.73 21 21 19.73l-9-9L4.27 3zM12 4L9.91 6.09 12 8.18V4z"/>'}
function saveFrame(){if(!hasPhoto)return;const old=elapsed;drawSky();const t=14;drawFireworks();drawDrones(t);const a=document.createElement("a");a.download=(name.trim()?name.trim().replace(/[^a-z0-9_-]/gi,"-"):"portrait")+"-drone-show.png";a.href=canvas.toDataURL("image/png");a.click();elapsed=old}
function choose(){fileInput.click()}
fileInput.addEventListener("change",e=>{const f=e.target.files[0];if(f){const reader=new FileReader();reader.onload=()=>loadPhoto(reader.result);reader.readAsDataURL(f)}});
document.getElementById("chooseWelcome").onclick=choose;
document.querySelectorAll("[data-action]").forEach(b=>b.onclick=()=>{const a=b.dataset.action;if(a==="photo")choose();if(a==="name"){const v=prompt("Name to write in drones (leave empty for no name):",name);if(v!==null){name=v.trim().toUpperCase().slice(0,24);localStorage.setItem("edusolveDroneName",name);buildDrones()}}if(a==="replay")start=performance.now();if(a==="save")saveFrame();if(a==="sound")toggleSound()});
function showUI(){controls.classList.remove("hidden-ui");clearTimeout(uiTimer);uiTimer=setTimeout(()=>controls.classList.add("hidden-ui"),2800)}
["mousemove","pointerdown","touchstart"].forEach(e=>addEventListener(e,showUI,{passive:true}));
addEventListener("keydown",e=>{if(e.target.matches("input"))return;const k=e.key.toLowerCase();if(k==="u")choose();if(k==="n")document.querySelector('[data-action="name"]').click();if(k==="r")start=performance.now();if(k==="s")saveFrame();if(k==="m")toggleSound()});
addEventListener("dragover",e=>e.preventDefault());addEventListener("drop",e=>{e.preventDefault();const f=e.dataTransfer.files[0];if(f&&f.type.startsWith("image/")){const r=new FileReader();r.onload=()=>loadPhoto(r.result);r.readAsDataURL(f)}});
canvas.addEventListener("click",()=>{if(!hasPhoto)return;start=performance.now()-4.8*1000});
const params=new URLSearchParams(location.search);if(params.get("name")!==null){name=params.get("name").toUpperCase().slice(0,24);localStorage.setItem("edusolveDroneName",name)}
if(params.get("photo"))loadPhoto(params.get("photo"));
if(soundOn)soundIcon.style.opacity=".65";
resize();showUI();requestAnimationFrame(frame);
})();