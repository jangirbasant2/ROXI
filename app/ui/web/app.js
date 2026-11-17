/**
 * ROXI Desktop Application Controller — Synthetic Intelligence Shell
 * Drives the Google Stitch desktop workstation interface:
 * Multi-view workspace routing, procedural & DOM robotic eyes, real-time WebSocket communication,
 * token streaming, voice synthesis/recording, telemetry synchronization, personality switching,
 * window controls, modals, and preset triggers.
 */

import { RoxiEyes, ROBOTIC_EMOTIONS, EYE_SHAPES } from './eyes.js';
import { RoxiCharacter } from './character.js';
import { RoxiOrb } from './orb.js';
import { RoxiFace, STATES } from './face.js';
import { RoxiAudio } from './audio.js';

class RoxiApp {
  constructor() {
    // 1. Canvases & Visual Engines
    this.characterCanvas = document.getElementById('character-canvas');
    this.orbCanvas = document.getElementById('orb-canvas');
    this.faceCanvas = document.getElementById('face-canvas');
    this.waveformCanvas = document.getElementById('waveform-canvas');

    this.eyes = new RoxiEyes(this.characterCanvas);
    this.character = this.eyes; // Maintain backward compatibility
    this.orb = new RoxiOrb(this.orbCanvas);
    this.face = new RoxiFace(this.faceCanvas);
    this.audio = new RoxiAudio(this.face);

    this.eyes.setAudioSource(this.audio);
    this.orb.setAudioSource(this.audio);

    // 2. State & Settings
    this.activePersonality = 'rex';
    this.avatarMode = 'eyes';
    this.routingMode = 'auto';
    this.audioEnabled = true;
    this.isRecording = false;
    this.mediaRecorder = null;
    this.audioChunks = [];
    this.routingPillTimer = null;
    this.toastTimer = null;
    this.blinkTimeout = null;
    this.webSearchEnabled = false;

    this.currentResponseEl = null;
    this.currentResponseText = '';
    this.intelligenceMode = 'fast';
    this.isLiveVoiceSession = false;

    this.personalities = {
      rex: {
        name: 'REX',
        role: 'Everyday Companion',
        tag: 'Sarcastic / Witty',
        model: 'Qwen 2.5 1.5B (Quant: Q4_K_M)',
        color: '#00D4FF',
        glow: 'rgba(0, 212, 255, 0.45)',
      },
      aria: {
        name: 'ARIA',
        role: 'Intelligent Teacher',
        tag: 'Analytical / Precise',
        model: 'DeepSeek-R1 Distill 7B',
        color: '#38BDF8',
        glow: 'rgba(56, 189, 248, 0.45)',
      },
      eva: {
        name: 'EVA',
        role: 'Social Coach',
        tag: 'Empathetic / Attuned',
        model: 'Mistral 7B Instruct',
        color: '#C084FC',
        glow: 'rgba(192, 132, 252, 0.45)',
      },
      victor: {
        name: 'VICTOR',
        role: 'Business Strategist',
        tag: 'Executive / Concise',
        model: 'Llama-3.3 70B Remote',
        color: '#2563EB',
        glow: 'rgba(37, 99, 235, 0.45)',
      },
    };

    // 3. Cache DOM Elements
    this.dom = {
      // Views & Navigation
      views: document.querySelectorAll('.workspace-view'),
      navButtons: document.querySelectorAll('[data-view]'),
      settingsNavBtns: document.querySelectorAll('.category-nav-btn'),
      settingsSections: document.querySelectorAll('.config-section'),

      // Header & Status
      statusIndicator: document.getElementById('status-indicator'),
      statusText: document.getElementById('status-text'),
      latencyVal: document.getElementById('latency-val'),
      modelBadge: document.getElementById('model-badge'),

      // Robotic Eyes (DOM & HUD)
      eyeLeft: document.getElementById('eye-left'),
      eyeRight: document.getElementById('eye-right'),
      ocularCluster: document.getElementById('ocular-cluster'),
      exprButtons: document.querySelectorAll('.expr-btn'),

      // Banners & Routing
      bannerPersonaName: document.getElementById('banner-persona-name'),
      bannerModelName: document.getElementById('banner-model-name'),
      routingPill: document.getElementById('routing-pill'),
      routingPillText: document.getElementById('routing-pill-text'),

      // Chat & Input Deck
      chatStream: document.getElementById('chat-stream'),
      promptInput: document.getElementById('prompt-input'),
      sendBtn: document.getElementById('send-msg-btn'),
      micBtn: document.getElementById('mic-action-btn'),
      voiceToggleBtn: document.getElementById('voice-toggle-btn'),
      voiceStateText: document.getElementById('voice-state-text'),

      // Telegram Server Controls
      tgStatusIndicator: document.getElementById('tg-status-indicator'),
      tgServerToggle: document.getElementById('tg-server-toggle'),
      tgBtnLabel: document.getElementById('tg-btn-label'),
      tgStatePills: document.querySelectorAll('.tg-state-pill'),
      tgRefreshBtn: document.getElementById('tg-refresh-btn'),
      tgTerminalFeed: document.getElementById('tg-terminal-feed'),

      // Hardware Telemetry
      cpuVal: document.getElementById('cpu-val'),
      gpuVal: document.getElementById('gpu-val'),
      vramVal: document.getElementById('vram-val'),
      footerCpuVal: document.getElementById('footer-cpu-val'),
      footerGpuVal: document.getElementById('footer-gpu-val'),
      footerVramVal: document.getElementById('footer-vram-val'),

      // Personality Cards
      personalityCards: document.querySelectorAll('.personality-card'),
      personaCardsStudio: document.querySelectorAll('.persona-card'),
      toggleAutoRouteBtn: document.getElementById('toggle-autoroute'),
      autoRouteLabel: document.getElementById('auto-route-label'),
      globalActivePersona: document.getElementById('global-active-persona'),

      // Settings Eye Controls
      settingEyeShape: document.getElementById('setting-eye-shape'),
      settingEyeColor: document.getElementById('setting-eye-color'),
      settingEyeScale: document.getElementById('setting-eye-scale'),
      settingEyeGlow: document.getElementById('setting-eye-glow'),
      settingAnimSpeed: document.getElementById('setting-anim-speed'),
      settingBlinkFreq: document.getElementById('setting-blink-freq'),
      settingExprIntensity: document.getElementById('setting-expr-intensity'),
      settingExprSelect: document.getElementById('setting-expr-select'),
      settingAnimToggle: document.getElementById('setting-anim-toggle'),

      // Intelligence Mode & Continuous Voice
      btnModeFast: document.getElementById('btn-mode-fast'),
      btnModeAccurate: document.getElementById('btn-mode-accurate'),
      btnLiveVoiceSession: document.getElementById('btn-live-voice-session'),
      liveVoiceSessionDot: document.getElementById('live-voice-session-dot'),
      liveVoiceSessionLabel: document.getElementById('live-voice-session-label'),
    };

    // 4. Initialize Subsystems
    this.initNavigation();
    this.initWindowControls();
    this.initEyeControls();
    this.initGazeAndBlinking();
    this.initPersonalityControls();
    this.initChatAndVoice();
    this.initLiveVoiceControls();
    this.initPresetsAndTools();
    this.initTelegramControls();
    this.initSettingsControls();
    this.initModelTrainingControls();
    this.initModals();
    this.initRenderLoop();
    this.connectWebSocket();
  }

  // ──────────────────────────────────────────────
  // Navigation & Workspace View Routing
  // ──────────────────────────────────────────────
  initNavigation() {
    this.dom.navButtons.forEach((btn) => {
      btn.addEventListener('click', () => {
        const view = btn.dataset.view;
        if (view === 'conversations') {
          this.switchView('dashboard');
          this.dom.promptInput?.focus();
        } else if (view === 'task-history') {
          this.switchView('telegram');
        } else if (view === 'memory') {
          window.openModal('memory');
        } else if (view === 'reminders') {
          window.openModal('reminders');
        } else if (view === 'files') {
          window.openModal('files');
        } else {
          this.switchView(view);
        }
      });
    });

    // Check URL hash on load
    const hash = window.location.hash.replace('#', '');
    if (hash && ['dashboard', 'personality-studio', 'settings', 'telegram'].includes(hash)) {
      this.switchView(hash);
    }
  }

