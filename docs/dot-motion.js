// FOOUND motion specimen · public scores. Coordinates are in dot pitches.
// The resting SVG is also the source of the lettering. Sample a single
// temporary path during playback, leaving the layout and hit targets alone.
const unit = x => Math.min(1,Math.max(0,x));
const mix = (a,b,t) => a + (b-a)*t;
const smooth = x => x*x*(3-2*x);
const interval = (t,a,b) => unit((t-a)/(b-a));

function surface(parent,w,h,kind='film') {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  const path = document.createElementNS(svg.namespaceURI,'path');
  svg.setAttribute('aria-hidden','true');
  svg.setAttribute('viewBox',[-w/2,-h/2,w,h].join(' '));
  svg.setAttribute('class',kind);
  svg.append(path);
  parent.append(svg);
  let d='';
  function dot(x,y,r){
    if(r<.001)return;
    d+=`M${x-r} ${y}a${r} ${r} 0 1 0 ${r*2} 0a${r} ${r} 0 1 0 ${r*-2} 0`;
  }
  return {
    paint(sample,t){
      d='';
      sample(t,dot);
      path.setAttribute('d',d);
    },
    remove(){svg.remove()}
  };
}

function lettering(root,compact=false) {
  const halves=[...root.querySelectorAll('svg')];
  const span = (compact?17.06:halves.length===1?halves[0].viewBox.baseVal.width:34.21) - (halves.length===1?.9:.96);
  const rows=[],letters=[],points=[];
  halves.forEach((svg,k)=>{
    const line=compact?k:0;
    const y=compact?(k-.5)*8.85:0;
    const w=svg.viewBox.baseVal.width;
    const inset=svg.viewBox.baseVal.height-6;
    const left=compact?-(w-inset)/2:-span/2+(k?17.15:0);
    rows[line]={span:compact?w-inset:span,y};
    for(const group of svg.querySelectorAll('g[data-pos]')){
      const x=left+Number(group.dataset.pos)+2;
      const letter={x,y,i:letters.length,points:[]};
      for(const cell of group.querySelectorAll('circle')){
        const row=Math.round(cell.cy.baseVal.value-inset/2);
        const col=Math.round(cell.cx.baseVal.value-inset/2);
        const dx=col-2,dy=row-3,id=points.length;
        const p={id,line,row,col,dx,dy,x:x+dx,y:y+dy,seed:noise(id+51),alt:noise(id+613)};
        points.push(p);
        letter.points.push(p);
      }
      letters.push(letter);
    }
  });
  return {letters,points,rows,span};
}

export function opening(root,id,weight){
  const compact=getComputedStyle(root).gridTemplateColumns.split(' ').length===1;
  const g=lettering(root,compact);
  const film=surface(root,compact?17.06:34.21,compact?15.81:6.96);
  const r=weight/200;
  const sample=id==='sift'?sift({g,r,s:.21,a:.75,e:smooth}):spell({g,r,s:.69,a:.52,e:smooth});
  return {duration:id==='sift'?1680:2100,paint:t=>film.paint(sample,t),remove:film.remove};
}

export function report(root){
  const g=lettering(root);
  const film=surface(root,g.span+.9,6.9);
  const pen=trace({g,r:.45,s:.94,a:.62,e:smooth});
  return {duration:1120,paint:t=>film.paint((u,dot)=>{
    for(const p of g.points)dot(p.x,p.y,.45*.48);
    pen(u,dot);
  },t),remove:film.remove};
}

// The same 5 × 7 alphabet and spacing as the member site. Only the letters
// needed for this heading travel to the public site.
function title(){
  const matrix={
    H:[17,17,17,31,17,17,17],O:[14,17,17,17,17,17,14],W:[17,17,17,17,21,21,10],
    I:[31,4,4,4,4,4,31],T:[31,4,4,4,4,4,4],R:[30,17,17,30,20,18,17],
    K:[17,18,20,24,20,18,17],S:[15,16,16,14,1,1,30]
  };
  const letters=[],points=[];
  let left=0;
  for(const c of 'HOW IT WORKS'){
    if(c===' '){left+=1.94;continue}
    const letter={line:0,span:4,x:left+2,points:[]};
    matrix[c].forEach((bits,row)=>{
      for(let col=0;col<5;col++)if(bits&(16>>col)){
        const p={x:left+col,y:row-3};
        points.push(p);
        letter.points.push(p);
      }
    });
    letters.push(letter);
    left+=6.2;
  }
  const span=left-2.2;
  for(const l of letters)l.x-=span/2;
  for(const p of points){p.x-=span/2;p.along=p.x/span+.5}
  return {letters,points,span,rows:[{span,y:0}]};
}

