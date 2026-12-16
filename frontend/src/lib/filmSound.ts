// 短促、只随操作发声。每次放映独享声场，退出或静音即销毁。
export function filmSound(id: string) {
  const audio = new AudioContext();
  let master: GainNode;
  function strike(hz: number, delay: number, duration: number, strength: number, pan = 0) {
    const t = audio.currentTime + delay;
    const osc = audio.createOscillator();
    const env = audio.createGain();
    const pos = audio.createStereoPanner();
    pos.pan.value = pan;
    osc.type = "sine";
    osc.frequency.setValueAtTime(hz, t);
    osc.frequency.exponentialRampToValueAtTime(hz * .94, t + duration);
    env.gain.setValueAtTime(.0001, t);
    env.gain.linearRampToValueAtTime(strength, t + .009);
    env.gain.exponentialRampToValueAtTime(.0001, t + duration);
    osc.connect(env).connect(pos).connect(master);
    osc.start(t); osc.stop(t + duration);
  }
  const voices: Record<string, number> = {
    sealed_well: 184, last_bus: 79, the_third_minute: 396, night_watch: 253,
    echo_valley: 126, paper_children: 89, the_fourth_beat: 165, slow_reflection: 343,
  };
  function play(frame: number, found = false) {
    if (audio.state === "closed") return;
    // 快速翻格时淡出上一格，包括尚未响起的敲击。
    master?.gain.setTargetAtTime(0, audio.currentTime, .006);
    master = audio.createGain();
    master.gain.value = 0.12;
    master.connect(audio.destination);
    const f = voices[id] ?? 150;
    strike(920, 0, .045, .28);
    strike(54 + frame, 0, 1.35, .55);
    if (id === "the_fourth_beat") {
      const count = [3, 2, 2, 4][frame];
      for (let i = 0; i < count; i++) strike(f, .28 * i, .53, .67, -.4);
      const reply = count * .28 + .14;
      strike(f * .63, reply, .25, .85, .7);
      if (frame === 2) strike(f, reply + .46, .53, .67, -.4);
    } else if (id === "night_watch" && frame >= 2) {
      strike(f, .1, .19, .7, frame === 2 ? -.72 : .72);
      if (frame === 2) strike(f, .35, .19, .7, -.72);
    } else if (id === "echo_valley" && (frame === 0 || frame === 3)) {
      for (let i = 0; i < 4; i++) strike(f, i * .32, .63, .8 / (1 + i), i % 2 ? .6 : -.6);
    } else {
      strike(f, .05, 1.8, .31, -.35);
      strike(f * 1.022, .13, 1.85, .31, .35);
    }
    if (found || (id === "slow_reflection" && frame === 3)) {
      strike(1011, .35, .77, .27, .7); strike(1224, .54, .9, .18, .75);
    }
  }
  return { play, close: () => { void audio.close(); } };
}
