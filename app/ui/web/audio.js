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

    // Microphone capture
    this.mediaRecorder = null;
    this.recordedChunks = [];
    this.isRecording = false;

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
    this.audioChunkQueue = [];
    this.isPlayingChunkQueue = false;
    if (this.currentSource) {
      try {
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
   * Capture user voice via microphone
   */
  async startRecording(onAudioReady) {
    this.ensureAudioContext();
    if (this.isRecording) return;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const micSource = this.audioCtx.createMediaStreamSource(stream);
      micSource.connect(this.analyser); // React to user's voice while listening

      this.mediaRecorder = new MediaRecorder(stream);
      this.recordedChunks = [];

      this.mediaRecorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) {
          this.recordedChunks.push(e.data);
        }
      };

      this.mediaRecorder.onstop = () => {
        const audioBlob = new Blob(this.recordedChunks, { type: 'audio/webm' });
        this.isRecording = false;
        micSource.disconnect();
        stream.getTracks().forEach((track) => track.stop());

        if (onAudioReady) {
          onAudioReady(audioBlob);
        }
      };

      this.mediaRecorder.start();
      this.isRecording = true;
    } catch (err) {
      console.error('Microphone access denied or error:', err);
      this.isRecording = false;
    }
  }

  stopRecording() {
    if (this.mediaRecorder && this.isRecording) {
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

    // Send frequency energy to the 3D Face shader
    if (this.face) {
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
