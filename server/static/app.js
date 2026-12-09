// ---------- startup diagnostics ----------
// On old browsers (Firefox 88 on Ubuntu 16, Safari <14 on iOS) the console is
// the only place an error surfaces — the UI either loads or doesn't. Print a
// compact "I'm here" banner so the user can tell the script reached this
// point, and so they can paste the line back if the page doesn't come up.
(function diagnosticsBanner() {
  try {
    const feats = {
      WebSocket: typeof WebSocket !== 'undefined',
      requestAnimationFrame: typeof requestAnimationFrame !== 'undefined',
      Audio: typeof Audio !== 'undefined',
      localStorage: (function () { try { return !!window.localStorage; } catch { return false; } })(),
      touch: ('ontouchstart' in window) || (navigator.maxTouchPoints > 0),
      pointerEvents: typeof PointerEvent !== 'undefined',
      CSSvars: window.CSS && CSS.supports && CSS.supports('(--a: 0)'),
    };
    const ua = (navigator.userAgent || '').slice(0, 120);
    console.log('[SMUT] app.js loaded. ua=' + ua);
    console.log('[SMUT] features:', feats);
    // Explicit red flags so an old browser can tell the user what's missing.
    if (!feats.WebSocket)        console.warn('[SMUT] WebSocket missing — no transport.');
    if (!feats.CSSvars)          console.warn('[SMUT] CSS variables missing — colors will look wrong.');
    if (!feats.requestAnimationFrame) console.warn('[SMUT] rAF missing — animation will be choppy.');
  } catch (e) {
    try { console.log('[SMUT] banner failed:', e); } catch {}
  }
})();

const SVG_NS = 'http://www.w3.org/2000/svg';
const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
function noteName(n) {
  const oct = Math.floor(n / 12) - 1;
  return NOTE_NAMES[n % 12] + oct;
}

const GM_INSTRUMENTS = [
  "Acoustic Grand Piano","Bright Acoustic Piano","Electric Grand Piano","Honky-tonk Piano",
  "Electric Piano 1","Electric Piano 2","Harpsichord","Clavi",
  "Celesta","Glockenspiel","Music Box","Vibraphone","Marimba","Xylophone","Tubular Bells","Dulcimer",
  "Drawbar Organ","Percussive Organ","Rock Organ","Church Organ","Reed Organ","Accordion","Harmonica","Tango Accordion",
  "Acoustic Guitar (nylon)","Acoustic Guitar (steel)","Electric Guitar (jazz)","Electric Guitar (clean)",
  "Electric Guitar (muted)","Overdriven Guitar","Distortion Guitar","Guitar Harmonics",
  "Acoustic Bass","Electric Bass (finger)","Electric Bass (pick)","Fretless Bass",
  "Slap Bass 1","Slap Bass 2","Synth Bass 1","Synth Bass 2",
  "Violin","Viola","Cello","Contrabass","Tremolo Strings","Pizzicato Strings","Orchestral Harp","Timpani",
  "String Ensemble 1","String Ensemble 2","Synth Strings 1","Synth Strings 2",
  "Choir Aahs","Voice Oohs","Synth Voice","Orchestra Hit",
  "Trumpet","Trombone","Tuba","Muted Trumpet","French Horn","Brass Section","Synth Brass 1","Synth Brass 2",
  "Soprano Sax","Alto Sax","Tenor Sax","Baritone Sax","Oboe","English Horn","Bassoon","Clarinet",
  "Piccolo","Flute","Recorder","Pan Flute","Blown Bottle","Shakuhachi","Whistle","Ocarina",
  "Lead 1 (square)","Lead 2 (sawtooth)","Lead 3 (calliope)","Lead 4 (chiff)",
  "Lead 5 (charang)","Lead 6 (voice)","Lead 7 (fifths)","Lead 8 (bass + lead)",
  "Pad 1 (new age)","Pad 2 (warm)","Pad 3 (polysynth)","Pad 4 (choir)",
  "Pad 5 (bowed)","Pad 6 (metallic)","Pad 7 (halo)","Pad 8 (sweep)",
  "FX 1 (rain)","FX 2 (soundtrack)","FX 3 (crystal)","FX 4 (atmosphere)",
  "FX 5 (brightness)","FX 6 (goblins)","FX 7 (echoes)","FX 8 (sci-fi)",
  "Sitar","Banjo","Shamisen","Koto","Kalimba","Bag pipe","Fiddle","Shanai",
  "Tinkle Bell","Agogo","Steel Drums","Woodblock","Taiko Drum","Melodic Tom","Synth Drum","Reverse Cymbal",
  "Guitar Fret Noise","Breath Noise","Seashore","Bird Tweet","Telephone Ring","Helicopter","Applause","Gunshot",
];

const track         = document.getElementById('track');
const connEl        = document.getElementById('conn');
const dotEl         = document.getElementById('dot');
const bpmEl         = document.getElementById('bpm');
const progNumEl     = document.getElementById('progNum');
const progNameEl    = document.getElementById('progName');
const progUpBtn     = document.getElementById('progUp');
const progDownBtn   = document.getElementById('progDown');
const selInfoEl     = document.getElementById('selInfo');
const vizGridG      = document.getElementById('vizGrid');
const vizNotesG     = document.getElementById('vizNotes');
const vizCursor     = document.getElementById('vizCursor');
const vizPlayhead   = document.getElementById('vizPlayhead');
const btnPlay       = document.getElementById('btnPlay');
const btnPause      = document.getElementById('btnPause');
const btnStop       = document.getElementById('btnStop');
const transportState = document.getElementById('transportState');
const listenBtn     = document.getElementById('listenBtn');
const bitrateEl     = document.getElementById('bitrate');
const gainCaptureEl = document.getElementById('gainCapture');
const gainSynthEl   = document.getElementById('gainSynth');
const muteCaptureEl = document.getElementById('muteCapture');
const muteSynthEl   = document.getElementById('muteSynth');
const gainCaptureValEl = document.getElementById('gainCaptureVal');
const gainSynthValEl   = document.getElementById('gainSynthVal');
const descCaptureEl = document.getElementById('descCapture');
const descSynthEl   = document.getElementById('descSynth');
const soundfontSelectEl = document.getElementById('soundfontSelect');
const captureModeEl = document.getElementById('captureMode');
const midiLocalEl   = document.getElementById('midiLocal');
const midiLocalLabelEl = document.getElementById('midiLocalLabel');
const usbMidiEnabledEl = document.getElementById('usbMidiEnabled');
const usbMidiLabelEl   = document.getElementById('usbMidiLabel');
const usbMidiPortEl    = document.getElementById('usbMidiPort');
const usbMidiChannelEl = document.getElementById('usbMidiChannel');
const usbMidiHintEl    = document.getElementById('usbMidiHint');
const blockSizeEl      = document.getElementById('blockSize');
const encQualityEl     = document.getElementById('encQuality');
const codecEl          = document.getElementById('codec');
const codecCellEl      = document.getElementById('codecCell');
const codecHintEl      = document.getElementById('codecHint');
const opusFecEl        = document.getElementById('opusFec');
const opusFecLabelEl   = document.getElementById('opusFecLabel');
const fecCellEl        = document.getElementById('fecCell');
const opusDtxEl        = document.getElementById('opusDtx');
const opusDtxLabelEl   = document.getElementById('opusDtxLabel');
const dtxCellEl        = document.getElementById('dtxCell');
const dragHudEl        = document.getElementById('dragHud');
const stepsPerRowEl    = document.getElementById('stepsPerRow');
const midiTransportEl      = document.getElementById('midiTransport');
const midiTransportLabelEl = document.getElementById('midiTransportLabel');
const midiClockEl          = document.getElementById('midiClock');
const midiClockLabelEl     = document.getElementById('midiClockLabel');
const syncSoundBtn         = document.getElementById('syncSoundBtn');
const syncOffsetSliderEl   = document.getElementById('syncOffsetSlider');
const syncOffsetReadoutEl  = document.getElementById('syncOffsetReadout');
const syncResetBtn         = document.getElementById('syncResetBtn');

