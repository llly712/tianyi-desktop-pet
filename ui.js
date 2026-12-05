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
  let smile = 0;
  let browserTts = true;
  let stateTimer = null;
  let mouth = 0;
  let motionVersion = 0;
  let gesturePlaying = false;
  let reactionTimer;
  let utterance;
  let elapsed = 0;
  let delta = 0;
  const pointer = { x: 0, y: 0 };
  const gaze = { x: 0, y: 0 };
  const parameters = new Set();
  let initialized = false;

  const smiles = {
    idle: .08, cute: .35, happy: .55, thinking: .12, sad: -.28,
    angry: -.42, shy: .28, surprised: .1, sleepy: 0, speaking: .22
  };

  const api = () => window.pywebview && window.pywebview.api;
  const callApi = (name, ...args) => {
    const bridge = api();
    return bridge && typeof bridge[name] === 'function' ? bridge[name](...args) : Promise.resolve(null);
  };

  function setStatus(text) { status.textContent = text || '本地陪伴'; }
  function showBubble(text, temporary = false) {
    bubble.textContent = text || '';
    bubble.classList.toggle('hidden', !text);
    if (temporary) {
      window.clearTimeout(stateTimer);
      stateTimer = window.setTimeout(() => bubble.classList.add('hidden'), 9000);
    }
  }

  function setState(next, seconds = 0) {
    window.clearTimeout(reactionTimer);
    petState = next || 'idle';
    if (seconds) reactionTimer = window.setTimeout(() => setState('idle'), seconds * 1000);
  }

  async function playMotion(name) {
    if (!model) return;
    const version = ++motionVersion;
    gesturePlaying = true;
    try {
      if (await model.motion(name, 0, PIXI.live2d.MotionPriority.FORCE)) return;
    } catch (e) {
      console.warn('动作加载失败', name, e);
    }
    if (version === motionVersion) gesturePlaying = false;
  }

  function addParameter(id, value) {
    if (parameters.has(id)) core.addParameterValueById(id, value);
  }

  function setParameter(id, value) {
    if (parameters.has(id)) core.setParameterValueById(id, value);
  }

  function setPointer(clientX, clientY) {
    const bounds = stage.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    const x = (clientX - bounds.left) / bounds.width;
    const y = (clientY - bounds.top) / bounds.height;
    // Keep the response soft even when the cursor is far across the desktop.
    pointer.x = Math.tanh((x - .5) * 2.4);
    pointer.y = Math.tanh((.26 - y) * 2.4);
  }

  async function followDesktopPointer() {
    try {
      if (!document.hidden) {
        const position = await callApi('get_pointer');
        if (position) setPointer(position[0] * window.innerWidth, position[1] * window.innerHeight);
      }
    } catch (error) {
      pointer.x = pointer.y = 0;
    }
    window.setTimeout(followDesktopPointer, 80);
  }

  function applyParams(dt) {
    if (!core) return;
    const smooth = 1 - Math.exp(-dt * 7);
    gaze.x += (pointer.x - gaze.x) * smooth;
    gaze.y += (pointer.y - gaze.y) * smooth;
    smile += ((smiles[petState] ?? smiles.idle) - smile) * smooth;
    if (!gesturePlaying) {
      setParameter('ParamAngleX', gaze.x * 2.8);
      setParameter('ParamAngleY', gaze.y * 2);
      setParameter('ParamEyeBallX', gaze.x * .58);
      setParameter('ParamEyeBallY', gaze.y * .45);
      addParameter('ParamMouthForm', smile);
    }
    elapsed += dt;
    const mouthTarget = petState === 'speaking' ? .12 + .9 * Math.max(0, Math.sin(elapsed * 24)) : 0;
    mouth += (mouthTarget - mouth) * Math.min(1, dt * 13);
    addParameter('ParamMouthOpenY', mouth);
  }

  function fitModel() {
    if (!app || !model) return;
    const { clientWidth: width, clientHeight: height } = stage;
    if (!width || !height) return;
    app.renderer.resize(width, height);
    model.position.set(0);
    model.scale.set(1);
    const bounds = model.getBounds();
    if (!bounds.width || !bounds.height) return;
    const s = Math.min(width * .95 / bounds.width, height * .98 / bounds.height);
    model.scale.set(s);
    const fitted = model.getBounds();
    model.x = (width - fitted.width) / 2 - fitted.x;
    model.y = height - fitted.height - fitted.y;
  }

  async function initModel(url) {
    try {
      if (!window.PIXI || !PIXI.live2d || !PIXI.live2d.Live2DModel) throw new Error('Live2D runtime 未就绪');
      app = new PIXI.Application({ view: canvas, width: stage.clientWidth, height: stage.clientHeight, backgroundAlpha: 0, antialias: true, autoDensity: true, resolution: Math.min(window.devicePixelRatio || 1, 2) });
      app.ticker.maxFPS = 45;
      model = await PIXI.live2d.Live2DModel.from(url, { autoInteract: false, autoUpdate: false });
      core = model.internalModel.coreModel;
      for (const id of ['ParamAngleX', 'ParamAngleY',
        'ParamEyeBallX', 'ParamEyeBallY', 'ParamMouthForm', 'ParamMouthOpenY']) {
        if (core.getParameterIndex(id) < core.getParameterCount()) parameters.add(id);
      }
      app.stage.addChild(model);
      fitModel();
      model.internalModel.on('beforeModelUpdate', () => applyParams(delta));
      model.internalModel.motionManager.on('motionFinish', () => { gesturePlaying = false; });
      app.ticker.add(() => {
        delta = Math.min(.1, app.ticker.deltaMS / 1000);
        model.update(app.ticker.deltaMS);
      });
      if (api()?.get_pointer) {
        followDesktopPointer();
      } else {
        stage.addEventListener('pointermove', (event) => setPointer(event.clientX, event.clientY));
        stage.addEventListener('pointerleave', () => { pointer.x = pointer.y = 0; });
      }
      document.addEventListener('visibilitychange', () => {
        if (document.hidden) app.ticker.stop();
        else app.ticker.start();
      });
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
    const speech = new SpeechSynthesisUtterance(text);
    utterance = speech;
    speech.lang = 'zh-CN';
    speech.rate = .98;
    speech.pitch = 1.08;
    speech.onstart = () => { if (utterance === speech) setState('speaking'); };
    speech.onend = speech.onerror = () => {
      if (utterance === speech) setState('idle');
    };
    window.speechSynthesis.speak(speech);
  }

  window.petReceive = (event) => {
    if (!event) return;
    if (event.type === 'status') setStatus(event.text);
    if (event.type === 'user') { showBubble(`你：${event.text}`, true); setState('thinking'); }
    if (event.type === 'state') setState(event.state);
    if (event.type === 'reply') { showBubble(event.text, true); setState(event.state || 'idle', 4); speak(event.text); }
  };

  async function init() {
    if (initialized) return;
    initialized = true;
    const data = await callApi('get_state');
    const stateData = data || { modelUrl: '/model/LuoTianyi-B.model3.json', browserTts: false, status: '模型预览' };
    browserTts = stateData.browserTts !== false;
    setStatus(stateData.status);
    document.getElementById('always-on-top').checked = !!stateData.alwaysOnTop;
    document.getElementById('browser-tts').checked = browserTts;
    document.getElementById('ws-url').value = stateData.wsUrl || '';
    document.getElementById('ws-token').placeholder = stateData.hasToken ? '已保存 · 留空保留' : '可选';
    await initModel(stateData.modelUrl);
    if (stateData.greetText) { showBubble(stateData.greetText, true); setState('cute', 4); }
  }

  document.getElementById('chat-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    try {
      const result = await callApi('send_message', text);
      if (result?.ok && input.value.trim() === text) input.value = '';
    } catch (error) {
      showBubble('消息发送失败，请重试。', true);
    }
  });
  document.querySelectorAll('[data-motion]').forEach((button) => button.addEventListener('click', () => playMotion(button.dataset.motion)));
  document.querySelectorAll('[data-state]').forEach((button) => button.addEventListener('click', () => setState(button.dataset.state, 4)));
  document.getElementById('settings-toggle').addEventListener('click', () => settings.classList.toggle('hidden'));
  document.getElementById('settings-close').addEventListener('click', () => settings.classList.add('hidden'));
  document.getElementById('minimize').addEventListener('click', () => callApi('minimize'));
  document.getElementById('close').addEventListener('click', () => callApi('close'));
  document.getElementById('settings-save').addEventListener('click', async () => {
    const values = {
      alwaysOnTop: document.getElementById('always-on-top').checked,
      browserTts: document.getElementById('browser-tts').checked,
      wsUrl: document.getElementById('ws-url').value
    };
    const token = document.getElementById('ws-token');
    if (token.value.trim() || !values.wsUrl.trim()) values.wsToken = token.value;
    const feedback = document.getElementById('settings-error');
    feedback.textContent = '';
    try {
      const saved = await callApi('save_settings', values);
      if (!saved || saved.error) {
        feedback.textContent = saved?.error || '无法保存设置';
        return;
      }
      browserTts = saved.browserTts;
      if (!browserTts) window.speechSynthesis?.cancel();
      token.value = '';
      token.placeholder = saved.hasToken ? '已保存 · 留空保留' : '可选';
      setStatus(saved.status);
      settings.classList.add('hidden');
    } catch (error) {
      feedback.textContent = '保存失败，请重试。';
    }
  });
  window.addEventListener('resize', fitModel);
  window.addEventListener('pywebviewready', init);
  if (api()?.get_state || new URLSearchParams(location.search).has('preview')) init();
})();
