// A public example has no account state, session or backend.
(() => {
  const $ = s => document.querySelector(s);
  const all = s => Array.from(document.querySelectorAll(s));
  const page = document.documentElement;
  const home = $('.wordstage'), stage = home || $('.cityStage');
  const slider = $('.weight input'), replay = $('.wordReplay'), tools = $('.dotTool');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const device = matchMedia('(prefers-color-scheme: dark)');
  const companies = all('.company'), words = all('.editionWord');
  const rest = Number(slider.value);
  let weight = rest, current = rest, frame = 0, drag, moved = false, index = 0;
  function paint(n) {
    current = n;
    stage.style.setProperty('--weight', n/100);
    slider.value = Math.round(n);
  }
  function stop() {
    cancelAnimationFrame(frame);
    frame = 0;
    paint(weight);
    stage.classList.remove('changing');
    replay.setAttribute('aria-pressed','false');
    replay.querySelector('span').textContent = 'Replay';
  }
  function glide(stops) {
    stop();
    if (reduced.matches || document.querySelector('.sub:target, .explain:target')) return;
    stage.classList.add('changing');
    replay.setAttribute('aria-pressed','true');
    replay.querySelector('span').textContent = 'Stop';
    paint(stops[0][1]);
    let start;
    function tick(now) {
      start ??= now;
      const t = now - start;
      const next = stops.findIndex(([end]) => end > t);
      if (next < 1 || reduced.matches) return stop();
      const [begin,a] = stops[next-1], [end,b] = stops[next];
      const f = (t-begin)/(end-begin);
      paint(a+(b-a)*f*f*(3-2*f));
      frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
  }
  function play() {
    glide(home ? [[0,weight],[130,weight],[890,44],[990,44],[1910,112],[1980,112],[2580,weight]]
               : [[0,weight],[320,Math.max(25,weight*.56)],[1280,weight]]);
  }
  function size(n) {
    weight = Math.min(155,Math.max(25,Math.round(n)));
    stop();
  }
  function select(i) {
    if (index === i || drag) return;
    index = i;
    companies.forEach((a,j) => {
      a.dataset.current = String(i === j);
      words[j].hidden = i !== j;
    });
    const city = companies[i].dataset.city;
    const name = companies[i].querySelector('strong').firstChild.data.trim();
    stage.setAttribute('aria-label',city+' · '+name+'. Show '+companies[1-i].dataset.city+' next');
    glide([[0,frame ? current : Math.max(25,weight*.72)],[320,weight]]);
  }
  companies.forEach((a,i) => {
    a.onfocus = () => select(i);
    a.onpointerenter = e => { if (e.pointerType === 'mouse') select(i); };
    a.onkeydown = e => {
      if (e.altKey || e.ctrlKey || e.metaKey || !['ArrowLeft','ArrowRight'].includes(e.key)) return;
      e.preventDefault(); companies[1-i].focus();
    };
  });
  const hint = $('.coverLink'), idle = hint?.textContent;
  for (const a of all('.wordSpot')) {
    const active = () => {
      const on = a.matches(':hover,:focus-visible');
      $('[data-opening="'+a.dataset.node+'"]').classList.toggle('lit',on);
      hint.textContent = on ? a.dataset.tip : idle;
    };
    for (const kind of ['focus','blur','pointerenter','pointerleave']) a.addEventListener(kind,active);
  }
  stage.onpointerdown = e => {
    if (!e.isPrimary || e.button !== 0) return;
    moved = false;
    e.target.setPointerCapture(e.pointerId);
    drag = {id:e.pointerId,x:e.clientX};
  };
  stage.onpointermove = e => {
    if (drag?.id !== e.pointerId) return;
    const dx = e.clientX-drag.x;
    if (!moved && Math.abs(dx)<4) return;
    if (!moved) drag.weight = current;
    moved = true;
    size(drag.weight + dx*160/stage.clientWidth);
    stage.classList.add('changing');
  };
  stage.onpointerup = stage.onpointercancel = e => {
    if (e.pointerId !== drag?.id) return;
    if (moved) stage.classList.remove('changing');
    drag = null;
  };
  stage.onclick = e => {
    if (moved && e.detail) e.preventDefault();
    else if (!home) select(1-index);
    moved = false;
  };
  stage.ondblclick = slider.ondblclick = () => size(rest);
  slider.oninput = () => size(Number(slider.value));
  replay.onclick = () => frame ? stop() : play();
  $('.theme').onclick = () => {
    const dark = page.dataset.mode ? page.dataset.mode === 'dark' : device.matches;
    page.dataset.mode = dark ? 'light' : 'dark';
  };
  for (const kind of ['pointerdown','focusin']) document.addEventListener(kind,e => {
    if (!tools.contains(e.target)) tools.open = false;
  });
  window.addEventListener('keydown',e => {
    if (e.key === 'Escape') {
      stop();
      if (tools.open) { tools.open = false; tools.querySelector('summary').focus(); }
      else if ($('.explain:target')) location.hash = '';
      else if ($('.sub:target')) location.hash = 'edition';
    }
    if (e.altKey || e.metaKey || e.ctrlKey || e.target === slider || !['ArrowLeft','ArrowRight'].includes(e.key)) return;
    if (e.target !== stage && e.target !== document.body) return;
    e.preventDefault();
    if (home) size(current+(e.key === 'ArrowLeft' ? -2 : 2));
    else select(1-index);
  });
  function changePage(event) {
    stop();
    tools.open = false;
    const panel = $('.explain:target,.sub:target');
    const hash = !panel && event?.oldURL ? new URL(event.oldURL).hash : location.hash;
    const linked = companies.findIndex(a => a.hash === hash);
    if (linked >= 0) select(linked);
    for (const root of [$('.mast'),$('main'),$('.fine')]) {
      if (root) root.inert = Boolean($('.explain:target'));
    }
    if (panel) panel.focus({preventScroll:true});
    else if (home) $('.how').focus({preventScroll:true});
    else companies[index].focus({preventScroll:true});
    window.scrollTo(0,0);
  }
  window.addEventListener('hashchange',changePage);
  window.addEventListener('pagehide',stop);
  page.classList.add('ready');
  // Fragment targeting can happen after deferred scripts, especially on a
  // cold visit from a wordmark dot. Set the selected role once targets exist.
  if (location.hash && document.getElementById(location.hash.slice(1))) {
    if (document.readyState === 'complete') changePage();
    else window.addEventListener('load',changePage,{once:true});
  }
  else if (home) play();
  else glide([[0,weight*.56],[960,weight]]);
})();