// --- tabs (song / audio) ---
const tabButtons = document.querySelectorAll('.tab-btn');
const tabPanels = {
  song:  document.getElementById('tab-song'),
  audio: document.getElementById('tab-audio'),
};
function selectTab(name) {
  for (const btn of tabButtons) {
    const on = btn.dataset.tab === name;
    btn.classList.toggle('active', on);
    btn.setAttribute('aria-selected', on ? 'true' : 'false');
  }
  for (const [key, panel] of Object.entries(tabPanels)) {
    panel.classList.toggle('hidden', key !== name);
  }
  // Remember across reloads but NOT across new browsers.
  try { localStorage.setItem('smut.tab', name); } catch {}
}
for (const btn of tabButtons) {
  btn.addEventListener('click', () => selectTab(btn.dataset.tab));
}
try {
  const saved = localStorage.getItem('smut.tab');
  if (saved && tabPanels[saved]) selectTab(saved);
} catch {}

// --- steps per row ---
// User-configurable grid width. Saved per-browser. Default 16 keeps the
// original one-row layout; drop to 8/4/2 to zoom in on a section.
function applyStepsPerRow(n) {
  n = Math.max(1, Math.min(16, Math.floor(Number(n) || 16)));
  track.style.setProperty('--cols', String(n));
  if (stepsPerRowEl && stepsPerRowEl.value !== String(n)) stepsPerRowEl.value = String(n);
  try { localStorage.setItem('smut.cols', String(n)); } catch {}
}
try {
  const saved = parseInt(localStorage.getItem('smut.cols'), 10);
  if (saved >= 1 && saved <= 16) applyStepsPerRow(saved);
  else applyStepsPerRow(16);
} catch { applyStepsPerRow(16); }
if (stepsPerRowEl) {
  stepsPerRowEl.addEventListener('input', () => applyStepsPerRow(stepsPerRowEl.value));
  stepsPerRowEl.addEventListener('change', () => applyStepsPerRow(stepsPerRowEl.value));
}

// --- phone detection ---
// We call something a "phone" when it's touch-capable AND the viewport is
// narrow enough that the keyboard-first editor doesn't make sense. The body
// class lights up the drag bar and hides the kbd hint.
const _hasTouch = ('ontouchstart' in window) || navigator.maxTouchPoints > 0;
function recomputePhone() {
  const narrow = window.matchMedia('(max-width: 640px)').matches;
  const phone = _hasTouch && narrow;
  document.body.classList.toggle('phone', phone);
  return phone;
}
let IS_PHONE = recomputePhone();
window.addEventListener('resize', () => { IS_PHONE = recomputePhone(); });
console.log('[SMUT] phone mode:', IS_PHONE, 'touch=' + _hasTouch);

// --- drag-edit state ---
// Phone mode: any touch-drag on a step edits whichever attribute the X and Y
// axis radios say. A tap (negligible movement) still toggles the step. The
// axis assignment is fully independent — e.g. X=note, Y=vel lets the user
// draw melody+dynamics with a single swipe.
// Attribute options: note (pitch), vel (velocity), len (on_time), pos
// (microtiming). The "pos" axis fine-shifts within a step; the big "move
// to another step" action stays in keyboard land to avoid accidents.
const DRAG_PX_PER_UNIT = { note: 14, vel: 18, len: 20, pos: 10 };
function readAxis(name, dflt) {
  try {
    const saved = localStorage.getItem('smut.drag' + name.toUpperCase());
    if (saved) return saved;
  } catch {}
  const el = document.querySelector(`input[name="drag${name}"]:checked`);
  return (el && el.value) || dflt;
}
let dragX = readAxis('X', 'pos');
let dragY = readAxis('Y', 'note');
function syncAxisRadios() {
  for (const r of document.querySelectorAll('input[name="dragX"]')) r.checked = (r.value === dragX);
  for (const r of document.querySelectorAll('input[name="dragY"]')) r.checked = (r.value === dragY);
}
syncAxisRadios();
document.querySelectorAll('input[name="dragX"]').forEach(r => r.addEventListener('change', () => {
  if (r.checked) { dragX = r.value; try { localStorage.setItem('smut.dragX', dragX); } catch {} }
}));
document.querySelectorAll('input[name="dragY"]').forEach(r => r.addEventListener('change', () => {
  if (r.checked) { dragY = r.value; try { localStorage.setItem('smut.dragY', dragY); } catch {} }
}));

function fireAxisDelta(pick, step, deltaUnits) {
  if (!deltaUnits) return;
  if (pick === 'note')     send({ type: 'nudge_note',       step, delta: deltaUnits });
  else if (pick === 'vel') send({ type: 'nudge_velocity',   step, delta: deltaUnits });
  else if (pick === 'len') send({ type: 'nudge_on_time',    step, delta: deltaUnits * 0.1 });
  else if (pick === 'pos') send({ type: 'nudge_microtiming', step, delta: deltaUnits });
}
// Optimistic HUD state: each pointermove bumps this by the same delta we send
// to the server, so the HUD reflects the LAST motion immediately instead of
// waiting for the WebSocket echo (which arrives after we've already rendered).
// Cleared on pointerup; replaced wholesale on pointerdown from state.
let dragPred = null;
function dragPredApply(pick, delta) {
  if (!dragPred) return;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  if (pick === 'note')      dragPred.note = clamp(dragPred.note + delta, 0, 127);
  else if (pick === 'vel')  dragPred.velocity = clamp(dragPred.velocity + delta, 0, 127);
  else if (pick === 'len')  dragPred.on_time = clamp(dragPred.on_time + delta * 0.1, 0, 10);
  else if (pick === 'pos')  dragPred.microtiming = clamp(dragPred.microtiming + delta, -5, 5);
}
function axisLabel(pick) {
  return { note: 'pitch', vel: 'velocity', len: 'length', pos: 'position' }[pick] || pick;
}
function axisValue(pick, s) {
  if (!s) return '—';
  if (pick === 'note') return noteName(s.note);
  if (pick === 'vel')  return 'v' + s.velocity;
  if (pick === 'len')  return 't' + Number(s.on_time).toFixed(1);
  if (pick === 'pos')  return 'μ' + (s.microtiming >= 0 ? '+' + s.microtiming : s.microtiming);
  return '—';
}
function showDragHud(step) {
  if (!dragHudEl) return;
  dragHudEl.hidden = false;
  updateDragHud(step);
}
function hideDragHud() {
  if (dragHudEl) dragHudEl.hidden = true;
}
function updateDragHud(step) {
  if (!dragHudEl || !state) return;
  // Prefer the optimistic prediction over state while a drag is active;
  // state.steps[step] is one WS round-trip behind the finger.
  const s = dragPred || state.steps[step];
  if (!s) return;
  // Headline is Y attribute (that's what the finger's primary motion
  // tracks); X attribute shown below. Keeps the most interesting value
  // big and visible from across the phone.
  const headlineLabel = axisLabel(dragY);
  const headline = axisValue(dragY, s);
  const subLabel = axisLabel(dragX);
  const sub = axisValue(dragX, s);
  dragHudEl.innerHTML = '';
  const stepLine = document.createElement('div');
  stepLine.className = 'hud-step';
  stepLine.textContent = `STEP ${String(step + 1).padStart(2, '0')}`;
  dragHudEl.appendChild(stepLine);
  const main = document.createElement('div');
  main.className = 'hud-main';
  main.textContent = `${headlineLabel}: ${headline}`;
  dragHudEl.appendChild(main);
  const subEl = document.createElement('div');
  subEl.className = 'hud-sub';
  subEl.innerHTML = `${subLabel}: <span class="hud-hi">${sub}</span>`;
  dragHudEl.appendChild(subEl);
}

let ws = null;
let state = null;
let transport = { playing: true, step: 0 };
let playingStep = -1;
let focusedStep = -1;
let cells = [];

