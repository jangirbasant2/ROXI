/**
 * ROXI 3D Holographic Digital Face & Identity Engine
 * Built with Three.js WebGL & Procedural Shaders
 *
 * Designed for 60 FPS performance on 4GB VRAM with < 30MB VRAM footprint.
 */
import * as THREE from './vendor/three.module.js';

// Visual Identity Color Palette
export const PALETTE = {
  black: new THREE.Color(0x050608),
  darkCharcoal: new THREE.Color(0x101318),
  electricCyan: new THREE.Color(0x00D9FF),
  cyberBlue: new THREE.Color(0x168BFF),
  white: new THREE.Color(0xF5F7FA),
  purple: new THREE.Color(0x795CFF),
  green: new THREE.Color(0x00E5A0),
  amber: new THREE.Color(0xFFB547),
  red: new THREE.Color(0xFF4545),
};

// 7 Animation States
export const STATES = {
  IDLE: 0,
  LISTENING: 1,
  THINKING: 2,
  SPEAKING: 3,
  EXECUTING: 4,
  SUCCESS: 5,
  ERROR: 6,
};

const STATE_CONFIGS = {
  [STATES.IDLE]: {
    baseColor: PALETTE.electricCyan,
    accentColor: PALETTE.cyberBlue,
    particleSpeed: 0.8,
    ringSpeed: 0.4,
    breatheAmp: 0.03,
    eyeIntensity: 1.0,
  },
  [STATES.LISTENING]: {
    baseColor: PALETTE.white,
    accentColor: PALETTE.electricCyan,
    particleSpeed: 1.2,
    ringSpeed: 0.7,
    breatheAmp: 0.05,
    eyeIntensity: 1.5,
  },
  [STATES.THINKING]: {
    baseColor: PALETTE.purple,
    accentColor: PALETTE.electricCyan,
    particleSpeed: 2.8,
    ringSpeed: 2.5,
    breatheAmp: 0.06,
    eyeIntensity: 1.3,
  },
  [STATES.SPEAKING]: {
    baseColor: PALETTE.electricCyan,
    accentColor: PALETTE.cyberBlue,
    particleSpeed: 1.5,
    ringSpeed: 1.0,
    breatheAmp: 0.04,
    eyeIntensity: 1.2,
  },
  [STATES.EXECUTING]: {
    baseColor: PALETTE.amber,
    accentColor: PALETTE.electricCyan,
    particleSpeed: 2.0,
    ringSpeed: 1.8,
    breatheAmp: 0.05,
    eyeIntensity: 1.3,
  },
  [STATES.SUCCESS]: {
    baseColor: PALETTE.green,
    accentColor: PALETTE.electricCyan,
    particleSpeed: 1.6,
    ringSpeed: 1.2,
    breatheAmp: 0.04,
    eyeIntensity: 1.8,
  },
  [STATES.ERROR]: {
    baseColor: PALETTE.red,
    accentColor: PALETTE.amber,
    particleSpeed: 2.4,
    ringSpeed: 2.0,
    breatheAmp: 0.07,
    eyeIntensity: 1.6,
  },
};

export class RoxiFace {
  constructor(canvas) {
    this.canvas = canvas;
    this.currentState = STATES.IDLE;
    this.targetState = STATES.IDLE;
    this.stateProgress = 1.0;
    this.clock = new THREE.Clock();

    // Audio reactivity uniforms
    this.audioLevels = { bass: 0.0, mid: 0.0, treble: 0.0, volume: 0.0 };

    // Gaze / Mouse tracking
    this.targetGaze = { x: 0, y: 0 };
    this.currentGaze = { x: 0, y: 0 };

    // Blinking mechanism
    this.blinkTimer = 0.0;
    this.nextBlinkTime = 3.5;
    this.blinkProgress = 0.0;
    this.isBlinking = false;

    this.initScene();
    this.initProceduralFace();
    this.initOrbitalRings();
    this.initParticleDust();
    this.bindEvents();
    this.animate = this.animate.bind(this);
    this.rafId = requestAnimationFrame(this.animate);
  }

