/**
 * ROXI Expressive Robotic Eyes Character Adapter
 * Wraps RoxiEyes to provide the primary robotic eye avatar while preserving
 * complete API compatibility for existing desktop HUD controllers and tests.
 */
import { RoxiEyes, ROBOTIC_EMOTIONS, EYE_SHAPES } from './eyes.js';

export { ROBOTIC_EMOTIONS, EYE_SHAPES };

export class RoxiCharacter extends RoxiEyes {
  constructor(canvas) {
    super(canvas);
  }
}
