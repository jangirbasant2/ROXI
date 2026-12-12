import { RoxiAudio } from './audio.js';

const AGENT_THEMES = {
  roxi: '#00d9ff',
  atlas: '#ffb020',
  jarvis_dev: '#28e88c',
  athena: '#a855f7',
  nova: '#ff4db8',
  friday: '#3b82f6',
};

const AGENT_ORDER = ['roxi', 'atlas', 'jarvis_dev', 'athena', 'nova', 'friday'];

const AGENT_LABELS = {
  roxi: 'Auto · ROXI',
  atlas: 'ATLAS',
  jarvis_dev: 'JARVIS-DEV',
  athena: 'ATHENA',
  nova: 'NOVA',
  friday: 'FRIDAY',
};

function getTauriCore() {
  return window.__TAURI__?.core || window.__TAURI__?.tauri || null;
}

function getTauriEvent() {
  return window.__TAURI__?.event || null;
}

async function invokeTauri(cmd, args = {}) {
  const core = getTauriCore();
  if (!core || typeof core.invoke !== 'function') return null;
  try {
    return await core.invoke(cmd, args);
  } catch (err) {
    console.warn('Tauri invoke failed:', cmd, err);
    return null;
  }
}

async function listenTauri(eventName, handler) {
  const evt = getTauriEvent();
  if (!evt || typeof evt.listen !== 'function') return () => {};
  try {
    return await evt.listen(eventName, (e) => handler(e.payload));
  } catch {
    return () => {};
  }
}

/**
 * 60 FPS Canvas Floating Robotic Character Engine (pure character, zero enclosing box).
 */
