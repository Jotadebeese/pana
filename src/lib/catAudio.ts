import type { CatBioSoundId } from '@/types/feline';

export interface AudioStartOptions {
  heartRateBpm?: number;
}

/**
 * Pure Web Audio API feline bio-acoustic synthesizer.
 * Synthesizes 4 biologically grounded acoustic models without external audio assets
 * and exposes an AnalyserNode for real-time oscilloscope + FFT spectrogram rendering.
 */
export class CatBioAudioEngine {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private analyser: AnalyserNode | null = null;
  private compressor: DynamicsCompressorNode | null = null;

  private activeSound: CatBioSoundId | null = null;
  private heartRateBpm = 160;

  private activeNodes: AudioNode[] = [];
  private activeSources = new Set<AudioScheduledSourceNode>();
  private sessionGain: GainNode | null = null;
  private startSeq = 0;
  private schedulerId: number | null = null;
  private nextEventTime = 0;
  private noiseBuffer: AudioBuffer | null = null;

  public getActiveSound(): CatBioSoundId | null {
    return this.activeSound;
  }

  public getAnalyser(): AnalyserNode | null {
    return this.analyser;
  }

  public getSampleRate(): number {
    return this.ctx?.sampleRate ?? 48000;
  }

  public setHeartRate(bpm: number): void {
    const clamped = Math.max(60, Math.min(260, Math.round(bpm)));
    this.heartRateBpm = clamped;
  }

  private ensureContext(): AudioContext {
    if (typeof window === 'undefined') {
      throw new Error('Web Audio API is only available in browser contexts.');
    }

    if (!this.ctx) {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;

      if (!AudioCtx) {
        throw new Error('Web Audio API is not supported in this browser.');
      }

      this.ctx = new AudioCtx();
      this.compressor = this.ctx.createDynamicsCompressor();
      this.compressor.threshold.value = -14;
      this.compressor.knee.value = 18;
      this.compressor.ratio.value = 6;
      this.compressor.attack.value = 0.004;
      this.compressor.release.value = 0.14;

      this.masterGain = this.ctx.createGain();
      this.masterGain.gain.value = 0.0001;

      this.analyser = this.ctx.createAnalyser();
      this.analyser.fftSize = 1024;
      this.analyser.smoothingTimeConstant = 0.78;
      this.analyser.minDecibels = -90;
      this.analyser.maxDecibels = -12;

      this.masterGain.connect(this.compressor);
      this.compressor.connect(this.analyser);
      this.analyser.connect(this.ctx.destination);
    }

    if (!this.noiseBuffer) {
      this.noiseBuffer = this.createPinkNoiseBuffer(this.ctx, 4);
    }

    return this.ctx;
  }

  private createPinkNoiseBuffer(ctx: AudioContext, durationSeconds: number): AudioBuffer {
    const sampleCount = Math.floor(ctx.sampleRate * durationSeconds);
    const buffer = ctx.createBuffer(1, sampleCount, ctx.sampleRate);
    const data = buffer.getChannelData(0);

    // Voss-McCartney style 7-stage pink noise approximation for natural airflow texture
    let b0 = 0;
    let b1 = 0;
    let b2 = 0;
    let b3 = 0;
    let b4 = 0;
    let b5 = 0;
    let b6 = 0;

    for (let i = 0; i < sampleCount; i++) {
      const white = Math.random() * 2 - 1;
      b0 = 0.99886 * b0 + white * 0.0555179;
      b1 = 0.99332 * b1 + white * 0.0750759;
      b2 = 0.96900 * b2 + white * 0.1538520;
      b3 = 0.86650 * b3 + white * 0.3104856;
      b4 = 0.55000 * b4 + white * 0.5329522;
      b5 = -0.7616 * b5 - white * 0.0168980;
      const sample = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362) * 0.08;
      b6 = white * 0.115926;
      data[i] = Math.max(-1, Math.min(1, sample));
    }