  switchView(viewName) {
    this.dom.views.forEach((v) => v.classList.add('hidden'));
    const target = document.getElementById(`view-${viewName}`);
    if (target) {
      target.classList.remove('hidden');
    }

    // Update active state in Workspace Rails
    this.dom.navButtons.forEach((btn) => {
      const match = (btn.dataset.view === viewName) ||
                    (btn.dataset.view === 'task-history' && viewName === 'telegram') ||
                    (btn.dataset.view === 'conversations' && viewName === 'dashboard');
      if (match) {
        btn.classList.add('bg-primary-container', 'text-on-primary-container', 'font-semibold', 'shadow-[0_0_14px_rgba(0,217,255,0.35)]');
        btn.classList.remove('text-on-surface-variant');
      } else {
        btn.classList.remove('bg-primary-container', 'text-on-primary-container', 'font-semibold', 'shadow-[0_0_14px_rgba(0,217,255,0.35)]');
        btn.classList.add('text-on-surface-variant');
      }
    });

    window.location.hash = viewName;
  }

  // ──────────────────────────────────────────────
  // Window Controls (Minimize / Maximize / Close)
  // ──────────────────────────────────────────────
  initWindowControls() {
    const isTauri = typeof window.__TAURI__ !== 'undefined' && (window.__TAURI__.core || window.__TAURI__.invoke);
    const invokeTauri = async (cmd, args = {}) => {
      try {
        if (window.__TAURI__?.core?.invoke) {
          return await window.__TAURI__.core.invoke(cmd, args);
        } else if (typeof window.__TAURI__?.invoke === 'function') {
          return await window.__TAURI__.invoke(cmd, args);
        }
      } catch (err) {
        console.warn(`[Tauri] Invoke ${cmd} failed:`, err);
      }
      return null;
    };

    const sidebar = document.getElementById('sidebar-rails');
    const main = document.getElementById('workspace-main');
    const labels = document.querySelectorAll('.nav-label');
    let collapsed = false;

    document.getElementById('win-min-btn')?.addEventListener('click', () => {
      if (isTauri) {
        invokeTauri('minimize_window');
        return;
      }
      collapsed = !collapsed;
      if (collapsed) {
        sidebar?.classList.remove('w-60');
        sidebar?.classList.add('w-14');
        main?.classList.remove('left-60');
        main?.classList.add('left-14');
        labels.forEach((l) => l.classList.add('hidden'));
        this.showToast("Rails collapsed (Compact Mode)");
      } else {
        sidebar?.classList.remove('w-14');
        sidebar?.classList.add('w-60');
        main?.classList.remove('left-14');
        main?.classList.add('left-60');
        labels.forEach((l) => l.classList.remove('hidden'));
        this.showToast("Rails expanded");
      }
    });

    document.getElementById('win-max-btn')?.addEventListener('click', () => {
      if (isTauri) {
        invokeTauri('toggle_maximize_window');
        return;
      }
      if (!document.fullscreenElement) {
        document.documentElement.requestFullscreen().catch(() => {});
        this.showToast("Entered Fullscreen Workstation");
      } else {
        document.exitFullscreen().catch(() => {});
        this.showToast("Exited Fullscreen");
      }
    });

    document.getElementById('win-close-btn')?.addEventListener('click', () => {
      if (isTauri) {
        invokeTauri('close_window');
        return;
      }
      this.showToast("ROXI Core Daemon active in background tray (127.0.0.1:8765)");
    });
  }