function buildCells(count) {
  track.innerHTML = '';
  cells = [];
  for (let i = 0; i < count; i++) {
    const cell = document.createElement('div');
    cell.className = 'cell';
    cell.tabIndex = 0;
    cell.dataset.step = i;
    cell.innerHTML = `
      <div class="note">&mdash;</div>
      <div class="meta"><span class="vel">v&mdash;</span><span class="ontime">t&mdash;</span></div>
      <div class="idx">${String(i + 1).padStart(2, '0')}</div>
    `;

    // --- unified pointer drag-edit (mouse + touch) ---
    // Any drag past the per-axis threshold edits attributes per the X/Y
    // radios. A no-movement "tap" on a cell that was already focused toggles
    // it; a tap on a different cell just focuses it (so you can click to
    // select without immediately flipping the step). HUD only appears on
    // first real motion, so a plain click never flashes it.
    let drag = null;
    cell.addEventListener('pointerdown', (e) => {
      // Ignore non-primary buttons (right/middle click, multitouch second finger).
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      const wasFocused = (document.activeElement === cell);
      drag = {
        startX: e.clientX, startY: e.clientY,
        lastXUnits: 0, lastYUnits: 0,
        step: i, wasFocused, hudShown: false,
      };
      const s0 = state && state.steps && state.steps[i];
      dragPred = s0 ? { note: s0.note, velocity: s0.velocity, on_time: s0.on_time, microtiming: s0.microtiming } : null;
      try { cell.setPointerCapture(e.pointerId); } catch {}
      cell.focus();
      // Prevent touch scroll + any text-select behavior while dragging.
      if (e.pointerType === 'touch') e.preventDefault();
    });
    cell.addEventListener('pointermove', (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.startX;
      const dy = e.clientY - drag.startY;
      const xUnits = Math.trunc(dx / DRAG_PX_PER_UNIT[dragX]);
      // Y is inverted: up = positive.
      const yUnits = -Math.trunc(dy / DRAG_PX_PER_UNIT[dragY]);
      const xDelta = xUnits - drag.lastXUnits;
      const yDelta = yUnits - drag.lastYUnits;
      if (xDelta !== 0) { fireAxisDelta(dragX, drag.step, xDelta); dragPredApply(dragX, xDelta); }
      if (yDelta !== 0) { fireAxisDelta(dragY, drag.step, yDelta); dragPredApply(dragY, yDelta); }
      drag.lastXUnits = xUnits;
      drag.lastYUnits = yUnits;
      if (xDelta || yDelta) {
        if (!drag.hudShown) {
          cell.classList.add('dragging');
          showDragHud(drag.step);
          drag.hudShown = true;
        } else {
          updateDragHud(drag.step);
        }
      }
    });
    const endDrag = (e) => {
      if (!drag) return;
      const moved = Math.abs(drag.lastXUnits) > 0 || Math.abs(drag.lastYUnits) > 0;
      // Treat as a tap if there was no editing motion. Toggle only when the
      // cell was ALREADY focused — otherwise the first click just selects
      // (which is what the user expects when picking a step to look at).
      if (!moved && drag.wasFocused) send({ type: 'toggle', step: drag.step });
      drag = null;
      dragPred = null;
      cell.classList.remove('dragging');
      hideDragHud();
      try { cell.releasePointerCapture(e.pointerId); } catch {}
    };
    cell.addEventListener('pointerup', endDrag);
    cell.addEventListener('pointercancel', endDrag);

    // Only track focus gain — blur does NOT clear the cursor.
    cell.addEventListener('focus', updateFocus);

    cell.addEventListener('keydown', (e) => {
      if (!state) return;
      const ctrl = e.ctrlKey || e.metaKey;
      // Vertical: pitch (plain), velocity (shift).
      if (e.key === 'ArrowUp' && e.shiftKey) {
        send({ type: 'nudge_velocity', step: i, delta: +1 }); e.preventDefault();
      } else if (e.key === 'ArrowDown' && e.shiftKey) {
        send({ type: 'nudge_velocity', step: i, delta: -1 }); e.preventDefault();
      } else if (e.key === 'ArrowUp') {
        send({ type: 'nudge_note', step: i, delta: +1 }); e.preventDefault();
      } else if (e.key === 'ArrowDown') {
        send({ type: 'nudge_note', step: i, delta: -1 }); e.preventDefault();
      // Horizontal: move (plain), length (shift), microtiming (ctrl).
      } else if (e.key === 'ArrowLeft' && ctrl) {
        send({ type: 'nudge_microtiming', step: i, delta: -1 }); e.preventDefault();
      } else if (e.key === 'ArrowRight' && ctrl) {
        send({ type: 'nudge_microtiming', step: i, delta: +1 }); e.preventDefault();
      } else if (e.key === 'ArrowLeft' && e.shiftKey) {
        send({ type: 'nudge_on_time', step: i, delta: -0.1 }); e.preventDefault();
      } else if (e.key === 'ArrowRight' && e.shiftKey) {
        send({ type: 'nudge_on_time', step: i, delta: +0.1 }); e.preventDefault();
      } else if (e.key === 'ArrowRight') {
        (cells[(i + 1) % cells.length] || cell).focus(); e.preventDefault();
      } else if (e.key === 'ArrowLeft') {
        (cells[(i - 1 + cells.length) % cells.length] || cell).focus(); e.preventDefault();
      // Octave up/down. Ctrl+PgUp/PgDn is browser tab-switch; shift is free,
      // but plain works everywhere so that's what we bind.
      } else if (e.key === 'PageUp' && !ctrl) {
        send({ type: 'nudge_note', step: i, delta: +12 }); e.preventDefault();
      } else if (e.key === 'PageDown' && !ctrl) {
        send({ type: 'nudge_note', step: i, delta: -12 }); e.preventDefault();
      } else if (e.key === ' ' || e.key === 'Enter') {
        send({ type: 'toggle', step: i }); e.preventDefault();
      }
    });
    track.appendChild(cell);
    cells.push(cell);
  }
  renderVizGrid();
}

function renderVizGrid() {
  vizGridG.innerHTML = '';
  for (let i = 1; i < 16; i++) {
    const line = document.createElementNS(SVG_NS, 'line');
    line.setAttribute('x1', i * 10);
    line.setAttribute('x2', i * 10);
    line.setAttribute('y1', 0);
    line.setAttribute('y2', 24);
    line.setAttribute('class', i % 4 === 0 ? 'vizBeat' : 'vizStep');
    vizGridG.appendChild(line);
  }
}

function renderVizNotes() {
  if (!state) return;
  vizNotesG.innerHTML = '';
  for (let i = 0; i < state.steps.length; i++) {
    const s = state.steps[i];
    if (!s.enabled) continue;
    const mt = s.microtiming ?? 0;
    const x = i * 10 + (mt / 12) * 10;
    const w = Math.max(0.6, Number(s.on_time) * 10);
    const h = (s.velocity / 9) * 22;
    const y = 23 - h;
    const r = document.createElementNS(SVG_NS, 'rect');
    r.setAttribute('x', x);
    r.setAttribute('y', y);
    r.setAttribute('width', w);
    r.setAttribute('height', h);
    r.setAttribute('rx', 0.5);
    r.setAttribute('ry', 0.5);
    r.setAttribute('class', 'vizNote' + (i === focusedStep ? ' focused' : ''));
    vizNotesG.appendChild(r);
  }
}

function renderVizCursor() {
  if (focusedStep < 0) {
    vizCursor.setAttribute('visibility', 'hidden');
    return;
  }
  vizCursor.setAttribute('visibility', 'visible');
  vizCursor.setAttribute('x', focusedStep * 10 + 0.3);
  vizCursor.setAttribute('width', 9.4);
}

function setVizPlayhead(step) {
  const x = step * 10 + 5;
  vizPlayhead.setAttribute('x1', x);
  vizPlayhead.setAttribute('x2', x);
}