    return buffer;
  }

  private trackSource<T extends AudioScheduledSourceNode>(src: T): T {
    this.activeSources.add(src);
    src.onended = () => {
      this.activeSources.delete(src);
    };
    return src;
  }

  public async start(soundId: CatBioSoundId, options?: AudioStartOptions): Promise<void> {
    const seq = ++this.startSeq;
    if (options?.heartRateBpm !== undefined) {
      this.setHeartRate(options.heartRateBpm);
    }

    this.clearActiveGraph();

    const ctx = this.ensureContext();
    if (ctx.state === 'suspended') {
      await ctx.resume();
    }

    if (seq !== this.startSeq || !this.masterGain) {
      return;
    }

    const now = ctx.currentTime;
    this.masterGain.gain.cancelScheduledValues(now);
    this.masterGain.gain.setValueAtTime(0.0001, now);
    this.masterGain.gain.exponentialRampToValueAtTime(0.85, now + 0.06);

    const sessionOut = ctx.createGain();
    sessionOut.gain.setValueAtTime(1, now);
    sessionOut.connect(this.masterGain);
    this.sessionGain = sessionOut;
    this.activeNodes.push(sessionOut);

    this.activeSound = soundId;

    switch (soundId) {
      case 'purr':
        this.startPurr(ctx, sessionOut);
        break;
      case 'breath_normal':
        this.startNormalBreathing(ctx, sessionOut, seq);
        break;
      case 'breath_wheeze':
        this.startWheezeBreathing(ctx, sessionOut, seq);
        break;
      case 'heart_cadence':
        this.startHeartCadence(ctx, sessionOut, seq);
        break;
    }
  }

  private startPurr(ctx: AudioContext, output: AudioNode): void {
    if (!this.noiseBuffer) return;
    const now = ctx.currentTime;

    // Dual-frequency vocal-fold resonance: 26 Hz fundamental + 52 Hz octave + warm chest harmonic
    const osc26 = ctx.createOscillator();
    osc26.type = 'sine';
    osc26.frequency.setValueAtTime(26, now);

    const osc52 = ctx.createOscillator();
    osc52.type = 'sawtooth';
    osc52.frequency.setValueAtTime(52, now);

    const osc78 = ctx.createOscillator();
    osc78.type = 'triangle';
    osc78.frequency.setValueAtTime(78, now);

    const gain26 = ctx.createGain();
    gain26.gain.setValueAtTime(0.56, now);

    const gain52 = ctx.createGain();
    gain52.gain.setValueAtTime(0.36, now);

    const gain78 = ctx.createGain();
    gain78.gain.setValueAtTime(0.16, now);

    // Warm chest-cavity lowpass so 52 Hz sawtooth radiates natural thoracic harmonics without harsh buzz
    const chestFilter = ctx.createBiquadFilter();
    chestFilter.type = 'lowpass';
    chestFilter.frequency.setValueAtTime(255, now);
    chestFilter.Q.setValueAtTime(1.8, now);

    // Modulated breath VCA driven by ~0.4 Hz respiratory cycle (continuous inhale + exhale purring)
    const purrVca = ctx.createGain();
    purrVca.gain.setValueAtTime(0.55, now);

    const breathLfo = ctx.createOscillator();
    breathLfo.type = 'sine';
    breathLfo.frequency.setValueAtTime(0.4, now);

    const breathGainDepth = ctx.createGain();
    breathGainDepth.gain.setValueAtTime(0.26, now);

    const breathFilterDepth = ctx.createGain();
    breathFilterDepth.gain.setValueAtTime(55, now);

    // Subtle pitch undulation between inhale and exhale phases
    const pitchModDepth = ctx.createGain();
    pitchModDepth.gain.setValueAtTime(1.1, now);

    // Soft airway airflow bed underneath the vocal fold pulse
    const noiseSrc = ctx.createBufferSource();
    noiseSrc.buffer = this.noiseBuffer;
    noiseSrc.loop = true;

    const airBand = ctx.createBiquadFilter();
    airBand.type = 'bandpass';
    airBand.frequency.setValueAtTime(310, now);
    airBand.Q.setValueAtTime(1.1, now);

    const airGain = ctx.createGain();
    airGain.gain.setValueAtTime(0.08, now);

    breathLfo.connect(breathGainDepth);
    breathGainDepth.connect(purrVca.gain);

    breathLfo.connect(breathFilterDepth);
    breathFilterDepth.connect(chestFilter.frequency);

    breathLfo.connect(pitchModDepth);
    pitchModDepth.connect(osc26.frequency);
    pitchModDepth.connect(osc52.frequency);

    osc26.connect(gain26);
    osc52.connect(gain52);
    osc78.connect(gain78);

    gain26.connect(chestFilter);
    gain52.connect(chestFilter);
    gain78.connect(chestFilter);

    noiseSrc.connect(airBand);
    airBand.connect(airGain);
    airGain.connect(purrVca);

    chestFilter.connect(purrVca);
    purrVca.connect(output);

    osc26.start(now);
    osc52.start(now);
    osc78.start(now);
    breathLfo.start(now);
    noiseSrc.start(now);

    this.trackSource(osc26);
    this.trackSource(osc52);
    this.trackSource(osc78);
    this.trackSource(breathLfo);
    this.trackSource(noiseSrc);
    this.activeNodes.push(
      gain26,
      gain52,
      gain78,
      chestFilter,
      purrVca,
      breathGainDepth,
      breathFilterDepth,
      pitchModDepth,
      airBand,
      airGain
    );
  }

  private startNormalBreathing(ctx: AudioContext, output: AudioNode, seq: number): void {
    if (!this.noiseBuffer) return;
    const now = ctx.currentTime;

    const noiseSrc = ctx.createBufferSource();
    noiseSrc.buffer = this.noiseBuffer;
    noiseSrc.loop = true;

    const laminarFilter = ctx.createBiquadFilter();
    laminarFilter.type = 'bandpass';
    laminarFilter.frequency.setValueAtTime(380, now);
    laminarFilter.Q.setValueAtTime(1.35, now);

    const softLowFilter = ctx.createBiquadFilter();
    softLowFilter.type = 'lowpass';
    softLowFilter.frequency.setValueAtTime(950, now);

    const breathEnvelope = ctx.createGain();
    breathEnvelope.gain.setValueAtTime(0.02, now);

    noiseSrc.connect(laminarFilter);
    laminarFilter.connect(softLowFilter);
    softLowFilter.connect(breathEnvelope);
    breathEnvelope.connect(output);

    noiseSrc.start(now);
    this.trackSource(noiseSrc);
    this.activeNodes.push(laminarFilter, softLowFilter, breathEnvelope);

    // ~22 breaths/min => 2.727 seconds per full cycle
    const cycleDuration = 60 / 22;
    this.nextEventTime = now + 0.03;

    const scheduleCycle = (t: number) => {
      // Inspiration (~1.05s): gentle swell up to laminar peak
      breathEnvelope.gain.setValueAtTime(0.015, t);
      breathEnvelope.gain.linearRampToValueAtTime(0.48, t + 0.45);
      breathEnvelope.gain.linearRampToValueAtTime(0.05, t + 1.08);
      laminarFilter.frequency.setValueAtTime(340, t);
      laminarFilter.frequency.linearRampToValueAtTime(480, t + 0.55);
      laminarFilter.frequency.linearRampToValueAtTime(310, t + 1.1);

      // Passive Expiration (~1.28s): slightly lower pitch, softer decline
      const exStart = t + 1.18;
      breathEnvelope.gain.setValueAtTime(0.04, exStart);
      breathEnvelope.gain.linearRampToValueAtTime(0.32, exStart + 0.34);
      breathEnvelope.gain.exponentialRampToValueAtTime(0.015, exStart + 1.24);
      laminarFilter.frequency.setValueAtTime(310, exStart);
      laminarFilter.frequency.linearRampToValueAtTime(245, exStart + 1.15);
    };

    const tick = () => {
      if (seq !== this.startSeq || this.activeSound !== 'breath_normal' || !this.ctx) return;
      while (this.nextEventTime < this.ctx.currentTime + 0.35) {
        scheduleCycle(this.nextEventTime);
        this.nextEventTime += cycleDuration;
      }
    };

    tick();
    this.schedulerId = window.setInterval(tick, 100);
  }

  private startWheezeBreathing(ctx: AudioContext, output: AudioNode, seq: number): void {
    if (!this.noiseBuffer) return;
    const now = ctx.currentTime;

    // Restricted airway broadband noise + high-Q resonant wheeze path
    const noiseSrc = ctx.createBufferSource();
    noiseSrc.buffer = this.noiseBuffer;
    noiseSrc.loop = true;

    const airwayBand = ctx.createBiquadFilter();
    airwayBand.type = 'bandpass';
    airwayBand.frequency.setValueAtTime(760, now);
    airwayBand.Q.setValueAtTime(12.5, now);

    const broadBand = ctx.createBiquadFilter();
    broadBand.type = 'bandpass';
    broadBand.frequency.setValueAtTime(520, now);
    broadBand.Q.setValueAtTime(1.5, now);

    // Subtle tonal harmonic whistle for audible airway constriction resonance
    const whistleOsc = ctx.createOscillator();
    whistleOsc.type = 'sine';
    whistleOsc.frequency.setValueAtTime(740, now);

    const whistleOverOsc = ctx.createOscillator();
    whistleOverOsc.type = 'sine';
    whistleOverOsc.frequency.setValueAtTime(1480, now);

    const whistleGain = ctx.createGain();
    whistleGain.gain.setValueAtTime(0.0001, now);

    const whistleOverGain = ctx.createGain();
    whistleOverGain.gain.setValueAtTime(0.0001, now);

    const broadGain = ctx.createGain();
    broadGain.gain.setValueAtTime(0.02, now);

    const resGain = ctx.createGain();
    resGain.gain.setValueAtTime(0.02, now);

    noiseSrc.connect(airwayBand);
    airwayBand.connect(resGain);
    resGain.connect(output);

    noiseSrc.connect(broadBand);
    broadBand.connect(broadGain);
    broadGain.connect(output);

    whistleOsc.connect(whistleGain);
    whistleGain.connect(output);

    whistleOverOsc.connect(whistleOverGain);
    whistleOverGain.connect(output);

    noiseSrc.start(now);
    whistleOsc.start(now);
    whistleOverOsc.start(now);

    this.trackSource(noiseSrc);
    this.trackSource(whistleOsc);
    this.trackSource(whistleOverOsc);
    this.activeNodes.push(
      airwayBand,
      broadBand,
      whistleGain,
      whistleOverGain,
      broadGain,
      resGain
    );

    // Tachypneic asthma cadence: ~32 breaths/min (1.875s cycle)
    const cycleDuration = 60 / 32;
    this.nextEventTime = now + 0.04;

    const triggerCrackle = (atTime: number, pitchHz: number, level: number) => {
      if (seq !== this.startSeq || !this.noiseBuffer) return;
      const crackleSrc = ctx.createBufferSource();
      crackleSrc.buffer = this.noiseBuffer;

      const hp = ctx.createBiquadFilter();
      hp.type = 'bandpass';
      hp.frequency.setValueAtTime(pitchHz, atTime);
      hp.Q.setValueAtTime(3.2, atTime);

      const env = ctx.createGain();
      env.gain.setValueAtTime(0.0001, atTime);
      env.gain.linearRampToValueAtTime(level, atTime + 0.003);
      env.gain.exponentialRampToValueAtTime(0.0001, atTime + 0.022);

      crackleSrc.connect(hp);
      hp.connect(env);
      env.connect(output);

      this.trackSource(crackleSrc);
      crackleSrc.start(atTime, Math.random() * 2.5, 0.03);
      crackleSrc.stop(atTime + 0.032);
    };

    const scheduleWheezeCycle = (t: number) => {
      // Rapid, effortful inhalation (0.52s)
      broadGain.gain.setValueAtTime(0.02, t);
      broadGain.gain.linearRampToValueAtTime(0.38, t + 0.2);
      broadGain.gain.linearRampToValueAtTime(0.08, t + 0.52);

      // Fine inspiratory crackles as collapsed airways pop open
      triggerCrackle(t + 0.26, 1750, 0.24);
      triggerCrackle(t + 0.34, 2150, 0.18);
      triggerCrackle(t + 0.43, 1920, 0.22);

      // Prolonged forced expiration (1.18s) with high-Q musical wheeze dropping 790 -> 630 Hz
      const exStart = t + 0.55;
      resGain.gain.setValueAtTime(0.04, exStart);
      resGain.gain.linearRampToValueAtTime(0.55, exStart + 0.16);
      resGain.gain.linearRampToValueAtTime(0.42, exStart + 0.72);
      resGain.gain.exponentialRampToValueAtTime(0.02, exStart + 1.15);

      broadGain.gain.setValueAtTime(0.05, exStart);
      broadGain.gain.linearRampToValueAtTime(0.24, exStart + 0.25);
      broadGain.gain.exponentialRampToValueAtTime(0.02, exStart + 1.15);

      airwayBand.frequency.setValueAtTime(790, exStart);
      airwayBand.frequency.exponentialRampToValueAtTime(635, exStart + 1.12);

      whistleOsc.frequency.setValueAtTime(775, exStart);
      whistleOsc.frequency.exponentialRampToValueAtTime(625, exStart + 1.12);
      whistleOverOsc.frequency.setValueAtTime(1550, exStart);
      whistleOverOsc.frequency.exponentialRampToValueAtTime(1250, exStart + 1.12);

      whistleGain.gain.setValueAtTime(0.0001, exStart);
      whistleGain.gain.linearRampToValueAtTime(0.11, exStart + 0.18);
      whistleGain.gain.linearRampToValueAtTime(0.085, exStart + 0.72);
      whistleGain.gain.exponentialRampToValueAtTime(0.0001, exStart + 1.14);

      whistleOverGain.gain.setValueAtTime(0.0001, exStart);
      whistleOverGain.gain.linearRampToValueAtTime(0.03, exStart + 0.2);
      whistleOverGain.gain.exponentialRampToValueAtTime(0.0001, exStart + 1.1);

      // Occasional late expiratory crackle
      triggerCrackle(exStart + 0.58, 1620, 0.14);
    };

    const tick = () => {
      if (seq !== this.startSeq || this.activeSound !== 'breath_wheeze' || !this.ctx) return;
      while (this.nextEventTime < this.ctx.currentTime + 0.35) {
        scheduleWheezeCycle(this.nextEventTime);
        this.nextEventTime += cycleDuration;
      }
    };

    tick();
    this.schedulerId = window.setInterval(tick, 90);
  }

  private startHeartCadence(ctx: AudioContext, output: AudioNode, seq: number): void {
    if (!this.noiseBuffer) return;
    this.nextEventTime = ctx.currentTime + 0.04;

    const triggerValveThump = (
      atTime: number,
      startFreq: number,
      endFreq: number,
      duration: number,
      peakGain: number
    ) => {
      if (seq !== this.startSeq || !this.noiseBuffer) return;

      const osc = ctx.createOscillator();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(startFreq, atTime);
      osc.frequency.exponentialRampToValueAtTime(endFreq, atTime + duration);

      const env = ctx.createGain();
      env.gain.setValueAtTime(0.0001, atTime);
      env.gain.linearRampToValueAtTime(peakGain, atTime + 0.007);
      env.gain.exponentialRampToValueAtTime(0.0001, atTime + duration);

      // Warm pericardial dampened transient burst
      const noiseBurst = ctx.createBufferSource();
      noiseBurst.buffer = this.noiseBuffer;

      const lp = ctx.createBiquadFilter();
      lp.type = 'lowpass';
      lp.frequency.setValueAtTime(220, atTime);

      const burstEnv = ctx.createGain();
      burstEnv.gain.setValueAtTime(0.0001, atTime);
      burstEnv.gain.linearRampToValueAtTime(peakGain * 0.28, atTime + 0.005);
      burstEnv.gain.exponentialRampToValueAtTime(0.0001, atTime + duration * 0.65);

      osc.connect(env);
      env.connect(output);

      noiseBurst.connect(lp);
      lp.connect(burstEnv);
      burstEnv.connect(output);

      this.trackSource(osc);
      this.trackSource(noiseBurst);

      osc.start(atTime);
      osc.stop(atTime + duration + 0.02);

      noiseBurst.start(atTime, Math.random() * 2, duration + 0.01);
      noiseBurst.stop(atTime + duration + 0.02);
    };

    const tick = () => {
      if (seq !== this.startSeq || this.activeSound !== 'heart_cadence' || !this.ctx) return;
      const beatInterval = 60 / this.heartRateBpm;
      // Systolic S1->S2 gap scales physiologically with feline HR (~110 ms at 160 bpm)
      const s2Delay = Math.min(0.135, beatInterval * 0.31);

      while (this.nextEventTime < this.ctx.currentTime + 0.16) {
        // S1 "Lub": AV valve closure (deeper, slightly longer)
        triggerValveThump(this.nextEventTime, 94, 42, 0.072, 0.85);
        // S2 "Dub": Semilunar valve closure (crisper, higher pitch)
        triggerValveThump(this.nextEventTime + s2Delay, 118, 54, 0.052, 0.62);
        this.nextEventTime += beatInterval;
      }
    };

    tick();
    this.schedulerId = window.setInterval(tick, 25);
  }

  private clearActiveGraph(): void {
    if (this.schedulerId !== null) {
      window.clearInterval(this.schedulerId);
      this.schedulerId = null;
    }

    if (this.sessionGain) {
      if (this.ctx) {
        const now = this.ctx.currentTime;
        this.sessionGain.gain.cancelScheduledValues(now);
        this.sessionGain.gain.setValueAtTime(0, now);
      }
      try {
        this.sessionGain.disconnect();
      } catch {
        // Ignore already disconnected session gain
      }
      this.sessionGain = null;
    }

    for (const src of this.activeSources) {
      src.onended = null;
      try {
        src.stop();
      } catch {
        // Source may already be stopped
      }
    }
    this.activeSources.clear();

    for (const node of this.activeNodes) {
      try {
        node.disconnect();
      } catch {
        // Ignore already disconnected nodes
      }
    }
    this.activeNodes = [];
    this.activeSound = null;
  }

  public stop(): void {
    this.startSeq++;
    if (this.ctx && this.masterGain) {
      const now = this.ctx.currentTime;
      this.masterGain.gain.cancelScheduledValues(now);
      this.masterGain.gain.setTargetAtTime(0.0001, now, 0.015);
    }
    this.clearActiveGraph();
  }

  public dispose(): void {
    this.stop();
    if (this.masterGain) {
      try {
        this.masterGain.disconnect();
      } catch {
        // Ignore
      }
      this.masterGain = null;
    }
    if (this.compressor) {
      try {
        this.compressor.disconnect();
      } catch {
        // Ignore
      }
      this.compressor = null;
    }
    if (this.analyser) {
      try {
        this.analyser.disconnect();
      } catch {
        // Ignore
      }
      this.analyser = null;
    }
    if (this.ctx) {
      void this.ctx.close().catch(() => {});
      this.ctx = null;
    }
    this.noiseBuffer = null;
  }
}
