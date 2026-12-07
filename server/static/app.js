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

    cell.addEventListener('mousedown', () => {
      cell._wasFocused = (document.activeElement === cell);
    });
    cell.addEventListener('click', () => {
      if (cell._wasFocused) send({ type: 'toggle', step: i });
    });

    cell.addEventListener('focus', updateFocus);
    cell.addEventListener('blur',  updateFocus);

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

function updateFocus() {
  const ae = document.activeElement;
  focusedStep = (ae && ae.classList && ae.classList.contains('cell'))
    ? parseInt(ae.dataset.step, 10) : -1;
  renderVizNotes();
  renderVizCursor();
  updateSelInfo();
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

function updatePlayhead(step) {
  if (playingStep !== step) {
    if (playingStep >= 0 && cells[playingStep]) cells[playingStep].classList.remove('playing');
    playingStep = step;
    if (cells[step]) cells[step].classList.add('playing');
  }
  setVizPlayhead(step);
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
  selInfoEl.textContent =
    `step ${String(focusedStep+1).padStart(2,'0')}   ` +
    `${s.enabled ? 'ON ' : 'off'}   ` +
    `note ${noteName(s.note)}   ` +
    `vel ${s.velocity}   ` +
    `on-time ${Number(s.on_time).toFixed(1)}   ` +
    `μ ${mt}`;
}

function applyTransport(t) {
  if (!t) return;
  transport = t;
  transportState.textContent = t.playing ? 'playing' : 'paused';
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
      if (msg.transport) applyTransport(msg.transport);
      if (msg.audio) applyAudio(msg.audio);
      if (msg.routing) applyRouting(msg.routing);
      renderState();
    } else if (msg.type === 'tick') {
      updatePlayhead(msg.step);
    } else if (msg.type === 'transport') {
      applyTransport({ playing: msg.playing, step: msg.step });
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

progUpBtn.addEventListener('click',   () => send({ type: 'nudge_program', delta: +1 }));
progDownBtn.addEventListener('click', () => send({ type: 'nudge_program', delta: -1 }));

btnPlay.addEventListener('click',  () => send({ type: 'transport', action: 'play'  }));
btnPause.addEventListener('click', () => send({ type: 'transport', action: 'pause' }));
btnStop.addEventListener('click',  () => send({ type: 'transport', action: 'stop'  }));
document.getElementById('btnPanic').addEventListener('click', () => {
  send({ type: 'transport', action: 'panic' });
});

// --- audio stream (listen button) ---
const audioEl = new Audio();
audioEl.preload = 'none';

function setListenActive(active) {
  if (active) {
    listenBtn.classList.add('active');
    listenBtn.innerHTML = '🔇 mute';
  } else {
    listenBtn.classList.remove('active');
    listenBtn.innerHTML = '🔈 listen';
  }
}

function stopListening() {
  try { audioEl.pause(); } catch {}
  try { audioEl.removeAttribute('src'); audioEl.load(); } catch {}
  setListenActive(false);
}

listenBtn.addEventListener('click', () => {
  if (listenBtn.classList.contains('active')) {
    stopListening();
  } else {
    audioEl.src = '/audio?t=' + Date.now();
    audioEl.play()
      .then(() => setListenActive(true))
      .catch(err => {
        console.error('[stream] play failed', err);
        setListenActive(false);
      });
  }
});

audioEl.addEventListener('ended', () => setListenActive(false));
audioEl.addEventListener('error', () => {
  if (listenBtn.classList.contains('active')) {
    setTimeout(() => {
      audioEl.src = '/audio?t=' + Date.now();
      audioEl.play().catch(() => setListenActive(false));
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
}

function applyRouting(r) {
  if (!r) return;
  if (typeof r.midi_local === 'boolean') {
    midiLocalEl.checked = r.midi_local;
    midiLocalLabelEl.textContent = r.midi_local ? 'on' : 'off';
  }
  if (r.usb_midi) applyUsbMidi(r.usb_midi);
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

// Inspiration image: refreshed once per minute from picsum.photos.
// Old Firefox (Ubuntu 16-era) throws unhandled errors when it tries to
// generate moz-page-thumb for cross-origin images, which can bubble up as
// console noise and in extreme cases interferes with other scripts. We
// bind onerror so the thumbnail failure is contained to this element.
const inspImg = document.getElementById('inspImg');
let inspFailCount = 0;
inspImg.addEventListener('error', (e) => {
  // Don't let the browser propagate its thumbnail failure to global handlers.
  if (e.stopImmediatePropagation) e.stopImmediatePropagation();
  inspFailCount += 1;
  if (inspFailCount >= 3) {
    // picsum keeps failing — hide the panel rather than retry forever.
    const panel = document.getElementById('inspiration');
    if (panel) panel.style.display = 'none';
  }
});
function refreshInspiration() {
  try {
    const seed = Math.floor(Math.random() * 1_000_000);
    const img = new Image();
    img.onload = () => { inspImg.src = img.src; inspFailCount = 0; };
    img.onerror = () => {
      // Swallow — the <img>'s own onerror above tracks for the hide decision.
      inspFailCount += 1;
    };
    img.src = `https://picsum.photos/seed/${seed}/400/400`;
  } catch (e) {
    console.warn('[inspiration] load failed:', e);
  }
}
// Global safety net: if the browser raises any unhandled error that
// originates from an <img> (moz-page-thumb, cross-origin, …), eat it so
// the rest of the page keeps running.
window.addEventListener('error', (e) => {
  if (e && e.target && e.target.tagName === 'IMG') {
    e.preventDefault();
    e.stopImmediatePropagation && e.stopImmediatePropagation();
    return false;
  }
}, true);
refreshInspiration();
setInterval(refreshInspiration, 60_000);

renderVizGrid();
updateSelInfo();
connect();