// --- viz click → jump focus ---
// Click on a note rect to jump the cursor to that step. Hit-test uses BOTH
// X and Y of the SVG viewBox, so a click above a note's bar (empty space in
// its column) falls through to the column's step instead of grabbing the
// nearby rect. When several notes truly overlap at the click point we
// cycle through them on repeat clicks at the SAME spot; any click at a
// different spot resets the cycle so switching focus to another rect is
// instant (no lockout from the previous selection).
let _vizClickCycle = { key: '', idx: -1 };
function vizNotesAt(vbX, vbY, steps) {
  const hits = [];
  for (let i = 0; i < steps.length; i++) {
    const s = steps[i];
    if (!s.enabled) continue;
    const mt = s.microtiming ?? 0;
    const sx = i * 10 + (mt / 12) * 10;
    const sw = Math.max(0.6, Number(s.on_time) * 10);
    const sh = (s.velocity / 9) * 22;
    const sy = 23 - sh;
    if (vbX >= sx && vbX <= sx + sw && vbY >= sy && vbY <= sy + sh + 0.5) hits.push(i);
  }
  hits.sort((a, b) => a - b);
  return hits;
}
function onVizClick(e) {
  if (!state || !cells.length) return;
  const r = vizSvg.getBoundingClientRect();
  if (r.width <= 0 || r.height <= 0) return;
  const vbX = (e.clientX - r.left) / r.width * 160;
  const vbY = (e.clientY - r.top)  / r.height * 24;
  const columnStep = Math.max(0, Math.min(cells.length - 1, Math.floor(vbX / 10)));
  const hits = vizNotesAt(vbX, vbY, state.steps);
  let target;
  if (hits.length) {
    // Cycle key pins the cycle to the exact column of the click, so moving
    // to a different column always resets.
    const key = columnStep + ':' + hits.join(',');
    if (_vizClickCycle.key === key) {
      _vizClickCycle.idx = (_vizClickCycle.idx + 1) % hits.length;
    } else {
      _vizClickCycle = { key, idx: 0 };
    }
    target = hits[_vizClickCycle.idx];
  } else {
    _vizClickCycle = { key: '', idx: -1 };
    target = columnStep;
    // Empty-slot click on a disabled step propagates through to a toggle,
    // matching what clicking the cell twice would do but in one tap.
    const s = state.steps[columnStep];
    if (s && !s.enabled) send({ type: 'toggle', step: columnStep });
  }
  const cell = cells[target];
  if (cell) cell.focus();
}
const vizSvg = document.getElementById('viz');
// --- viz drag passthrough ---
// Pointerdown on the viz identifies the step column under the cursor and
// forwards every pointermove to that step's drag editor (same math as the
// cell drag). Pointerup with no motion delegates to onVizClick so taps
// still focus (and toggle disabled steps). Thus the viz acts as a thin
// proxy for whatever row of the main grid it's drawn over.
let vizDrag = null;
if (vizSvg) {
  vizSvg.style.cursor = 'pointer';
  vizSvg.addEventListener('pointerdown', (e) => {
    if (!state || !cells.length) return;
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    const r = vizSvg.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) return;
    const vbX = (e.clientX - r.left) / r.width * 160;
    const vbY = (e.clientY - r.top)  / r.height * 24;
    const columnStep = Math.max(0, Math.min(cells.length - 1, Math.floor(vbX / 10)));
    const hits = vizNotesAt(vbX, vbY, state.steps);
    const target = hits.length ? hits[0] : columnStep;
    vizDrag = {
      startX: e.clientX, startY: e.clientY,
      lastXUnits: 0, lastYUnits: 0,
      step: target, pointerId: e.pointerId, hudShown: false,
      clickX: e.clientX, clickY: e.clientY,
    };
    const s0 = state.steps[target];
    dragPred = s0 ? { note: s0.note, velocity: s0.velocity, on_time: s0.on_time, microtiming: s0.microtiming } : null;
    try { vizSvg.setPointerCapture(e.pointerId); } catch {}
    if (e.pointerType === 'touch') e.preventDefault();
  });
  vizSvg.addEventListener('pointermove', (e) => {
    if (!vizDrag) return;
    const dx = e.clientX - vizDrag.startX;
    const dy = e.clientY - vizDrag.startY;
    const xUnits = Math.trunc(dx / DRAG_PX_PER_UNIT[dragX]);
    const yUnits = -Math.trunc(dy / DRAG_PX_PER_UNIT[dragY]);
    const xDelta = xUnits - vizDrag.lastXUnits;
    const yDelta = yUnits - vizDrag.lastYUnits;
    if (xDelta !== 0) { fireAxisDelta(dragX, vizDrag.step, xDelta); dragPredApply(dragX, xDelta); }
    if (yDelta !== 0) { fireAxisDelta(dragY, vizDrag.step, yDelta); dragPredApply(dragY, yDelta); }
    vizDrag.lastXUnits = xUnits;
    vizDrag.lastYUnits = yUnits;
    if (xDelta || yDelta) {
      if (!vizDrag.hudShown) { showDragHud(vizDrag.step); vizDrag.hudShown = true; }
      else updateDragHud(vizDrag.step);
    }
  });
  const vizEnd = (e) => {
    if (!vizDrag) return;
    const moved = Math.abs(vizDrag.lastXUnits) > 0 || Math.abs(vizDrag.lastYUnits) > 0;
    if (!moved) {
      // Pass through to the ordinary click handler (focus, cycle, empty-slot toggle).
      onVizClick({ clientX: vizDrag.clickX, clientY: vizDrag.clickY });
    }
    try { vizSvg.releasePointerCapture(e.pointerId); } catch {}
    vizDrag = null;
    dragPred = null;
    hideDragHud();
  };
  vizSvg.addEventListener('pointerup', vizEnd);
  vizSvg.addEventListener('pointercancel', vizEnd);
}

// Cursor state is OWN state, not derived from DOM focus — so clicking a
// control outside the grid (BPM, server-control toggles) doesn't clear
// the highlighted step. The .cursor class on the current cell drives the
// halo; keyboard focus still follows (because arrow-key handlers need it),
// but losing focus never clears the cursor.
function setCursor(step) {
  if (step === focusedStep) return;
  for (const c of cells) c.classList.remove('cursor');
  focusedStep = step;
  if (step >= 0 && cells[step]) cells[step].classList.add('cursor');
  renderVizNotes();
  renderVizCursor();
  updateSelInfo();
}
function updateFocus() {
  const ae = document.activeElement;
  if (ae && ae.classList && ae.classList.contains('cell')) {
    setCursor(parseInt(ae.dataset.step, 10));
  }
}

function renderState() {
  if (!state) return;
  for (let i = 0; i < state.steps.length; i++) {
    const s = state.steps[i];
    const cell = cells[i];
    if (!cell) continue;
    cell.classList.toggle('on', s.enabled);
    cell.querySelector('.note').textContent = noteName(s.note);
    cell.querySelector('.vel').textContent = 'v' + s.velocity;
    cell.querySelector('.ontime').textContent = 't' + Number(s.on_time).toFixed(1);
  }
  if (document.activeElement !== bpmEl) bpmEl.value = state.bpm;
  const prog = (state.program ?? 0);
  progNumEl.textContent = String(prog + 1);
  progNameEl.textContent = GM_INSTRUMENTS[prog] || '';
  renderVizNotes();
  updateSelInfo();
}

// --- predictive playhead + audio sync ---
// Phase 1 sync: server emits a "sync" message at step 0 of every measure
// carrying the step period derived from the current BPM. The client times
// each sync arrival against performance.now() and uses that as the anchor;
// between syncs (and between step ticks) a rAF loop advances the cursor on
// the local clock. Real step ticks still refine the anchor so drift can't
// build up between measure boundaries.
//
// Phase 2 sync: the user presses "Sync sound" the moment they *hear* the
// downbeat. The measured delay between the latest sync anchor and that
// press is `audioOffsetMs` — the audio pipeline's latency. The rAF loop
// then lags the cursor by audioOffsetMs so the on-screen playhead matches
// what the user is actually hearing.
let lastTickClient = 0;     // performance.now() at the last sync/step
let lastTickStep = -1;      // step the anchor corresponds to
let predictedStep = -1;     // what we're currently showing
let audioOffsetMs = 0;      // measured audio pipeline delay
let audioOffsetSliderSteps = 0; // fine-tune from the ±2-step slider
let syncStepPeriodMs = null;    // most recent period from server (preferred)

function stepPeriodMs() {
  if (syncStepPeriodMs && syncStepPeriodMs > 0) return syncStepPeriodMs;
  const bpm = (state && state.bpm) ? state.bpm : 120;
  return 60000 / bpm / 4;
}
function nSteps() { return cells.length || 16; }

