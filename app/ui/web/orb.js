/**
 * ROXI Multi-Personality Orb Avatar Engine
 * Renders procedural, audio-reactive energetic orbs for:
 * - REX: High-energy electric orange & dark blue dual vortex with energetic spark bursts
 * - ARIA: Concentric cyan blueprint rings with analytical laser scanning
 * - EVA: Bioluminescent lavender & rose gold pulsing harmonic aura
 * - VICTOR: Segmented platinum & navy executive gyroscopic sphere with radar sweep
 */

export class RoxiOrb {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d', { alpha: true });

    this.activePersonality = 'rex';
    this.state = 0; // 0: IDLE, 1: LISTENING, 2: THINKING, 3: SPEAKING, 4: EXECUTING, 5: SUCCESS, 6: ERROR
    this.time = 0;
    this.audioSource = null;

    // Orb metrics
    this.radius = 85;
    this.pulse = 1.0;
    this.rotation = 0;
    this.rotationSpeed = 1.0;

    // Swirling particle cloud
    this.particles = [];
    this.maxParticles = 50;

    this.resize();
    this.initParticles();
    window.addEventListener('resize', () => this.resize());
  }

  resize() {
    const parent = this.canvas.parentElement;
    if (!parent) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = parent.clientWidth * dpr;
    this.canvas.height = parent.clientHeight * dpr;
    this.width = this.canvas.width;
    this.height = this.canvas.height;
    this.radius = Math.min(this.width, this.height) * 0.16;
  }

  setAudioSource(audio) {
    this.audioSource = audio;
  }

  setState(state) {
    this.state = state;
  }

  setPersonality(personalityId) {
    this.activePersonality = personalityId || 'rex';
    this.initParticles();
  }

  initParticles() {
    this.particles = [];
    for (let i = 0; i < this.maxParticles; i++) {
      this.particles.push({
        angle: Math.random() * Math.PI * 2,
        dist: this.radius * (0.8 + Math.random() * 1.5),
        speed: 0.02 + Math.random() * 0.04,
        size: 1.5 + Math.random() * 3.5,
        alpha: 0.2 + Math.random() * 0.7,
      });
    }
  }

  update(delta) {
    this.time += delta;

    let targetSpeed = 1.0;
    if (this.state === 2) targetSpeed = 4.0; // THINKING
    if (this.state === 3) targetSpeed = 2.5; // SPEAKING
    if (this.state === 4) targetSpeed = 3.2; // EXECUTING
    this.rotationSpeed += (targetSpeed - this.rotationSpeed) * 0.1;
    this.rotation += delta * this.rotationSpeed;

    // Audio reactivity
    let audioPulse = 0;
    if (this.audioSource && this.audioSource.audioData) {
      const { bass, volume } = this.audioSource.audioData;
      if (this.state === 3 || volume > 0.04) {
        audioPulse = bass * 0.45 + volume * 0.25;
      }
    }

    const breathe = Math.sin(this.time * 2.2) * 0.08;
    this.pulse = 1.0 + breathe + audioPulse;

    for (const p of this.particles) {
      p.angle += p.speed * (this.state === 2 ? 3 : 1);
    }
  }

  render() {
    if (!this.ctx || !this.width) return;
    const ctx = this.ctx;
    ctx.clearRect(0, 0, this.width, this.height);

    const cx = this.width / 2;
    const cy = this.height / 2;

    switch (this.activePersonality) {
      case 'aria':
        this.renderAriaOrb(ctx, cx, cy);
        break;
      case 'eva':
        this.renderEvaOrb(ctx, cx, cy);
        break;
      case 'victor':
        this.renderVictorOrb(ctx, cx, cy);
        break;
      case 'rex':
      default:
        this.renderRexOrb(ctx, cx, cy);
        break;
    }
  }

  renderRexOrb(ctx, cx, cy) {
    const r = this.radius * this.pulse;

    // 1. Radiant Orange/Dark Blue Vortex
    const aura = ctx.createRadialGradient(cx, cy, r * 0.3, cx, cy, r * 2.2);
    aura.addColorStop(0, 'rgba(249, 115, 22, 0.5)');
    aura.addColorStop(0.5, 'rgba(30, 58, 138, 0.3)');
    aura.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = aura;
    ctx.beginPath();
    ctx.arc(cx, cy, r * 2.2, 0, Math.PI * 2);
    ctx.fill();

    // 2. High-Energy Core
    const core = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
    core.addColorStop(0, '#FFFFFF');
    core.addColorStop(0.35, '#F97316');
    core.addColorStop(0.85, '#1E3A8A');
    core.addColorStop(1, 'rgba(30, 58, 138, 0.6)');

    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();

    // 3. Electric Spark Arcs
    ctx.save();
    ctx.strokeStyle = '#FDBA74';
    ctx.lineWidth = 2.0;
    for (let i = 0; i < 4; i++) {
      const a = (Math.PI * 2 / 4) * i + this.rotation * 1.5;
      ctx.beginPath();
      ctx.arc(cx, cy, r * 1.25, a, a + Math.PI * 0.25);
      ctx.stroke();
    }
    ctx.restore();
  }

  renderAriaOrb(ctx, cx, cy) {
    const r = this.radius * this.pulse;

    // Concentric Blueprint Gyroscopic Rings
    ctx.save();
    ctx.strokeStyle = '#00D9FF';
    ctx.lineWidth = 2.5;

    ctx.beginPath();
    ctx.ellipse(cx, cy, r * 1.5, r * 0.55, this.rotation, 0, Math.PI * 2);
    ctx.stroke();

    ctx.strokeStyle = '#0284C7';
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    ctx.ellipse(cx, cy, r * 1.25, r * 0.45, -this.rotation * 1.4, 0, Math.PI * 2);
    ctx.stroke();

    // Analytical Central Core
    const core = ctx.createRadialGradient(cx, cy, 0, cx, cy, r * 0.7);
    core.addColorStop(0, '#FFFFFF');
    core.addColorStop(0.4, '#00D9FF');
    core.addColorStop(0.8, '#0284C7');
    core.addColorStop(1, 'rgba(2, 132, 199, 0)');
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(cx, cy, r * 0.7, 0, Math.PI * 2);
    ctx.fill();

    // Subtle coordinate reticle
    ctx.strokeStyle = 'rgba(0, 217, 255, 0.4)';
    ctx.lineWidth = 1.0;
    ctx.beginPath();
    ctx.moveTo(cx - r * 1.1, cy);
    ctx.lineTo(cx + r * 1.1, cy);
    ctx.moveTo(cx, cy - r * 1.1);
    ctx.lineTo(cx, cy + r * 1.1);
    ctx.stroke();
    ctx.restore();
  }

  renderEvaOrb(ctx, cx, cy) {
    const r = this.radius * this.pulse;

    // Warm Lavender/Rose Coronal Halo
    const aura = ctx.createRadialGradient(cx, cy, r * 0.2, cx, cy, r * 2.0);
    aura.addColorStop(0, 'rgba(236, 72, 153, 0.45)');
    aura.addColorStop(0.45, 'rgba(168, 85, 247, 0.35)');
    aura.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = aura;
    ctx.beginPath();
    ctx.arc(cx, cy, r * 2.0, 0, Math.PI * 2);
    ctx.fill();

    // Soft Harmonic Sphere
    const core = ctx.createRadialGradient(cx, cy, 0, cx, cy, r * 0.85);
    core.addColorStop(0, '#FFFFFF');
    core.addColorStop(0.4, '#F472B6');
    core.addColorStop(0.85, '#A855F7');
    core.addColorStop(1, 'rgba(168, 85, 247, 0.4)');
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(cx, cy, r * 0.85, 0, Math.PI * 2);
    ctx.fill();

    // Floating Petal Aura
    ctx.save();
    for (const p of this.particles) {
      const px = cx + Math.cos(p.angle) * p.dist * this.pulse;
      const py = cy + Math.sin(p.angle) * p.dist * this.pulse;
      ctx.fillStyle = '#EC4899';
      ctx.globalAlpha = p.alpha;
      ctx.beginPath();
      ctx.arc(px, py, p.size, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  renderVictorOrb(ctx, cx, cy) {
    const r = this.radius * this.pulse;

    // Segmented Platinum & Navy Gyroscopic Shell
    ctx.save();
    ctx.strokeStyle = '#E2E8F0';
    ctx.lineWidth = 3.5;
    const segments = 4;
    for (let i = 0; i < segments; i++) {
      const start = (Math.PI * 2 / segments) * i + this.rotation * 0.9;
      const end = start + Math.PI * 0.35;
      ctx.beginPath();
      ctx.arc(cx, cy, r * 1.35, start, end);
      ctx.stroke();
    }

    // Executive Core
    const core = ctx.createRadialGradient(cx, cy, 0, cx, cy, r * 0.85);
    core.addColorStop(0, '#FFFFFF');
    core.addColorStop(0.35, '#38BDF8');
    core.addColorStop(0.85, '#0F172A');
    core.addColorStop(1, 'rgba(15, 23, 42, 0)');
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(cx, cy, r * 0.85, 0, Math.PI * 2);
    ctx.fill();

    // Precision Radar Sweep
    const sweep = this.time * 2.5;
    ctx.strokeStyle = 'rgba(56, 189, 248, 0.85)';
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + Math.cos(sweep) * (r * 1.2), cy + Math.sin(sweep) * (r * 1.2));
    ctx.stroke();
    ctx.restore();
  }
}
