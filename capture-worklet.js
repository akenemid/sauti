/* Sauti Écoute — capture audio.
   Mélange les canaux en mono, ramène le signal à 16 kHz (filtre passe-bas puis interpolation)
   et livre des trames de 512 échantillons (32 ms) au programme principal. */
'use strict';

class Resampler {
  constructor(inRate, outRate) {
    this.pass = inRate === outRate;
    this.step = inRate / outRate;
    const M = 24, taps = 2 * M + 1;
    const fc = Math.min(0.5, 0.45 * outRate / inRate);      // fréquence de coupure, en cycles par échantillon d'entrée
    const h = new Float32Array(taps);
    let sum = 0;
    for (let n = 0; n < taps; n++) {
      const k = n - M;
      const sinc = k === 0 ? 2 * fc : Math.sin(2 * Math.PI * fc * k) / (Math.PI * k);
      h[n] = sinc * (0.5 - 0.5 * Math.cos(2 * Math.PI * n / (taps - 1)));
      sum += h[n];
    }
    for (let n = 0; n < taps; n++) h[n] /= sum;
    this.h = h; this.M = M;
    this.buf = new Float32Array(0);
    this.pos = M;                                            // position (fractionnaire) du prochain échantillon de sortie
  }
  fir(c) {
    const h = this.h, b = this.buf, start = c - this.M;
    let acc = 0;
    for (let n = 0; n < h.length; n++) acc += h[n] * b[start + n];
    return acc;
  }
  process(x) {
    if (this.pass) return x;
    const b = new Float32Array(this.buf.length + x.length);
    b.set(this.buf); b.set(x, this.buf.length);
    this.buf = b;
    const out = [], M = this.M;
    for (;;) {
      const c = Math.floor(this.pos);
      if (c + 1 + M >= b.length) break;
      const f = this.pos - c, a = this.fir(c);
      out.push(f > 1e-6 ? a + (this.fir(c + 1) - a) * f : a);
      this.pos += this.step;
    }
    const drop = Math.max(0, Math.floor(this.pos) - M);
    if (drop > 0) { this.buf = b.slice(drop); this.pos -= drop; }
    return out;
  }
}

if (typeof registerProcessor === 'function') {
  class SautiCapture extends AudioWorkletProcessor {
    constructor() {
      super();
      this.rs = new Resampler(sampleRate, 16000);
      this.frame = new Float32Array(512);
      this.n = 0;
    }
    process(inputs) {
      const input = inputs[0];
      if (!input || !input.length || !input[0] || !input[0].length) return true;
      let mono = input[0];
      if (input.length > 1) {
        const len = mono.length;
        mono = new Float32Array(len);
        for (let c = 0; c < input.length; c++) { const ch = input[c]; for (let i = 0; i < len; i++) mono[i] += ch[i]; }
        for (let i = 0; i < len; i++) mono[i] /= input.length;
      }
      const out = this.rs.process(mono);
      for (let i = 0; i < out.length; i++) {
        this.frame[this.n++] = out[i];
        if (this.n === 512) {
          const f = this.frame;
          this.port.postMessage(f, [f.buffer]);
          this.frame = new Float32Array(512);
          this.n = 0;
        }
      }
      return true;
    }
  }
  registerProcessor('sauti-capture', SautiCapture);
}
if (typeof module !== 'undefined' && module.exports) module.exports = { Resampler };