class RoxiBotCharacter {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.state = 'idle'; // 'idle' | 'listening' | 'thinking' | 'speaking' | 'delegating' | 'app-reacting' | 'executing'
    this.agentId = 'roxi';
    this.accent = AGENT_THEMES.roxi;
    this.connected = false;
    this.unlocked = true;
    this.audioVolume = 0;
    this.audioBass = 0;
    this.audioMid = 0;
    this.t = 0;
    this.blinkTimer = 0;
    this.blinking = false;
    this._raf = null;
  }

  setAgent(agentId, color) {
    this.agentId = agentId || 'roxi';
    this.accent = color || AGENT_THEMES[this.agentId] || AGENT_THEMES.roxi;
    document.documentElement.style.setProperty('--accent', this.accent);
    document.documentElement.style.setProperty('--accent-glow', `${this.accent}59`);
  }

  setState(state) {
    this.state = state || 'idle';
  }

  setAudioLevels(bass, mid, _treble, volume) {
    this.audioBass = bass || 0;
    this.audioMid = mid || 0;
    this.audioVolume = volume || 0;
  }

  start() {
    const loop = () => {
      this.t += 0.05;
      this.blinkTimer += 1;
      if (this.blinkTimer > 190) {
        this.blinking = true;
        if (this.blinkTimer > 199) {
          this.blinking = false;
          this.blinkTimer = 0;
        }
      }
      this.draw();
      this._raf = requestAnimationFrame(loop);
    };
    this._raf = requestAnimationFrame(loop);
  }

  draw() {
    const ctx = this.ctx;
    const w = this.canvas.width;
    const h = this.canvas.height;
    ctx.clearRect(0, 0, w, h);

    const cx = w / 2;
    const cy = h / 2 + Math.sin(this.t * 0.9) * 2.5;
    const headW = 62;
    const headH = 44;
    const pulse = this.state === 'speaking'
      ? 1 + this.audioVolume * 0.12
      : this.state === 'listening'
        ? 1 + 0.05 * Math.sin(this.t * 3.5)
        : 1 + 0.025 * Math.sin(this.t * 1.4);

    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(pulse, pulse);

    // Subtle unlock drag indicator halo (zero box)
    if (this.unlocked) {
      ctx.save();
      ctx.strokeStyle = `${this.accent}66`;
      ctx.lineWidth = 1.3;
      ctx.setLineDash([4, 5]);
      ctx.beginPath();
      ctx.arc(0, 0, 38, this.t * 0.15, this.t * 0.15 + Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }

    // Outer volumetric cyber aura
    const aura = ctx.createRadialGradient(0, 0, 10, 0, 0, 42);
    aura.addColorStop(0, `${this.accent}44`);
    aura.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = aura;
    ctx.beginPath();
    ctx.arc(0, 0, 42, 0, Math.PI * 2);
    ctx.fill();

    // Orbit ring when thinking/delegating
    if (this.state === 'thinking' || this.state === 'delegating' || this.state === 'executing') {
      ctx.strokeStyle = this.accent;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(0, 0, 34, this.t * 2, this.t * 2 + Math.PI * 1.25);
      ctx.stroke();
    }

    // Metallic antenna tip
    ctx.strokeStyle = this.accent;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, -headH / 2);
    ctx.lineTo(0, -headH / 2 - 9);
    ctx.stroke();

    ctx.fillStyle = this.state === 'listening' ? '#ff4b6e' : this.connected ? this.accent : '#ffb020';
    ctx.shadowColor = this.accent;
    ctx.shadowBlur = 10;
    ctx.beginPath();
    ctx.arc(0, -headH / 2 - 11, 3, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;

    // Robot head chassis (self-contained character silhouette, no outer pill)
    const rx = -headW / 2;
    const ry = -headH / 2;
    const grad = ctx.createLinearGradient(0, ry, 0, ry + headH);
    grad.addColorStop(0, '#1e2b45');
    grad.addColorStop(1, '#0b1220');
    ctx.fillStyle = grad;
    ctx.strokeStyle = this.accent;
    ctx.lineWidth = 2.1;
    this._roundRect(ctx, rx, ry, headW, headH, 16);
    ctx.fill();
    ctx.stroke();

    // Inner dark glass visor
    ctx.fillStyle = '#050811';
    this._roundRect(ctx, rx + 7, ry + 7, headW - 14, headH - 14, 10);
    ctx.fill();

    // Expressive glowing eyes
    const eyeY = -1;
    const eyeH = this.blinking ? 2.2 : (this.state === 'listening' ? 12 : 10);
    const eyeW = 9;
    const eyeColor = this.state === 'listening'
      ? '#ff4b6e'
      : this.connected
        ? this.accent
        : '#ffb020';
    ctx.fillStyle = eyeColor;
    ctx.shadowColor = eyeColor;
    ctx.shadowBlur = 12;

    this._roundRect(ctx, -14 - eyeW / 2, eyeY - eyeH / 2, eyeW, eyeH, 4);
    ctx.fill();
    this._roundRect(ctx, 14 - eyeW / 2, eyeY - eyeH / 2, eyeW, eyeH, 4);
    ctx.fill();

    // Reactive LED voice bar inside visor when speaking
    if (this.state === 'speaking' || this.audioVolume > 0.04) {
      const bars = 5;
      const bw = 3.2;
      const bgap = 2.6;
      const startX = -((bars * (bw + bgap)) - bgap) / 2;
      for (let i = 0; i < bars; i++) {
        const amp = Math.max(2.5, (0.3 + Math.abs(Math.sin(this.t * 4.2 + i))) * (5 + this.audioVolume * 14));
        ctx.fillRect(startX + i * (bw + bgap), 9 - amp / 2, bw, amp);
      }
    }

    ctx.shadowBlur = 0;
    ctx.restore();
  }

  _roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }
}

class RoxiFloatingBotApp {
  constructor() {
    const viewParam = new URLSearchParams(window.location.search).get('view');
    this.isSettingsWindow = viewParam === 'settings';
    this.isCursorWindow = viewParam === 'cursor';
    this.ws = null;
    this.wsPort = 18765;
    this.connected = false;
    this.reconnectTimer = null;
    this.bubbleOpen = false;
    this.positionLocked = false;
    this.savedX = null;
    this.savedY = null;
    this.liveVoiceActive = false;
    this._typingTimer = null;
    this._typingHideTimer = null;

    this.settings = {
      layout_mode: 'float',
      active_agent: 'roxi',
      intel_mode: 'fast',
      voice_enabled: true,
      app_awareness: true,
      desktop_mode: false,
      position_locked: false,
      proactive_career: true,
      local_trust_mode: true,
      autostart: false,
      gemini_configured: false,
      gemini_key_masked: '',
    };

    this.streamBuffers = {};
    this.audio = null;
    this.character = null;

    this._init();
  }

  async _init() {
    if (this.isCursorWindow) {
      document.getElementById('bot-stage').classList.add('hidden');
      document.getElementById('cursor-view').classList.remove('hidden');
      await this._wireCursorOverlay();
      return;
    }

    if (this.isSettingsWindow) {
      document.getElementById('bot-stage').classList.add('hidden');
      document.getElementById('settings-view').classList.remove('hidden');
      this._wireSettingsWindow();
    } else {
      const canvas = document.getElementById('bot-canvas');
      this.character = new RoxiBotCharacter(canvas);
      this.audio = new RoxiAudio(this.character);
      this.character.start();
      this._wireMainBotWindow();
      await this._syncPositionFromNativeAndStorage();
    }

    await this._resolveWsPort();
    this._connectWebSocket();
    await this._wireTauriEvents();
  }

