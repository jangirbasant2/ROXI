/**
 * ROXI Audio Reactive Engine & Web Audio API Visualizer
 * Handles real-time FFT frequency analysis, TTS MP3 playback, and microphone capture.
 */

export class RoxiAudio {
  constructor(faceEngine) {
    this.face = faceEngine;
    this.audioCtx = null;
    this.analyser = null;
    this.dataArray = null;
    this.isPlaying = false;
    this.currentSource = null;
    this.audioQueue = [];
    this.audioChunkQueue = [];
    this.isPlayingChunkQueue = false;

    // Continuous voice & barge-in detection
    this.isContinuousListening = false;
    this.isSpeakingDetected = false;
    this.lastSpeechTime = 0;
    this.micStream = null;
    this.micSource = null;
    this.micAnalyser = null;
    this.micDataArray = null;
    this.continuousRecorder = null;
    this.continuousChunks = [];
    this.continuousMonitorTimer = null;
    this.onBargeIn = null;

    // Microphone capture & Gemini Live duplex streaming
    this.mediaRecorder = null;
    this.recordedChunks = [];
    this.isRecording = false;
    this.isLivePcmStreaming = false;
    this._livePcmCleanup = null;
    this.scheduledPcmSources = [];
    this.nextPcmPlayTime = 0;

    // Visualizer canvas
    this.waveformCanvas = document.getElementById('waveform-canvas');
    if (this.waveformCanvas) {
      this.waveformCtx = this.waveformCanvas.getContext('2d');
    }

    this.updateLoop = this.updateLoop.bind(this);
    requestAnimationFrame(this.updateLoop);
  }

  ensureAudioContext() {
    if (!this.audioCtx) {
      const AudioCtxClass = window.AudioContext || window.webkitAudioContext;
      this.audioCtx = new AudioCtxClass();
      this.analyser = this.audioCtx.createAnalyser();
      this.analyser.fftSize = 256;
      this.analyser.smoothingTimeConstant = 0.8;
      this.dataArray = new Uint8Array(this.analyser.frequencyBinCount);
    }
    if (this.audioCtx.state === 'suspended') {
      this.audioCtx.resume();
    }
  }

  /**
   * Play a base64 MP3 audio payload synthesized by ROXI's TTS engine.
   */
  async playBase64Audio(base64String, onEndedCallback, interruptPrevious = true) {
    this.ensureAudioContext();
    if (interruptPrevious) {
      this.stopPlayback(); // Interrupt any ongoing speech
    }

    try {
      const binaryStr = window.atob(base64String);
      const len = binaryStr.length;
      const bytes = new Uint8Array(len);
      for (let i = 0; i < len; i++) {
        bytes[i] = binaryStr.charCodeAt(i);
      }

      const audioBuffer = await this.audioCtx.decodeAudioData(bytes.buffer);
      const source = this.audioCtx.createBufferSource();
      source.buffer = audioBuffer;

      source.connect(this.analyser);
      this.analyser.connect(this.audioCtx.destination);

      this.currentSource = source;
      this.isPlaying = true;

      source.onended = () => {
        this.isPlaying = false;
        this.currentSource = null;
        if (onEndedCallback) {
          onEndedCallback();
        }
      };

      source.start(0);
    } catch (err) {
      console.warn('Audio decoding / playback failed:', err);
      this.isPlaying = false;
      if (onEndedCallback) {
        onEndedCallback();
      }
    }
  }

  /**
   * Queue incoming streaming audio chunk for gapless playback.
   */
  enqueueAudioChunk(base64String, isFinal = false, onChunkPlayed = null) {
    this.audioChunkQueue.push({ base64: base64String, isFinal, onChunkPlayed });
    if (!this.isPlayingChunkQueue) {
      this._playNextChunk();
    }
  }