function updatePlayhead(step) {
  if (predictedStep !== step) {
    if (predictedStep >= 0 && cells[predictedStep]) cells[predictedStep].classList.remove('playing');
    predictedStep = step;
    playingStep = step;
    if (cells[step]) cells[step].classList.add('playing');
  }
  setVizPlayhead(step);
}

// Real tick from server: record it and show it.
function onServerTick(step) {
  lastTickClient = performance.now();
  lastTickStep = step;
  updatePlayhead(stepWithOffset(step, 0));
}

// Fresh measure anchor from the server (step 0 + BPM-derived period).
function onServerSync(msg) {
  if (typeof msg.step_period_ms === 'number') syncStepPeriodMs = msg.step_period_ms;
  lastTickClient = performance.now();
  lastTickStep = (typeof msg.step === 'number') ? msg.step : 0;
  updatePlayhead(stepWithOffset(lastTickStep, 0));
}

// Apply audio offset (measured + slider) to a server-authoritative step.
function stepWithOffset(baseStep, extraElapsedMs) {
  const period = stepPeriodMs();
  const n = nSteps();
  if (period <= 0 || n <= 0) return baseStep;
  const offsetMs = audioOffsetMs + audioOffsetSliderSteps * period;
  // Subtract the offset: positive offset means audio arrives LATER than the
  // server sent it, so the displayed cursor should LAG the server by that
  // much.
  const shiftedElapsed = extraElapsedMs - offsetMs;
  let steps = Math.floor(shiftedElapsed / period);
  // JS % with a negative numerator keeps the sign, so normalize to [0, n).
  let out = ((baseStep + steps) % n + n) % n;
  return out;
}

function playheadRaf() {
  if (transport && transport.playing && lastTickStep >= 0) {
    const elapsed = performance.now() - lastTickClient;
    const want = stepWithOffset(lastTickStep, elapsed);
    if (want !== predictedStep) updatePlayhead(want);
  }
  requestAnimationFrame(playheadRaf);
}
if (typeof requestAnimationFrame !== 'undefined') requestAnimationFrame(playheadRaf);

function formatOffset() {
  if (!syncOffsetReadoutEl) return;
  const period = stepPeriodMs();
  const totalMs = audioOffsetMs + audioOffsetSliderSteps * period;
  const stepsEq = period > 0 ? (totalMs / period) : 0;
  syncOffsetReadoutEl.textContent =
    `${stepsEq.toFixed(2)} steps · ${totalMs.toFixed(0)} ms`;
}
function setAudioOffset(ms) {
  audioOffsetMs = ms;
  try { localStorage.setItem('smut.audioOffsetMs', String(ms)); } catch {}
  formatOffset();
}
function setSliderSteps(n) {
  audioOffsetSliderSteps = n;
  if (syncOffsetSliderEl && Number(syncOffsetSliderEl.value) !== n) {
    syncOffsetSliderEl.value = String(n);
  }
  try { localStorage.setItem('smut.audioOffsetSliderSteps', String(n)); } catch {}
  formatOffset();
}
// Restore persisted sync values.
try {
  const savedMs = parseFloat(localStorage.getItem('smut.audioOffsetMs'));
  if (!isNaN(savedMs)) audioOffsetMs = savedMs;
  const savedSlider = parseFloat(localStorage.getItem('smut.audioOffsetSliderSteps'));
  if (!isNaN(savedSlider)) audioOffsetSliderSteps = savedSlider;
  if (syncOffsetSliderEl) syncOffsetSliderEl.value = String(audioOffsetSliderSteps);
  formatOffset();
} catch {}

if (syncSoundBtn) {
  syncSoundBtn.addEventListener('click', () => {
    // Elapsed since the last known server step anchor is exactly the
    // round-trip audio latency, modulo the step period (so the user can
    // press on any beat they hear, not just step 0 — we subtract any whole
    // steps' worth of lag and keep the within-step residue).
    if (lastTickStep < 0) return;
    const period = stepPeriodMs();
    const raw = performance.now() - lastTickClient;
    const residue = period > 0 ? ((raw % period) + period) % period : raw;
    setAudioOffset(residue);
    syncSoundBtn.classList.add('flash');
    setTimeout(() => syncSoundBtn.classList.remove('flash'), 180);
  });
}
if (syncOffsetSliderEl) {
  syncOffsetSliderEl.addEventListener('input', () => {
    setSliderSteps(parseFloat(syncOffsetSliderEl.value) || 0);
  });
}
if (syncResetBtn) {
  syncResetBtn.addEventListener('click', () => {
    setAudioOffset(0);
    setSliderSteps(0);
  });
}

function updateSelInfo() {
  if (!state || focusedStep < 0) {
    selInfoEl.classList.add('empty');
    selInfoEl.textContent = ' ';
    return;
  }
  const s = state.steps[focusedStep];
  if (!s) { selInfoEl.classList.add('empty'); selInfoEl.textContent = ' '; return; }
  const mt = s.microtiming >= 0 ? '+' + s.microtiming : String(s.microtiming);
  selInfoEl.classList.remove('empty');
  // Rebuild as pair spans joined by middots. Each pair stays together so a
  // narrow viewport wraps between pairs instead of mid-token.
  const pairs = [
    `step ${String(focusedStep+1).padStart(2,'0')}`,
    s.enabled ? 'ON' : 'off',
    `note ${noteName(s.note)}`,
    `vel ${s.velocity}`,
    `on-time ${Number(s.on_time).toFixed(1)}`,
    `μ ${mt}`,
  ];
  selInfoEl.innerHTML = '';
  pairs.forEach((text, idx) => {
    if (idx > 0) {
      const sep = document.createElement('span');
      sep.className = 'sep';
      sep.textContent = '·';
      selInfoEl.appendChild(sep);
    }
    const span = document.createElement('span');
    span.className = 'pair';
    span.textContent = text;
    selInfoEl.appendChild(span);
  });
}

function applyTransport(t) {
  if (!t) return;
  transport = t;
  // Stopped vs paused: server sends stopped=true when it's parked at step 0,
  // which is the state Stop leaves us in (pause keeps position).
  transportState.textContent = t.playing ? 'playing' : (t.stopped ? 'stopped' : 'paused');
  btnPlay.classList.toggle('active', t.playing);
  btnPause.classList.toggle('active', !t.playing);
  if (!t.playing) updatePlayhead(t.step);
}

function send(msg) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
}

function setConn(ok, label) {
  dotEl.classList.toggle('ok', !!ok);
  connEl.textContent = label;
}

function connect() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  setConn(false, 'connecting to server…');
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onopen = () => setConn(true, 'connected to server');
  ws.onclose = () => { setConn(false, 'disconnected from server'); setTimeout(connect, 1000); };
  ws.onerror = () => {};
  ws.onmessage = (ev) => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch { return; }
    if (msg.type === 'state') {
      state = msg.song;
      if (!cells.length) buildCells(state.num_steps || state.steps.length);
      if (msg.transport) applyTransport(msg.transport);
      if (msg.audio) applyAudio(msg.audio);
      if (msg.routing) applyRouting(msg.routing);
      renderState();
    } else if (msg.type === 'tick') {
      onServerTick(msg.step);
    } else if (msg.type === 'sync') {
      onServerSync(msg);
    } else if (msg.type === 'transport') {
      applyTransport({ playing: msg.playing, step: msg.step, stopped: msg.stopped });
    } else if (msg.type === 'audio') {
      applyAudio(msg.audio);
    } else if (msg.type === 'routing') {
      applyRouting(msg);
    }
  };
}

bpmEl.addEventListener('change', () => {
  const v = parseInt(bpmEl.value, 10);
  if (!isNaN(v)) send({ type: 'bpm', bpm: v });
});
// Big +/- tempo buttons next to the BPM input. Clamp here so the server
// never sees garbage from a stale local value.
function nudgeBpm(delta) {
  const cur = state && state.bpm ? state.bpm : parseInt(bpmEl.value, 10) || 120;
  const next = Math.max(20, Math.min(300, cur + delta));
  bpmEl.value = next;
  send({ type: 'bpm', bpm: next });
}
const bpmUpBtn = document.getElementById('bpmUp');
const bpmDownBtn = document.getElementById('bpmDown');
if (bpmUpBtn)   bpmUpBtn.addEventListener('click',   () => nudgeBpm(+1));
if (bpmDownBtn) bpmDownBtn.addEventListener('click', () => nudgeBpm(-1));