  async _wireCursorOverlay() {
    const ring = document.getElementById('cursor-ring');
    const triggerPulse = () => {
      if (!ring) return;
      ring.classList.remove('pulse');
      void ring.offsetWidth;
      ring.classList.add('pulse');
    };
    triggerPulse();
    await listenTauri('roxi://cursor-pulse', () => triggerPulse());
  }

  async _resolveWsPort() {
    const tauriPort = await invokeTauri('get_ws_port');
    if (typeof tauriPort === 'number' && tauriPort > 0) {
      this.wsPort = tauriPort;
      return;
    }
    const locPort = parseInt(window.location.port, 10);
    if (!Number.isNaN(locPort) && locPort > 0) {
      this.wsPort = locPort;
    }
  }

  async _syncPositionFromNativeAndStorage() {
    const localRaw = localStorage.getItem('roxi_window_pos');
    let localPos = null;
    if (localRaw) {
      try { localPos = JSON.parse(localRaw); } catch {}
    }

    const nativePos = await invokeTauri('get_position_state');
    if (nativePos) {
      if (nativePos.x == null && localPos?.x != null && nativePos.locked === false) {
        const restored = await invokeTauri('save_window_position', {
          x: localPos.x,
          y: localPos.y,
          locked: Boolean(localPos.locked),
        });
        this._applyPositionState(restored || localPos);
      } else {
        this._applyPositionState(nativePos);
      }
    } else if (localPos) {
      this._applyPositionState(localPos);
    }
  }

  _applyPositionState(pos) {
    if (!pos) return;
    if (pos.x != null) this.savedX = pos.x;
    if (pos.y != null) this.savedY = pos.y;
    if (typeof pos.locked === 'boolean') {
      this.positionLocked = pos.locked;
      this.settings.position_locked = pos.locked;
    }
    try {
      localStorage.setItem('roxi_window_pos', JSON.stringify({
        x: this.savedX,
        y: this.savedY,
        locked: this.positionLocked,
      }));
    } catch {}

    const trigger = document.getElementById('face-trigger');
    if (trigger) {
      trigger.classList.toggle('unlocked', !this.positionLocked);
    }
    if (this.character) {
      this.character.unlocked = !this.positionLocked;
    }
    this._renderPositionUi();
  }

  _renderPositionUi() {
    const unlockBtn = document.getElementById('btn-unlock-pos');
    const hint = document.getElementById('pos-coords-hint');
    if (unlockBtn) {
      unlockBtn.classList.toggle('active', !this.positionLocked);
      unlockBtn.textContent = this.positionLocked ? 'Move / Unlock Position' : 'Unlocked (Movable)';
    }
    if (hint) {
      const coords = this.savedX != null && this.savedY != null
        ? `(${Math.round(this.savedX)}, ${Math.round(this.savedY)})`
        : 'Default';
      hint.textContent = this.positionLocked
        ? `Locked at ${coords}`
        : `Unlocked at ${coords} · Drag face anywhere`;
    }
  }

