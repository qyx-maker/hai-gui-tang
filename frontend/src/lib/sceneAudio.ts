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
    if (action === "strike") {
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
