(() => {
  'use strict';

  const canvas = document.getElementById('avatar');
  const loading = document.getElementById('model-loading');
  const error = document.getElementById('model-error');
  const bubble = document.getElementById('bubble');
  const status = document.getElementById('status');
  const input = document.getElementById('chat-input');
  const settings = document.getElementById('settings');
  const stage = document.getElementById('stage-wrap');
  let app = null;
  let model = null;
  let core = null;
  let petState = 'idle';
  let currentState = null;
  let browserTts = true;
  let stateTimer = null;
  let blinkClock = 2.8;
  let blink = 0;
  let mouth = 0;
  let mouthTarget = 0;
  let stateData = {};
  let initialized = false;

  const profiles = {
    idle: { x: 0, y: 0, z: 0, eyeX: 0, eyeY: 0, smile: 0.08 },
    cute: { x: -4, y: 2, z: -6, eyeX: -0.2, eyeY: 0.1, smile: 0.35 },
    happy: { x: 0, y: 1, z: 3, eyeX: 0, eyeY: 0.05, smile: 0.55 },
    thinking: { x: 5, y: 6, z: 9, eyeX: 0.45, eyeY: 0.35, smile: 0.12 },
    sad: { x: -2, y: -3, z: -4, eyeX: 0, eyeY: -0.25, smile: -0.28 },
    angry: { x: 2, y: 1, z: -3, eyeX: 0, eyeY: 0, smile: -0.42 },
    shy: { x: -4, y: 1, z: -8, eyeX: -0.2, eyeY: 0, smile: 0.28 },
    speaking: { x: 0, y: 1, z: 2, eyeX: 0, eyeY: 0, smile: 0.22 }
  };

  const api = () => window.pywebview && window.pywebview.api;
  const callApi = (name, ...args) => {
    const bridge = api();
    return bridge && typeof bridge[name] === 'function' ? bridge[name](...args) : Promise.resolve(null);
  };

  function setStatus(text) { status.textContent = text || '本地模式 · 可直接聊天'; }
  function showBubble(text, temporary = false) {
    bubble.textContent = text || '';
    bubble.classList.toggle('hidden', !text);
    if (temporary) {
      window.clearTimeout(stateTimer);
      stateTimer = window.setTimeout(() => bubble.classList.add('hidden'), 9000);
    }
  }

  function setState(next) {
    petState = next || 'idle';
    if (model && (petState === 'idle' || petState === 'cute')) playMotion('Idle');
    if (petState === 'speaking') mouthTarget = 0.8;
    if (petState !== 'speaking') mouthTarget = 0;
  }

  function playMotion(name) {
    if (!model) return;
    try { model.motion(name); } catch (e) { console.debug('[motion]', name, e); }
  }

  function has(id) {
    try {
      for (let i = 0; i < core.getParameterCount(); i++) if (core.getParameterId(i) === id) return true;
    } catch (e) {}
    return false;
  }

  function write(id, value) {
    if (!has(id)) return;
    try { core.setParameterValueById(id, value); } catch (e) {}
  }

  function applyParams(dt) {
    if (!core) return;
    const profile = profiles[petState] || profiles.idle;
    const smooth = Math.min(1, dt * 5.5);
    const target = (currentState ||= { x: 0, y: 0, z: 0, eyeX: 0, eyeY: 0, smile: 0 });
    for (const key of Object.keys(target)) target[key] += ((profile[key] || 0) - target[key]) * smooth;
    write('ParamAngleX', target.x);
    write('ParamAngleY', target.y);
    write('ParamAngleZ', target.z);
    write('ParamBodyAngleX', target.x * .24);
    write('ParamBodyAngleZ', target.z * .4);
    write('ParamEyeBallX', target.eyeX);
    write('ParamEyeBallY', target.eyeY);
    write('ParamMouthForm', target.smile);
    mouth += (mouthTarget - mouth) * Math.min(1, dt * 10);
    write('ParamMouthOpenY', petState === 'speaking' ? mouth : mouth * .25);

    blinkClock -= dt;
    if (blinkClock <= 0 && blink < 0) blink = 0;
    if (blink >= 0) {
      blink += dt;
      const value = blink < .08 ? blink / .08 : blink < .14 ? 1 : 1 - Math.min(1, (blink - .14) / .13);
      write('ParamEyeLOpen', 1 - value);
      write('ParamEyeROpen', 1 - value);
      if (blink > .27) { blink = -1; blinkClock = 2.4 + Math.random() * 3.3; write('ParamEyeLOpen', 1); write('ParamEyeROpen', 1); }
    }
  }

  function fitModel() {
    if (!model) return;
    const bounds = model.getBounds();
    if (!bounds.width || !bounds.height) return;
    const s = Math.min(820 / bounds.width, 1060 / bounds.height);
    model.scale.set(s);
    const fitted = model.getBounds();
    model.x += (900 - fitted.width) / 2 - fitted.x;
    model.y += 1100 - fitted.height - fitted.y + 18;
  }

  async function initModel(url) {
    try {
      if (!window.PIXI || !PIXI.live2d || !PIXI.live2d.Live2DModel) throw new Error('Live2D runtime 未就绪');
      app = new PIXI.Application({ view: canvas, width: 900, height: 1100, backgroundAlpha: 0, antialias: true, autoDensity: true, resolution: Math.min(window.devicePixelRatio || 1, 2) });
      model = await PIXI.live2d.Live2DModel.from(url, { autoInteract: false, autoUpdate: false });
      core = model.internalModel.coreModel;
      app.stage.addChild(model);
      await new Promise(requestAnimationFrame);
      fitModel();
      model.internalModel.on('afterMotionUpdate', () => applyParams(1 / 60));
      app.ticker.add(() => { model.update(app.ticker.deltaMS); applyParams(Math.max(.001, app.ticker.deltaMS / 1000)); });
      playMotion('Idle');
      loading.classList.add('hidden');
      setState('idle');
    } catch (e) {
      console.error(e);
      loading.classList.add('hidden');
      error.classList.remove('hidden');
      setStatus('模型加载失败 · 请检查模型文件');
    }
  }

  function speak(text) {
    if (!browserTts || !window.speechSynthesis || !text) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'zh-CN';
    utterance.rate = .98;
    utterance.pitch = 1.08;
    utterance.onstart = () => setState('speaking');
    utterance.onend = () => setState('idle');
    window.speechSynthesis.speak(utterance);
  }

  window.petReceive = (event) => {
    if (!event) return;
    if (event.type === 'status') setStatus(event.text);
    if (event.type === 'user') { showBubble(`你：${event.text}`, true); setState('thinking'); }
    if (event.type === 'state') setState(event.state);
    if (event.type === 'motion') playMotion(event.name);
    if (event.type === 'reply') { showBubble(event.text, true); setState(event.state || 'idle'); speak(event.text); }
  };

  async function init() {
    if (initialized) return;
    initialized = true;
    const data = await callApi('get_state');
    stateData = data || { modelUrl: 'assets/live2d/LuoTianyi-B-v11/LuoTianyi-B.model3.json', browserTts: true, status: '本地模式 · 可直接聊天' };
    browserTts = stateData.browserTts !== false;
    setStatus(stateData.status);
    document.getElementById('always-on-top').checked = !!stateData.alwaysOnTop;
    document.getElementById('browser-tts').checked = browserTts;
    await initModel(stateData.modelUrl);
    if (stateData.greetText) { showBubble(stateData.greetText, true); setState('cute'); }
  }

  document.getElementById('chat-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    input.value = '';
    await callApi('send_message', text);
  });
  document.querySelectorAll('[data-motion]').forEach((button) => button.addEventListener('click', () => { playMotion(button.dataset.motion); callApi('trigger_motion', button.dataset.motion); }));
  document.querySelectorAll('[data-state]').forEach((button) => button.addEventListener('click', () => { setState(button.dataset.state); }));
  document.getElementById('settings-toggle').addEventListener('click', () => settings.classList.toggle('hidden'));
  document.getElementById('settings-close').addEventListener('click', () => settings.classList.add('hidden'));
  document.getElementById('minimize').addEventListener('click', () => callApi('minimize'));
  document.getElementById('close').addEventListener('click', () => callApi('close'));
  document.getElementById('settings-save').addEventListener('click', async () => {
    browserTts = document.getElementById('browser-tts').checked;
    const values = {
      alwaysOnTop: document.getElementById('always-on-top').checked,
      browserTts,
      wsUrl: document.getElementById('ws-url').value,
      wsToken: document.getElementById('ws-token').value
    };
    const saved = await callApi('save_settings', values);
    setStatus(saved && saved.status ? saved.status : '设置已保存');
    settings.classList.add('hidden');
  });
  window.addEventListener('resize', fitModel);
  window.addEventListener('pywebviewready', init);
  // pywebview exposes its bridge asynchronously.  Wait for it so settings
  // and chat calls use the Python API on the first launch.  A plain browser
  // has no bridge, so it falls back to the local diagnostic state shortly.
  if (window.pywebview) {
    init();
  } else {
    const started = performance.now();
    const waitForBridge = window.setInterval(() => {
      if (window.pywebview) {
        window.clearInterval(waitForBridge);
        init();
      } else if (performance.now() - started > 1500) {
        window.clearInterval(waitForBridge);
        init();
      }
    }, 50);
  }
})();