export function guide(heading){
  const g=title();
  const width=g.span+2.9,height=8.9;
  const film=surface(heading,width,height,'guide-title');
  const view=reverse({g,r:.45,s:.32,a:.98,e:smooth});
  heading.querySelector('span').classList.add('visually-hidden');
  const still=()=>film.paint(view,1);
  still();
  return {
    reveal:{duration:1320,paint:t=>film.paint(view,t),remove:still},
    fold(controls){
      const rect=heading.querySelector(".guide-title").getBoundingClientRect();
      if(rect.bottom<=0||!rect.width)return;
      const w=window.innerWidth,h=window.innerHeight;
      const box={x:rect.left+rect.width/2-w/2,y:rect.top+rect.height/2-h/2,w:rect.width,h:rect.height};
      const spots=Array.from(controls,el=>{
        const {x,y,width,height}=el.getBoundingClientRect();
        return {x:x+width/2-w/2,y:y+height/2-h/2,r:width/2};
      });
      const score={width:width-2,height:height-2,sample:fold({g,r:.45,s:.24,a:.64,e:smooth})};
      const motion=headerMotion(score,box,spots);
      const overlay=surface(document.body,w,h,'fold');
      return {duration:520,paint:t=>overlay.paint(motion.sample,t),remove:overlay.remove};
    }
  };
}

function noise(index) {
  let n=Math.imul(index ^ 0x9e3779b9,0x21f0aaad);
  n=Math.imul(n^(n>>>16),0x735a2d97);
  return ((n^(n>>>15))>>>0)/4294967296;
}

function strokeOrder(points) {
  const free=new Set(points);
  let prior,dx=0,dy=0;
  const order=[];
  while(free.size){
    let best=Infinity,pick;
    for(const p of free){
      const x=p.x-(prior?.x??0),y=p.y-(prior?.y??0);
      const cost=prior?x*x+y*y-.15*(x*dx+y*dy):p.row*12+p.col;
      if(cost<best){best=cost;pick=p}
    }
    dx=prior?pick.x-prior.x:0;
    dy=prior?pick.y-prior.y:0;
    prior=pick;
    order.push(pick);
    free.delete(pick);
  }
  return order;
}

function spell({g,r,s,a,e}){
  // Keep the original letter beats. Use the last beat's letter as the
  // source of the finish, so there is no cut to an unrelated dot field.
  const n=g.letters.length;
  const split=n===1?1:Math.min(.93,Math.max(.12,(n*345/(n*345+940))+.42*(s-.69)));
  const stem=r*(1-.23*a);
  const last=g.letters[n-1];
  const missing=g.letters.map(l=>[-3,-2,-1,0,1,2,3].filter(y=>!l.points.some(p=>p.dy===y)));
  const lines=g.rows.length;
  const openAt=lines===1?.21:.36;
  // On multiple lines, each dot divides vertically in reading order before
  // any lateral movement. No dot crosses another row on the way out.
  const rails=g.rows.flatMap(({y},row)=>Array.from({length:7},(_,i)=>({
    y:y+i-3,from:Math.floor((row*7+i)/lines)-3
  })));
  return (t,dot)=>{
    if(t<split){
      const beat=t/split*n,idx=Math.min(n-1,beat|0),part=beat-idx;
      const pressure=1-.34*a*(1-e(unit(part/.29)));
      for(const p of g.letters[idx].points)dot(p.dx,p.dy,pressure*r);
      return;
    }
    const u=interval(t,split,1);
    // Close the last glyph to a single seven-dot vertical. Punctuation
    // borrows only the missing rows, and gives them back on opening.
    if(u<.17){
      const close=e(interval(u,0,.17));
      for(const p of last.points)dot(p.dx*(1-close),p.dy,mix(r,stem,close));
      for(const y of missing[n-1])dot(0,y,stem*close);
      return;
    }
    if(u<openAt){
      if(lines===1||u<=.20){
        for(let y=-3;y<=3;y++)dot(0,y,stem);
      }else{
        const v=e(interval(u,.20,.35));
        for(const p of rails)dot(0,mix(p.from,p.y,v),stem);
      }
      return;
    }
    // Travel in parallel. Hold the stems on their optical centres before
    // opening all outlines at once. Each dot stays on its own baseline.
    if(u<.68){
      const x=e(interval(u,openAt,.58));
      for(const l of g.letters)for(let y=-3;y<=3;y++)dot(l.x*x,l.y+y,stem);
      return;
    }
    const width=e(interval(u,.68,.965));
    const weight=mix(stem,r,width);
    for(const l of g.letters){
      for(const p of l.points)dot(l.x+p.dx*width,p.y,weight);
      if(width<1)for(const y of missing[l.i])dot(l.x,l.y+y,stem*(1-width));
    }
  };
}

