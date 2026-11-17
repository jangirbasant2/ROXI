/**
 * ROXI Minimal Robotic Display Eyes AI Engine
 * Inspired by desktop companion robots (Looi, Eilik, Vani, Cozmo, Vector).
 * 
 * Design Concept:
 * - A minimal black digital display containing two large, luminous, expressive digital eyes.
 * - No human facial features, no realistic eyes, no mouth, no body. The display is ROXI's face.
 * - Procedural vector rendering with smooth shape deformation, blinking, and gaze tracking.
 * - 18 Distinct expressive emotions with smooth tweened morphing.
 * - 4 Personality profiles with signature palettes and behaviors (Rex, Aria, Eva, Victor).
 * - Real-time audio reactivity, natural Poisson blinking, and ambient micro-dynamics.
 */

export const ROBOTIC_EMOTIONS = {
  NORMAL: 'normal',
  IDLE: 'idle',           // Alias for normal (tested in test_robotic_eyes.py)
  HAPPY: 'happy',
  EXCITED: 'excited',
  SAD: 'sad',
  ANGRY: 'angry',
  CONFUSED: 'confused',
  CURIOUS: 'curious',
  SURPRISED: 'surprised',
  SLEEPY: 'sleepy',
  BORED: 'bored',
  SARCASTIC: 'sarcastic',
  THINKING: 'thinking',
  LISTENING: 'listening',
  SPEAKING: 'speaking',
  FOCUSED: 'focused',
  EXECUTING: 'executing',
  LOVING: 'loving',
  EMBARRASSED: 'embarrassed',
  PLAYFUL: 'playful',
  SUCCESS: 'success',
  ERROR: 'error',
  // Backwards compatibility aliases
  AMUSED: 'playful',
  ANNOYED: 'bored',
  EMPATHETIC: 'loving',
  SUSPICIOUS: 'focused',
};

export const EYE_SHAPES = {
  ROUNDED_RECT: 'rounded-rect',
  OVAL: 'oval',
  CIRCLE: 'circle',
  CURVED: 'curved',
};

export class RoxiEyes {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d', { alpha: true });

    // Active Personality & Emotion
    this.activePersonality = 'rex';
    this.currentEmotion = ROBOTIC_EMOTIONS.NORMAL;
    this.targetEmotion = ROBOTIC_EMOTIONS.NORMAL;

    // Assistant State: 0: IDLE, 1: LISTENING, 2: THINKING, 3: SPEAKING, 4: EXECUTING, 5: SUCCESS, 6: ERROR
    this.state = 0;