  async _playNextChunk() {
    if (this.audioChunkQueue.length === 0) {
      this.isPlayingChunkQueue = false;
      return;
    }

    this.isPlayingChunkQueue = true;
    const item = this.audioChunkQueue.shift();

    await this.playBase64Audio(item.base64, () => {
      if (item.onChunkPlayed) item.onChunkPlayed();
      this._playNextChunk();
    }, false);
  }

  stopPlayback() {
    this.flushAudioQueue();
  }

  /**
   * Flush all queued & currently playing audio immediately (for instant Gemini Live barge-in).
   */
  flushAudioQueue() {
    this.audioChunkQueue = [];
    this.isPlayingChunkQueue = false;
    this.nextPcmPlayTime = 0;
    if (Array.isArray(this.scheduledPcmSources)) {
      for (const src of this.scheduledPcmSources) {
        try {
          src.onended = null;
          src.stop();
          src.disconnect();
        } catch (e) {}
      }
      this.scheduledPcmSources = [];
    }
    if (this.currentSource) {
      try {
        this.currentSource.onended = null;
        this.currentSource.stop();
        this.currentSource.disconnect();
      } catch (e) {
        // already stopped
      }
      this.currentSource = null;
    }
    this.isPlaying = false;
    if (this.face) {
      this.face.setAudioLevels(0, 0, 0, 0);
    }
  }

  /**
   * Schedule a raw 16-bit signed LE mono PCM chunk (Gemini Live output, default 24 kHz) cleanly gapless.
   */
  enqueuePcmAudioChunk(base64Pcm, sampleRate = 24000, onIdleCallback = null) {
    if (!base64Pcm) return;
    this.ensureAudioContext();
    try {
      const bin = window.atob(base64Pcm);
      const byteLen = bin.length - (bin.length % 2);
      if (byteLen <= 0) return;
      const bytes = new Uint8Array(byteLen);
      for (let i = 0; i < byteLen; i++) bytes[i] = bin.charCodeAt(i);

      const view = new DataView(bytes.buffer);
      const sampleCount = byteLen / 2;
      const floatBuf = new Float32Array(sampleCount);
      for (let i = 0; i < sampleCount; i++) {
        floatBuf[i] = view.getInt16(i * 2, true) / 32768.0;
      }

      const rate = Number(sampleRate) || 24000;
      const audioBuf = this.audioCtx.createBuffer(1, sampleCount, rate);
      audioBuf.copyToChannel(floatBuf, 0);

      const source = this.audioCtx.createBufferSource();
      source.buffer = audioBuf;
      source.connect(this.analyser);
      this.analyser.connect(this.audioCtx.destination);

      const now = this.audioCtx.currentTime;
      const startAt = Math.max(now + 0.015, this.nextPcmPlayTime || now + 0.015);
      this.nextPcmPlayTime = startAt + audioBuf.duration;

      this.scheduledPcmSources.push(source);
      this.isPlaying = true;

      source.onended = () => {
        const idx = this.scheduledPcmSources.indexOf(source);
        if (idx >= 0) this.scheduledPcmSources.splice(idx, 1);
        if (this.scheduledPcmSources.length === 0) {
          this.isPlaying = false;
          this.nextPcmPlayTime = 0;
          if (onIdleCallback) onIdleCallback();
        }
      };

      source.start(startAt);
    } catch (err) {
      console.warn('PCM audio chunk playback failed:', err);
    }
  }