// Pattern rotation on , and . keys (Reason / FL convention). Shift gives
// 4-step jumps so you can swing the pattern by a beat. Only fires when no
// input is focused (otherwise it'd eat typing into BPM, step, etc.).
window.addEventListener('keydown', (e) => {
  const ae = document.activeElement;
  const typing = ae && (ae.tagName === 'INPUT' || ae.tagName === 'SELECT' || ae.tagName === 'TEXTAREA');
  // Cells accept arrow keys; rotate only when a cell is focused or nothing is.
  const cellFocused = ae && ae.classList && ae.classList.contains('cell');
  if (typing && !cellFocused) return;
  if (e.key === ',' && !e.ctrlKey && !e.metaKey) {
    send({ type: 'rotate', delta: e.shiftKey ? -4 : -1 }); e.preventDefault();
  } else if (e.key === '.' && !e.ctrlKey && !e.metaKey) {
    send({ type: 'rotate', delta: e.shiftKey ? +4 : +1 }); e.preventDefault();
  }
});

progUpBtn.addEventListener('click',   () => send({ type: 'nudge_program', delta: +1 }));
progDownBtn.addEventListener('click', () => send({ type: 'nudge_program', delta: -1 }));

btnPlay.addEventListener('click',  () => send({ type: 'transport', action: 'play'  }));
btnPause.addEventListener('click', () => {
  // If already paused, pause button toggles back to play. This makes the
  // one button do "hold and resume" without reaching across the row to
  // play — the pause state effectively becomes a bookmark.
  const playing = transport && transport.playing;
  send({ type: 'transport', action: playing ? 'pause' : 'play' });
});
btnStop.addEventListener('click',  () => send({ type: 'transport', action: 'stop'  }));
document.getElementById('btnPanic').addEventListener('click', () => {
  send({ type: 'transport', action: 'panic' });
});

// --- recorder (server-side tape recorder, buttons in the song panel) ---
// REC / PAUSE / STOP send {type:'record', action:'start'|'pause'|'stop'}.
// The server tees its encoded output (MP3 or Ogg Opus) into a file under
// smut/recordings/smut-TIMESTAMP.{mp3,ogg}. State is driven by the
// audio.recording field in the WS state message.
const recStartEl  = document.getElementById('recStart');
const recPauseEl  = document.getElementById('recPause');
const recStopEl   = document.getElementById('recStop');
const recStatusEl = document.getElementById('recStatus');
function sendRecord(action) { send({ type: 'record', action }); }
if (recStartEl) recStartEl.addEventListener('click', () => sendRecord('start'));
if (recPauseEl) recPauseEl.addEventListener('click', () => sendRecord('pause'));
if (recStopEl)  recStopEl.addEventListener('click',  () => sendRecord('stop'));

function fmtDuration(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const mm = String(Math.floor(s / 60)).padStart(2, '0');
  const ss = String(s % 60).padStart(2, '0');
  return `${mm}:${ss}`;
}

function applyRecording(r) {
  if (!r || !recStatusEl) return;
  const state = r.state || 'idle';
  const recording = state === 'recording';
  const paused    = state === 'paused';
  const idle      = state === 'idle';
  recStartEl.classList.toggle('active', recording || paused);
  recPauseEl.classList.toggle('active', paused);
  recStartEl.disabled = recording || paused;
  recPauseEl.disabled = idle;
  recStopEl.disabled  = idle;
  // Base for the local tick: rebase every state change.
  _recTickBase = {
    recording,
    baseSeconds: Number(r.seconds) || 0,
    baseAt: performance.now(),
  };
  recStatusEl.className = 'rec-status';
  recStatusEl.innerHTML = '';
  if (idle) return;
  // Show filename on line 1 (most important: where it saved), containing
  // directory on line 2, elapsed time on line 3. Keeps the one-line overflow
  // issue off the phone screen.
  const label = recording ? 'REC' : 'PAUSED';
  recStatusEl.classList.add(recording ? 'active' : 'paused');
  if (r.filename) {
    const file = document.createElement('div');
    file.className = 'rec-file';
    file.textContent = r.filename;
    recStatusEl.appendChild(file);
  }
  if (r.path) {
    const dir = document.createElement('div');
    dir.className = 'rec-dir';
    // Strip filename from the end of path to show the directory.
    const idx = Math.max(r.path.lastIndexOf('/'), r.path.lastIndexOf('\\'));
    dir.textContent = idx > 0 ? r.path.slice(0, idx) : r.path;
    recStatusEl.appendChild(dir);
  }
  const t = document.createElement('div');
  t.className = 'rec-time';
  t.textContent = `${label} ${fmtDuration(r.seconds || 0)}`;
  recStatusEl.appendChild(t);
  recStartEl.title = idle
    ? 'Record: start writing the server-side encoded stream to recordings/.'
    : recording
      ? (r.filename ? `Recording → ${r.filename}` : 'Recording')
      : 'Paused — file stays open, press REC to resume';
}

// --- audio stream (listen button) ---
// The server is always producing the mixdown — clicking "listen" just opens
// an HTTP subscriber to /audio. There's no WebRTC and no server-side
// start-up: the browser's <audio> element pulls chunks from an endless
// response. Takes 1–3 seconds to buffer enough to decode, so we show a
// spinner between click and the first audible frame.
const audioEl = new Audio();
audioEl.preload = 'none';
const listenStatusEl = document.getElementById('listenStatus');

function setListenState(state, msg) {
  // states: 'idle' | 'loading' | 'playing' | 'err'
  listenBtn.classList.toggle('active', state === 'playing');
  listenBtn.classList.toggle('loading', state === 'loading');
  listenBtn.innerHTML = state === 'playing' ? '🔇 mute' : '🔈 listen';
  if (!listenStatusEl) return;
  listenStatusEl.className = 'listen-status';
  if (state === 'loading') { listenStatusEl.classList.add('loading'); listenStatusEl.textContent = msg || 'connecting to stream…'; }
  else if (state === 'playing') { listenStatusEl.classList.add('playing'); listenStatusEl.textContent = msg || 'live'; }
  else if (state === 'err')    { listenStatusEl.classList.add('err');     listenStatusEl.textContent = msg || 'error'; }
  else                         { listenStatusEl.textContent = ''; }
}

function stopListening() {
  try { audioEl.pause(); } catch {}
  try { audioEl.removeAttribute('src'); audioEl.load(); } catch {}
  setListenState('idle');
}

listenBtn.addEventListener('click', () => {
  if (listenBtn.classList.contains('active') || listenBtn.classList.contains('loading')) {
    stopListening();
  } else {
    setListenState('loading', 'opening /audio…');
    audioEl.src = '/audio?t=' + Date.now();
    audioEl.play()
      .then(() => { /* 'playing' event flips the state */ })
      .catch(err => {
        console.error('[stream] play failed', err);
        setListenState('err', 'browser refused: ' + (err && err.name || 'unknown'));
      });
  }
});

audioEl.addEventListener('loadstart', () => {
  if (!listenBtn.classList.contains('active')) {
    setListenState('loading', 'buffering mp3…');
  }
});
audioEl.addEventListener('waiting', () => {
  if (listenBtn.classList.contains('active')) setListenState('loading', 're-buffering…');
});
audioEl.addEventListener('playing', () => setListenState('playing'));
audioEl.addEventListener('ended', () => setListenState('idle'));
audioEl.addEventListener('error', () => {
  // The server never ends the stream normally; an error usually means the
  // subscription dropped. Retry quietly after a short pause.
  if (listenBtn.classList.contains('active') || listenBtn.classList.contains('loading')) {
    setListenState('loading', 'reconnecting…');
    setTimeout(() => {
      audioEl.src = '/audio?t=' + Date.now();
      audioEl.play().catch(() => setListenState('err', 'reconnect failed'));
    }, 1500);
  }
});

