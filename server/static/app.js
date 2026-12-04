const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
function noteName(n) {
  const oct = Math.floor(n / 12) - 1;
  return NOTE_NAMES[n % 12] + oct;
}

const track = document.getElementById('track');
const connEl = document.getElementById('conn');
const dotEl = document.getElementById('dot');
const bpmEl = document.getElementById('bpm');

let ws = null;
let state = null;
let playingStep = -1;
let cells = [];

function buildCells(count) {
  track.innerHTML = '';
  cells = [];
  for (let i = 0; i < count; i++) {
    const cell = document.createElement('div');
    cell.className = 'cell';
    cell.tabIndex = 0;
    cell.dataset.step = i;
    cell.innerHTML = `<div class="note">--</div><div class="idx">${String(i + 1).padStart(2, '0')}</div>`;
    cell.addEventListener('click', () => {
      cell.focus();
      send({ type: 'toggle', step: i });
    });
    cell.addEventListener('keydown', (e) => {
      if (!state) return;
      const s = state.steps[i];
      if (e.key === 'ArrowUp')      { send({ type: 'nudge_note', step: i, delta: +1 }); e.preventDefault(); }
      else if (e.key === 'ArrowDown') { send({ type: 'nudge_note', step: i, delta: -1 }); e.preventDefault(); }
      else if (e.key === 'ArrowRight') { (cells[(i+1)%cells.length] || cell).focus(); e.preventDefault(); }
      else if (e.key === 'ArrowLeft')  { (cells[(i-1+cells.length)%cells.length] || cell).focus(); e.preventDefault(); }
      else if (e.key === ' ' || e.key === 'Enter') { send({ type: 'toggle', step: i }); e.preventDefault(); }
    });
    track.appendChild(cell);
    cells.push(cell);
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
  }
  if (document.activeElement !== bpmEl) bpmEl.value = state.bpm;
}

function updatePlayhead(step) {
  if (playingStep === step) return;
  if (playingStep >= 0 && cells[playingStep]) cells[playingStep].classList.remove('playing');
  playingStep = step;
  if (cells[step]) cells[step].classList.add('playing');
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
  setConn(false, 'connecting…');
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onopen = () => setConn(true, 'connected');
  ws.onclose = () => { setConn(false, 'disconnected'); setTimeout(connect, 1000); };
  ws.onerror = () => { /* swallow; onclose will fire */ };
  ws.onmessage = (ev) => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch { return; }
    if (msg.type === 'state') {
      state = msg.song;
      if (!cells.length) buildCells(state.num_steps || state.steps.length);
      renderState();
    } else if (msg.type === 'tick') {
      updatePlayhead(msg.step);
    }
  };
}

bpmEl.addEventListener('change', () => {
  const v = parseInt(bpmEl.value, 10);
  if (!isNaN(v)) send({ type: 'bpm', bpm: v });
});

// Inspiration image: refreshed once per minute from picsum.photos
const inspImg = document.getElementById('inspImg');
function refreshInspiration() {
  // seed with a changing path so the browser actually fetches a new one
  const seed = Math.floor(Math.random() * 1_000_000);
  inspImg.src = `https://picsum.photos/seed/${seed}/400/400`;
}
refreshInspiration();
setInterval(refreshInspiration, 60_000);

connect();
