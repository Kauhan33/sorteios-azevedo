// Confetes com física simples (gravidade, arrasto, balanço e giro 3D falso).

const rnd = (a, b) => a + Math.random() * (b - a);

export class Confete {
  constructor(canvas, cores) {
    this.cv = canvas;
    this.ctx = canvas.getContext('2d');
    this.cores = cores?.length ? cores : ['#7A1232', '#C9A24A', '#FFFFFF'];
    this.p = [];
    this.rodando = false;
    this._quadro = this._quadro.bind(this);
    this._tam = () => {
      this.dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = innerWidth * this.dpr;
      canvas.height = innerHeight * this.dpr;
    };
    this._tam();
    window.addEventListener('resize', this._tam);
  }

  destruir() {
    window.removeEventListener('resize', this._tam);
    this.p = [];
  }

  /** Rajada a partir de (x, y) em px da tela, ângulo em graus (0 = direita, -90 = cima). */
  explosao({ x, y, angulo = -90, abertura = 70, qtd = 160, forca = 18 }) {
    const d = this.dpr;
    for (let i = 0; i < qtd; i++) {
      const a = ((angulo + rnd(-abertura / 2, abertura / 2)) * Math.PI) / 180;
      const v = rnd(forca * 0.45, forca) * d;
      this.p.push({
        x: x * d, y: y * d, vx: Math.cos(a) * v, vy: Math.sin(a) * v,
        w: rnd(6, 12) * d, h: rnd(10, 18) * d, rot: rnd(0, 6.28), vr: rnd(-0.25, 0.25),
        osc: rnd(0, 6.28), vosc: rnd(0.05, 0.16), cor: this.cores[(Math.random() * this.cores.length) | 0],
        forma: Math.random() < 0.22 ? 'circulo' : 'fita', vida: 1,
      });
    }
    if (!this.rodando) { this.rodando = true; requestAnimationFrame(this._quadro); }
  }

  /** Chuva suave caindo do topo por alguns segundos. */
  chuva(ms = 4000) {
    const fim = performance.now() + ms;
    const passo = () => {
      if (performance.now() > fim) return;
      this.explosao({ x: rnd(0, innerWidth), y: -20, angulo: 90, abertura: 30, qtd: 6, forca: 4 });
      setTimeout(passo, 90);
    };
    passo();
  }

  _quadro() {
    const { ctx, cv } = this;
    ctx.clearRect(0, 0, cv.width, cv.height);
    const g = 0.32 * this.dpr;
    this.p = this.p.filter((p) => p.y < cv.height + 40 && p.vida > 0);
    for (const p of this.p) {
      p.vx *= 0.985;
      p.vy = p.vy * 0.985 + g;
      p.osc += p.vosc;
      p.x += p.vx + Math.sin(p.osc) * 1.2 * this.dpr;
      p.y += p.vy;
      p.rot += p.vr;
      if (p.vy > 0) p.vy = Math.min(p.vy, 5.5 * this.dpr);
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rot);
      ctx.fillStyle = p.cor;
      if (p.forma === 'circulo') {
        ctx.beginPath();
        ctx.ellipse(0, 0, p.w * 0.45, p.w * 0.45 * Math.abs(Math.cos(p.osc)), 0, 0, 6.28);
        ctx.fill();
      } else {
        ctx.fillRect(-p.w / 2, (-p.h / 2) * Math.cos(p.osc), p.w, p.h * Math.cos(p.osc));
      }
      ctx.restore();
    }
    if (this.p.length) requestAnimationFrame(this._quadro);
    else { this.rodando = false; ctx.clearRect(0, 0, cv.width, cv.height); }
  }
}