// local gain commit guard so dragging the slider doesn't echo-flood
let _localMixerEdit = { capture: 0, synth: 0 };

function applyAudio(a) {
  if (!a) return;
  if (a.available) {
    listenBtn.disabled = false;
    bitrateEl.disabled = false;
    const src = a.source ? ` — ${a.source}` : '';
    listenBtn.title = `Listen (${a.bitrate_kbps} kbps MP3${src})`;
  } else {
    listenBtn.disabled = true;
    bitrateEl.disabled = true;
    listenBtn.title = `Audio unavailable: ${a.error || 'unknown'}`;
    stopListening();
  }
  if (a.bitrate_kbps && !bitrateEl.matches(':focus')) {
    bitrateEl.value = String(a.bitrate_kbps);
  }
  if (a.channels) applyMixerChannels(a.channels);
  if (a.capture_mode && !captureModeEl.matches(':focus')) {
    captureModeEl.value = a.capture_mode;
  }
  if (a.block_size && !blockSizeEl.matches(':focus')) {
    blockSizeEl.value = String(a.block_size);
  }
  if (a.enc_quality != null && !encQualityEl.matches(':focus')) {
    encQualityEl.value = String(a.enc_quality);
  }
  // Codec picker: lock to MP3 if the server says Opus isn't available.
  const opusOK = !!a.opus_available;
  if (codecEl) {
    const opusOpt = codecEl.querySelector('option[value="opus"]');
    if (opusOpt) {
      opusOpt.disabled = !opusOK;
      opusOpt.textContent = opusOK ? 'Opus' : 'Opus (no libopus)';
    }
    if (a.codec && !codecEl.matches(':focus')) {
      codecEl.value = a.codec;
    }
    const isOpus = codecEl.value === 'opus';
    fecCellEl.classList.toggle('disabled', !isOpus);
    dtxCellEl.classList.toggle('disabled', !isOpus);
    opusFecEl.disabled = !isOpus;
    opusDtxEl.disabled = !isOpus;
    if (codecHintEl) {
      codecHintEl.title = opusOK
        ? 'Opus available. Switching codec resets the audio stream.'
        : (a.opus_error || 'Opus unavailable — drop libopus-0.dll into libs/.');
    }
  }
  if (a.opus_fec != null) {
    opusFecEl.checked = !!a.opus_fec;
    if (opusFecLabelEl) opusFecLabelEl.textContent = a.opus_fec ? 'on' : 'off';
  }
  if (a.opus_dtx != null) {
    opusDtxEl.checked = !!a.opus_dtx;
    if (opusDtxLabelEl) opusDtxLabelEl.textContent = a.opus_dtx ? 'on' : 'off';
  }
  if (a.recording) applyRecording(a.recording);
}

// While recording is active, tick the status label locally so it reads mm:ss
// in real time without waiting for the next WS state message.
let _recTickBase = { recording: false, baseSeconds: 0, baseAt: 0 };
function recLocalTick() {
  if (_recTickBase.recording && recStatusEl) {
    const elapsed = (performance.now() - _recTickBase.baseAt) / 1000;
    const total = _recTickBase.baseSeconds + elapsed;
    const timeLine = recStatusEl.querySelector('.rec-time');
    if (timeLine) timeLine.textContent = `REC ${fmtDuration(total)}`;
  }
  setTimeout(recLocalTick, 500);
}
setTimeout(recLocalTick, 500);

function applyRouting(r) {
  if (!r) return;
  if (typeof r.midi_local === 'boolean') {
    midiLocalEl.checked = r.midi_local;
    midiLocalLabelEl.textContent = r.midi_local ? 'on' : 'off';
  }
  if (r.usb_midi) applyUsbMidi(r.usb_midi);
  if (midiTransportEl && typeof r.midi_transport === 'boolean' && !midiTransportEl.matches(':focus')) {
    midiTransportEl.checked = r.midi_transport;
    midiTransportLabelEl.textContent = r.midi_transport ? 'on' : 'off';
  }
  if (midiClockEl && typeof r.midi_clock === 'boolean' && !midiClockEl.matches(':focus')) {
    midiClockEl.checked = r.midi_clock;
    midiClockLabelEl.textContent = r.midi_clock ? 'on' : 'off';
  }
}

function applyUsbMidi(u) {
  // Enable toggle
  if (!usbMidiEnabledEl.matches(':focus')) {
    usbMidiEnabledEl.checked = !!u.enabled;
  }
  usbMidiLabelEl.textContent = u.enabled ? 'on' : 'off';
  // Port list — only rebuild when it actually changes.
  const ports = u.ports || [];
  const prev = Array.from(usbMidiPortEl.options).map(o => o.value).join('|');
  const next = ports.map(p => String(p.index)).join('|');
  if (prev !== next) {
    usbMidiPortEl.innerHTML = '';
    if (!ports.length) {
      const o = document.createElement('option');
      o.value = ''; o.textContent = '(no port)';
      usbMidiPortEl.appendChild(o);
    } else {
      for (const p of ports) {
        const o = document.createElement('option');
        o.value = String(p.index);
        o.textContent = p.name + (p.index === -1 ? ' (mapper)' : '');
        usbMidiPortEl.appendChild(o);
      }
    }
  }
  if (!usbMidiPortEl.matches(':focus')) {
    if (u.device_index != null) {
      usbMidiPortEl.value = String(u.device_index);
    } else {
      // Nothing open yet — default-pick a real USB MIDI port over the mapper
      // so the enable switch does the right thing on first flip.
      const prefer = ports.find(p => /usb\s*midi/i.test(p.name));
      if (prefer) usbMidiPortEl.value = String(prefer.index);
    }
  }
  usbMidiPortEl.disabled = !u.available || ports.length === 0;
  // Channel 1..16 (0-indexed under the hood)
  if (!usbMidiChannelEl.options.length) {
    for (let ch = 0; ch < 16; ch++) {
      const o = document.createElement('option');
      o.value = String(ch); o.textContent = String(ch + 1);
      usbMidiChannelEl.appendChild(o);
    }
  }
  if (!usbMidiChannelEl.matches(':focus') && typeof u.channel === 'number') {
    usbMidiChannelEl.value = String(u.channel);
  }
  // Hint tooltip gets the actual device name / error
  if (u.error) {
    usbMidiHintEl.title = 'USB MIDI: ' + u.error;
    usbMidiHintEl.style.color = 'var(--bad)';
  } else if (u.device_name) {
    usbMidiHintEl.title = 'USB MIDI out → ' + u.device_name + ' (ch ' + (u.channel + 1) + ')';
    usbMidiHintEl.style.color = '';
  } else if (!u.available) {
    usbMidiHintEl.title = 'USB MIDI output is Windows-only (winmm).';
    usbMidiHintEl.style.color = 'var(--muted)';
  } else {
    usbMidiHintEl.title = 'Pick a port, flip the switch.';
    usbMidiHintEl.style.color = '';
  }
}

captureModeEl.addEventListener('change', () => {
  send({ type: 'capture', mode: captureModeEl.value });
});
soundfontSelectEl.addEventListener('change', () => {
  if (soundfontSelectEl.value) {
    send({ type: 'soundfont', filename: soundfontSelectEl.value });
  }
});
midiLocalEl.addEventListener('change', () => {
  midiLocalLabelEl.textContent = midiLocalEl.checked ? 'on' : 'off';
  send({ type: 'midi_local', enabled: midiLocalEl.checked });
});

usbMidiEnabledEl.addEventListener('change', () => {
  usbMidiLabelEl.textContent = usbMidiEnabledEl.checked ? 'on' : 'off';
  send({ type: 'usb_midi', enabled: usbMidiEnabledEl.checked });
});
usbMidiPortEl.addEventListener('change', () => {
  const idx = parseInt(usbMidiPortEl.value, 10);
  if (!isNaN(idx)) send({ type: 'usb_midi', device_index: idx });
});
usbMidiChannelEl.addEventListener('change', () => {
  const ch = parseInt(usbMidiChannelEl.value, 10);
  if (!isNaN(ch)) send({ type: 'usb_midi', channel: ch });
});
if (midiTransportEl) {
  midiTransportEl.addEventListener('change', () => {
    midiTransportLabelEl.textContent = midiTransportEl.checked ? 'on' : 'off';
    send({ type: 'midi_transport', enabled: midiTransportEl.checked });
  });
}
if (midiClockEl) {
  midiClockEl.addEventListener('change', () => {
    midiClockLabelEl.textContent = midiClockEl.checked ? 'on' : 'off';
    send({ type: 'midi_clock', enabled: midiClockEl.checked });
  });
}

