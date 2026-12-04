const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
function noteName(n) {
  const oct = Math.floor(n / 12) - 1;
  return NOTE_NAMES[n % 12] + oct;
}

// General MIDI program names, index 0..127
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
    cell.innerHTML = `
      <div class="note">&mdash;</div>
      <div class="meta"><span class="vel">v&mdash;</span><span class="ontime">t&mdash;</span></div>
      <div class="idx">${String(i + 1).padStart(2, '0')}</div>
    `;
    cell.addEventListener('click', () => { cell.focus(); send({ type: 'toggle', step: i }); });
    cell.addEventListener('keydown', (e) => {
      if (!state) return;
      if (e.key === 'ArrowUp' && e.shiftKey) {
        send({ type: 'nudge_velocity', step: i, delta: +1 }); e.preventDefault();
      } else if (e.key === 'ArrowDown' && e.shiftKey) {
        send({ type: 'nudge_velocity', step: i, delta: -1 }); e.preventDefault();
      } else if (e.key === 'ArrowUp') {
        send({ type: 'nudge_note', step: i, delta: +1 }); e.preventDefault();
      } else if (e.key === 'ArrowDown') {
        send({ type: 'nudge_note', step: i, delta: -1 }); e.preventDefault();
      } else if (e.key === ']') {
        send({ type: 'nudge_on_time', step: i, delta: +0.1 }); e.preventDefault();
      } else if (e.key === '[') {
        send({ type: 'nudge_on_time', step: i, delta: -0.1 }); e.preventDefault();
      } else if (e.key === 'ArrowRight') {
        (cells[(i + 1) % cells.length] || cell).focus(); e.preventDefault();
      } else if (e.key === 'ArrowLeft') {
        (cells[(i - 1 + cells.length) % cells.length] || cell).focus(); e.preventDefault();
      } else if (e.key === ' ' || e.key === 'Enter') {
        send({ type: 'toggle', step: i }); e.preventDefault();
      }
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
    cell.querySelector('.vel').textContent = 'v' + s.velocity;
    cell.querySelector('.ontime').textContent = 't' + Number(s.on_time).toFixed(1);
  }
  if (document.activeElement !== bpmEl) bpmEl.value = state.bpm;
  const prog = (state.program ?? 0);
  progNumEl.textContent = String(prog + 1);
  progNameEl.textContent = GM_INSTRUMENTS[prog] || '';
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
  ws.onerror = () => {};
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

progUpBtn.addEventListener('click',   () => send({ type: 'nudge_program', delta: +1 }));
progDownBtn.addEventListener('click', () => send({ type: 'nudge_program', delta: -1 }));

// Inspiration image: refreshed once per minute from picsum.photos
const inspImg = document.getElementById('inspImg');
function refreshInspiration() {
  const seed = Math.floor(Math.random() * 1_000_000);
  inspImg.src = `https://picsum.photos/seed/${seed}/400/400`;
}
refreshInspiration();
setInterval(refreshInspiration, 60_000);

connect();