  _connectWebSocket() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }
    const wsUrl = `ws://127.0.0.1:${this.wsPort}/ws`;
    this.ws = new WebSocket(wsUrl);

    this.ws.onopen = () => {
      this.connected = true;
      if (this.character) {
        this.character.connected = true;
        this.character.setState('idle');
      }
      this.wsSend({ type: 'bot:get_settings' });
    };

    this.ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        this._handleServerMessage(msg);
      } catch (e) {
        console.warn('Invalid WS payload:', e);
      }
    };

    this.ws.onclose = () => {
      this.connected = false;
      if (this.character) this.character.connected = false;
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = setTimeout(async () => {
        await this._resolveWsPort();
        this._connectWebSocket();
      }, 1500);
    };

    this.ws.onerror = () => {
      this.connected = false;
      if (this.character) this.character.connected = false;
    };
  }

  wsSend(obj) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(obj));
      return true;
    }
    return false;
  }

  _handleServerMessage(msg) {
    switch (msg.type) {
      case 'roxi:state':
        this.character?.setState(msg.state);
        break;

      case 'roxi:agent_changed': {
        const ag = msg.agent || {};
        this.settings.active_agent = ag.id || 'roxi';
        this.character?.setAgent(ag.id, ag.color);
        const agentPill = document.getElementById('btn-agent-cycle');
        if (agentPill) agentPill.textContent = AGENT_LABELS[ag.id] || ag.name || 'Auto · ROXI';
        break;
      }

      case 'roxi:intelligence_mode':
        this.settings.intel_mode = msg.mode || 'fast';
        this._renderModePill();
        break;

      case 'roxi:desktop_mode': {
        this.settings.desktop_mode = Boolean(msg.enabled);
        this._renderDesktopUi(msg.app_context);
        break;
      }

      case 'roxi:desktop_result': {
        this._appendMessage('FRIDAY · Desktop', msg.summary || 'Executed.', 'roxi');
        break;
      }

      case 'roxi:bot_settings':
        if (msg.settings) {
          Object.assign(this.settings, msg.settings);
          this._syncSettingsUI();
          this._renderModePill();
          this._renderDesktopUi();
          if (typeof msg.settings.position_locked === 'boolean' && msg.settings.window_x != null) {
            this._applyPositionState({
              x: msg.settings.window_x,
              y: msg.settings.window_y,
              locked: msg.settings.position_locked,
            });
          }
        }
        break;

      case 'roxi:app_context': {
        const target = msg.target || {};
        const label = document.getElementById('desktop-target-label');
        if (label && (target.title || target.process_name)) {
          label.textContent = `Active: ${(target.title || target.process_name).slice(0, 26)}`;
        }
        break;
      }

      case 'roxi:transcription':
      case 'roxi:user_speech':
        this._appendMessage('You (Voice)', msg.text, 'user');
        break;

      case 'roxi:voice_state':
        if (msg.state) this.character?.setState(msg.state);
        break;

      case 'roxi:command_executed':
        this._appendMessage('FRIDAY · Voice Cmd', msg.speech || 'Executed.', 'roxi');
        break;

      case 'roxi:token':
        this._appendStreamToken(msg);
        break;

      case 'roxi:response':
      case 'roxi:voice_response_complete':
        this._finalizeStreamOrAppend({
          ...msg,
          stream_id: msg.stream_id || (msg.type === 'roxi:voice_response_complete' ? 'voice' : undefined),
          text: msg.text || msg.full_text,
        });
        break;

      case 'roxi:voice_interrupted':
        this.audio?.flushAudioQueue();
        this.character?.setState(this.liveVoiceActive ? 'listening' : 'idle');
        break;

      case 'roxi:gemini_status':
        this.settings.gemini_configured = Boolean(msg.configured);
        this.settings.gemini_key_masked = msg.masked || '';
        this._renderGeminiKeyHint();
        break;

      case 'roxi:live_session_status': {
        const micBtn = document.getElementById('btn-mic');
        this.liveVoiceActive = Boolean(msg.active);
        if (this.liveVoiceActive) {
          if (micBtn) {
            micBtn.classList.add('recording');
            micBtn.textContent = 'LIVE';
          }
          this.character?.setState(msg.state || 'listening');
        } else {
          this.audio?.stopLivePcmStreaming();
          if (micBtn && !this.audio?.isRecording) {
            micBtn.classList.remove('recording');
            micBtn.textContent = 'MIC';
          }
          if (msg.error) {
            this._appendMessage('ROXI · Gemini Live', msg.error, 'roxi');
          }
          this.character?.setState('idle');
        }
        break;
      }

      case 'roxi:live_audio_chunk':
        if (this.settings.voice_enabled && msg.audio_base64 && this.audio) {
          this.character?.setState('speaking');
          this.audio.enqueuePcmAudioChunk(msg.audio_base64, msg.sample_rate || 24000, () => {
            this.character?.setState(this.liveVoiceActive ? 'listening' : 'idle');
          });
        }
        break;

      case 'roxi:audio':
        if (this.settings.voice_enabled && msg.audio_base64 && this.audio) {
          this.character?.setState('speaking');
          this.audio.playBase64Audio(msg.audio_base64, () => {
            this.character?.setState('idle');
          });
        }
        break;

      case 'roxi:audio_chunk':
        if (this.settings.voice_enabled && msg.audio_base64 && this.audio) {
          this.character?.setState('speaking');
          this.audio.enqueueAudioChunk(msg.audio_base64, Boolean(msg.is_final), () => {
            if (msg.is_final) this.character?.setState(this.liveVoiceActive ? 'listening' : 'idle');
          });
        }
        break;

      case 'roxi:proactive_checkin':
        this._appendMessage(msg.agent_name || 'ATLAS', msg.message, 'roxi');
        if (!this.bubbleOpen) this.toggleBubble(true);
        break;

      case 'roxi:action_cursor':
        if (!this.isSettingsWindow && !this.isCursorWindow && msg.x != null && msg.y != null) {
          invokeTauri('show_action_cursor', {
            x: Number(msg.x),
            y: Number(msg.y),
            action: String(msg.action || 'click'),
          });
        }
        break;

      case 'roxi:typing_state':
        if (!this.isSettingsWindow && !this.isCursorWindow) {
          this._setTypingAnimation(Boolean(msg.active), msg.keys || [], Number(msg.delay_ms || 0));
        }
        break;

      case 'error':
        this._appendMessage('ROXI', msg.message || 'Error occurred.', 'roxi');
        break;
    }
  }

  _wireMainBotWindow() {
    const faceTrigger = document.getElementById('face-trigger');
    const closeBtn = document.getElementById('btn-close-bubble');
    const settingsBtn = document.getElementById('btn-open-settings');
    const modeBtn = document.getElementById('btn-mode-toggle');
    const desktopBtn = document.getElementById('btn-desktop-mode');
    const agentBtn = document.getElementById('btn-agent-cycle');
    const sendBtn = document.getElementById('btn-send');
    const micBtn = document.getElementById('btn-mic');
    const input = document.getElementById('chat-input');

    // Left-click toggles quick chat; drag when unlocked initiates native Tauri move
    let downPt = null;
    let dragged = false;

    faceTrigger.addEventListener('mousedown', (e) => {
      if (e.button !== 0) return;
      downPt = { x: e.screenX, y: e.screenY };
      dragged = false;
    });

    window.addEventListener('mousemove', (e) => {
      if (!downPt || dragged) return;
      const dx = Math.abs(e.screenX - downPt.x);
      const dy = Math.abs(e.screenY - downPt.y);
      if (dx > 4 || dy > 4) {
        dragged = true;
        downPt = null;
        if (!this.positionLocked && !this.bubbleOpen) {
          invokeTauri('start_drag');
        }
      }
    });

    window.addEventListener('mouseup', () => {
      downPt = null;
    });

    faceTrigger.addEventListener('click', (e) => {
      if (e.button !== 0 || dragged) {
        dragged = false;
        return;
      }
      this.toggleBubble();
    });

    // Right-click opens full native Settings/Control Menu
    faceTrigger.addEventListener('contextmenu', async (e) => {
      e.preventDefault();
      await invokeTauri('show_context_menu', {
        activeAgent: this.settings.active_agent,
        intelMode: this.settings.intel_mode,
        voiceEnabled: this.settings.voice_enabled,
        desktopMode: Boolean(this.settings.desktop_mode),
        positionLocked: Boolean(this.positionLocked),
      });
    });

    closeBtn.addEventListener('click', () => this.toggleBubble(false));

    settingsBtn.addEventListener('click', () => invokeTauri('open_settings_window'));

    agentBtn.addEventListener('click', () => {
      const idx = AGENT_ORDER.indexOf(this.settings.active_agent);
      const next = AGENT_ORDER[(idx + 1) % AGENT_ORDER.length];
      this.wsSend({ type: 'agent:set', agent_id: next, auto_route: next === 'roxi' });
    });

    modeBtn.addEventListener('click', () => {
      const next = this.settings.intel_mode === 'fast' ? 'accurate' : 'fast';
      this.settings.intel_mode = next;
      this._renderModePill();
      this.wsSend({ type: 'voice:set_mode', mode: next });
    });

    desktopBtn.addEventListener('click', () => {
      const next = !this.settings.desktop_mode;
      this.settings.desktop_mode = next;
      this._renderDesktopUi();
      if (!this.wsSend({ type: 'desktop:set_mode', enabled: next })) {
        this._appendMessage('ROXI', 'Connecting to backend before enabling Desktop mode...', 'roxi');
        return;
      }
      if (next) {
        this.wsSend({ type: 'desktop:execute', command: 'active_app' });
      }
    });

    document.querySelectorAll('.chip-btn[data-desktop-cmd]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const cmd = btn.getAttribute('data-desktop-cmd');
        if (cmd) {
          this.wsSend({ type: 'desktop:execute', command: cmd });
        }
      });
    });

    const submitText = () => {
      const text = input.value.trim();
      if (!text) return;
      this._appendMessage('You', text, 'user');
      input.value = '';
      if (!this.wsSend({ type: 'chat:message', text })) {
        this._appendMessage('ROXI', 'Backend reconnecting... retrying automatically.', 'roxi');
        this._connectWebSocket();
      }
    };

    sendBtn.addEventListener('click', submitText);
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') submitText();
    });

    // Single-Click Always-On Hands-Free Live Voice (Gemini Live OR Local WebRTC VAD)
    micBtn.addEventListener('click', async () => {
      if (!this.audio) return;

      // Second explicit click ends the continuous voice call
      if (this.liveVoiceActive || this.audio.isLivePcmStreaming) {
        this.wsSend({ type: 'voice:live_stop' });
        this.audio.stopLivePcmStreaming();
        this.audio.flushAudioQueue();
        this.liveVoiceActive = false;
        micBtn.classList.remove('recording');
        micBtn.textContent = 'MIC';
        this.character?.setState('idle');
        return;
      }

      micBtn.textContent = 'WAIT...';
      this.character?.setState('listening');
      const started = await this.audio.startLivePcmStreaming(
        (b64Pcm, sampleRate) => {
          this.wsSend({ type: 'voice:pcm_chunk', audio_base64: b64Pcm, sample_rate: sampleRate });
        },
        (errMsg) => {
          this.liveVoiceActive = false;
          micBtn.classList.remove('recording');
          micBtn.textContent = 'MIC';
          this.character?.setState('idle');
          this._appendMessage('ROXI · Mic', errMsg, 'roxi');
        },
      );
      if (started && this.audio.isLivePcmStreaming) {
        this.liveVoiceActive = true;
        micBtn.classList.add('recording');
        micBtn.textContent = 'LIVE';
        this.wsSend({ type: 'voice:live_start' });
      } else {
        this.liveVoiceActive = false;
        micBtn.classList.remove('recording');
        micBtn.textContent = 'MIC';
        this.character?.setState('idle');
      }
    });
  }

  _setTypingAnimation(active, keys = [], delayMs = 0) {
    const kb = document.getElementById('mini-keyboard');
    if (!kb) return;

    const clearAnim = () => {
      clearInterval(this._typingTimer);
      this._typingTimer = null;
      kb.querySelectorAll('.mk-key.active').forEach((el) => el.classList.remove('active'));
    };

    if (active) {
      clearTimeout(this._typingHideTimer);
      clearAnim();
      kb.classList.remove('hidden');
      this.character?.setState('executing');
      invokeTauri('set_typing_keyboard', { active: true });

      const allKeys = Array.from(kb.querySelectorAll('.mk-key'));
      let idx = 0;
      const highlightNext = () => {
        kb.querySelectorAll('.mk-key.active').forEach((el) => el.classList.remove('active'));
        const keyChar = keys.length ? String(keys[idx % keys.length]).toUpperCase() : '';
        const targetEl = keyChar
          ? kb.querySelector(`.mk-key[data-k="${CSS.escape(keyChar)}"]`)
          : null;
        const chosen = targetEl || allKeys[idx % allKeys.length];
        chosen?.classList.add('active');
        idx += 1;
      };
      highlightNext();
      this._typingTimer = setInterval(highlightNext, 95);
    } else {
      clearTimeout(this._typingHideTimer);
      this._typingHideTimer = setTimeout(() => {
        clearAnim();
        kb.classList.add('hidden');
        this.character?.setState('idle');
        invokeTauri('set_typing_keyboard', { active: false });
      }, Math.max(0, delayMs));
    }
  }

  _wireSettingsWindow() {
    const unlockBtn = document.getElementById('btn-unlock-pos');
    const lockSaveBtn = document.getElementById('btn-lock-save-pos');

    this._syncPositionFromNativeAndStorage();

    document.getElementById('btn-close-settings').addEventListener('click', () => {
      invokeTauri('close_settings_window');
    });

    document.getElementById('settings-drag-handle').addEventListener('mousedown', (e) => {
      if (e.button === 0 && !e.target.closest('button')) {
        invokeTauri('start_drag');
      }
    });

    unlockBtn.addEventListener('click', async () => {
      const nextLocked = !this.positionLocked;
      const res = await invokeTauri('set_position_locked', { locked: nextLocked });
      if (res) {
        this._applyPositionState(res);
        this.wsSend({
          type: 'bot:save_settings',
          settings: { position_locked: res.locked, window_x: res.x, window_y: res.y },
        });
      }
    });

    lockSaveBtn.addEventListener('click', async () => {
      const res = await invokeTauri('set_position_locked', { locked: true });
      if (res) {
        this._applyPositionState(res);
        this.wsSend({
          type: 'bot:save_settings',
          settings: { position_locked: true, window_x: res.x, window_y: res.y },
        });
      }
    });

    const savePatch = (patch) => {
      Object.assign(this.settings, patch);
      this.wsSend({ type: 'bot:save_settings', settings: patch });
      invokeTauri('broadcast_settings_patch', { patch });
    };

    document.getElementById('btn-save-gemini-key').addEventListener('click', () => {
      const keyInput = document.getElementById('set-gemini-key');
      const rawKey = (keyInput?.value || '').trim();
      if (!rawKey) return;
      this.wsSend({ type: 'bot:set_gemini_key', api_key: rawKey });
      if (keyInput) keyInput.value = '';
    });

    document.getElementById('set-agent').addEventListener('change', (e) => {
      const aid = e.target.value;
      savePatch({ active_agent: aid });
      this.wsSend({ type: 'agent:set', agent_id: aid, auto_route: aid === 'roxi' });
    });

    document.getElementById('set-mode').addEventListener('change', (e) => {
      savePatch({ intel_mode: e.target.value });
      this.wsSend({ type: 'voice:set_mode', mode: e.target.value });
    });

    document.getElementById('set-voice').addEventListener('change', (e) => {
      savePatch({ voice_enabled: e.target.checked });
    });

    document.getElementById('set-desktop-mode').addEventListener('change', (e) => {
      const enabled = e.target.checked;
      savePatch({ desktop_mode: enabled, app_awareness: enabled ? true : this.settings.app_awareness });
      this.wsSend({ type: 'desktop:set_mode', enabled });
    });

    document.getElementById('set-proactive').addEventListener('change', (e) => {
      savePatch({ proactive_career: e.target.checked });
    });

    document.getElementById('set-trust').addEventListener('change', (e) => {
      savePatch({ local_trust_mode: e.target.checked });
    });

    document.getElementById('set-autostart').addEventListener('change', (e) => {
      savePatch({ autostart: e.target.checked });
    });

    document.getElementById('btn-restart-backend').addEventListener('click', () => {
      invokeTauri('restart_backend');
    });

    document.getElementById('btn-quit-roxi').addEventListener('click', () => {
      invokeTauri('quit_app');
    });
  }

  _syncSettingsUI() {
    if (!this.isSettingsWindow) return;
    const setVal = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.value = val;
    };
    const setChk = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.checked = Boolean(val);
    };
    setVal('set-agent', this.settings.active_agent);
    setVal('set-mode', this.settings.intel_mode);
    setChk('set-voice', this.settings.voice_enabled);
    setChk('set-desktop-mode', this.settings.desktop_mode);
    setChk('set-proactive', this.settings.proactive_career);
    setChk('set-trust', this.settings.local_trust_mode);
    setChk('set-autostart', this.settings.autostart);
    this._renderPositionUi();
    this._renderGeminiKeyHint();
  }

  _renderGeminiKeyHint() {
    const hint = document.getElementById('gemini-key-hint');
    if (!hint) return;
    if (this.settings.gemini_configured) {
      hint.textContent = `Gemini Live Ready (${this.settings.gemini_key_masked || 'configured'})`;
      hint.style.color = '#28e88c';
    } else {
      hint.textContent = 'No key · Using local voice fallback';
      hint.style.color = '';
    }
  }

  _renderModePill() {
    const modePill = document.getElementById('btn-mode-toggle');
    if (modePill) {
      modePill.textContent = (this.settings.intel_mode || 'fast').toUpperCase();
    }
  }

  _renderDesktopUi(appContext = null) {
    const btn = document.getElementById('btn-desktop-mode');
    const bar = document.getElementById('desktop-toolbar');
    const label = document.getElementById('desktop-target-label');
    const enabled = Boolean(this.settings.desktop_mode);
    if (btn) {
      btn.classList.toggle('active', enabled);
      btn.textContent = enabled ? 'Desktop: ON' : 'Desktop: OFF';
    }
    if (bar) {
      bar.classList.toggle('hidden', !enabled);
    }
    if (label && appContext?.target) {
      const t = appContext.target;
      label.textContent = `Active: ${(t.title || t.process_name || 'Desktop').slice(0, 26)}`;
    }
  }

  async toggleBubble(forceState = null) {
    const bubble = document.getElementById('quick-bubble');
    if (!bubble) return;
    const next = forceState !== null ? Boolean(forceState) : !this.bubbleOpen;
    if (next === this.bubbleOpen) return;

    if (next) {
      this.bubbleOpen = true;
      bubble.classList.remove('closing', 'hidden');
      await invokeTauri('set_bot_layout', { mode: 'float', expanded: true });
      setTimeout(() => document.getElementById('chat-input')?.focus(), 70);
    } else {
      this.bubbleOpen = false;
      bubble.classList.add('closing');
      setTimeout(async () => {
        if (!this.bubbleOpen) {
          bubble.classList.add('hidden');
          bubble.classList.remove('closing');
          await invokeTauri('set_bot_layout', { mode: 'float', expanded: false });
        }
      }, 175);
    }
  }

  _appendMessage(sender, text, role) {
    const log = document.getElementById('chat-log');
    if (!log) return;
    const div = document.createElement('div');
    div.className = `msg ${role === 'user' ? 'msg-user' : 'msg-roxi'}`;

    const meta = document.createElement('span');
    meta.className = 'msg-meta';
    meta.textContent = sender;

    const body = document.createElement('span');
    body.textContent = text;

    div.appendChild(meta);
    div.appendChild(body);
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
    return div;
  }

  _appendStreamToken(msg) {
    const log = document.getElementById('chat-log');
    if (!log) return;
    const sid = msg.stream_id || 'default';
    const chunk = msg.token !== undefined ? msg.token : (msg.text || '');
    let entry = this.streamBuffers[sid];
    if (!entry) {
      const div = document.createElement('div');
      div.className = 'msg msg-roxi';
      const meta = document.createElement('span');
      meta.className = 'msg-meta';
      meta.textContent = msg.agent_name || 'ROXI';
      const body = document.createElement('span');
      div.appendChild(meta);
      div.appendChild(body);
      log.appendChild(div);
      entry = { div, body, text: '' };
      this.streamBuffers[sid] = entry;
    }
    entry.text += chunk;
    entry.body.textContent = entry.text;
    log.scrollTop = log.scrollHeight;
  }

  _finalizeStreamOrAppend(msg) {
    const sid = msg.stream_id || 'default';
    if (this.streamBuffers[sid]) {
      this.streamBuffers[sid].body.textContent = msg.text || this.streamBuffers[sid].text;
      delete this.streamBuffers[sid];
    } else {
      this._appendMessage(msg.agent_name || 'ROXI', msg.text || '', 'roxi');
    }
    this.character?.setState('idle');
  }

  async _wireTauriEvents() {
    await listenTauri('roxi://backend-ready', async (port) => {
      if (typeof port === 'number' && port > 0) {
        this.wsPort = port;
      }
      if (!this.connected) {
        this._connectWebSocket();
      }
    });

    await listenTauri('roxi://position-state', (pos) => {
      this._applyPositionState(pos);
    });

    await listenTauri('roxi://toggle-bubble', () => {
      if (!this.isSettingsWindow) this.toggleBubble();
    });

    await listenTauri('roxi://settings-updated', (patch) => {
      if (patch && typeof patch === 'object') {
        Object.assign(this.settings, patch);
        this._renderModePill();
        this._renderDesktopUi();
      }
    });

    await listenTauri('roxi://menu-action', (action) => {
      if (!action || this.isSettingsWindow) return;
      if (action === 'toggle_bubble') {
        this.toggleBubble();
      } else if (action === 'mode_fast') {
        this.settings.intel_mode = 'fast';
        this._renderModePill();
        this.wsSend({ type: 'voice:set_mode', mode: 'fast' });
      } else if (action === 'mode_accurate') {
        this.settings.intel_mode = 'accurate';
        this._renderModePill();
        this.wsSend({ type: 'voice:set_mode', mode: 'accurate' });
      } else if (action === 'toggle_voice') {
        const next = !this.settings.voice_enabled;
        this.wsSend({ type: 'bot:save_settings', settings: { voice_enabled: next } });
      } else if (action === 'toggle_desktop') {
        const next = !this.settings.desktop_mode;
        this.settings.desktop_mode = next;
        this._renderDesktopUi();
        this.wsSend({ type: 'desktop:set_mode', enabled: next });
      } else if (action.startsWith('agent:')) {
        const aid = action.split(':')[1];
        this.wsSend({ type: 'agent:set', agent_id: aid, auto_route: aid === 'roxi' });
      }
    });
  }
}

window.addEventListener('DOMContentLoaded', () => {
  window.__roxiBot = new RoxiFloatingBotApp();
});