    // Viewport Metrics
    this.width = canvas.width || 800;
    this.height = canvas.height || 600;
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);

    // Customizable Settings (Persisted in localStorage)
    this.settings = {
      enabled: true,
      eyeScale: 1.0,           // 0.7 to 1.5
      eyeShape: EYE_SHAPES.ROUNDED_RECT, // 'rounded-rect' | 'oval' | 'circle' | 'curved'
      glowIntensity: 1.0,      // 0.2 to 2.0
      animationSpeed: 1.0,     // 0.5 to 1.5
      blinkingFrequency: 1.0,  // 0.5 (slow) to 1.8 (fast)
      expressionIntensity: 1.0,// 0.5 to 1.5
      customColor: null,       // null = auto from active personality
    };

    // Personality Styling & Dynamic Profiles
    this.personalityStyles = {
      rex: {
        id: 'rex',
        name: 'Rex',
        primary: '#00D4FF',     // Electric Blue
        secondary: '#0099FF',
        core: '#E0F2FE',
        glow: 'rgba(0, 212, 255, 0.65)',
        blinkMin: 2.0,
        blinkMax: 4.2,
        blinkDuration: 130,     // Snappy, witty blinks
        saccadeInterval: 1.8,
        damping: 0.14,
        defaultEmotion: ROBOTIC_EMOTIONS.SARCASTIC,
      },
      aria: {
        id: 'aria',
        name: 'Aria',
        primary: '#38BDF8',     // Soft Cyan
        secondary: '#0284C7',
        core: '#F0F9FF',
        glow: 'rgba(56, 189, 248, 0.55)',
        blinkMin: 3.5,
        blinkMax: 6.0,
        blinkDuration: 240,     // Calm, serene blinks
        saccadeInterval: 3.2,
        damping: 0.08,
        defaultEmotion: ROBOTIC_EMOTIONS.FOCUSED,
      },
      eva: {
        id: 'eva',
        name: 'Eva',
        primary: '#C084FC',     // Lavender / Soft Purple
        secondary: '#A855F7',
        core: '#FAF5FF',
        glow: 'rgba(192, 132, 252, 0.60)',
        blinkMin: 2.6,
        blinkMax: 5.0,
        blinkDuration: 200,     // Gentle, warm blinks
        saccadeInterval: 2.4,
        damping: 0.10,
        defaultEmotion: ROBOTIC_EMOTIONS.LOVING,
      },
      victor: {
        id: 'victor',
        name: 'Victor',
        primary: '#2563EB',     // Deep Executive Blue
        secondary: '#1D4ED8',
        core: '#FFFFFF',
        accent: '#CBD5E1',     // Silver highlight
        glow: 'rgba(37, 99, 235, 0.55)',
        blinkMin: 4.0,
        blinkMax: 7.0,
        blinkDuration: 170,     // Controlled, deliberate blinks
        saccadeInterval: 3.6,
        damping: 0.12,
        defaultEmotion: ROBOTIC_EMOTIONS.FOCUSED,
      },
    };

    // State Matrices: Left Eye and Right Eye
    this.current = this.createDefaultEyeState();
    this.target = this.createDefaultEyeState();

    // Time & Animation
    this.time = 0;
    this.lastFrameTime = performance.now();

    // Natural Poisson Blinking
    this.isBlinking = false;
    this.blinkProgress = 0; // 0 (open) -> 1 (closed) -> 0
    this.nextBlinkTime = performance.now() + 2500;
    this.blinkStartTime = 0;

    // Gaze Tracking & Saccades
    this.mouseX = 0;
    this.mouseY = 0;
    this.gazeX = 0;
    this.gazeY = 0;
    this.saccadeX = 0;
    this.saccadeY = 0;
    this.nextSaccadeTime = performance.now() + 1500;

    // Audio Reactivity
    this.audioSource = null;
    this.audioVolume = 0;

    // Scanline & Execution Beam (for executing state)
    this.scanlineY = 0;

    // Load persisted settings
    this.loadSettings();

    // Event Listeners & Initial Layout
    this.initEvents();
    this.resize();
    this.setEmotion(ROBOTIC_EMOTIONS.NORMAL);
  }

  createDefaultEyeState() {
    return {
      left: {
        widthScale: 1.0,
        heightScale: 1.0,
        offsetX: 0.0,
        offsetY: 0.0,
        rotation: 0.0,
        slant: 0.0,          // Inward/outward top angle cut (-0.5 to 0.5)
        curve: 0.0,          // Upward crescent curve (-1 to 1, >0 is happy smile)
        openness: 1.0,       // 1.0 = open, 0.05 = closed blink slit
        shapeOverride: null, // null | 'crescent' | 'heart' | 'circle'
        brightness: 1.0,
      },
      right: {
        widthScale: 1.0,
        heightScale: 1.0,
        offsetX: 0.0,
        offsetY: 0.0,
        rotation: 0.0,
        slant: 0.0,
        curve: 0.0,
        openness: 1.0,
        shapeOverride: null,
        brightness: 1.0,
      },
      glowBoost: 1.0,
      colorOverride: null,
      showBlush: false,
      blushOpacity: 0.0,
      showScanline: false,
      bounceY: 0.0,
    };
  }

  initEvents() {
    window.addEventListener('resize', () => this.resize());

    window.addEventListener('mousemove', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      this.mouseX = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
      this.mouseY = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
    });
  }

  loadSettings() {
    try {
      const saved = localStorage.getItem('roxi_robot_display_settings');
      if (saved) {
        const parsed = JSON.parse(saved);
        Object.assign(this.settings, parsed);
      }
    } catch (_) {}
  }

  saveSettings() {
    try {
      localStorage.setItem('roxi_robot_display_settings', JSON.stringify(this.settings));
    } catch (_) {}
  }

  resize() {
    const parent = this.canvas.parentElement || document.body;
    const rect = parent.getBoundingClientRect();
    this.width = rect.width || 720;
    this.height = rect.height || 420;

    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = Math.floor(this.width * this.dpr);
    this.canvas.height = Math.floor(this.height * this.dpr);
    this.canvas.style.width = `${this.width}px`;
    this.canvas.style.height = `${this.height}px`;

    this.ctx.setTransform(1, 0, 0, 1, 0, 0);
    this.ctx.scale(this.dpr, this.dpr);
  }

  setAudioSource(audio) {
    this.audioSource = audio;
  }

  loadPersonality(pid) {
    const cleanId = (pid || 'rex').toLowerCase().trim();
    if (this.personalityStyles[cleanId]) {
      this.activePersonality = cleanId;
      this.scheduleNextBlink();
      if (this.state === 0) {
        this.setEmotion(ROBOTIC_EMOTIONS.NORMAL);
      }
    }
  }

  setState(stateId) {
    this.state = Number(stateId) || 0;

    switch (this.state) {
      case 1: // LISTENING
        this.setEmotion(ROBOTIC_EMOTIONS.LISTENING);
        break;
      case 2: // THINKING
        this.setEmotion(ROBOTIC_EMOTIONS.THINKING);
        break;
      case 3: // SPEAKING
        this.setEmotion(ROBOTIC_EMOTIONS.SPEAKING);
        break;
      case 4: // EXECUTING
        this.setEmotion(ROBOTIC_EMOTIONS.EXECUTING);
        break;
      case 5: // SUCCESS
        this.setEmotion(ROBOTIC_EMOTIONS.SUCCESS);
        break;
      case 6: // ERROR
        this.setEmotion(ROBOTIC_EMOTIONS.ERROR);
        break;
      case 0: // IDLE
      default:
        this.setEmotion(ROBOTIC_EMOTIONS.NORMAL);
        break;
    }
  }

  /**
   * Set one of the 18 robot display expressions.
   */
  setEmotion(emotionName) {
    const raw = (emotionName || ROBOTIC_EMOTIONS.NORMAL).toLowerCase().trim();
    this.targetEmotion = (raw === 'idle') ? ROBOTIC_EMOTIONS.NORMAL : raw;
    this.currentEmotion = this.targetEmotion;

    const t = this.createDefaultEyeState();
    const intensity = this.settings.expressionIntensity || 1.0;

    switch (this.targetEmotion) {
      case ROBOTIC_EMOTIONS.NORMAL:
      case 'idle':
        // Personality-specific baseline resting eye
        if (this.activePersonality === 'rex') {
          // Subtle sarcastic smirk
          t.left.slant = -0.06 * intensity;
          t.right.slant = 0.12 * intensity;
          t.right.curve = 0.15 * intensity;
        } else if (this.activePersonality === 'aria') {
          // Serene, intelligent calm
          t.left.heightScale = 0.95;
          t.right.heightScale = 0.95;
        } else if (this.activePersonality === 'eva') {
          // Warm open gaze
          t.left.curve = 0.18 * intensity;
          t.right.curve = 0.18 * intensity;
          t.glowBoost = 1.15;
        } else if (this.activePersonality === 'victor') {
          // Confident, razor-focused composure
          t.left.heightScale = 0.90;
          t.right.heightScale = 0.90;
          t.left.slant = 0.08 * intensity;
          t.right.slant = -0.08 * intensity;
        }
        break;

      case ROBOTIC_EMOTIONS.HAPPY:
        // Upward curved crescents (⌒ ⌒) like Eilik / Looi!
        t.left.shapeOverride = 'crescent';
        t.right.shapeOverride = 'crescent';
        t.left.curve = 0.95 * intensity;
        t.right.curve = 0.95 * intensity;
        t.left.heightScale = 0.78;
        t.right.heightScale = 0.78;
        t.glowBoost = 1.35;
        break;

      case ROBOTIC_EMOTIONS.EXCITED:
        // Wide energetic eyes bouncing joyfully
        t.left.widthScale = 1.15 * intensity;
        t.left.heightScale = 1.18 * intensity;
        t.right.widthScale = 1.15 * intensity;
        t.right.heightScale = 1.18 * intensity;
        t.left.curve = 0.35 * intensity;
        t.right.curve = 0.35 * intensity;
        t.glowBoost = 1.5;
        t.bounceY = -12;
        break;

      case ROBOTIC_EMOTIONS.SAD:
        // Drooping smaller eyes slanting downwards (\ /)
        t.left.heightScale = 0.72;
        t.right.heightScale = 0.72;
        t.left.slant = 0.28 * intensity;   // Droop down-out
        t.right.slant = -0.28 * intensity;
        t.left.offsetY = 14 * intensity;
        t.right.offsetY = 14 * intensity;
        t.glowBoost = 0.65;
        break;

      case ROBOTIC_EMOTIONS.ANGRY:
        // Sharp inward angled cuts (> <), intense glow
        t.left.slant = -0.42 * intensity;  // Inward steep V
        t.right.slant = 0.42 * intensity;
        t.left.heightScale = 0.78;
        t.right.heightScale = 0.78;
        t.glowBoost = 1.5;
        t.colorOverride = '#EF4444'; // Red alert flare
        break;

      case ROBOTIC_EMOTIONS.CONFUSED:
        // Asymmetric: one eye wide, one tilted squint (o _ -)
        t.left.widthScale = 1.12;
        t.left.heightScale = 1.12;
        t.left.slant = -0.15 * intensity;
        t.right.heightScale = 0.48;
        t.right.slant = 0.25 * intensity;
        t.left.offsetX = -8;
        t.right.offsetX = -8;
        break;

      case ROBOTIC_EMOTIONS.CURIOUS:
        // Tilted sideways, one eye slightly larger (112%), inquisitive
        t.left.rotation = 0.10 * intensity;
        t.right.rotation = 0.10 * intensity;
        t.left.widthScale = 1.12;
        t.left.heightScale = 1.14;
        t.right.heightScale = 0.94;
        t.left.offsetY = -10;
        t.right.offsetY = -6;
        t.glowBoost = 1.2;
        break;

      case ROBOTIC_EMOTIONS.SURPRISED:
        // Huge wide open eyes (O O)
        t.left.widthScale = 1.25 * intensity;
        t.left.heightScale = 1.28 * intensity;
        t.right.widthScale = 1.25 * intensity;
        t.right.heightScale = 1.28 * intensity;
        t.glowBoost = 1.6;
        break;

      case ROBOTIC_EMOTIONS.SLEEPY:
        // Half-closed droopy horizontal capsules, calm breathing
        t.left.heightScale = 0.28 * intensity;
        t.right.heightScale = 0.28 * intensity;
        t.left.offsetY = 10;
        t.right.offsetY = 10;
        t.glowBoost = 0.60;
        break;

      case ROBOTIC_EMOTIONS.BORED:
        // Flat top edge, lazy eyes looking sideways
        t.left.heightScale = 0.48 * intensity;
        t.right.heightScale = 0.48 * intensity;
        t.left.offsetX = 28 * intensity;
        t.right.offsetX = 28 * intensity;
        t.glowBoost = 0.70;
        break;

      case ROBOTIC_EMOTIONS.SARCASTIC:
        // Rex signature: One eye smirk slit, other eye raised with eye roll
        t.left.heightScale = 0.35 * intensity;
        t.left.slant = 0.18 * intensity;
        t.right.heightScale = 0.92;
        t.right.slant = -0.12 * intensity;
        t.left.offsetX = 25 * intensity;
        t.left.offsetY = -14 * intensity;
        t.right.offsetX = 25 * intensity;
        t.right.offsetY = -14 * intensity;
        t.glowBoost = 1.2;
        break;

      case ROBOTIC_EMOTIONS.THINKING:
        // Eyes drift upward-sideways with subtle scanning pulse
        t.left.heightScale = 0.78 * intensity;
        t.right.heightScale = 0.78 * intensity;
        t.left.slant = -0.14 * intensity;
        t.right.slant = 0.14 * intensity;
        t.left.offsetX = 26 * intensity;
        t.left.offsetY = -24 * intensity;
        t.right.offsetX = 26 * intensity;
        t.right.offsetY = -24 * intensity;
        t.glowBoost = 1.0;
        break;

      case ROBOTIC_EMOTIONS.LISTENING:
        // Attentive wide forward eyes with listening pulse
        t.left.widthScale = 1.10;
        t.left.heightScale = 1.08;
        t.right.widthScale = 1.10;
        t.right.heightScale = 1.08;
        t.glowBoost = 1.35;
        break;

      case ROBOTIC_EMOTIONS.SPEAKING:
        // Active speech aperture
        t.left.heightScale = 1.02;
        t.right.heightScale = 1.02;
        t.glowBoost = 1.30;
        if (this.activePersonality === 'rex') {
          t.left.slant = -0.08 * intensity;
          t.right.slant = 0.12 * intensity;
        } else if (this.activePersonality === 'eva') {
          t.left.curve = 0.35 * intensity;
          t.right.curve = 0.35 * intensity;
        }
        break;

      case ROBOTIC_EMOTIONS.FOCUSED:
        // Sharp, concentrated horizontal letterbox slit eyes
        t.left.heightScale = 0.44 * intensity;
        t.right.heightScale = 0.44 * intensity;
        t.left.slant = -0.06 * intensity;
        t.right.slant = 0.06 * intensity;
        t.glowBoost = 1.25;
        break;

      case ROBOTIC_EMOTIONS.EXECUTING:
        // Concentrated eyes with cybernetic scanline sweep
        t.left.heightScale = 0.50 * intensity;
        t.right.heightScale = 0.50 * intensity;
        t.showScanline = true;
        t.glowBoost = 1.35;
        break;

      case ROBOTIC_EMOTIONS.LOVING:
        // Heart-shaped eyes or soft curved crescents with rosy blush!
        t.left.shapeOverride = 'heart';
        t.right.shapeOverride = 'heart';
        t.left.curve = 0.85 * intensity;
        t.right.curve = 0.85 * intensity;
        t.showBlush = true;
        t.blushOpacity = 0.95;
        t.colorOverride = '#F43F5E'; // Loving Rose Pink
        t.glowBoost = 1.45;
        break;

      case ROBOTIC_EMOTIONS.EMBARRASSED:
        // Shyly looking down-inward with glowing digital blush patches!
        t.left.heightScale = 0.68 * intensity;
        t.right.heightScale = 0.68 * intensity;
        t.left.slant = 0.18 * intensity;
        t.right.slant = -0.18 * intensity;
        t.left.offsetX = 8 * intensity;
        t.left.offsetY = 16 * intensity;
        t.right.offsetX = -8 * intensity;
        t.right.offsetY = 16 * intensity;
        t.showBlush = true;
        t.blushOpacity = 0.90;
        t.glowBoost = 1.2;
        break;

      case ROBOTIC_EMOTIONS.PLAYFUL:
        // Winking eye: Left eye crescent smile, Right eye playful wink slit
        t.left.shapeOverride = 'crescent';
        t.left.curve = 0.95 * intensity;
        t.left.heightScale = 0.80;
        t.right.heightScale = 0.18; // Winking slit
        t.right.widthScale = 1.05;
        t.right.offsetY = 4;
        t.left.rotation = 0.08 * intensity;
        t.right.rotation = 0.08 * intensity;
        t.glowBoost = 1.3;
        break;

      case ROBOTIC_EMOTIONS.SUCCESS:
        // Bright emerald celebratory illumination with happy crescents
        t.left.shapeOverride = 'crescent';
        t.right.shapeOverride = 'crescent';
        t.left.curve = 0.90 * intensity;
        t.right.curve = 0.90 * intensity;
        t.colorOverride = '#10B981'; // Emerald Green
        t.glowBoost = 1.7;
        t.bounceY = -8;
        break;

      case ROBOTIC_EMOTIONS.ERROR:
        // Sharp warning expression with amber/red accents
        t.left.slant = -0.35 * intensity;
        t.right.slant = 0.35 * intensity;
        t.left.heightScale = 0.58 * intensity;
        t.right.heightScale = 0.58 * intensity;
        t.colorOverride = '#F59E0B'; // Amber Warning
        t.glowBoost = 1.6;
        break;
    }

    this.target = t;
  }

  scheduleNextBlink() {
    const style = this.personalityStyles[this.activePersonality] || this.personalityStyles.rex;
    const freqMult = 1.0 / (this.settings.blinkingFrequency || 1.0);
    const minMs = (style.blinkMin || 2.5) * 1000 * freqMult;
    const maxMs = (style.blinkMax || 5.0) * 1000 * freqMult;
    const delta = minMs + Math.random() * (maxMs - minMs);
    this.nextBlinkTime = performance.now() + delta;
  }

  triggerBlink() {
    this.isBlinking = true;
    this.blinkStartTime = performance.now();
    this.blinkProgress = 0;
  }

  update(delta) {
    if (!this.settings.enabled) return;

    const now = performance.now();
    const style = this.personalityStyles[this.activePersonality] || this.personalityStyles.rex;
    const dt = Math.min(delta, 0.1) * (this.settings.animationSpeed || 1.0);
    this.time += dt;

    // 1. Web Audio Frequency Analysis
    let audioAmp = 0;
    if (this.audioSource && this.audioSource.analyser) {
      try {
        const dataArray = new Uint8Array(this.audioSource.analyser.frequencyBinCount);
        this.audioSource.analyser.getByteFrequencyData(dataArray);
        let sum = 0;
        const count = Math.min(24, dataArray.length);
        for (let i = 2; i < count; i++) {
          sum += dataArray[i];
        }
        audioAmp = (sum / (count - 2)) / 255;
      } catch (_) {}
    }
    this.audioVolume += (audioAmp - this.audioVolume) * 0.3;

    // 2. Autonomous Saccades (Living gaze drift)
    if (now >= this.nextSaccadeTime) {
      if (this.currentEmotion === ROBOTIC_EMOTIONS.NORMAL || this.currentEmotion === ROBOTIC_EMOTIONS.LISTENING) {
        const angle = Math.random() * Math.PI * 2;
        const dist = Math.random() * 22;
        this.saccadeX = Math.cos(angle) * dist;
        this.saccadeY = Math.sin(angle) * dist * 0.6;
      } else {
        this.saccadeX = 0;
        this.saccadeY = 0;
      }
      const sInterval = (style.saccadeInterval || 2.0) * 1000;
      this.nextSaccadeTime = now + sInterval * (0.6 + Math.random() * 0.8);
    }

    // Smooth Cursor + Saccade Gaze Damping
    const targetGazeX = this.mouseX * 28 + this.saccadeX;
    const targetGazeY = this.mouseY * 22 + this.saccadeY;
    const damping = style.damping || 0.1;
    this.gazeX += (targetGazeX - this.gazeX) * damping;
    this.gazeY += (targetGazeY - this.gazeY) * damping;

    // 3. Scanline Animation (Executing state)
    this.scanlineY = (this.scanlineY + dt * 180) % (this.height * 0.85);

    // 4. Natural Blinking Animation
    if (!this.isBlinking && now >= this.nextBlinkTime) {
      this.triggerBlink();
    }

    if (this.isBlinking) {
      const bDuration = style.blinkDuration || 160;
      const progress = (now - this.blinkStartTime) / bDuration;
      if (progress >= 1.0) {
        this.isBlinking = false;
        this.blinkProgress = 0;
        this.scheduleNextBlink();
        if (Math.random() < 0.15) {
          // Double blink
          this.nextBlinkTime = now + 90;
        }
      } else {
        // Sine wave squash: 0 -> 1 -> 0
        this.blinkProgress = Math.sin(progress * Math.PI);
      }
    }

    // 5. Interpolate (Lerp) Eye State toward Target
    const lerpRate = 1.0 - Math.pow(0.001, dt);
    const interpProps = (cur, tgt) => {
      for (const k in tgt) {
        if (typeof tgt[k] === 'number') {
          cur[k] += (tgt[k] - cur[k]) * lerpRate;
        } else {
          cur[k] = tgt[k];
        }
      }
    };
    interpProps(this.current.left, this.target.left);
    interpProps(this.current.right, this.target.right);
    this.current.glowBoost += (this.target.glowBoost - this.current.glowBoost) * lerpRate;
    this.current.blushOpacity += (this.target.blushOpacity - this.current.blushOpacity) * lerpRate;
    this.current.bounceY += (this.target.bounceY - this.current.bounceY) * lerpRate;
    this.current.colorOverride = this.target.colorOverride;
    this.current.showBlush = this.target.showBlush;
    this.current.showScanline = this.target.showScanline;
  }

  render() {
    if (!this.settings.enabled) return;

    const ctx = this.ctx;
    ctx.clearRect(0, 0, this.width, this.height);

    const style = this.personalityStyles[this.activePersonality] || this.personalityStyles.rex;
    const baseColor = this.settings.customColor || this.current.colorOverride || style.primary;
    const secColor = style.secondary;
    const coreColor = style.core;

    // Display Center
    const cx = this.width * 0.5;
    const cy = this.height * 0.5;

    // Geometry Metrics
    const scale = this.settings.eyeScale || 1.0;
    const baseEyeW = 125 * scale;
    const baseEyeH = 175 * scale;
    const eyeSpacing = 68 * scale;

    // Breathing & Audio Bounce
    const breathe = Math.sin(this.time * 2.2) * 2.8 * scale;
    const audioBounce = this.audioVolume * 22 * scale;
    const speakingFlutter = (this.state === 3) ? Math.sin(this.time * 16) * 5 * scale : 0;

    const leftX = cx - (baseEyeW * 0.5 + eyeSpacing * 0.5) + this.gazeX + this.current.left.offsetX;
    const rightX = cx + (baseEyeW * 0.5 + eyeSpacing * 0.5) + this.gazeX + this.current.right.offsetX;
    const eyeY = cy + breathe + this.gazeY + this.current.bounceY;

    // ──────────────────────────────────────────────
    // 1. Digital Display Visor Screen Glow (OLED Bloom)
    // ──────────────────────────────────────────────
    this.renderDisplayGlow(ctx, cx, cy, baseEyeW * 3.2, baseColor);

    // ──────────────────────────────────────────────
    // 2. Rosy Digital LED Blush Patches (Loving / Embarrassed)
    // ──────────────────────────────────────────────
    if (this.current.showBlush && this.current.blushOpacity > 0.05) {
      this.renderBlush(ctx, leftX, eyeY + baseEyeH * 0.62, 34 * scale, 14 * scale, this.current.blushOpacity);
      this.renderBlush(ctx, rightX, eyeY + baseEyeH * 0.62, 34 * scale, 14 * scale, this.current.blushOpacity);
    }

    // ──────────────────────────────────────────────
    // 3. Render Left and Right Luminous Digital Eyes
    // ──────────────────────────────────────────────
    this.renderSingleEye(
      ctx,
      leftX,
      eyeY + this.current.left.offsetY,
      baseEyeW * this.current.left.widthScale,
      (baseEyeH * this.current.left.heightScale + audioBounce + speakingFlutter),
      this.current.left,
      baseColor,
      secColor,
      coreColor,
      false
    );

    this.renderSingleEye(
      ctx,
      rightX,
      eyeY + this.current.right.offsetY,
      baseEyeW * this.current.right.widthScale,
      (baseEyeH * this.current.right.heightScale + audioBounce + speakingFlutter),
      this.current.right,
      baseColor,
      secColor,
      coreColor,
      true
    );

    // ──────────────────────────────────────────────
    // 4. Cybernetic Scanline (Executing state)
    // ──────────────────────────────────────────────
    if (this.current.showScanline) {
      this.renderScanline(ctx, baseColor);
    }
  }

  renderDisplayGlow(ctx, cx, cy, radius, color) {
    ctx.save();
    const glowMult = (this.settings.glowIntensity || 1.0) * (this.current.glowBoost + this.audioVolume * 0.5);
    if (glowMult <= 0.02) {
      ctx.restore();
      return;
    }

    const radGrad = ctx.createRadialGradient(cx, cy, 10, cx, cy, radius);
    radGrad.addColorStop(0, color.replace(')', ', 0.22)').replace('rgb', 'rgba'));
    radGrad.addColorStop(0.5, color.replace(')', ', 0.07)').replace('rgb', 'rgba'));
    radGrad.addColorStop(1, 'rgba(0, 0, 0, 0)');

    ctx.fillStyle = radGrad;
    ctx.fillRect(cx - radius, cy - radius, radius * 2, radius * 2);
    ctx.restore();
  }

  renderBlush(ctx, x, y, rx, ry, opacity) {
    ctx.save();
    ctx.globalAlpha = Math.min(1.0, opacity);
    const grad = ctx.createRadialGradient(x, y, 2, x, y, rx);
    grad.addColorStop(0.0, 'rgba(255, 105, 180, 0.75)');
    grad.addColorStop(0.6, 'rgba(255, 105, 180, 0.35)');
    grad.addColorStop(1.0, 'rgba(255, 105, 180, 0)');

    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  renderSingleEye(ctx, cx, cy, w, h, eyeState, primaryColor, secondaryColor, coreColor, isRight) {
    ctx.save();

    // Blink Squash: 1.0 (open) down to 0.06 (crisp horizontal slit)
    const blinkSquash = Math.max(0.06, 1.0 - this.blinkProgress * 0.94);
    const effH = Math.max(6, h * eyeState.openness * blinkSquash);
    const effW = w;
    const halfW = effW * 0.5;
    const halfH = effH * 0.5;

    ctx.translate(cx, cy);
    if (eyeState.rotation) {
      ctx.rotate(eyeState.rotation);
    }

    // Outer Neon Glow of the Digital Eye
    const glowMult = (this.settings.glowIntensity || 1.0) * this.current.glowBoost;
    if (glowMult > 0.05) {
      ctx.shadowColor = primaryColor;
      ctx.shadowBlur = Math.min(50, 22 * glowMult + this.audioVolume * 15);
    }

    // Eye Shape Selector
    const shape = eyeState.shapeOverride || this.settings.eyeShape || EYE_SHAPES.ROUNDED_RECT;

    // Draw the Digital Eye Shape
    ctx.beginPath();

    if (shape === 'crescent' || eyeState.curve > 0.5) {
      // ────────────────────────────────────────────
      // Upward Curved Crescent (⌒) like Eilik & Looi
      // ────────────────────────────────────────────
      const archH = halfH * (1.1 + eyeState.curve * 0.4);
      ctx.moveTo(-halfW, halfH * 0.4);
      // Outer arc curving up
      ctx.quadraticCurveTo(0, -archH, halfW, halfH * 0.4);
      // Right rounded tip
      ctx.arc(halfW - 8, halfH * 0.1, 10, -Math.PI * 0.2, Math.PI * 0.5);
      // Inner arc curving up
      ctx.quadraticCurveTo(0, -archH + effH * 0.52, -halfW + 8, halfH * 0.1);
      // Left rounded tip
      ctx.arc(-halfW + 8, halfH * 0.1, 10, Math.PI * 0.5, Math.PI * 1.2);
      ctx.closePath();

    } else if (shape === 'heart') {
      // ────────────────────────────────────────────
      // Glowing Digital Heart (Loving expression)
      // ────────────────────────────────────────────
      const hw = halfW * 0.95;
      const hh = halfH * 0.95;
      ctx.moveTo(0, hh * 0.7);
      ctx.bezierCurveTo(-hw * 1.3, -hh * 0.3, -hw * 1.1, -hh * 1.1, 0, -hh * 0.4);
      ctx.bezierCurveTo(hw * 1.1, -hh * 1.1, hw * 1.3, -hh * 0.3, 0, hh * 0.7);
      ctx.closePath();

    } else if (shape === EYE_SHAPES.CIRCLE) {
      // ────────────────────────────────────────────
      // Circular Digital Eye
      // ────────────────────────────────────────────
      ctx.ellipse(0, 0, halfW, halfH, 0, 0, Math.PI * 2);

    } else if (shape === EYE_SHAPES.OVAL) {
      // ────────────────────────────────────────────
      // Vertical Oval Eye
      // ────────────────────────────────────────────
      ctx.ellipse(0, 0, halfW * 0.92, halfH, 0, 0, Math.PI * 2);

    } else if (shape === EYE_SHAPES.CURVED) {
      // ────────────────────────────────────────────
      // Curved Digital Capsule
      // ────────────────────────────────────────────
      const curveOffset = halfW * 0.25 * (isRight ? 1 : -1);
      ctx.moveTo(-halfW + curveOffset, -halfH);
      ctx.quadraticCurveTo(0, -halfH - 6, halfW + curveOffset, -halfH);
      ctx.quadraticCurveTo(halfW + curveOffset * 0.5, 0, halfW, halfH);
      ctx.quadraticCurveTo(0, halfH + 6, -halfW, halfH);
      ctx.quadraticCurveTo(-halfW + curveOffset * 0.5, 0, -halfW + curveOffset, -halfH);
      ctx.closePath();

    } else {
      // ────────────────────────────────────────────
      // Rounded Rectangle / Squircle Pill (Default)
      // ────────────────────────────────────────────
      const radius = Math.min(halfW, halfH, 50);
      const slantY = halfW * Math.tan(eyeState.slant || 0);

      // Support Slant Cut (Angry, Sad, Sarcastic)
      ctx.moveTo(-halfW, -halfH + slantY + radius);
      ctx.lineTo(-halfW, halfH - radius);
      ctx.arcTo(-halfW, halfH, -halfW + radius, halfH, radius);
      ctx.lineTo(halfW - radius, halfH);
      ctx.arcTo(halfW, halfH, halfW, halfH - radius, radius);
      ctx.lineTo(halfW, -halfH - slantY + radius);
      ctx.arcTo(halfW, -halfH - slantY, halfW - radius, -halfH - slantY, radius);
      ctx.lineTo(-halfW + radius, -halfH + slantY);
      ctx.arcTo(-halfW, -halfH + slantY, -halfW, -halfH + slantY + radius, radius);
      ctx.closePath();
    }

    // ──────────────────────────────────────────────
    // Luminous Gradient Fill
    // ──────────────────────────────────────────────
    const fillGrad = ctx.createLinearGradient(0, -halfH, 0, halfH);
    fillGrad.addColorStop(0.0, coreColor);
    fillGrad.addColorStop(0.35, primaryColor);
    fillGrad.addColorStop(0.85, secondaryColor);
    fillGrad.addColorStop(1.0, primaryColor);

    ctx.fillStyle = fillGrad;
    ctx.fill();

    // ──────────────────────────────────────────────
    // Specular Catchlight (Glass Reflection)
    // ──────────────────────────────────────────────
    if (effH > 24) {
      ctx.save();
      const specX = isRight ? halfW * 0.32 : -halfW * 0.32;
      const specY = -halfH * 0.42;
      ctx.fillStyle = '#FFFFFF';
      ctx.globalAlpha = 0.85;
      ctx.beginPath();
      ctx.ellipse(specX, specY, halfW * 0.24, Math.min(effH * 0.18, 18), isRight ? 0.2 : -0.2, 0, Math.PI * 2);
      ctx.fill();

      // Secondary smaller highlight
      ctx.globalAlpha = 0.50;
      ctx.beginPath();
      ctx.ellipse(specX * 1.35, specY + 16, halfW * 0.10, Math.min(effH * 0.10, 9), 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    ctx.restore();
  }

  renderScanline(ctx, color) {
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.0;
    ctx.globalAlpha = 0.45;
    ctx.beginPath();
    ctx.moveTo(this.width * 0.1, this.scanlineY);
    ctx.lineTo(this.width * 0.9, this.scanlineY);
    ctx.stroke();
    ctx.restore();
  }
}
