# ROXI Multi-Personality Avatar Design & Visual Specification

**Visual Direction:** Premium Stylized 2.5D / 3D Anime Character Universe  
**Target Resolution:** 720 × 1280 (Portrait Aspect Ratio)  
**Hardware Rendering Target:** HTML5 2D Canvas + WebGL Shaders (< 25 MB VRAM, 60 FPS)  

---

## 1. Character Visual Design System

All four characters belong to one visually unified, high-quality character universe designed for desktop AI assistant interfaces. Each character possesses distinct silhouettes, color palettes, hairstyles, and facial expressions:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      ROXI CHARACTER UNIVERSE OVERVIEW                       │
├─────────────────┬─────────────────┬──────────────────┬──────────────────────┤
│      REX        │      ARIA       │       EVA        │       VICTOR         │
│  (Companion)    │    (Mentor)     │     (Coach)      │    (Strategist)      │
├─────────────────┼─────────────────┼──────────────────┼──────────────────────┤
│ Young 20M       │ Intelligent 22F │ Warm 21F         │ Mature 28M           │
│ Streetwear      │ Academic Blazer │ Lavender Knit    │ Tailored 3-Piece Suit│
│ Messy Hair      │ Sleek & Glasses │ Wavy Chestnut    │ Undercut Dark Hair   │
│ Smirk & Sparks  │ Kind Smile      │ Welcoming Eyes   │ Executive Composure  │
│ Dark Blue/Orange│ Sky Blue/Cyan   │ Lavender/Rose    │ Navy/Silver/Charcoal │
└─────────────────┴─────────────────┴──────────────────┴──────────────────────┘
```

---

## 2. Character Visual Specifications

### 1. REX — The Brutally Honest Companion
- **Visual Concept:** Dynamic, streetwear-inspired, energetic young male.
- **Physical Features:** Messy black hair with dynamic locks, expressive eyebrows, confident smirk, sharp hazel/brown eyes.
- **Attire:** High-collar dark blue streetwear bomber jacket with vibrant safety-orange zipper accents, dark graphic t-shirt, techwear details.
- **Color Identity:**
  - Primary: Dark Blue (`#1E3A8A`)
  - Accent: Electric Neon Orange (`#F97316`)
  - Neutral: Midnight Slate (`#0F172A`)
  - Background Aura: Radiant orange and blue electrical spark particles.
- **Facial Landmark Anchors (Normalized Coordinates on 720×1280):**
  - Left Eye: `[305, 380, 24]`
  - Right Eye: `[415, 380, 24]`
  - Mouth: `[360, 448, 32, 16]`
  - Head Center: `[360, 380]`

### 2. ARIA — The Intelligent Mentor
- **Visual Concept:** Sophisticated, approachable young female scholar and engineer.
- **Physical Features:** Sleek dark blue-black hair with subtle cyan highlights, modern slim-frame glasses, warm intelligent smile, clear articulate expression.
- **Attire:** Tailored navy academic blazer over a crisp white button-down, subtle cyan academic tie/vest, holding a holographic engineering stylus/tablet.
- **Color Identity:**
  - Primary: Scholarly Sky Blue (`#0284C7`)
  - Accent: Neon Cyan (`#00D9FF`)
  - Neutral: Crisp White (`#FFFFFF`) & Charcoal (`#1E293B`)
  - Background Aura: Concentric geometric blueprint rings and floating glowing mathematical equations.
- **Facial Landmark Anchors:**
  - Left Eye: `[305, 380, 24]`
  - Right Eye: `[415, 380, 24]`
  - Mouth: `[360, 448, 30, 15]`
  - Head Center: `[360, 380]`

### 3. EVA — The Social & Relationship Coach
- **Visual Concept:** Warm, empathetic, welcoming young female companion.
- **Physical Features:** Wavy chestnut brown hair cascading gently, warm and communicative hazel-amber eyes, soft natural smile, expressive eyebrows.
- **Attire:** Cozy modern casual lavender knit sweater, delicate rose gold necklace, soft neutral scarf.
- **Color Identity:**
  - Primary: Lavender Purple (`#A855F7`)
  - Accent: Soft Rose Pink (`#EC4899`)
  - Neutral: Warm Cream (`#FDF2F8`) & Deep Violet (`#2E1065`)
  - Background Aura: Gentle floating rose petals, soft radial bokeh, and harmonic light pulses.
- **Facial Landmark Anchors:**
  - Left Eye: `[305, 380, 24]`
  - Right Eye: `[415, 380, 24]`
  - Mouth: `[360, 448, 32, 16]`
  - Head Center: `[360, 380]`

### 4. VICTOR — The Business Strategist
- **Visual Concept:** Refined, charismatic, highly capable executive strategist.
- **Physical Features:** Neatly styled dark hair with a clean fade/undercut, sharp calculating jawline, confident piercing gray-blue eyes, composed expression.
- **Attire:** Tailored Italian-cut navy blue three-piece suit with charcoal waistcoat, crisp white shirt, platinum silver tie, and pocket square.
- **Color Identity:**
  - Primary: Executive Navy (`#0F172A`)
  - Accent: Platinum Silver (`#E2E8F0`)
  - Neutral: Dark Gunmetal (`#334155`) & Muted Gold (`#EAB308`)
  - Background Aura: Clean isometric grid lines, corporate telemetry nodes, and metallic reflection glints.
- **Facial Landmark Anchors:**
  - Left Eye: `[305, 380, 24]`
  - Right Eye: `[415, 380, 24]`
  - Mouth: `[360, 448, 30, 14]`
  - Head Center: `[360, 380]`

---

## 3. Layered 2D Animation Specification

The `RoxiCharacter` engine renders all avatars at locked 60 FPS:

1. **Sub-Pixel Natural Breathing:**
   - Harmonic torso offset: `breathe = Math.sin(time * speed) * 2.8px`
2. **Damped Gaze Tracking:**
   - Eye pupils and head tilt follow cursor coordinates smoothly:
     `gazeX += (targetX - gazeX) * 0.08`
3. **Natural Poisson-Distributed Eye Blinking:**
   - Interval: Random between 2.8s and 5.2s.
   - Duration: 110ms total (35ms close, 75ms open).
   - Eyelid curves dynamically drawn over eye regions matching skin tone and accessories.
4. **Real-Time Audio-Reactive Lip-Sync:**
   - `AudioContext` + `AnalyserNode` frequency splitting:
     - 40–300 Hz (Bass): Modulates vertical mouth opening `[0 to 14px]`.
     - 300–2200 Hz (Mid): Modulates horizontal width `[1.0 to 1.35x]`.
   - Smooth decay factor (`* 0.82`) on speech pauses ensures zero clicking or snapping.
5. **Personality Atmospheric Particle Systems:**
   - REX: Upward floating neon orange & dark blue embers.
   - ARIA: Rotating blueprint coordinate rings and geometric particles.
   - EVA: Gentle floating lavender light orbs with soft alpha pulsation.
   - VICTOR: Horizontal tech scan line and metallic glints.

---

## 4. The 4 Procedural 3D Orb Variants

In Orb Mode, each companion is represented by a dedicated 3D procedural energy sphere:

- **REX Orb:** High-energy electric orange and dark blue dual vortex with energetic coronal spark bursts.
- **ARIA Orb:** Triple concentric cyan blueprint rings revolving on gyroscopic axes around an analytical white core.
- **EVA Orb:** Bioluminescent lavender and rose gold soft sphere with pulsing harmonic aura waves.
- **VICTOR Orb:** Segmented dark platinum and navy executive gyroscopic sphere with precision sweep radar.