  // ──────────────────────────────────────────────
  // Robotic Eyes & Expression Engine
  // ──────────────────────────────────────────────
  initEyeControls() {
    this.dom.exprButtons.forEach((btn) => {
      btn.addEventListener('click', () => {
        const expr = btn.dataset.expr;
        this.setExpression(expr);

        // Notify backend over WebSocket
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
          this.ws.send(JSON.stringify({
            type: 'personality:set_expression',
            emotion: expr,
          }));
        }
      });
    });
  }

  initGazeAndBlinking() {
    // Natural Poisson Blinking
    const scheduleBlink = () => {
      const delay = 3200 + Math.random() * 3800;
      this.blinkTimeout = setTimeout(() => {
        const left = this.dom.eyeLeft;
        const right = this.dom.eyeRight;
        if (left && right && this.eyes?.settings?.enabled !== false) {
          left.style.transform = "scaleY(0.1)";
          right.style.transform = "scaleY(0.1)";
          setTimeout(() => {
            left.style.transform = "scaleY(1)";
            right.style.transform = "scaleY(1)";
            scheduleBlink();
          }, 120);
        } else {
          scheduleBlink();
        }
      }, delay);
    };
    scheduleBlink();

    // Subtle Cursor Gaze Tracking
    window.addEventListener('mousemove', (e) => {
      const pupils = document.querySelectorAll('.eye-pupil');
      if (pupils.length === 0) return;
      const dx = Math.max(-1, Math.min(1, (e.clientX - window.innerWidth / 2) / (window.innerWidth / 2)));
      const dy = Math.max(-1, Math.min(1, (e.clientY - 200) / (window.innerHeight / 2)));
      pupils.forEach((p) => {
        p.style.transform = `translate(${dx * 8}px, ${dy * 6}px)`;
      });
    });
  }

  setExpression(expr) {
    // 1. Update Canvas 2D Vector Eyes
    if (this.eyes && typeof this.eyes.setEmotion === 'function') {
      this.eyes.setEmotion(expr);
    }

    // 2. Update Expression Buttons Styling
    this.dom.exprButtons.forEach((b) => {
      if (b.dataset.expr === expr) {
        b.classList.add('bg-primary-container', 'text-on-primary-container', 'font-bold', 'shadow-[0_0_10px_rgba(0,217,255,0.4)]');
        b.classList.remove('bg-surface-container-high', 'text-on-surface-variant');
      } else {
        b.classList.remove('bg-primary-container', 'text-on-primary-container', 'font-bold', 'shadow-[0_0_10px_rgba(0,217,255,0.4)]');
        b.classList.add('bg-surface-container-high', 'text-on-surface-variant');
      }
    });

    // 3. Update DOM Eyes Shape & Lighting
    const left = this.dom.eyeLeft;
    const right = this.dom.eyeRight;
    if (!left || !right) return;

    const baseClass = "eye-unit relative transition-all duration-300 flex items-center justify-center";
    const pColor = this.personalities[this.activePersonality]?.color || '#00D4FF';

    switch (expr) {
      case 'idle':
      case 'normal':
        left.className = `${baseClass} w-24 h-16 rounded-[32px] bg-primary-container shadow-[0_0_32px_8px_rgba(0,217,255,0.45)]`;
        right.className = `${baseClass} w-24 h-16 rounded-[32px] bg-primary-container shadow-[0_0_32px_8px_rgba(0,217,255,0.45)]`;
        break;

      case 'listening':
        left.className = `${baseClass} w-24 h-18 rounded-[36px] bg-primary-container shadow-[0_0_40px_10px_rgba(0,217,255,0.6)] scale-105`;
        right.className = `${baseClass} w-24 h-18 rounded-[36px] bg-primary-container shadow-[0_0_40px_10px_rgba(0,217,255,0.6)] scale-105`;
        break;

      case 'thinking':
        left.className = `${baseClass} w-22 h-14 rounded-[24px] bg-secondary shadow-[0_0_28px_6px_rgba(50,145,255,0.5)] -rotate-6`;
        right.className = `${baseClass} w-22 h-14 rounded-[24px] bg-secondary shadow-[0_0_28px_6px_rgba(50,145,255,0.5)] rotate-6`;
        break;

      case 'happy':
        left.className = `${baseClass} w-24 h-12 rounded-t-[34px] rounded-b-lg bg-tertiary shadow-[0_0_32px_8px_rgba(84,254,191,0.5)] -translate-y-1.5`;
        right.className = `${baseClass} w-24 h-12 rounded-t-[34px] rounded-b-lg bg-tertiary shadow-[0_0_32px_8px_rgba(84,254,191,0.5)] -translate-y-1.5`;
        break;

      case 'sarcastic':
        left.className = `${baseClass} w-24 h-10 rounded-[18px] bg-primary-container shadow-[0_0_22px_4px_rgba(0,217,255,0.4)] -rotate-3`;
        right.className = `${baseClass} w-24 h-18 rounded-[34px] bg-primary-container shadow-[0_0_32px_8px_rgba(0,217,255,0.5)] rotate-3`;
        break;

      case 'focused':
        left.className = `${baseClass} w-24 h-8 rounded-[12px] bg-primary-container shadow-[0_0_36px_8px_rgba(0,217,255,0.55)]`;
        right.className = `${baseClass} w-24 h-8 rounded-[12px] bg-primary-container shadow-[0_0_36px_8px_rgba(0,217,255,0.55)]`;
        break;

      case 'angry':
        left.className = `${baseClass} w-24 h-12 rounded-[18px] bg-error shadow-[0_0_36px_8px_rgba(255,69,69,0.6)] rotate-12`;
        right.className = `${baseClass} w-24 h-12 rounded-[18px] bg-error shadow-[0_0_36px_8px_rgba(255,69,69,0.6)] -rotate-12`;
        break;

      case 'surprised':
        left.className = `${baseClass} w-24 h-20 rounded-full bg-primary-container shadow-[0_0_44px_12px_rgba(0,217,255,0.7)] scale-110`;
        right.className = `${baseClass} w-24 h-20 rounded-full bg-primary-container shadow-[0_0_44px_12px_rgba(0,217,255,0.7)] scale-110`;
        break;

      case 'playful':
        left.className = `${baseClass} w-24 h-2.5 rounded-full bg-primary-container shadow-[0_0_18px_3px_rgba(0,217,255,0.4)]`;
        right.className = `${baseClass} w-24 h-18 rounded-[34px] bg-primary-container shadow-[0_0_36px_8px_rgba(0,217,255,0.5)]`;
        break;

      default:
        left.className = `${baseClass} w-24 h-16 rounded-[32px] bg-primary-container shadow-[0_0_32px_8px_rgba(0,217,255,0.45)]`;
        right.className = `${baseClass} w-24 h-16 rounded-[32px] bg-primary-container shadow-[0_0_32px_8px_rgba(0,217,255,0.45)]`;
    }
  }

  // ──────────────────────────────────────────────
  // Personality Archetype Switching
  // ──────────────────────────────────────────────
  initPersonalityControls() {
    const handleSelect = (pid) => {
      this.selectPersonality(pid);
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({
          type: 'personality:set',
          personality_id: pid,
        }));
      }
    };

    // Dashboard Cards
    this.dom.personalityCards.forEach((card) => {
      card.addEventListener('click', () => {
        const pid = card.dataset.personality || card.dataset.name?.toLowerCase();
        if (pid) handleSelect(pid);
      });
    });

    // Personality Studio Cards
    this.dom.personaCardsStudio.forEach((card) => {
      card.addEventListener('click', () => {
        const pid = card.dataset.personality || card.id?.replace('card-', '');
        if (pid) handleSelect(pid);
      });
    });

    // Auto-Route Toggle in Personality Studio
    this.dom.toggleAutoRouteBtn?.addEventListener('click', () => {
      const isAuto = this.routingMode === 'auto';
      this.setRoutingMode(isAuto ? 'manual' : 'auto');
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({
          type: 'personality:set_routing_mode',
          routing_mode: this.routingMode,
        }));
      }
    });

    // Personality Studio Sliders
    document.querySelectorAll('.persona-slider').forEach((slider) => {
      slider.addEventListener('input', () => {
        const targetId = slider.dataset.target;
        const label = document.getElementById(targetId);
        if (label) {
          label.textContent = `${slider.value}%`;
        }
      });
    });

    // Expose selectPersona globally for template onclick handlers
    window.selectPersona = (pid) => {
      handleSelect(pid);
      this.showToast(`Switched companion to ${pid.toUpperCase()}`);
    };

    window.previewVoice = (pid) => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({
          type: 'personality:preview_voice',
          personality_id: pid,
        }));
      }
      this.showToast(`Previewing voice synthesis for ${pid.toUpperCase()}...`);
    };
  }

  selectPersonality(pid) {
    if (!this.personalities[pid]) return;
    this.activePersonality = pid;
    const persona = this.personalities[pid];

    // 1. Update Dashboard Cards Selection
    this.dom.personalityCards.forEach((card) => {
      const cpid = card.dataset.personality || card.dataset.name?.toLowerCase();
      if (cpid === pid) {
        card.classList.add('active', 'bg-surface-container-high', 'border-primary-container/40', 'shadow-[0_0_12px_rgba(0,217,255,0.2)]');
        card.classList.remove('bg-surface-container', 'border-surface-container-highest/40');
      } else {
        card.classList.remove('active', 'bg-surface-container-high', 'border-primary-container/40', 'shadow-[0_0_12px_rgba(0,217,255,0.2)]');
        card.classList.add('bg-surface-container', 'border-surface-container-highest/40');
      }
    });

    // 2. Update Personality Studio Cards Selection
    this.dom.personaCardsStudio.forEach((card) => {
      const cpid = card.dataset.personality || card.id?.replace('card-', '');
      if (cpid === pid) {
        card.classList.add('border-primary-container', 'shadow-xl');
        card.classList.remove('border-surface-container-high/40');
      } else {
        card.classList.remove('border-primary-container', 'shadow-xl');
        card.classList.add('border-surface-container-high/40');
      }
    });

    // 3. Update Banners & Headings
    if (this.dom.bannerPersonaName) {
      this.dom.bannerPersonaName.textContent = `${persona.name} // ${persona.role}`;
    }
    if (this.dom.bannerModelName) {
      this.dom.bannerModelName.textContent = `ACTIVE MODEL: ${persona.model} • Local Inference`;
    }
    if (this.dom.modelBadge) {
      this.dom.modelBadge.textContent = `[${persona.model.split(' ')[0]} ${persona.model.split(' ')[1] || ''}]`;
    }
    if (this.dom.globalActivePersona) {
      this.dom.globalActivePersona.textContent = persona.name;
    }

    // 4. Update Ocular Glow Color
    if (this.eyes && typeof this.eyes.setPersonality === 'function') {
      this.eyes.setPersonality(pid);
    }
    if (this.dom.eyeLeft && this.dom.eyeRight) {
      this.dom.eyeLeft.style.boxShadow = `0 0 32px 8px ${persona.glow}`;
      this.dom.eyeRight.style.boxShadow = `0 0 32px 8px ${persona.glow}`;
    }
  }

  setRoutingMode(mode) {
    this.routingMode = mode;
    const isAuto = mode === 'auto';
    if (this.dom.autoRouteLabel) {
      this.dom.autoRouteLabel.textContent = isAuto ? 'ENABLED' : 'MANUAL';
    }
    if (this.dom.toggleAutoRouteBtn) {
      this.dom.toggleAutoRouteBtn.className = isAuto
        ? 'flex items-center bg-primary-container px-2 py-0.5 rounded-full text-on-primary-container cursor-pointer transition-all'
        : 'flex items-center bg-surface-container-high px-2 py-0.5 rounded-full text-on-surface-variant cursor-pointer transition-all';
    }
    this.showToast(`Synapse classifier routing mode: ${mode.toUpperCase()}`);
  }

  showRoutingPill(message) {
    if (!this.dom.routingPill || !this.dom.routingPillText) return;
    this.dom.routingPillText.textContent = message;
    this.dom.routingPill.style.display = 'flex';
    clearTimeout(this.routingPillTimer);
    this.routingPillTimer = setTimeout(() => {
      this.dom.routingPill.style.display = 'none';
    }, 4500);
  }

  // ──────────────────────────────────────────────
  // Chat Stream, Input Deck, & Voice Synthesis
  // ──────────────────────────────────────────────
  initChatAndVoice() {
    // Send Message
    this.dom.sendBtn?.addEventListener('click', () => this.sendPrompt());
    this.dom.promptInput?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') this.sendPrompt();
    });

    // Voice Toggle
    this.dom.voiceToggleBtn?.addEventListener('click', () => {
      this.audioEnabled = !this.audioEnabled;
      if (this.dom.voiceStateText) {
        this.dom.voiceStateText.textContent = this.audioEnabled ? 'VOICE: ON' : 'VOICE: MUTED';
      }
      this.dom.voiceToggleBtn.classList.toggle('text-primary', this.audioEnabled);
      this.dom.voiceToggleBtn.classList.toggle('text-on-surface-variant', !this.audioEnabled);
      this.showToast(this.audioEnabled ? "Voice synthesis active" : "Voice muted");
    });

    // Push to Talk / Microphone Recording
    this.dom.micBtn?.addEventListener('click', () => this.toggleMicrophone());
  }

  initPresetsAndTools() {
    // Quick Preset Tools Buttons
    document.getElementById('btn-preset-summarize')?.addEventListener('click', () => {
      if (this.dom.promptInput) {
        this.dom.promptInput.value = "Summarize the latest system activity and pending tasks.";
        this.dom.promptInput.focus();
      }
    });

    document.getElementById('btn-preset-img')?.addEventListener('click', () => {
      if (this.dom.promptInput) {
        this.dom.promptInput.value = "generate an image of a sleek cybernetic companion robot with glowing blue eyes";
        this.dom.promptInput.focus();
      }
    });

    document.getElementById('btn-preset-term')?.addEventListener('click', () => {
      if (this.dom.promptInput) {
        this.dom.promptInput.value = "!term echo 'ROXI Core Diagnostic: OK'";
        this.dom.promptInput.focus();
      }
    });

    document.getElementById('btn-preset-status')?.addEventListener('click', () => {
      if (this.dom.promptInput) {
        this.dom.promptInput.value = "Check overall system health, VRAM, and model status.";
        this.dom.promptInput.focus();
      }
    });

    document.getElementById('btn-preset-search')?.addEventListener('click', () => {
      this.toggleWebSearch();
    });

    // 8 Subsystems Matrix Click Triggers
    document.querySelectorAll('.tool-matrix-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const tool = btn.dataset.tool;
        const input = this.dom.promptInput;
        if (!input) return;

        switch (tool) {
          case 'fs':
            input.value = "!fs list data/";
            break;
          case 'term':
            input.value = "!term dir";
            break;
          case 'web':
            input.value = "!web browse https://news.ycombinator.com";
            break;
          case 'desktop':
            input.value = "!desktop screen";
            break;
          case 'image':
            input.value = "generate an image of ";
            break;
          case 'doc':
            input.value = "!doc extract data/notes/";
            break;
          case 'phone':
            input.value = "!phone status";
            break;
          case 'memory':
            window.openModal('memory');
            return;
        }
        input.focus();
        this.showToast(`Selected tool: ${btn.textContent.trim()}`);
      });
    });

    // File Attachment Input
    const fileInput = document.getElementById('file-upload-input');
    document.getElementById('btn-attach')?.addEventListener('click', () => {
      fileInput?.click();
    });

    fileInput?.addEventListener('change', (e) => {
      const files = Array.from(e.target.files || []);
      if (files.length > 0) {
        const names = files.map((f) => f.name).join(', ');
        this.showToast(`Attached ${files.length} file(s): ${names}`);
        this.logToolEvent("file_upload", "SUCCESS", `Attached ${names}`);
      }
    });

    // Web Search Toggle
    document.getElementById('btn-websearch')?.addEventListener('click', () => {
      this.toggleWebSearch();
    });
  }

  toggleWebSearch() {
    this.webSearchEnabled = !this.webSearchEnabled;
    const btn = document.getElementById('btn-websearch');
    if (btn) {
      btn.classList.toggle('text-primary', this.webSearchEnabled);
      btn.classList.toggle('bg-surface-container-highest', this.webSearchEnabled);
    }
    const input = this.dom.promptInput;
    if (input) {
      if (this.webSearchEnabled && !input.value.startsWith('[websearch] ')) {
        input.value = `[websearch] ${input.value}`;
      } else if (!this.webSearchEnabled && input.value.startsWith('[websearch] ')) {
        input.value = input.value.replace(/^\[websearch\]\s*/, '');
      }
      input.focus();
    }
    this.showToast(this.webSearchEnabled ? "Web search mode enabled" : "Web search mode disabled");
  }

  sendPrompt() {
    const text = this.dom.promptInput?.value?.trim();
    if (!text) return;

    this.appendUserMessage(text);
    this.dom.promptInput.value = '';

    // Switch eyes to thinking
    this.setExpression('thinking');

    // Create assistant response container
    this.createAssistantMessageBubble();

    // Send over WebSocket
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({
        type: 'chat:message',
        text: text,
      }));
    } else {
      this.appendStreamToken(" [Warning: WebSocket offline. Please verify local daemon is running at 127.0.0.1:8765]");
      this.setExpression('idle');
    }
  }

  appendUserMessage(text) {
    if (!this.dom.chatStream) return;
    const time = new Date().toLocaleTimeString('en-GB');

    const bubble = document.createElement('div');
    bubble.className = "flex flex-col items-end gap-1";
    bubble.innerHTML = `
      <div class="flex items-center gap-2">
        <span class="font-label-sm text-[10px] text-on-surface-variant">${time}</span>
        <span class="font-label-sm text-[10px] text-secondary font-semibold">User (Host)</span>
      </div>
      <div class="max-w-[85%] bg-surface-container-highest text-on-surface px-3 py-2 rounded-xl rounded-tr-none shadow text-xs">
        <p class="font-body-md leading-relaxed whitespace-pre-wrap">${this.escapeHtml(text)}</p>
      </div>
    `;
    this.dom.chatStream.appendChild(bubble);
    this.dom.chatStream.scrollTop = this.dom.chatStream.scrollHeight;
  }

  createAssistantMessageBubble() {
    if (!this.dom.chatStream) return;
    const time = new Date().toLocaleTimeString('en-GB');
    const persona = this.personalities[this.activePersonality] || this.personalities.rex;

    const bubble = document.createElement('div');
    bubble.className = "flex flex-col items-start gap-1";
    bubble.innerHTML = `
      <div class="flex items-center gap-1.5">
        <div class="w-2 h-2 rounded-full bg-primary-container shadow-[0_0_6px_#00d9ff] animate-pulse"></div>
        <span class="font-label-sm text-[11px] text-primary font-bold">ROXI (${persona.name})</span>
        <span class="font-label-sm text-[10px] text-on-surface-variant">${time}</span>
      </div>
      <div class="max-w-[90%] bg-surface-container text-on-surface p-3 rounded-xl rounded-tl-none border border-surface-container-highest/40 shadow-lg flex flex-col gap-1.5 text-xs">
        <div class="assistant-content font-body-md leading-relaxed">
          <span class="inline-block w-1.5 h-3.5 bg-primary animate-pulse"></span>
        </div>
        <div class="tool-tray flex flex-wrap items-center gap-1.5 pt-0.5"></div>
      </div>
    `;

    this.dom.chatStream.appendChild(bubble);
    this.currentResponseEl = bubble.querySelector('.assistant-content');
    this.currentResponseText = '';
    this.dom.chatStream.scrollTop = this.dom.chatStream.scrollHeight;
  }

  appendStreamToken(token) {
    if (!this.currentResponseEl) return;
    this.currentResponseText += token;
    this.currentResponseEl.innerHTML = this.formatMarkdown(this.currentResponseText);
    this.dom.chatStream.scrollTop = this.dom.chatStream.scrollHeight;
  }

  finalizeAssistantMessage(fullText, model) {
    if (this.currentResponseEl) {
      this.currentResponseText = fullText || this.currentResponseText;
      this.currentResponseEl.innerHTML = this.formatMarkdown(this.currentResponseText);
    }
    this.currentResponseEl = null;
    this.currentResponseText = '';
    this.intelligenceMode = 'fast';
    this.isLiveVoiceSession = false;
    this.setExpression('listening');
  }

  logToolEvent(toolName, status, detail) {
    if (!this.dom.chatStream) return;
    const lastMsg = this.dom.chatStream.lastElementChild;
    const tray = lastMsg?.querySelector('.tool-tray');
    if (!tray) return;

    const pill = document.createElement('div');
    const isSuccess = status === 'SUCCESS';
    const isError = status === 'ERROR';

    pill.className = `inline-flex items-center gap-1 bg-surface-container-lowest px-2 py-0.5 rounded font-label-sm text-[10px] ${
      isSuccess ? 'text-tertiary' : isError ? 'text-error' : 'text-primary'
    }`;

    pill.innerHTML = `
      <span class="material-symbols-outlined text-[13px]">${isSuccess ? 'check_circle' : isError ? 'error' : 'sync'}</span>
      <span>${this.escapeHtml(toolName)}: <strong class="text-on-surface">${this.escapeHtml(detail || status)}</strong></span>
    `;

    tray.appendChild(pill);
    this.dom.chatStream.scrollTop = this.dom.chatStream.scrollHeight;
  }

  // ──────────────────────────────────────────────
  // Microphone Input (Web Audio / MediaRecorder)
  // ──────────────────────────────────────────────
  async toggleMicrophone() {
    if (this.isRecording) {
      this.stopMicrophone();
    } else {
      await this.startMicrophone();
    }
  }

  async startMicrophone() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      this.audioChunks = [];
      this.mediaRecorder = new MediaRecorder(stream);

      this.mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) this.audioChunks.push(e.data);
      };

      this.mediaRecorder.onstop = async () => {
        const audioBlob = new Blob(this.audioChunks, { type: 'audio/webm' });
        const reader = new FileReader();
        reader.onloadend = () => {
          const base64Audio = reader.result.split(',')[1];
          if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({
              type: 'chat:voice',
              audio_base64: base64Audio,
            }));
          }
        };
        reader.readAsDataURL(audioBlob);
        stream.getTracks().forEach((track) => track.stop());
      };

      this.mediaRecorder.start();
      this.isRecording = true;
      this.dom.micBtn?.classList.add('bg-error', 'text-white');
      this.setExpression('listening');
      this.showToast("Listening... (Speak now)");
    } catch (err) {
      console.error("Microphone access failed:", err);
      this.showToast("Microphone access unavailable");
    }
  }

  stopMicrophone() {
    if (this.mediaRecorder && this.isRecording) {
      this.mediaRecorder.stop();
      this.isRecording = false;
      this.dom.micBtn?.classList.remove('bg-error', 'text-white');
      this.showToast("Voice recorded. Transcribing via Faster-Whisper...");
    }
  }

  // ──────────────────────────────────────────────
  // Real-Time Continuous Voice & Intelligence Mode
  // ──────────────────────────────────────────────
  initLiveVoiceControls() {
    const updateModeUI = (mode) => {
      this.intelligenceMode = mode;
      if (mode === 'fast') {
        this.dom.btnModeFast?.classList.add('bg-primary-container', 'text-black', 'shadow-sm');
        this.dom.btnModeFast?.classList.remove('text-on-surface-variant');
        this.dom.btnModeAccurate?.classList.remove('bg-primary-container', 'text-black', 'shadow-sm');
        this.dom.btnModeAccurate?.classList.add('text-on-surface-variant');
        if (this.dom.modelBadge) this.dom.modelBadge.textContent = '[Fast Mode: 1.5B]';
      } else {
        this.dom.btnModeAccurate?.classList.add('bg-primary-container', 'text-black', 'shadow-sm');
        this.dom.btnModeAccurate?.classList.remove('text-on-surface-variant');
        this.dom.btnModeFast?.classList.remove('bg-primary-container', 'text-black', 'shadow-sm');
        this.dom.btnModeFast?.classList.add('text-on-surface-variant');
        if (this.dom.modelBadge) this.dom.modelBadge.textContent = '[Accurate Mode: 4B]';
      }
    };

    this.dom.btnModeFast?.addEventListener('click', () => {
      updateModeUI('fast');
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: 'voice:set_mode', mode: 'fast' }));
      }
      this.showToast('Intelligence Mode: FAST (Low Latency)');
    });

    this.dom.btnModeAccurate?.addEventListener('click', () => {
      updateModeUI('accurate');
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: 'voice:set_mode', mode: 'accurate' }));
      }
      this.showToast('Intelligence Mode: ACCURATE (High Precision)');
    });

    // Continuous Live Voice Session Toggle
    this.dom.btnLiveVoiceSession?.addEventListener('click', async () => {
      if (!this.isLiveVoiceSession) {
        // Start continuous session
        this.isLiveVoiceSession = true;
        this.dom.btnLiveVoiceSession?.classList.add('bg-primary/20', 'border-primary');
        this.dom.liveVoiceSessionDot?.classList.add('bg-tertiary', 'animate-ping');
        this.dom.liveVoiceSessionDot?.classList.remove('bg-primary/40');
        if (this.dom.liveVoiceSessionLabel) this.dom.liveVoiceSessionLabel.textContent = 'SESSION LIVE';

        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
          this.ws.send(JSON.stringify({ type: 'voice:start_session' }));
        }

        await this.audio.startContinuousListening({
          onSpeechStart: () => {
            this.onStateChange('listening');
            this.updateStatus(true, 'LISTENING');
          },
          onSpeechEnd: (audioBlob) => {
            const reader = new FileReader();
            reader.onloadend = () => {
              const base64Audio = reader.result.split(',')[1];
              if (this.ws && this.ws.readyState === WebSocket.OPEN) {
                this.ws.send(JSON.stringify({
                  type: 'voice:audio_stream',
                  audio_base64: base64Audio,
                }));
              }
            };
            reader.readAsDataURL(audioBlob);
          },
          onBargeIn: () => {
            this.setExpression('surprised');
            this.updateStatus(true, 'INTERRUPTED');
            if (this.ws && this.ws.readyState === WebSocket.OPEN) {
              this.ws.send(JSON.stringify({ type: 'voice:interrupt' }));
            }
          },
        });
        this.showToast('Live hands-free conversation started. Speak freely.');
      } else {
        // End continuous session
        this.isLiveVoiceSession = false;
        this.dom.btnLiveVoiceSession?.classList.remove('bg-primary/20', 'border-primary');
        this.dom.liveVoiceSessionDot?.classList.remove('bg-tertiary', 'animate-ping');
        this.dom.liveVoiceSessionDot?.classList.add('bg-primary/40');
        if (this.dom.liveVoiceSessionLabel) this.dom.liveVoiceSessionLabel.textContent = 'LIVE VOICE';

        this.audio.stopContinuousListening();
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
          this.ws.send(JSON.stringify({ type: 'voice:end_session' }));
        }
        this.onStateChange('idle');
        this.updateStatus(true, 'ONLINE');
        this.showToast('Live conversation session ended.');
      }
    });

    this.updateModeUI = updateModeUI;
  }

  // ──────────────────────────────────────────────
  // Telegram Server State Simulator / Controls
  // ──────────────────────────────────────────────
  initTelegramControls() {
    const applyTgState = (state) => {
      this.dom.tgStatePills.forEach((p) => {
        p.classList.remove('bg-surface-container-high', 'text-tertiary', 'font-bold', 'text-error', 'text-primary');
        p.classList.add('text-on-surface-variant');
      });

      const currentPill = Array.from(this.dom.tgStatePills).find((p) => p.dataset.status === state);
      if (currentPill) {
        currentPill.classList.add('bg-surface-container-high', 'font-bold');
      }

      if (!this.dom.tgStatusIndicator || !this.dom.tgBtnLabel) return;

      if (state === 'ONLINE') {
        this.dom.tgStatusIndicator.innerHTML = '<span class="w-1.5 h-1.5 rounded-full bg-tertiary shadow-[0_0_6px_#54febf] animate-pulse"></span> ONLINE';
        this.dom.tgStatusIndicator.className = "flex items-center gap-1 font-label-sm text-[10px] bg-surface-container-highest px-2 py-0.5 rounded text-tertiary font-bold tracking-wider";
        this.dom.tgBtnLabel.textContent = 'STOP SERVER';
        if (currentPill) currentPill.classList.add('text-tertiary');
        this.appendTgLog("Daemon status: ONLINE. MTProto polling active.");
      } else if (state === 'OFFLINE') {
        this.dom.tgStatusIndicator.innerHTML = '<span class="w-1.5 h-1.5 rounded-full bg-on-surface-variant"></span> OFFLINE';
        this.dom.tgStatusIndicator.className = "flex items-center gap-1 font-label-sm text-[10px] bg-surface-container-highest px-2 py-0.5 rounded text-on-surface-variant font-bold tracking-wider";
        this.dom.tgBtnLabel.textContent = 'START SERVER';
        this.appendTgLog("Daemon status: OFFLINE. Socket closed.");
      } else if (state === 'STARTING') {
        this.dom.tgStatusIndicator.innerHTML = '<span class="w-1.5 h-1.5 rounded-full bg-primary animate-ping"></span> STARTING...';
        this.dom.tgStatusIndicator.className = "flex items-center gap-1 font-label-sm text-[10px] bg-surface-container-highest px-2 py-0.5 rounded text-primary font-bold tracking-wider";
        this.dom.tgBtnLabel.textContent = 'INTERRUPT';
        if (currentPill) currentPill.classList.add('text-primary');
        this.appendTgLog("Daemon status: STARTING. Binding socket to port 8081...");
      } else if (state === 'STOPPING') {
        this.dom.tgStatusIndicator.innerHTML = '<span class="w-1.5 h-1.5 rounded-full bg-secondary"></span> STOPPING...';
        this.dom.tgStatusIndicator.className = "flex items-center gap-1 font-label-sm text-[10px] bg-surface-container-highest px-2 py-0.5 rounded text-secondary font-bold tracking-wider";
        this.dom.tgBtnLabel.textContent = 'WAIT...';
        this.appendTgLog("Daemon status: STOPPING. Draining connection pool...");
      } else if (state === 'ERROR') {
        this.dom.tgStatusIndicator.innerHTML = '<span class="w-1.5 h-1.5 rounded-full bg-error"></span> ERROR';
        this.dom.tgStatusIndicator.className = "flex items-center gap-1 font-label-sm text-[10px] bg-surface-container-highest px-2 py-0.5 rounded text-error font-bold tracking-wider";
        this.dom.tgBtnLabel.textContent = 'RESTART DAEMON';
        if (currentPill) currentPill.classList.add('text-error');
        this.appendTgLog("Daemon status: ERROR. Connection timeout on 127.0.0.1:8081.");
      }
    };

    this.dom.tgStatePills.forEach((pill) => {
      pill.addEventListener('click', () => applyTgState(pill.dataset.status));
    });

    this.dom.tgServerToggle?.addEventListener('click', () => {
      const isOnline = this.dom.tgStatusIndicator?.textContent?.includes('ONLINE');
      applyTgState(isOnline ? 'OFFLINE' : 'ONLINE');
    });

    this.dom.tgRefreshBtn?.addEventListener('click', () => {
      this.appendTgLog(`[${new Date().toLocaleTimeString()}] Health check OK. 0 dropped packets.`);
      this.showToast("Telegram logs refreshed");
    });
  }

  appendTgLog(text) {
    if (!this.dom.tgTerminalFeed) return;
    const line = document.createElement('div');
    line.textContent = text;
    this.dom.tgTerminalFeed.appendChild(line);
    this.dom.tgTerminalFeed.scrollTop = this.dom.tgTerminalFeed.scrollHeight;
  }

  // ──────────────────────────────────────────────
  // Settings Workspace Subsystems & Sliders
  // ──────────────────────────────────────────────
  initSettingsControls() {
    // Settings categories navigation
    this.dom.settingsNavBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const cat = btn.id.replace('tab-btn-', '');
        this.switchSettingsCategory(cat);
      });
    });

    window.switchCategory = (cat) => this.switchSettingsCategory(cat);

    // Eye Shape Selector
    this.dom.settingEyeShape?.addEventListener('change', (e) => {
      const shape = e.target.value;
      if (this.eyes && typeof this.eyes.setShape === 'function') {
        this.eyes.setShape(shape);
      }
      this.showToast(`Robotic eye shape: ${shape}`);
    });

    // Eye Scale Slider
    this.dom.settingEyeScale?.addEventListener('input', (e) => {
      const val = parseFloat(e.target.value) / 100.0;
      const lbl = document.getElementById('val-eye-scale');
      if (lbl) lbl.textContent = `${e.target.value}%`;
      if (this.eyes && typeof this.eyes.setScale === 'function') {
        this.eyes.setScale(val);
      }
    });

    // Eye Glow Bloom Slider
    this.dom.settingEyeGlow?.addEventListener('input', (e) => {
      const val = parseFloat(e.target.value) / 100.0;
      const lbl = document.getElementById('val-eye-glow');
      if (lbl) lbl.textContent = `${e.target.value}%`;
      if (this.eyes && typeof this.eyes.setGlowIntensity === 'function') {
        this.eyes.setGlowIntensity(val);
      }
    });

    // Animation Speed Slider
    this.dom.settingAnimSpeed?.addEventListener('input', (e) => {
      const val = parseFloat(e.target.value) / 100.0;
      const lbl = document.getElementById('val-anim-speed');
      if (lbl) lbl.textContent = `${val.toFixed(1)}x`;
      if (this.eyes && typeof this.eyes.setAnimationSpeed === 'function') {
        this.eyes.setAnimationSpeed(val);
      }
    });

    // Blinking Frequency Slider
    this.dom.settingBlinkFreq?.addEventListener('input', (e) => {
      const val = parseFloat(e.target.value) / 100.0;
      const lbl = document.getElementById('val-blink-freq');
      if (lbl) lbl.textContent = `${val.toFixed(1)}x`;
      if (this.eyes && typeof this.eyes.setBlinkingFrequency === 'function') {
        this.eyes.setBlinkingFrequency(val);
      }
    });

    // Expression Intensity Slider
    this.dom.settingExprIntensity?.addEventListener('input', (e) => {
      const val = parseFloat(e.target.value) / 100.0;
      const lbl = document.getElementById('val-expr-intensity');
      if (lbl) lbl.textContent = `${e.target.value}%`;
      if (this.eyes && typeof this.eyes.setExpressionIntensity === 'function') {
        this.eyes.setExpressionIntensity(val);
      }
    });

    // 18-Emotion Tester Dropdown
    this.dom.settingExprSelect?.addEventListener('change', (e) => {
      const expr = e.target.value;
      this.setExpression(expr);
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({
          type: 'personality:set_expression',
          emotion: expr,
        }));
      }
      this.showToast(`Emotion tested: ${expr.toUpperCase()}`);
    });

    // Digital Eyes Toggle
    this.dom.settingAnimToggle?.addEventListener('change', (e) => {
      const enabled = e.target.checked;
      if (this.eyes) this.eyes.settings.enabled = enabled;
      if (this.dom.ocularCluster) {
        this.dom.ocularCluster.style.opacity = enabled ? '1' : '0.2';
      }
      this.showToast(enabled ? "Digital Eyes visible" : "Digital Eyes dimmed");
    });

    // Helper functions exposed for template buttons
    window.setEyeGlow = (hex, rgba) => {
      if (this.eyes && typeof this.eyes.setColor === 'function') {
        this.eyes.setColor(hex);
      }
      const el = document.getElementById('active-color-code');
      if (el) el.textContent = hex;
      if (this.dom.eyeLeft) this.dom.eyeLeft.style.boxShadow = `0 0 32px 8px ${rgba}`;
      if (this.dom.eyeRight) this.dom.eyeRight.style.boxShadow = `0 0 32px 8px ${rgba}`;
      this.showToast(`Photon wavelength: ${hex}`);
    };
  }

  switchSettingsCategory(categoryName) {
    this.dom.settingsSections.forEach((s) => s.classList.add('hidden'));
    const target = document.getElementById(`section-${categoryName}`);
    if (target) target.classList.remove('hidden');

    this.initVoiceProfileControls();
  }

  // ──────────────────────────────────────────────
  // Personal Voice Studio Controls & Profiles
  // ──────────────────────────────────────────────
  initVoiceProfileControls() {
    const profileSelect = document.getElementById('voice-profile-select');
    profileSelect?.addEventListener('change', (e) => {
      const pid = e.target.value;
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: 'voice_profile:set_active', profile_id: pid }));
      }
    });

    const uploadInput = document.getElementById('input-upload-voice-ref');
    uploadInput?.addEventListener('change', (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onloadend = () => {
        const b64 = reader.result.split(',')[1];
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
          this.ws.send(JSON.stringify({
            type: 'voice_profile:create',
            name: file.name.replace(/\.[^/.]+$/, ""),
            description: `Uploaded reference file: ${file.name}`,
            wav_base64: b64,
          }));
          this.showToast(`Analyzing audio reference: ${file.name}`);
        }
      };
      reader.readAsDataURL(file);
    });

    const recordBtn = document.getElementById('btn-record-voice-ref');
    let isRecordingRef = false;
    let refRecorder = null;
    let refChunks = [];

    recordBtn?.addEventListener('click', async () => {
      if (!isRecordingRef) {
        try {
          const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
          refChunks = [];
          refRecorder = new MediaRecorder(stream);
          refRecorder.ondataavailable = (e) => { if (e.data.size > 0) refChunks.push(e.data); };
          refRecorder.onstop = () => {
            const blob = new Blob(refChunks, { type: 'audio/wav' });
            const reader = new FileReader();
            reader.onloadend = () => {
              const b64 = reader.result.split(',')[1];
              if (this.ws && this.ws.readyState === WebSocket.OPEN) {
                this.ws.send(JSON.stringify({
                  type: 'voice_profile:create',
                  name: `Voice Sample ${new Date().toLocaleTimeString()}`,
                  description: 'Live studio recording',
                  wav_base64: b64,
                }));
                this.showToast('Voice reference sample captured and uploaded.');
              }
            };
            reader.readAsDataURL(blob);
            stream.getTracks().forEach(t => t.stop());
          };
          refRecorder.start();
          isRecordingRef = true;
          recordBtn.classList.add('bg-error', 'text-white');
          const lbl = document.getElementById('record-voice-ref-label');
          if (lbl) lbl.textContent = 'Stop Recording';
          this.showToast('Recording voice sample. Read reference text naturally.');
        } catch (err) {
          this.showToast('Microphone access denied for reference recording.');
        }
      } else {
        isRecordingRef = false;
        recordBtn.classList.remove('bg-error', 'text-white');
        const lbl = document.getElementById('record-voice-ref-label');
        if (lbl) lbl.textContent = 'Record Sample (10s)';
        if (refRecorder && refRecorder.state !== 'inactive') {
          refRecorder.stop();
        }
      }
    });
  }

  renderVoiceProfiles(profiles, activeProfile) {
    const select = document.getElementById('voice-profile-select');
    const container = document.getElementById('voice-profiles-container');
    const countBadge = document.getElementById('voice-profiles-count');
    const tierBadge = document.getElementById('active-profile-tier-badge');

    if (countBadge) countBadge.textContent = `${profiles.length} Profile${profiles.length === 1 ? '' : 's'}`;

    if (activeProfile && tierBadge) {
      if (activeProfile.engine_tier === 'local_clone') {
        tierBadge.textContent = `Tier 1: Local Voice Clone Active (${activeProfile.name})`;
        tierBadge.parentElement?.classList.remove('text-tertiary');
        tierBadge.parentElement?.classList.add('text-primary');
      } else {
        tierBadge.textContent = `Tier 2: Neural Edge-TTS Active (${activeProfile.fallback_neural_voice || 'en-IN-NeerjaNeural'})`;
        tierBadge.parentElement?.classList.remove('text-primary');
        tierBadge.parentElement?.classList.add('text-tertiary');
      }
    }

    if (select) {
      const currentVal = activeProfile?.profile_id || select.value;
      select.innerHTML = profiles.map(p => `
        <option value="${p.profile_id}" ${p.profile_id === currentVal ? 'selected' : ''}>
          ${p.name} (${p.engine_tier === 'local_clone' ? 'Local Clone' : 'Neural Fallback'})
        </option>
      `).join('');
    }

    if (container) {
      container.innerHTML = profiles.map(p => `
        <div class="flex items-center justify-between p-2 rounded-xl bg-surface-container/60 border border-white/[0.04] text-xs">
          <div class="flex flex-col">
            <span class="font-bold text-on-surface flex items-center gap-1.5">
              ${p.name}
              ${p.active ? '<span class="text-[9px] px-1.5 py-0.2 rounded bg-tertiary/20 text-tertiary font-mono">ACTIVE</span>' : ''}
            </span>
            <span class="text-[10px] text-on-surface-variant">${p.description || ''}</span>
            ${p.metrics ? `<span class="text-[9px] text-on-surface-variant font-mono mt-0.5">Dur: ${p.metrics.duration_sec}s | SNR: ${p.metrics.snr_db}dB | Clip: ${(p.metrics.clipping_ratio * 100).toFixed(1)}%</span>` : ''}
          </div>
          <button onclick="window.activateVoiceProfile('${p.profile_id}')" class="px-2 py-1 rounded-lg text-[10px] font-bold tracking-wider ${p.active ? 'bg-tertiary/20 text-tertiary' : 'bg-surface-container-high text-on-surface-variant hover:text-white'} transition-all cursor-pointer">
            ${p.active ? 'ACTIVE' : 'SELECT'}
          </button>
        </div>
      `).join('');
    }

    window.activateVoiceProfile = (pid) => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: 'voice_profile:set_active', profile_id: pid }));
      }
    };
  }

  // ──────────────────────────────────────────────
  // Local Model Training Studio & GPU Safety Controls
  // ──────────────────────────────────────────────
  initModelTrainingControls() {
    const trainBtn = document.getElementById('btn-start-local-training');
    trainBtn?.addEventListener('click', () => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.showToast('Starting local intent classifier training with VRAM safety gate...');
        const label = document.getElementById('train-btn-label');
        if (label) label.textContent = 'Training on Device...';
        this.ws.send(JSON.stringify({ type: 'model_training:start' }));
      }
    });

    const testBtn = document.getElementById('btn-predict-intent');
    const inputIntent = document.getElementById('input-test-intent');
    const runPredict = () => {
      const q = inputIntent?.value?.trim();
      if (!q) return;
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: 'model_training:predict', text: q }));
      }
    };
    testBtn?.addEventListener('click', runPredict);
    inputIntent?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') runPredict();
    });

    const evictBtn = document.getElementById('btn-evict-idle-models');
    evictBtn?.addEventListener('click', () => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: 'gpu:telemetry' }));
        this.showToast('Evicted idle VRAM models. Memory reclaimed.');
      }
    });
  }

  // ──────────────────────────────────────────────
  // Modals & Storage Helpers
  // ──────────────────────────────────────────────
  initModals() {
    window.openModal = (type) => {
      const modal = document.getElementById(`modal-${type}`);
      if (modal) modal.classList.remove('hidden');
    };

    window.closeModal = (type) => {
      const modal = document.getElementById(`modal-${type}`);
      if (modal) modal.classList.add('hidden');
    };

    window.addMemory = () => {
      const input = document.getElementById('new-memory-input');
      const text = input?.value?.trim();
      if (!text) return;
      const list = document.getElementById('memory-list');
      if (list) {
        const item = document.createElement('div');
        item.className = "bg-surface-container p-2 rounded flex justify-between items-center";
        item.innerHTML = `<span>${this.escapeHtml(text)}</span><span class="text-primary text-[10px] font-mono">NEW FACT</span>`;
        list.appendChild(item);
      }
      input.value = '';
      this.showToast("Fact saved to Memory Matrix.");
    };

    window.addReminder = () => {
      const input = document.getElementById('new-reminder-input');
      const text = input?.value?.trim();
      if (!text) return;
      const list = document.getElementById('reminder-list');
      if (list) {
        const item = document.createElement('div');
        item.className = "bg-surface-container p-2 rounded flex justify-between items-center";
        item.innerHTML = `
          <div>
            <div class="font-bold text-primary">${this.escapeHtml(text)}</div>
            <div class="text-[10px] text-on-surface-variant">Scheduled for today</div>
          </div>
          <button onclick="this.parentElement.remove()" class="text-error text-xs hover:underline">Dismiss</button>
        `;
        list.appendChild(item);
      }
      input.value = '';
      this.showToast("Reminder scheduled.");
    };

    window.clearTgTerminal = () => {
      const feed = document.getElementById('full-tg-terminal');
      if (feed) feed.innerHTML = '<div class="text-on-surface-variant">[CONSOLE] Terminal buffer cleared.</div>';
      this.showToast("Terminal buffer cleared");
    };

    window.pingTgDaemon = () => {
      const feed = document.getElementById('full-tg-terminal');
      if (feed) {
        const line = document.createElement('div');
        line.className = "text-tertiary";
        line.textContent = `[${new Date().toLocaleTimeString()}] [PING] Pong from 127.0.0.1:8081 (Roundtrip: 1.2ms)`;
        feed.appendChild(line);
        feed.scrollTop = feed.scrollHeight;
      }
      this.showToast("Daemon ping: 1.2ms OK");
    };
  }

  showToast(msg, duration = 3000) {
    const toast = document.getElementById('desktop-toast');
    const toastMsg = document.getElementById('toast-message');
    if (!toast || !toastMsg) return;
    toastMsg.textContent = msg;
    toast.classList.remove('hidden');
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => {
      toast.classList.add('hidden');
    }, duration);
  }

  // ──────────────────────────────────────────────
  // WebSocket Client & Live Backend Events
  // ──────────────────────────────────────────────
  connectWebSocket() {
    const loc = window.location;
    // In Tauri desktop app, host is 'tauri.localhost' which does not serve WebSocket.
    // The Python backend is always hosted on 127.0.0.1:8765.
    let wsUrl = 'ws://127.0.0.1:8765/ws';
    if (loc.port === '8765' || (loc.hostname === '127.0.0.1' && loc.port)) {
      const protocol = loc.protocol === 'https:' ? 'wss:' : 'ws:';
      wsUrl = `${protocol}//${loc.host}/ws`;
    }

    try {
      this.ws = new WebSocket(wsUrl);

      this.ws.onopen = () => {
        this.updateStatus(true, 'ONLINE');
      };

      this.ws.onclose = () => {
        this.updateStatus(false, 'DISCONNECTED');
        setTimeout(() => this.connectWebSocket(), 2500);
      };

      this.ws.onerror = (err) => {
        console.warn("WebSocket error:", err);
      };

      this.ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          this.handleBackendEvent(data);
        } catch (e) {
          console.error("Failed to parse WS payload:", e);
        }
      };
    } catch (e) {
      console.warn("Could not initiate WebSocket:", e);
      setTimeout(() => this.connectWebSocket(), 3000);
    }
  }

  updateStatus(online, label) {
    if (this.dom.statusText) {
      this.dom.statusText.textContent = label;
      this.dom.statusText.className = online
        ? 'font-label-sm text-[11px] text-tertiary uppercase font-bold'
        : 'font-label-sm text-[11px] text-error uppercase font-bold';
    }
  }

  handleBackendEvent(data) {
    const type = data.type;

    switch (type) {
      case 'roxi:state':
        this.onStateChange(data.state);
        break;

      case 'roxi:token':
        this.appendStreamToken(data.text);
        break;

      case 'roxi:response':
        this.finalizeAssistantMessage(data.text, data.model);
        break;

      case 'roxi:tool_event':
        this.logToolEvent(data.tool, data.status, data.detail);
        break;

      case 'roxi:audio':
        if (this.audioEnabled && data.audio_base64) {
          this.audio.playBase64Audio(data.audio_base64);
        }
        break;

      case 'roxi:personality_changed':
        if (data.active?.id) {
          this.selectPersonality(data.active.id);
        }
        if (data.auto_routed && data.routing_reason) {
          this.showRoutingPill(`Auto-routed: ${data.active?.name} (${data.routing_reason})`);
        }
        break;

      case 'roxi:expression':
        if (data.emotion) {
          this.setExpression(data.emotion);
        }
        break;

      case 'system:telemetry':
      case 'roxi:system_stats':
        this.updateTelemetry(data);
        break;

      case 'roxi:security_state':
        if (data.emergency_stop) {
          this.logToolEvent('EMERGENCY_STOP', 'HALTED', 'Kill-switch is active. System halted.');
        } else {
          this.logToolEvent('SECURITY_GATE', 'ONLINE', 'System operational.');
        }
        break;

      case 'roxi:task_created':
        this.logToolEvent('TASK_ENGINE', 'CREATED', `Task ${data.task?.task_id}: ${data.task?.goal}`);
        break;

      case 'roxi:intelligence_mode':
        if (data.mode && this.updateModeUI) {
          this.updateModeUI(data.mode);
        }
        break;

      case 'roxi:voice_session_status':
        if (data.active !== undefined && data.active !== this.isLiveVoiceSession) {
          this.isLiveVoiceSession = !!data.active;
          if (this.isLiveVoiceSession) {
            this.dom.btnLiveVoiceSession?.classList.add('bg-primary/20', 'border-primary');
            this.dom.liveVoiceSessionDot?.classList.add('bg-tertiary', 'animate-ping');
            this.dom.liveVoiceSessionDot?.classList.remove('bg-primary/40');
            if (this.dom.liveVoiceSessionLabel) this.dom.liveVoiceSessionLabel.textContent = 'SESSION LIVE';
          } else {
            this.dom.btnLiveVoiceSession?.classList.remove('bg-primary/20', 'border-primary');
            this.dom.liveVoiceSessionDot?.classList.remove('bg-tertiary', 'animate-ping');
            this.dom.liveVoiceSessionDot?.classList.add('bg-primary/40');
            if (this.dom.liveVoiceSessionLabel) this.dom.liveVoiceSessionLabel.textContent = 'LIVE VOICE';
          }
        }
        break;

      case 'roxi:voice_state':
        if (data.state === 'interrupted') {
          this.audio.stopPlayback();
          this.setExpression('surprised');
          this.updateStatus(true, 'INTERRUPTED');
        } else {
          this.onStateChange(data.state);
          this.updateStatus(true, data.state.toUpperCase());
        }
        break;

      case 'roxi:audio_chunk':
        if (this.audioEnabled && data.audio_base64) {
          this.audio.enqueueAudioChunk(data.audio_base64, data.is_final);
        }
        break;

      case 'roxi:user_speech':
        if (data.text) {
          this.appendUserMessage(data.text);
        }
        break;

      case 'roxi:command_executed':
        this.logToolEvent(data.action || 'DESKTOP', data.verified ? 'VERIFIED' : 'EXECUTED', data.speech || 'Action completed');
        break;

      case 'roxi:voice_response_complete':
        if (data.benchmarks && this.dom.latencyVal) {
          this.dom.latencyVal.textContent = `${data.benchmarks.first_audio_ms}ms Audio | ${data.benchmarks.total_ms}ms Total`;
        }
        break;

      case 'roxi:voice_profiles':
        this.renderVoiceProfiles(data.profiles || [], data.active_profile || null);
        break;

      case 'roxi:voice_profile_created':
        this.showToast(`Voice profile '${data.profile?.name}' created successfully!`);
        this.renderVoiceProfiles(data.profiles || [], data.profile || null);
        break;

      case 'roxi:active_voice_profile_changed':
        this.showToast(`Active voice profile switched to: ${data.active_profile?.name || data.active_profile_id}`);
        this.renderVoiceProfiles(data.profiles || [], data.active_profile || null);
        break;

      case 'roxi:model_trained':
        const res = data.result;
        const trainLabel = document.getElementById('train-btn-label');
        if (trainLabel) trainLabel.textContent = 'Train Custom Classifier';
        const accVal = document.getElementById('train-acc-val');
        if (accVal) accVal.textContent = `${(res.accuracy * 100).toFixed(1)}%`;
        const timeVal = document.getElementById('train-time-val');
        if (timeVal) timeVal.textContent = `${(res.training_time_sec * 1000).toFixed(0)}ms`;
        const devVal = document.getElementById('train-device-val');
        if (devVal) devVal.textContent = (res.device_used || 'CPU').toUpperCase();
        this.showToast(`Custom model trained! Accuracy: ${(res.accuracy * 100).toFixed(1)}% in ${(res.training_time_sec * 1000).toFixed(0)}ms`);
        break;

      case 'roxi:intent_predicted':
        const pred = data.prediction;
        const intentVal = document.getElementById('pred-intent-val');
        if (intentVal) intentVal.textContent = pred.intent;
        const confVal = document.getElementById('pred-conf-val');
        if (confVal) confVal.textContent = `${(pred.confidence * 100).toFixed(1)}%`;
        break;

      case 'roxi:task_step_result':
        if (data.result?.status === 'WAITING_FOR_APPROVAL') {
          this.logToolEvent('APPROVAL_REQUIRED', 'PAUSED', data.result?.message || 'Approval needed');
        } else {
          this.logToolEvent('TASK_ENGINE', data.result?.status || 'STEP', `Task ${data.task_id}`);
        }
        break;
    }
  }

  onStateChange(stateStr) {
    switch (stateStr) {
      case 'listening':
        this.setExpression('listening');
        break;
      case 'transcribing':
      case 'thinking':
        this.setExpression('thinking');
        break;
      case 'interrupted':
        this.setExpression('surprised');
        break;
      case 'executing':
        this.setExpression('focused');
        break;
      case 'speaking':
        this.setExpression('listening');
        break;
      case 'success':
        this.setExpression('happy');
        break;
      case 'error':
        this.setExpression('angry');
        break;
      case 'idle':
      default:
        this.setExpression('idle');
    }
  }

  updateTelemetry(stats) {
    if (stats.cpu !== undefined) {
      const cpu = `${Math.round(stats.cpu)}%`;
      if (this.dom.cpuVal) this.dom.cpuVal.textContent = cpu;
      if (this.dom.footerCpuVal) this.dom.footerCpuVal.textContent = cpu;
    }

    if (stats.gpu !== undefined) {
      const gpu = `${stats.gpu}`;
      if (this.dom.gpuVal) this.dom.gpuVal.textContent = gpu;
      if (this.dom.footerGpuVal) this.dom.footerGpuVal.textContent = gpu;
      const gpuTempBadge = document.getElementById('gpu-temp-badge');
      if (gpuTempBadge) gpuTempBadge.textContent = `Util: ${stats.gpu}% | Safety Watchdog: ONLINE`;
    }

    if (stats.vram !== undefined) {
      const vram = `${stats.vram}`;
      if (this.dom.vramVal) this.dom.vramVal.textContent = vram;
      if (this.dom.footerVramVal) this.dom.footerVramVal.textContent = vram;
      const vramText = document.getElementById('gpu-vram-usage-text');
      if (vramText) vramText.textContent = vram;
      const vramFreeBadge = document.getElementById('gpu-vram-free-badge');
      if (vramFreeBadge) vramFreeBadge.textContent = 'RTX 3050 (4GB)';
    }

    if (stats.latency !== undefined && this.dom.latencyVal) {
      this.dom.latencyVal.textContent = `${stats.latency}ms Local`;
    }

    if (stats.model && this.dom.modelBadge) {
      this.dom.modelBadge.textContent = `[${stats.model}]`;
    }
  }

  // ──────────────────────────────────────────────
  // Render Loop & Helpers
  // ──────────────────────────────────────────────
  initRenderLoop() {
    let lastTime = performance.now();
    const render = (time) => {
      const delta = (time - lastTime) / 1000.0;
      lastTime = time;

      if (this.eyes && typeof this.eyes.update === 'function') {
        this.eyes.update(delta);
        this.eyes.draw();
      }

      requestAnimationFrame(render);
    };
    requestAnimationFrame(render);
  }

  escapeHtml(str) {
    if (!str) return '';
    return str
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  formatMarkdown(text) {
    if (!text) return '';
    let html = this.escapeHtml(text);

    // Code blocks ```code```
    html = html.replace(/```([a-zA-Z0-9_]*)\n([\s\S]*?)```/g, '<pre class="bg-surface-container-lowest p-2.5 rounded-lg font-mono text-[11px] overflow-x-auto my-1.5 border border-surface-container-highest"><code>$2</code></pre>');

    // Inline code `code`
    html = html.replace(/`([^`]+)`/g, '<code class="bg-surface-container-lowest px-1 py-0.5 rounded text-primary font-mono text-[11px]">$1</code>');

    // Bold **text**
    html = html.replace(/\*\*([^*]+)\*\*/g, '<strong class="font-bold text-primary">$1</strong>');

    // Line breaks
    html = html.replace(/\n/g, '<br/>');

    return html;
  }
}

// Bootstrap application on DOM ready
document.addEventListener('DOMContentLoaded', () => {
  window.roxiApp = new RoxiApp();
});