function applyMixerChannels(chans) {
  applyChannel('capture', chans.capture, gainCaptureEl, gainCaptureValEl, muteCaptureEl, descCaptureEl);
  applyChannel('synth',   chans.synth,   gainSynthEl,   gainSynthValEl,   muteSynthEl,   descSynthEl);
  applySoundfontList(chans.synth);
}

function applySoundfontList(synth) {
  if (!synth) return;
  const fonts = synth.soundfonts || [];
  const current = synth.soundfont || '';
  // Only rebuild options when the list actually changes; keeps focus clean.
  const prevOpts = Array.from(soundfontSelectEl.options).map(o => o.value).join('|');
  const nextOpts = fonts.join('|');
  if (prevOpts !== nextOpts) {
    soundfontSelectEl.innerHTML = '';
    if (!fonts.length) {
      const o = document.createElement('option');
      o.value = ''; o.textContent = '(none)';
      soundfontSelectEl.appendChild(o);
    } else {
      for (const name of fonts) {
        const o = document.createElement('option');
        o.value = name; o.textContent = name;
        soundfontSelectEl.appendChild(o);
      }
    }
  }
  if (current && soundfontSelectEl.value !== current && !soundfontSelectEl.matches(':focus')) {
    soundfontSelectEl.value = current;
  }
  // Disable when fluid unavailable AND we have no files to hot-load into it.
  soundfontSelectEl.disabled = (!synth.available && fonts.length === 0);
  // When fluid is available, descSynth would just duplicate the dropdown label.
  descSynthEl.textContent = synth.available ? '' : (synth.error || '');
}

function applyChannel(name, ch, slider, valEl, muteBtn, descEl) {
  if (!ch) return;
  const chanEl = document.querySelector(`.chan[data-channel="${name}"]`);
  const now = performance.now();
  // Don't clobber a value the user is actively dragging.
  if (now - _localMixerEdit[name] > 400 && !slider.matches(':active')) {
    slider.value = String(Math.round(ch.gain * 100));
    valEl.textContent = Number(ch.gain).toFixed(2);
  }
  muteBtn.classList.toggle('on', !!ch.mute);
  if (ch.desc) descEl.textContent = ch.desc;
  if (ch.error) descEl.textContent = ch.error;
  descEl.classList.toggle('unavailable', !ch.available && !!ch.error);
  if (chanEl) chanEl.classList.toggle('disabled', ch.available === false);
}

function sendMixer(channel, patch) {
  _localMixerEdit[channel] = performance.now();
  send(Object.assign({ type: 'mixer', channel }, patch));
}

gainCaptureEl.addEventListener('input', () => {
  const g = parseInt(gainCaptureEl.value, 10) / 100;
  gainCaptureValEl.textContent = g.toFixed(2);
  sendMixer('capture', { gain: g });
});
gainSynthEl.addEventListener('input', () => {
  const g = parseInt(gainSynthEl.value, 10) / 100;
  gainSynthValEl.textContent = g.toFixed(2);
  sendMixer('synth', { gain: g });
});
muteCaptureEl.addEventListener('click', () => {
  const nowOn = !muteCaptureEl.classList.contains('on');
  muteCaptureEl.classList.toggle('on', nowOn);
  sendMixer('capture', { mute: nowOn });
});
muteSynthEl.addEventListener('click', () => {
  const nowOn = !muteSynthEl.classList.contains('on');
  muteSynthEl.classList.toggle('on', nowOn);
  sendMixer('synth', { mute: nowOn });
});
bitrateEl.addEventListener('change', () => {
  const kbps = parseInt(bitrateEl.value, 10);
  if (!isNaN(kbps)) send({ type: 'bitrate', kbps });
});
blockSizeEl.addEventListener('change', () => {
  const n = parseInt(blockSizeEl.value, 10);
  if (!isNaN(n)) send({ type: 'block_size', frames: n });
});
encQualityEl.addEventListener('change', () => {
  const q = parseInt(encQualityEl.value, 10);
  if (!isNaN(q)) send({ type: 'enc_quality', q });
});
if (codecEl) {
  codecEl.addEventListener('change', () => {
    // Switching codecs restarts the stream — stop the listen element first
    // so the browser doesn't try to decode the tail of the old format.
    stopListening();
    send({ type: 'codec', codec: codecEl.value });
  });
}
if (opusFecEl) {
  opusFecEl.addEventListener('change', () => {
    if (opusFecLabelEl) opusFecLabelEl.textContent = opusFecEl.checked ? 'on' : 'off';
    send({ type: 'opus_fec', enabled: opusFecEl.checked });
  });
}
if (opusDtxEl) {
  opusDtxEl.addEventListener('change', () => {
    if (opusDtxLabelEl) opusDtxLabelEl.textContent = opusDtxEl.checked ? 'on' : 'off';
    send({ type: 'opus_dtx', enabled: opusDtxEl.checked });
  });
}

// Inspiration: a <div> with background-image. Behind an enable button and
// collapsed by default. Fetching cross-origin images from picsum turned
// out to trip old Firefox's activity-stream.bundle.js thumbnail generator,
// and the panel isn't core to the editor, so new clients pay no cost for
// it until they turn it on. Preference persists per-browser.
const inspBg = document.getElementById('inspImg');
const inspPanel = document.getElementById('inspiration');
const inspToggle = document.getElementById('inspToggle');
let inspFailCount = 0;
let inspTimer = null;
let inspEnabled = false;

function refreshInspiration() {
  try {
    const seed = Math.floor(Math.random() * 1_000_000);
    const url = `https://picsum.photos/seed/${seed}/400/400`;
    const probe = new Image();
    probe.onload = () => {
      if (inspBg) inspBg.style.backgroundImage = `url("${url}")`;
      inspFailCount = 0;
    };
    probe.onerror = () => {
      inspFailCount += 1;
      if (inspFailCount >= 3) stopInspiration('load failed');
    };
    probe.src = url;
  } catch (e) {
    console.warn('[inspiration] load failed:', e);
  }
}
function startInspiration() {
  inspEnabled = true;
  if (inspPanel) inspPanel.classList.remove('collapsed');
  if (inspToggle) { inspToggle.classList.add('active'); inspToggle.textContent = 'disable'; }
  refreshInspiration();
  if (inspTimer == null) inspTimer = setInterval(refreshInspiration, 60_000);
  try { localStorage.setItem('smut.inspiration', '1'); } catch {}
}
function stopInspiration(_why) {
  inspEnabled = false;
  if (inspPanel) inspPanel.classList.add('collapsed');
  if (inspToggle) { inspToggle.classList.remove('active'); inspToggle.textContent = 'enable'; }
  if (inspTimer != null) { clearInterval(inspTimer); inspTimer = null; }
  if (inspBg) inspBg.style.backgroundImage = '';
  try { localStorage.setItem('smut.inspiration', '0'); } catch {}
}
if (inspToggle) {
  inspToggle.addEventListener('click', () => {
    if (inspEnabled) stopInspiration('toggle');
    else startInspiration();
  });
}
// Belt-and-braces: if any stray <img> error bubbles up anyway (an inline
// one injected by a browser extension, say), eat it so the rest of the
// page keeps running.
window.addEventListener('error', (e) => {
  if (e && e.target && e.target.tagName === 'IMG') {
    e.preventDefault();
    e.stopImmediatePropagation && e.stopImmediatePropagation();
    return false;
  }
}, true);
// Restore preference, but only if explicitly set to '1' — default stays off.
try {
  if (localStorage.getItem('smut.inspiration') === '1') startInspiration();
} catch {}

renderVizGrid();
updateSelInfo();
connect();
