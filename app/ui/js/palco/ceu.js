// Fundo vivo do palco: ondas de seda (como na moldura Azevedo) + partículas.
// A intensidade sobe durante a contagem e o "pulso" acompanha cada batida.

const rnd = (a, b) => a + Math.random() * (b - a);

function rgba(hex, a) {
  const h = hex.replace('#', '');
  const n = parseInt(h.length === 3 ? h.replace(/./g, '$&$&') : h, 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}

export class Ceu {
  constructor(canvas, tema) {
    this.cv = canvas;
    this.ctx = canvas.getContext('2d');
    const p = tema.palco ?? {};
    this.fundo = tema.cores?.['palco-fundo'] ?? '#0A0406';
    this.ondas = p.ondas ?? ['#7A1232', '#3B0715', '#C9A24A'];
    this.cfgPart = { tipo: 'brilho', cores: ['#F1DFA6', '#C9A24A'], quantidade: 90, ...(p.particulas ?? {}) };
    this.intensidade = 0.25;
    this.pulsoV = 0;
    this.t = 0;
    this.particulas = [];
    this.faiscas = [];
    this._redimensionar = this._redimensionar.bind(this);
    this._quadro = this._quadro.bind(this);
  }

  iniciar() {
    window.addEventListener('resize', this._redimensionar);
    this._redimensionar();
    for (let i = 0; i < this.cfgPart.quantidade; i++) this.particulas.push(this._nova(true));
    this.ultimo = performance.now();
    this.raf = requestAnimationFrame(this._quadro);
  }

  parar() {
    cancelAnimationFrame(this.raf);
    window.removeEventListener('resize', this._redimensionar);
  }

  pulso(forca = 1) { this.pulsoV = Math.min(1.5, this.pulsoV + forca); }

  /** Explosão de faíscas a partir do centro (revelação). */
  festa(x = this.w / 2, y = this.h * 0.45) {
    for (let i = 0; i < 160; i++) {
      const a = rnd(0, Math.PI * 2);
      const v = rnd(2, 13) * this.dpr;
      this.faiscas.push({ x: x * this.dpr, y: y * this.dpr, vx: Math.cos(a) * v, vy: Math.sin(a) * v, vida: 1, r: rnd(1, 3) * this.dpr,
        cor: this.cfgPart.cores[i % this.cfgPart.cores.length] });
    }
    this.pulso(1.5);
  }

  _redimensionar() {
    this.dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    this.w = window.innerWidth;
    this.h = window.innerHeight;
    this.cv.width = this.w * this.dpr;
    this.cv.height = this.h * this.dpr;
  }

  _nova(inicio = false) {
    const W = this.w * this.dpr;
    const H = this.h * this.dpr;
    const tipo = this.cfgPart.tipo;
    const cai = tipo === 'neve';
    return {
      x: rnd(0, W),
      y: inicio ? rnd(0, H) : cai ? -10 : H + 10,
      r: rnd(0.6, tipo === 'neve' ? 3 : 2.2) * this.dpr,
      vy: (cai ? rnd(0.3, 1.1) : -rnd(0.15, 0.7)) * this.dpr,
      vx: rnd(-0.2, 0.2) * this.dpr,
      fase: rnd(0, Math.PI * 2),
      cor: this.cfgPart.cores[(Math.random() * this.cfgPart.cores.length) | 0],
    };
  }

  _fita(ctx, W, H, base, amp, freq, vel, fase, cor, invertida) {
    const pts = [];
    for (let x = -20; x <= W + 20; x += 18 * this.dpr) {
      const nx = x / W;
      const y = base + amp * Math.sin(nx * freq + this.t * vel + fase) + amp * 0.45 * Math.sin(nx * freq * 2.3 - this.t * vel * 0.7 + fase * 1.7)
        + (invertida ? -1 : 1) * (nx - 0.5) * H * 0.22;
      pts.push([x, y]);
    }
    ctx.beginPath();
    ctx.moveTo(-20, invertida ? 0 : H);
    for (const [x, y] of pts) ctx.lineTo(x, y);
    ctx.lineTo(W + 20, invertida ? 0 : H);
    ctx.closePath();
    const g = ctx.createLinearGradient(0, invertida ? 0 : H, 0, base);
    g.addColorStop(0, rgba(cor, 0.85));
    g.addColorStop(1, rgba(cor, 0));
    ctx.fillStyle = g;
    ctx.fill();
    return pts;
  }

  _quadro(agora) {
    const dt = Math.min(50, agora - this.ultimo) / 1000;
    this.ultimo = agora;
    this.t += dt * (0.25 + this.intensidade * 1.6 + this.pulsoV * 0.8);
    this.pulsoV *= 0.92;

    const ctx = this.ctx;
    const W = this.cv.width;
    const H = this.cv.height;
    const [c1, c2, ouro] = this.ondas;
    const brilho = 0.35 + this.intensidade * 0.5 + this.pulsoV * 0.4;

    ctx.globalCompositeOperation = 'source-over';
    ctx.fillStyle = this.fundo;
    ctx.fillRect(0, 0, W, H);

    // luz central
    const rad = ctx.createRadialGradient(W / 2, H * 0.45, 0, W / 2, H * 0.45, Math.max(W, H) * 0.55);
    rad.addColorStop(0, rgba(ouro, 0.07 + brilho * 0.1));
    rad.addColorStop(0.5, rgba(c1, 0.08 + brilho * 0.06));
    rad.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, W, H);

    // fitas de seda (embaixo e em cima, espelhadas)
    const linhas = [];
    linhas.push(this._fita(ctx, W, H, H * 0.86, H * 0.05, 3.2, 0.5, 0, c2, false));
    linhas.push(this._fita(ctx, W, H, H * 0.92, H * 0.045, 2.4, 0.7, 2, c1, false));
    linhas.push(this._fita(ctx, W, H, H * 0.12, H * 0.05, 2.8, 0.55, 4, c2, true));
    linhas.push(this._fita(ctx, W, H, H * 0.07, H * 0.04, 2.1, 0.65, 1, c1, true));

    // filetes dourados nas bordas das fitas
    ctx.globalCompositeOperation = 'lighter';
    ctx.lineWidth = 1.3 * this.dpr;
    ctx.shadowColor = ouro;
    ctx.shadowBlur = 12 * this.dpr * brilho;
    for (const [i, pts] of linhas.entries()) {
      if (i % 2) continue;
      ctx.strokeStyle = rgba(ouro, 0.25 + brilho * 0.35);
      ctx.beginPath();
      pts.forEach(([x, y], k) => (k ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.stroke();
    }
    ctx.shadowBlur = 0;

    // partículas
    for (let i = 0; i < this.particulas.length; i++) {
      const p = this.particulas[i];
      const vel = 1 + this.intensidade * 2.5 + this.pulsoV * 2;
      p.y += p.vy * vel;
      p.x += p.vx * vel + Math.sin(this.t * 2 + p.fase) * 0.2 * this.dpr;
      if (p.y < -12 || p.y > H + 12 || p.x < -12 || p.x > W + 12) { this.particulas[i] = this._nova(); continue; }
      const a = (0.35 + 0.65 * Math.abs(Math.sin(this.t * 3 + p.fase))) * Math.min(1, brilho + 0.2);
      const r = p.r * (1 + this.pulsoV * 0.6);
      const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r * 4);
      g.addColorStop(0, rgba(p.cor, a));
      g.addColorStop(1, rgba(p.cor, 0));
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(p.x, p.y, r * 4, 0, Math.PI * 2);
      ctx.fill();
    }

    // faíscas da festa
    this.faiscas = this.faiscas.filter((f) => f.vida > 0);
    for (const f of this.faiscas) {
      f.x += f.vx; f.y += f.vy; f.vx *= 0.96; f.vy = f.vy * 0.96 + 0.06 * this.dpr; f.vida -= 0.012;
      ctx.fillStyle = rgba(f.cor, Math.max(0, f.vida));
      ctx.beginPath();
      ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
      ctx.fill();
    }

    this.raf = requestAnimationFrame(this._quadro);
  }
}
