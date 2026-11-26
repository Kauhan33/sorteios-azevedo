// Trilha do palco sintetizada em tempo real com Web Audio (sem arquivos de áudio).

export class Som {
  constructor(ativo = true) {
    this.ativo = ativo;
    this.ctx = null;
  }

  get c() {
    if (!this.ctx) {
      const ctx = new AudioContext();
      const comp = ctx.createDynamicsCompressor();
      comp.threshold.value = -14;
      comp.ratio.value = 4;
      this.mestre = ctx.createGain();
      this.mestre.gain.value = this.ativo ? 0.9 : 0;
      this.mestre.connect(comp).connect(ctx.destination);
      const n = ctx.sampleRate * 2;
      this.ruido = ctx.createBuffer(1, n, ctx.sampleRate);
      const d = this.ruido.getChannelData(0);
      for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
      this.ctx = ctx;
    }
    if (this.ctx.state === 'suspended') this.ctx.resume();
    return this.ctx;
  }

  alternar() {
    this.ativo = !this.ativo;
    if (this.ctx) this.mestre.gain.setTargetAtTime(this.ativo ? 0.9 : 0, this.ctx.currentTime, 0.05);
    return this.ativo;
  }

  fechar() { this.ctx?.close(); this.ctx = null; }

  // ------------------------------------------------------------ blocos
  _env(t, ataque, duracao, pico, curva = 'exp') {
    const g = this.c.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(pico, t + ataque);
    if (curva === 'exp') g.gain.exponentialRampToValueAtTime(0.0001, t + ataque + duracao);
    else g.gain.linearRampToValueAtTime(0.0001, t + ataque + duracao);
    return g;
  }

  _osc(tipo, f0, t, dur, vol, f1 = null, ataque = 0.005, destino = this.mestre) {
    const o = this.c.createOscillator();
    o.type = tipo;
    o.frequency.setValueAtTime(f0, t);
    if (f1) o.frequency.exponentialRampToValueAtTime(f1, t + dur);
    const g = this._env(t, ataque, dur, vol);
    o.connect(g).connect(destino);
    o.start(t);
    o.stop(t + ataque + dur + 0.05);
    return o;
  }

  _ruido(t, dur, vol, filtro = 'highpass', f0 = 1000, f1 = null, q = 0.7, ataque = 0.002) {
    const s = this.c.createBufferSource();
    s.buffer = this.ruido;
    const f = this.c.createBiquadFilter();
    f.type = filtro;
    f.Q.value = q;
    f.frequency.setValueAtTime(f0, t);
    if (f1) f.frequency.exponentialRampToValueAtTime(f1, t + dur);
    const g = this._env(t, ataque, dur, vol);
    s.connect(f).connect(g).connect(this.mestre);
    s.start(t, Math.random());
    s.stop(t + ataque + dur + 0.05);
  }

  // ---------------------------------------------------------- efeitos
  /** Batida de coração: tum-tum grave. */
  coracao(forca = 1) {
    const t = this.c.currentTime;
    this._osc('sine', 95, t, 0.22, 0.9 * forca, 42);
    this._osc('sine', 85, t + 0.17, 0.2, 0.55 * forca, 40);
    this._ruido(t, 0.05, 0.08 * forca, 'lowpass', 400);
  }

  /** Marcação de cada segundo; mais aguda conforme se aproxima do zero. */
  tique(restante, total, climax) {
    const t = this.c.currentTime;
    const prog = 1 - restante / total;
    const f = climax ? 880 * 2 ** ((3 - restante) / 6) : 520 + prog * 240;
    this._osc('triangle', f, t, climax ? 0.35 : 0.18, climax ? 0.35 : 0.18);
    this._osc('sine', f * 2, t, 0.12, climax ? 0.12 : 0.05);
    if (climax) this._ruido(t, 0.25, 0.12, 'highpass', 5000);
  }

  /** Subida de tensão (riser) nos últimos segundos. */
  subida(segundos) {
    const t = this.c.currentTime;
    this._ruido(t, segundos, 0.22, 'bandpass', 300, 6000, 2.5, segundos * 0.9);
    const o = this._osc('sawtooth', 110, t, segundos, 0.05, 880, segundos * 0.9);
    void o;
  }

  /** Clique mecânico da roleta. */
  giro(intensidade = 1) {
    const t = this.c.currentTime;
    this._ruido(t, 0.025, 0.16 * intensidade, 'bandpass', 2600, null, 3);
    this._osc('square', 1400, t, 0.015, 0.03 * intensidade);
  }

  /** Trava de cada dígito do slot. */
  trava() {
    const t = this.c.currentTime;
    this._osc('sine', 160, t, 0.18, 0.7, 60);
    this._ruido(t, 0.07, 0.3, 'bandpass', 1800, null, 1.5);
    this._osc('triangle', 1320, t + 0.01, 0.25, 0.12);
  }

  /** Impacto grave no fim da contagem. */
  impacto() {
    const t = this.c.currentTime;
    this._osc('sine', 120, t, 0.9, 1, 30);
    this._ruido(t, 0.6, 0.35, 'lowpass', 1200, 80);
  }

  /** Rufar de tambores durante a roleta. */
  rufar(segundos) {
    const t0 = this.c.currentTime;
    let t = t0;
    let passo = 0.07;
    while (t < t0 + segundos) {
      const prog = (t - t0) / segundos;
      this._ruido(t, 0.06, 0.1 + prog * 0.18, 'bandpass', 900 + prog * 600, null, 1.2);
      t += passo;
      passo = Math.max(0.035, passo * 0.985);
    }
  }

  /** Fanfarra de vitória: metais sintetizados + prato + brilho. */
  fanfarra() {
    const c = this.c;
    const t = c.currentTime + 0.02;
    const metal = (f, ini, dur, vol = 0.16) => {
      const filtro = c.createBiquadFilter();
      filtro.type = 'lowpass';
      filtro.frequency.setValueAtTime(700, ini);
      filtro.frequency.linearRampToValueAtTime(3200, ini + 0.08);
      filtro.frequency.exponentialRampToValueAtTime(1400, ini + dur);
      const g = this._env(ini, 0.03, dur, vol);
      filtro.connect(g).connect(this.mestre);
      for (const det of [-7, 7]) {
        const o = c.createOscillator();
        o.type = 'sawtooth';
        o.frequency.value = f;
        o.detune.value = det;
        o.connect(filtro);
        o.start(ini);
        o.stop(ini + dur + 0.1);
      }
    };
    const N = { G4: 392, C5: 523.25, E5: 659.25, G5: 783.99, C6: 1046.5 };
    metal(N.G4, t, 0.14);
    metal(N.C5, t + 0.15, 0.14);
    metal(N.E5, t + 0.3, 0.14);
    metal(N.G5, t + 0.45, 1.6, 0.2);
    metal(N.C5, t + 0.45, 1.6, 0.12);
    metal(N.E5, t + 0.45, 1.6, 0.1);
    metal(N.C6, t + 0.45, 1.4, 0.06);
    this._ruido(t + 0.45, 2.2, 0.28, 'highpass', 6500);
    this._osc('sine', 70, t + 0.45, 0.8, 0.8, 40);
    const brilho = [2093, 2349, 2637, 3136, 3520, 4186];
    for (let i = 0; i < 14; i++) {
      this._osc('sine', brilho[(Math.random() * brilho.length) | 0], t + 0.6 + i * 0.09, 0.5, 0.05);
    }
  }
}