  /**
   * Start continuous voice session with speech detection and instant barge-in.
   */
  async startContinuousListening(callbacks = {}) {
    this.ensureAudioContext();
    if (this.isContinuousListening) return;

    const { onSpeechStart, onSpeechEnd, onBargeIn } = callbacks;
    this.onBargeIn = onBargeIn;

    try {
      this.micStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: { ideal: true },
          noiseSuppression: { ideal: true },
          autoGainControl: { ideal: true },
          channelCount: 1,
          sampleRate: 16000,
        },
      });
      this.micSource = this.audioCtx.createMediaStreamSource(this.micStream);

      this.micAnalyser = this.audioCtx.createAnalyser();
      this.micAnalyser.fftSize = 256;
      this.micAnalyser.smoothingTimeConstant = 0.4;
      this.micDataArray = new Uint8Array(this.micAnalyser.frequencyBinCount);
      this.micSource.connect(this.micAnalyser);

      this.isContinuousListening = true;
      this.isSpeakingDetected = false;
      this.lastSpeechTime = 0;
      this.continuousChunks = [];

      this._initContinuousRecorder(onSpeechEnd);
      this._monitorMicrophone(onSpeechStart, onSpeechEnd);
      console.log('Continuous full-duplex voice session activated with Hardware AEC.');
    } catch (err) {
      console.error('Continuous microphone access error:', err);
      this.isContinuousListening = false;
    }
  }

  _initContinuousRecorder(onSpeechEnd) {
    if (!this.micStream) return;
    try {
      this.continuousRecorder = new MediaRecorder(this.micStream);
      this.continuousChunks = [];

      this.continuousRecorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) {
          this.continuousChunks.push(e.data);
        }
      };

      this.continuousRecorder.onstop = () => {
        if (this.continuousChunks.length > 0) {
          const audioBlob = new Blob(this.continuousChunks, { type: 'audio/webm' });
          this.continuousChunks = [];
          if (onSpeechEnd) {
            onSpeechEnd(audioBlob);
          }
        }
      };
    } catch (e) {
      console.warn('Continuous recorder init warning:', e);
    }
  }

  _monitorMicrophone(onSpeechStart, onSpeechEnd) {
    let bargeInStreak = 0;

    const checkVoice = () => {
      if (!this.isContinuousListening || !this.micAnalyser || !this.micDataArray) {
        return;
      }

      this.micAnalyser.getByteFrequencyData(this.micDataArray);
      let sum = 0;
      for (let i = 0; i < this.micDataArray.length; i++) {
        sum += this.micDataArray[i];
      }
      const volume = sum / (this.micDataArray.length * 255);

      const isRoxiSpeaking = this.isPlaying || this.isPlayingChunkQueue;
      // Speaker-gated dynamic threshold: Elevate threshold when ROXI's speaker is loud
      // to eliminate acoustic echo self-interruption, while allowing intentional loud barge-in
      const SPEECH_THRESHOLD = isRoxiSpeaking ? 0.16 : 0.04;
      const SILENCE_TIMEOUT_MS = 600;

      if (volume > SPEECH_THRESHOLD) {
        if (isRoxiSpeaking) {
          bargeInStreak++;
          // Require at least 2 consecutive frames (~80ms) above elevated threshold
          if (bargeInStreak >= 2) {
            console.log(`Barge-in verified (vol: ${volume.toFixed(3)}): user interrupted ROXI playback.`);
            this.stopPlayback();
            bargeInStreak = 0;
            if (this.onBargeIn) {
              this.onBargeIn();
            }
          }
        } else {
          bargeInStreak = 0;
        }

        if (!this.isSpeakingDetected) {
          this.isSpeakingDetected = true;
          this.lastSpeechTime = Date.now();
          if (this.continuousRecorder && this.continuousRecorder.state === 'inactive') {
            this.continuousChunks = [];
            this.continuousRecorder.start();
          }
          if (onSpeechStart) {
            onSpeechStart();
          }
        } else {
          this.lastSpeechTime = Date.now();
        }
      } else {
        bargeInStreak = 0;
        // Silence detected
        if (this.isSpeakingDetected && (Date.now() - this.lastSpeechTime > SILENCE_TIMEOUT_MS)) {
          this.isSpeakingDetected = false;
          if (this.continuousRecorder && this.continuousRecorder.state === 'recording') {
            this.continuousRecorder.stop();
          }
        }
      }

      this.continuousMonitorTimer = setTimeout(checkVoice, 40);
    };

    checkVoice();
  }

  stopContinuousListening() {
    this.isContinuousListening = false;
    this.isSpeakingDetected = false;
    if (this.continuousMonitorTimer) {
      clearTimeout(this.continuousMonitorTimer);
      this.continuousMonitorTimer = null;
    }
    if (this.continuousRecorder && this.continuousRecorder.state !== 'inactive') {
      try {
        this.continuousRecorder.stop();
      } catch (e) {}
    }
    if (this.micSource) {
      try {
        this.micSource.disconnect();
      } catch (e) {}
    }
    if (this.micStream) {
      this.micStream.getTracks().forEach((t) => t.stop());
      this.micStream = null;
    }
    console.log('Continuous full-duplex voice session deactivated.');
  }

  /**
   * Encode Float32 PCM chunks into a clean 16 kHz mono 16-bit PCM WAV Blob.
   * Ensures universal compatibility with faster-whisper / PyAV on Windows.
   */
  _encodeWav16k(chunks, inputSampleRate) {
    let totalLen = 0;
    for (const c of chunks) totalLen += c.length;
    const merged = new Float32Array(totalLen);
    let offset = 0;
    for (const c of chunks) {
      merged.set(c, offset);
      offset += c.length;
    }

    const targetRate = 16000;
    let samples = merged;
    if (inputSampleRate && inputSampleRate !== targetRate && totalLen > 0) {
      const ratio = inputSampleRate / targetRate;
      const outLen = Math.max(1, Math.round(totalLen / ratio));
      const downsampled = new Float32Array(outLen);
      for (let i = 0; i < outLen; i++) {
        const idx = Math.min(totalLen - 1, Math.floor(i * ratio));
        downsampled[i] = merged[idx];
      }
      samples = downsampled;
    }

    const dataSize = samples.length * 2;
    const buffer = new ArrayBuffer(44 + dataSize);
    const view = new DataView(buffer);
    const writeStr = (pos, s) => {
      for (let i = 0; i < s.length; i++) view.setUint8(pos + i, s.charCodeAt(i));
    };

    writeStr(0, 'RIFF');
    view.setUint32(4, 36 + dataSize, true);
    writeStr(8, 'WAVE');
    writeStr(12, 'fmt ');
    view.setUint32(16, 16, true); // PCM chunk size
    view.setUint16(20, 1, true);  // PCM format
    view.setUint16(22, 1, true);  // Mono
    view.setUint32(24, targetRate, true);
    view.setUint32(28, targetRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, 'data');
    view.setUint32(40, dataSize, true);

    let p = 44;
    for (let i = 0; i < samples.length; i++, p += 2) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(p, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Blob([buffer], { type: 'audio/wav' });
  }

  /**
   * Capture user voice via microphone as clean 16 kHz PCM WAV (with explicit error reporting).
   */
  async startRecording(onAudioReady, onError) {
    this.ensureAudioContext();
    if (this.isRecording) return true;

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      const msg = 'Microphone API unavailable in this WebView context.';
      console.error(msg);
      if (onError) onError(msg);
      return false;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: { ideal: true },
          noiseSuppression: { ideal: true },
          autoGainControl: { ideal: true },
          channelCount: 1,
        },
      });
      const micSource = this.audioCtx.createMediaStreamSource(stream);
      micSource.connect(this.analyser);

      const pcmChunks = [];
      const sampleRate = this.audioCtx.sampleRate || 48000;
      const processor = this.audioCtx.createScriptProcessor(4096, 1, 1);
      const silentGain = this.audioCtx.createGain();
      silentGain.gain.value = 0;

      processor.onaudioprocess = (ev) => {
        if (!this.isRecording) return;
        const input = ev.inputBuffer.getChannelData(0);
        pcmChunks.push(new Float32Array(input));
      };

      micSource.connect(processor);
      processor.connect(silentGain);
      silentGain.connect(this.audioCtx.destination);

      this._activeMicCleanup = () => {
        this.isRecording = false;
        try { processor.disconnect(); } catch (e) {}
        try { silentGain.disconnect(); } catch (e) {}
        try { micSource.disconnect(); } catch (e) {}
        try { stream.getTracks().forEach((t) => t.stop()); } catch (e) {}
        const wavBlob = this._encodeWav16k(pcmChunks, sampleRate);
        if (onAudioReady) onAudioReady(wavBlob);
      };

      this.isRecording = true;
      return true;
    } catch (err) {
      console.error('Microphone access denied or error:', err);
      this.isRecording = false;
      const msg = err?.name === 'NotAllowedError'
        ? 'Microphone permission denied. Allow mic access in Windows Settings or WebView2.'
        : err?.name === 'NotFoundError'
          ? 'No microphone input device detected.'
          : `Microphone error: ${err?.message || err}`;
      if (onError) onError(msg);
      return false;
    }
  }

  /**
   * Downsample Float32 PCM frame cleanly to raw 16-bit signed LE 16 kHz mono PCM base64.
   */
  _float32ToPcm16Base64(input, inputRate, targetRate = 16000) {
    const srcLen = input.length;
    if (!srcLen) return '';
    const ratio = (inputRate && inputRate > targetRate) ? (inputRate / targetRate) : 1.0;
    const outLen = Math.max(1, Math.floor(srcLen / ratio));
    const buf = new ArrayBuffer(outLen * 2);
    const view = new DataView(buf);
    for (let i = 0; i < outLen; i++) {
      const idx = Math.min(srcLen - 1, Math.floor(i * ratio));
      const clamped = Math.max(-1, Math.min(1, input[idx]));
      view.setInt16(i * 2, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    }
    const u8 = new Uint8Array(buf);
    let bin = '';
    for (let i = 0; i < u8.length; i++) bin += String.fromCharCode(u8[i]);
    return window.btoa(bin);
  }

  /**
   * Stream continuous hardware-AEC 16 kHz 16-bit LE mono PCM chunks for Gemini Live API.
   */
  async startLivePcmStreaming(onPcmChunk, onError) {
    this.ensureAudioContext();
    if (this.isLivePcmStreaming) return true;

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      const msg = 'Microphone API unavailable in this WebView context.';
      if (onError) onError(msg);
      return false;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
          channelCount: 1,
          sampleRate: 16000,
        },
      });
      const micSource = this.audioCtx.createMediaStreamSource(stream);
      micSource.connect(this.analyser);

      const sampleRate = this.audioCtx.sampleRate || 48000;
      const processor = this.audioCtx.createScriptProcessor(2048, 1, 1);
      const silentGain = this.audioCtx.createGain();
      silentGain.gain.value = 0;

      this.isLivePcmStreaming = true;
      processor.onaudioprocess = (ev) => {
        if (!this.isLivePcmStreaming) return;
        const ch = ev.inputBuffer.getChannelData(0);
        const b64 = this._float32ToPcm16Base64(ch, sampleRate, 16000);
        if (b64 && onPcmChunk) onPcmChunk(b64, 16000);
      };

      micSource.connect(processor);
      processor.connect(silentGain);
      silentGain.connect(this.audioCtx.destination);

      this._livePcmCleanup = () => {
        this.isLivePcmStreaming = false;
        try { processor.disconnect(); } catch (e) {}
        try { silentGain.disconnect(); } catch (e) {}
        try { micSource.disconnect(); } catch (e) {}
        try { stream.getTracks().forEach((t) => t.stop()); } catch (e) {}
      };
      return true;
    } catch (err) {
      this.isLivePcmStreaming = false;
      const msg = err?.name === 'NotAllowedError'
        ? 'Microphone permission denied. Allow mic access in Windows Settings or WebView2.'
        : `Microphone error: ${err?.message || err}`;
      if (onError) onError(msg);
      return false;
    }
  }

  stopLivePcmStreaming() {
    if (typeof this._livePcmCleanup === 'function') {
      const fn = this._livePcmCleanup;
      this._livePcmCleanup = null;
      fn();
    } else {
      this.isLivePcmStreaming = false;
    }
  }

  stopRecording() {
    if (this.isRecording && typeof this._activeMicCleanup === 'function') {
      const finish = this._activeMicCleanup;
      this._activeMicCleanup = null;
      finish();
    } else if (this.mediaRecorder && this.isRecording) {
      this.mediaRecorder.stop();
    }
  }

  updateLoop() {
    requestAnimationFrame(this.updateLoop);

    if (!this.analyser || !this.dataArray) {
      this.drawIdleWaveform();
      return;
    }

    this.analyser.getByteFrequencyData(this.dataArray);

    let bass = 0;
    let mid = 0;
    let treble = 0;
    let total = 0;

    const binCount = this.analyser.frequencyBinCount; // 128 bins
    const bassEnd = Math.floor(binCount * 0.12); // ~0 to 300Hz
    const midEnd = Math.floor(binCount * 0.45); // ~300 to 2200Hz

    for (let i = 0; i < binCount; i++) {
      const val = this.dataArray[i] / 255.0;
      total += val;
      if (i <= bassEnd) {
        bass += val;
      } else if (i <= midEnd) {
        mid += val;
      } else {
        treble += val;
      }
    }

    const normBass = bassEnd > 0 ? (bass / bassEnd) * 1.4 : 0;
    const normMid = midEnd > bassEnd ? (mid / (midEnd - bassEnd)) * 1.2 : 0;
    const normTreble = (treble / (binCount - midEnd)) * 1.5;
    const volume = total / binCount;

    // Send frequency energy to active visual engine if supported
    if (this.face && typeof this.face.setAudioLevels === 'function') {
      this.face.setAudioLevels(
        Math.min(1.0, normBass),
        Math.min(1.0, normMid),
        Math.min(1.0, normTreble),
        Math.min(1.0, volume)
      );
    }

    this.drawLiveWaveform(this.dataArray, volume);
  }

  drawLiveWaveform(bins, volume) {
    if (!this.waveformCanvas || !this.waveformCtx) return;
    const ctx = this.waveformCtx;
    const w = this.waveformCanvas.width;
    const h = this.waveformCanvas.height;

    ctx.clearRect(0, 0, w, h);

    const barWidth = 3;
    const gap = 2;
    const count = Math.min(bins.length, Math.floor(w / (barWidth + gap)));
    const startX = (w - count * (barWidth + gap)) / 2;

    for (let i = 0; i < count; i++) {
      const v = bins[i] / 255.0;
      const barHeight = Math.max(2, v * (h * 0.85));
      const x = startX + i * (barWidth + gap);
      const y = (h - barHeight) / 2;

      // Cyan to blue gradient
      const grad = ctx.createLinearGradient(0, y, 0, y + barHeight);
      grad.addColorStop(0, '#00D9FF');
      grad.addColorStop(1, '#168BFF');

      ctx.fillStyle = grad;
      ctx.fillRect(x, y, barWidth, barHeight);
    }
  }

  drawIdleWaveform() {
    if (!this.waveformCanvas || !this.waveformCtx) return;
    const ctx = this.waveformCtx;
    const w = this.waveformCanvas.width;
    const h = this.waveformCanvas.height;

    ctx.clearRect(0, 0, w, h);

    const time = Date.now() * 0.003;
    const bars = 48;
    const barWidth = 3;
    const gap = 3;
    const totalW = bars * (barWidth + gap);
    const startX = (w - totalW) / 2;

    for (let i = 0; i < bars; i++) {
      const wave = Math.sin(time + i * 0.2) * 0.5 + 0.5;
      const barHeight = 2 + wave * 6;
      const x = startX + i * (barWidth + gap);
      const y = (h - barHeight) / 2;

      ctx.fillStyle = 'rgba(0, 217, 255, 0.28)';
      ctx.fillRect(x, y, barWidth, barHeight);
    }
  }
}