  initScene() {
    this.scene = new THREE.Scene();
    this.scene.background = null; // Transparent background for HUD integration

    const width = this.canvas.clientWidth || window.innerWidth;
    const height = this.canvas.clientHeight || window.innerHeight;

    this.camera = new THREE.PerspectiveCamera(50, width / height, 0.1, 100);
    this.camera.position.set(0, 0, 5.0);

    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas,
      antialias: true,
      alpha: true,
      powerPreference: 'high-performance',
    });
    this.renderer.setSize(width, height, false);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

    this.faceGroup = new THREE.Group();
    this.scene.add(this.faceGroup);
  }

  initProceduralFace() {
    const facePoints = [];
    const mouthIndices = [];
    const eyeIndices = [];
    const pointTypes = []; // 0 = contour, 1 = mouth, 2 = eye

    // 1. Symmetrical Facial Cranium / Contour
    for (let u = -Math.PI; u <= Math.PI; u += 0.09) {
      for (let v = -1.2; v <= 1.4; v += 0.12) {
        // Parametric superellipse modified for humanoid proportions
        const r = 1.0 - 0.22 * Math.cos(v * 1.5) - (v < -0.2 ? Math.abs(v) * 0.15 : 0.0);
        const x = r * Math.sin(u) * 0.95;
        const y = v * 1.05;
        const z = r * Math.cos(u) * 0.72 - (y < -0.3 ? (y + 0.3) * 0.2 : 0.0);

        // Keep front-facing hemisphere only
        if (z > -0.25) {
          facePoints.push(x, y, z);
          pointTypes.push(0.0);
        }
      }
    }

    // 2. Symmetrical Eyes (Left & Right Glowing Double Orbit Rings)
    const eyePositions = [
      { x: -0.42, y: 0.22, z: 0.65 },
      { x: 0.42, y: 0.22, z: 0.65 },
    ];

    eyePositions.forEach((center) => {
      // Outer iris ring
      for (let theta = 0; theta < Math.PI * 2; theta += 0.2) {
        const rad = 0.14;
        const x = center.x + Math.cos(theta) * rad;
        const y = center.y + Math.sin(theta) * rad * 0.8;
        const z = center.z + 0.05;
        facePoints.push(x, y, z);
        eyeIndices.push(facePoints.length / 3 - 1);
        pointTypes.push(2.0);
      }
      // Inner glowing pupil
      for (let theta = 0; theta < Math.PI * 2; theta += 0.4) {
        const rad = 0.06;
        const x = center.x + Math.cos(theta) * rad;
        const y = center.y + Math.sin(theta) * rad;
        const z = center.z + 0.07;
        facePoints.push(x, y, z);
        eyeIndices.push(facePoints.length / 3 - 1);
        pointTypes.push(2.0);
      }
      // Center pupil point
      facePoints.push(center.x, center.y, center.z + 0.08);
      eyeIndices.push(facePoints.length / 3 - 1);
      pointTypes.push(2.0);
    });

    // 3. Audio-Reactive Mouth Contour
    for (let t = -0.32; t <= 0.32; t += 0.025) {
      // Upper lip
      const yUpper = -0.52 - Math.pow(t * 1.8, 2) * 0.1;
      const zUpper = 0.66 - Math.abs(t) * 0.15;
      facePoints.push(t, yUpper, zUpper);
      mouthIndices.push(facePoints.length / 3 - 1);
      pointTypes.push(1.0);

      // Lower lip
      const yLower = -0.54 - Math.pow(t * 1.8, 2) * 0.08;
      const zLower = 0.64 - Math.abs(t) * 0.15;
      facePoints.push(t, yLower, zLower);
      mouthIndices.push(facePoints.length / 3 - 1);
      pointTypes.push(1.0);
    }

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(facePoints, 3));
    geometry.setAttribute('aType', new THREE.Float32BufferAttribute(pointTypes, 1));

    // Custom Hologram Shaders
    const uniforms = {
      uTime: { value: 0.0 },
      uAudioBass: { value: 0.0 },
      uAudioMid: { value: 0.0 },
      uAudioTreble: { value: 0.0 },
      uBaseColor: { value: PALETTE.electricCyan.clone() },
      uAccentColor: { value: PALETTE.cyberBlue.clone() },
      uEyeIntensity: { value: 1.0 },
      uBlink: { value: 1.0 },
      uBreathe: { value: 0.0 },
    };

    const vertexShader = `
      uniform float uTime;
      uniform float uAudioBass;
      uniform float uAudioMid;
      uniform float uAudioTreble;
      uniform float uBlink;
      uniform float uBreathe;
      attribute float aType;

      varying vec3 vPosition;
      varying float vType;
      varying float vDepth;

      void main() {
        vType = aType;
        vec3 pos = position;

        // 1. Organic Breathing
        pos.y += sin(uTime * 1.5) * uBreathe;
        pos.z += cos(uTime * 1.5) * uBreathe * 0.6;

        // 2. Audio Reactive Mouth Movement (aType == 1.0)
        if (aType > 0.5 && aType < 1.5) {
          // Open jaw and mouth vertices downwards with bass
          float distFromCenter = abs(pos.x);
          float drop = uAudioBass * 0.28 * (1.0 - distFromCenter * 1.5);
          pos.y -= drop;
          // Slight width stretch with mids
          pos.x += sign(pos.x) * (uAudioMid * 0.08);
        }

        // 3. Eyelid Blinking Mechanism (aType == 2.0)
        if (aType > 1.5) {
          // Flatten Y coordinate toward eye center during blink
          float eyeCenterY = 0.22;
          pos.y = eyeCenterY + (pos.y - eyeCenterY) * uBlink;
        }

        vPosition = pos;
        vec4 mvPosition = modelViewMatrix * vec4(pos, 1.0);
        gl_Position = projectionMatrix * mvPosition;

        // Point size attenuation
        float baseSize = (aType > 1.5) ? 6.5 : (aType > 0.5 ? 4.8 : 3.8);
        gl_PointSize = (baseSize + uAudioTreble * 3.0) * (3.5 / -mvPosition.z);
        vDepth = -mvPosition.z;
      }
    `;

    const fragmentShader = `
      uniform float uTime;
      uniform vec3 uBaseColor;
      uniform vec3 uAccentColor;
      uniform float uEyeIntensity;
      varying vec3 vPosition;
      varying float vType;
      varying float vDepth;

      void main() {
        // Circular soft-edge particle
        vec2 coord = gl_PointCoord - vec2(0.5);
        float dist = length(coord);
        if (dist > 0.5) discard;

        float alpha = smoothstep(0.5, 0.05, dist);

        // Scanline sweep
        float scanline = sin(vPosition.y * 32.0 - uTime * 4.5) * 0.15 + 0.85;

        // Color blending
        vec3 col = mix(uAccentColor, uBaseColor, vPosition.z * 0.8 + 0.5);

        // Eyes have intense glowing emissive white-cyan core
        if (vType > 1.5) {
          col = mix(col, vec3(1.0, 1.0, 1.0), 0.65) * uEyeIntensity;
          alpha = min(1.0, alpha * 1.6);
        } else if (vType > 0.5) {
          // Mouth
          col = mix(col, vec3(0.3, 0.9, 1.0), 0.3);
        }

        gl_FragColor = vec4(col * scanline, alpha * 0.85);
      }
    `;

    const material = new THREE.ShaderMaterial({
      vertexShader,
      fragmentShader,
      uniforms,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });

    this.faceMesh = new THREE.Points(geometry, material);
    this.faceGroup.add(this.faceMesh);
    this.faceUniforms = uniforms;
  }

  initOrbitalRings() {
    this.rings = [];
    const ringConfigs = [
      { radius: 1.85, tiltX: 0.35, tiltY: 0.15, speed: 0.35, width: 2.0 },
      { radius: 2.15, tiltX: -0.25, tiltY: 0.45, speed: -0.5, width: 1.5 },
      { radius: 2.45, tiltX: 0.5, tiltY: -0.3, speed: 0.25, width: 1.8 },
    ];

    ringConfigs.forEach((cfg) => {
      const segments = 120;
      const points = [];
      for (let i = 0; i <= segments; i++) {
        const theta = (i / segments) * Math.PI * 2;
        points.push(new THREE.Vector3(Math.cos(theta) * cfg.radius, Math.sin(theta) * cfg.radius, 0));
      }
      const geom = new THREE.BufferGeometry().setFromPoints(points);
      const mat = new THREE.LineDashedMaterial({
        color: PALETTE.electricCyan,
        dashSize: 0.35,
        gapSize: 0.18,
        transparent: true,
        opacity: 0.35,
        blending: THREE.AdditiveBlending,
      });
      const line = new THREE.Line(geom, mat);
      line.computeLineDistances();
      line.rotation.x = cfg.tiltX;
      line.rotation.y = cfg.tiltY;
      line.userData = { speed: cfg.speed };
      this.faceGroup.add(line);
      this.rings.push(line);
    });
  }

  initParticleDust() {
    const particleCount = 450;
    const positions = new Float32Array(particleCount * 3);
    for (let i = 0; i < particleCount * 3; i += 3) {
      const radius = 1.2 + Math.random() * 2.5;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(Math.random() * 2 - 1);
      positions[i] = radius * Math.sin(phi) * Math.cos(theta);
      positions[i + 1] = radius * Math.sin(phi) * Math.sin(theta);
      positions[i + 2] = radius * Math.cos(phi);
    }

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));

    const material = new THREE.PointsMaterial({
      color: PALETTE.electricCyan,
      size: 0.035,
      transparent: true,
      opacity: 0.45,
      blending: THREE.AdditiveBlending,
    });

    this.dust = new THREE.Points(geometry, material);
    this.faceGroup.add(this.dust);
  }

  bindEvents() {
    window.addEventListener('resize', () => this.onResize());

    window.addEventListener('mousemove', (e) => {
      const normX = (e.clientX / window.innerWidth) * 2 - 1;
      const normY = -(e.clientY / window.innerHeight) * 2 + 1;
      this.targetGaze.x = normX * 0.35;
      this.targetGaze.y = normY * 0.25;
    });

    // Touch support for mobile/tablets
    window.addEventListener('touchmove', (e) => {
      if (e.touches.length > 0) {
        const t = e.touches[0];
        const normX = (t.clientX / window.innerWidth) * 2 - 1;
        const normY = -(t.clientY / window.innerHeight) * 2 + 1;
        this.targetGaze.x = normX * 0.35;
        this.targetGaze.y = normY * 0.25;
      }
    });
  }

  onResize() {
    const width = this.canvas.clientWidth || window.innerWidth;
    const height = this.canvas.clientHeight || window.innerHeight;
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);
  }

  setState(newState) {
    if (this.targetState !== newState) {
      this.targetState = newState;
      this.stateProgress = 0.0;
    }
  }

  setAudioLevels(bass, mid, treble, volume) {
    this.audioLevels.bass = bass;
    this.audioLevels.mid = mid;
    this.audioLevels.treble = treble;
    this.audioLevels.volume = volume;
  }

  updateBlinking(delta) {
    this.blinkTimer += delta;
    if (!this.isBlinking && this.blinkTimer >= this.nextBlinkTime) {
      this.isBlinking = true;
      this.blinkProgress = 0.0;
      this.blinkTimer = 0.0;
      this.nextBlinkTime = 2.5 + Math.random() * 4.0; // Random intervals
    }

    if (this.isBlinking) {
      this.blinkProgress += delta * 6.5; // ~150ms full blink cycle
      if (this.blinkProgress < 0.5) {
        // Fast close
        this.faceUniforms.uBlink.value = 1.0 - this.blinkProgress * 2.0;
      } else if (this.blinkProgress < 1.0) {
        // Natural ease-out open
        this.faceUniforms.uBlink.value = (this.blinkProgress - 0.5) * 2.0;
      } else {
        this.faceUniforms.uBlink.value = 1.0;
        this.isBlinking = false;
      }
    } else {
      this.faceUniforms.uBlink.value = 1.0;
    }
  }

  animate() {
    this.rafId = requestAnimationFrame(this.animate);

    const delta = this.clock.getDelta();
    const elapsedTime = this.clock.getElapsedTime();

    // 1. Smooth State Color & Parameter Interpolation
    if (this.stateProgress < 1.0) {
      this.stateProgress = Math.min(1.0, this.stateProgress + delta * 2.8);
      const currCfg = STATE_CONFIGS[this.currentState];
      const targetCfg = STATE_CONFIGS[this.targetState];

      this.faceUniforms.uBaseColor.value.lerpColors(currCfg.baseColor, targetCfg.baseColor, this.stateProgress);
      this.faceUniforms.uAccentColor.value.lerpColors(currCfg.accentColor, targetCfg.accentColor, this.stateProgress);
      this.faceUniforms.uEyeIntensity.value = THREE.MathUtils.lerp(currCfg.eyeIntensity, targetCfg.eyeIntensity, this.stateProgress);
      this.faceUniforms.uBreathe.value = THREE.MathUtils.lerp(currCfg.breatheAmp, targetCfg.breatheAmp, this.stateProgress);

      if (this.stateProgress >= 1.0) {
        this.currentState = this.targetState;
      }
    }

    const currentCfg = STATE_CONFIGS[this.currentState];

    // 2. Audio Reactive Uniforms Lerping
    this.faceUniforms.uTime.value = elapsedTime;
    this.faceUniforms.uAudioBass.value = THREE.MathUtils.lerp(this.faceUniforms.uAudioBass.value, this.audioLevels.bass, 0.4);
    this.faceUniforms.uAudioMid.value = THREE.MathUtils.lerp(this.faceUniforms.uAudioMid.value, this.audioLevels.mid, 0.35);
    this.faceUniforms.uAudioTreble.value = THREE.MathUtils.lerp(this.faceUniforms.uAudioTreble.value, this.audioLevels.treble, 0.3);

    // 3. Smooth Gaze Easing
    this.currentGaze.x = THREE.MathUtils.lerp(this.currentGaze.x, this.targetGaze.x, 0.05);
    this.currentGaze.y = THREE.MathUtils.lerp(this.currentGaze.y, this.targetGaze.y, 0.05);
    this.faceGroup.rotation.y = this.currentGaze.x;
    this.faceGroup.rotation.x = -this.currentGaze.y;

    // 4. Natural Blinking
    this.updateBlinking(delta);

    // 5. Orbital Rings Rotation
    this.rings.forEach((ring) => {
      ring.rotation.z += ring.userData.speed * delta * currentCfg.ringSpeed;
    });

    // 6. Dust Drift
    if (this.dust) {
      this.dust.rotation.y += delta * 0.06 * currentCfg.particleSpeed;
    }

    this.renderer.render(this.scene, this.camera);
  }

  destroy() {
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
    }
    window.removeEventListener('resize', this.onResize);
    this.renderer.dispose();
  }
}
