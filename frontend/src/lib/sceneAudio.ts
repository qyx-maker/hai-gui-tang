// 只有用户主动开声才创建。每个声源独立衰减，敲击次数与现场动作一一对应。
export function sceneAudio() {
  const ctx = new AudioContext();
  function note(f: number, pan: number, level: number, decay: number, delay = 0) {
    const at = ctx.currentTime + delay;
    const osc = ctx.createOscillator(), gain = ctx.createGain(), pos = ctx.createStereoPanner();
    pos.pan.value = pan;
    osc.frequency.value = f;
    gain.gain.setValueAtTime(0, at);
    gain.gain.linearRampToValueAtTime(level, at + .005);
    gain.gain.exponentialRampToValueAtTime(.0001, at + decay);
    osc.connect(pos).connect(gain).connect(ctx.destination);
    osc.start(at); osc.stop(at + decay);
  }
  function play(action: string) {
    if (action === "up" || action === "down") {
      note(55, .2, .12, 1.35);
      for (let i=0;i<7;i++) note(84+i*2,.4,.038,.18,i*.12);
      note(743, .7, .035, 1.3, .85);
      if (action === "down") note(107, -.23, .13, .32, 1.24);
    } else if (action === "tilt" || action === "woman" || action === "man") {
      for (let i=0;i<14;i++) note(280+i*15, -.35+i*.05, .019, .14, i*.023);
      note(519, .45, .043, .31, .8);
    } else if (action === "glass" || action === "curtain") {
      for (let i=0;i<36;i++) note(130+Math.random()*340,-.65+i*.03,.012,.1,i*.02);
      note(67,-.2,.12,.2,.92); note(62,-.2,.1,.19,1.13);
    } else if (action === "loosen" || action === "rewind") {
      for (let i=0;i<5;i++) note(180+i*7,.71,.05,.08,i*.086);
      note(328,-.63,.033,1.12,.51);
    } else if (action === "strike") {
      [131, 207, 311, 478, 661, 911, 1303].forEach((hz, i) => note(hz, .65, .105/(1+i*.4), 3-i*.41));
    } else if (action === "listen") {
      note(97,-.28,.27,.43,.3); note(217,-.28,.15,.15,.3);
    } else if (action === "bells") {
      for (const delay of [0, .38]) {
        note(1492,-.75,.048,.88,delay); note(2078,-.72,.021,.7,delay);
      }
    } else if (action === "table" || action === "m1") {
      for(let i=0;i<12;i++) note(68+i*5,0,.046,.32,i*.042);
    } else if (action === "pour" || action === "place") {
      for(let i=0;i<42;i++) note(300+Math.random()*630, Math.random()-.5,.018,.05,i*.012);
    } else note(217,0,.044,.13);
  }
  return {play, close: () => void ctx.close()};
}