function trace({g,r,s,a,e}){
  const path=g.letters.flatMap(l=>strokeOrder(l.points));
  const n=path.length;
  return (t,dot)=>{
    for(let i=0;i<n;i++){
      const p=path[i],start=i/Math.max(1,n-1)*s;
      if(t<start)break;
      const v=e(unit((t-start)/(1-s)));
      dot(p.x,p.y,r*(.38+.62*unit(v*4)+.34*a*Math.sin(Math.PI*v)));
    }
  };
}

function sift({g,r,s,a,e}){
  const field=g.points.map(p=>({
    p,dx:(p.seed-.5)*Math.min(8.8,g.span*.56),dy:(p.alt-.5)*7-p.dy,
    lag:s*noise(p.id+812)
  }));
  return (t,dot)=>{
    for(const {p,dx,dy,lag} of field){
      const v=unit((t-lag*.68)/(1-.68*s));
      const lock=e(interval(v,0,.48)),sort=e(interval(v,.46,1));
      const limit=g.rows[p.line].span/2;
      const x=mix(Math.max(-limit,Math.min(limit,p.x+dx*a)),p.x,sort);
      const y=p.y+dy*(1-lock)*Math.min(a,1.12);
      dot(x,y,r*(.31+.16*lock+.53*sort));
    }
  };
}

function reverse({g,r,s,a,e}){
  // An extra row around the cap and the baseline makes the negative glyphs
  // legible even along the outer edge of the field.
  const field=[];
  for(const [i,row] of g.rows.entries()){
    const line=g.letters.filter(l=>l.line===i);
    const coords=[-row.span/2-1];
    for(const l of line)for(let j=0;j<=l.span;j++){
      const x=l.x-l.span/2+j;
      const gap=x-coords.at(-1);
      const count=Math.round(gap);
      for(let k=1;k<count;k++)coords.push(x-gap*(count-k)/count);
      coords.push(x);
    }
    coords.push(row.span/2+1);
    for(const x of coords){
      const start=i>0?-3:-4;
      for(let y=start;y<=4;y++){
        const py=y+row.y;
        const on=line.some(l=>Math.abs(l.x-x)<2.1&&l.points.some(p=>Math.abs(p.x-x)<.01&&p.y===py));
        field.push({x,y:py,on,phase:.78*(x/(row.span+2)+.5)+.22*(y+4)/8});
      }
    }
  }
  return (t,dot)=>{
    for(const p of field){
      const u=unit((t-.50*s*p.phase)/(1-.50*s));
      const cut=e(interval(u,.04,.33));
      const turn=e(interval(u,.645,.955));
      const minus=.36*Math.min(1.26,.45+.55*a);
      const size=p.on?minus*(1-cut)+r*turn:minus*(1-turn);
      dot(p.x,p.y,size);
    }
  };
}

function fold({g,r,s,a,e}){
  const d=Math.max(r*2.15,1.32);
  const ranks=g.points.map(p=>({p,index:p.x<-(g.span*.16)?-1:p.x>g.span*.16?1:0}));
  return (t,dot)=>{
    for(const {p,index} of ranks){
      const v=unit((t-.06-.63*s*(1-p.along))/(.94-.63*s));
      const down=e(unit(v/.52)),close=e(interval(v,.45,1));
      const ripple=Math.sin(Math.PI*down);
      const x=mix(p.x,index*d,close);
      dot(x,p.y*(1-down)+Math.sign(p.y)*.35*ripple*a,
        r*mix(1-.54*down,1+index*.33,close));
    }
  };
}

function headerMotion(score,box,controls){
  const pitch=Math.min(box.w/(score.width+2),box.h/(score.height+2));
  return {
    sample(t,draw){
      const slide=controls?smooth(interval(t,.39,1)):0;
      const merge=controls?smooth(interval(t,.79,1)):0;
      score.sample(t,(x,y,r)=>{
        const px=box.x+x*pitch,py=box.y+y*pitch;
        if(!slide){draw(px,py,r*pitch);return}
        // Fold away finishes three ranks at −1.32, 0, +1.32 pitches.
        const v=x/1.32,i=v<0?0:1,k=v<0?1+v:v;
        const a=controls[i],b=controls[i+1];
        const cx=mix(a.x,b.x,k),cy=mix(a.y,b.y,unit(k)),rad=mix(a.r,b.r,unit(k));
        draw(mix(px,cx,slide),mix(py,cy,slide),mix(r*pitch,rad,merge));
      });
    }
  };
}
