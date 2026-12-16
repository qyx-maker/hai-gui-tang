/* 海龟汤 · 联机版前端（无构建，原生 JS）
   视图：auth 登录 / home 房间列表 / game 游戏 / admin 管理 */
(() => {
  const $ = (s) => document.querySelector(s);
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };

  const S = {
    token: localStorage.getItem("hgt.token") || "",
    guest: null,
    invitedRoom: null,
    me: null,
    ws: null,
    roomReady: false,
    state: null,
    room: null,
    view: "boot",
    homeMode: "tutorial",
    catalog: null,
    authMode: "login",
    lastKey: "",
    lastSeq: 0,
    composeMode: "ask",
    replyClue: null,
    discussionRefs: [],
    surfaceQuote: null,
    mechanismMode: "ask",
    readingReturn: null,
    tableOpen: false,
    tableRound: null,
    newMessages: 0,
    privateRound: {},
    groupMode: false,
    teammates: new Set(),
    giveUpTimer: null,
    leaveArmed: false,
    leaving: false,
    pendingRoom: null,
    managedRoom: null,
    creatorRoom: null,
    adminTimer: null,
  };

  /* ---------------- 网络 ---------------- */

  async function api(path, { method = "GET", body, signal } = {}) {
    const token = S.token || S.guest?.token;
    const res = await fetch(path, {
      method,
      signal,
      headers: {
        "content-type": "application/json",
        ...(token ? { authorization: "Bearer " + token } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    let data = {};
    try {
      data = await res.json();
    } catch {
      /* 非 JSON */
    }
    if (!res.ok) {
      const msg = data.detail || data.message || `请求失败（${res.status}）`;
      const error = new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
      error.status = res.status;
      throw error;
    }
    return data;
  }

  function send(obj) {
    if ((!S.roomReady && obj.type !== "adult_reply") || S.ws?.readyState !== WebSocket.OPEN) {
      if (!S.leaving) toast("房间连接未就绪，请稍后再试");
      return false;
    }
    S.ws.send(JSON.stringify(obj));
    return true;
  }

  /* ---------------- 视图 ---------------- */

  const ambienceProfiles = {
    paper: {notes: [52, 78, 114], drift: 0.23, filter: 370},
    glass: {notes: [58, 83, 121], drift: 0.16, filter: 510},
    echo: {notes: [46, 69, 138], drift: 0.12, filter: 290},
  };
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let ambienceRound = "";
  let ambienceAudio = null;
  let ambienceGain = null;
  let cueRound = "";
  let cueSeen = false;
  let glassStage = "quiet";

  function availableAmbience(state) {
    return S.view === "game" && state?.phase === "playing" && Object.hasOwn(ambienceProfiles, state.ambience)
      ? state.ambience : "";
  }

  function renderRoomAmbience(state) {
    const profile = availableAmbience(state);
    const round = profile ? `${state.room}/${state.round_id}` : "";
    if (ambienceRound && ambienceRound !== round) stopRoomAmbience();
    $("#roomAmbienceToggle").hidden = !profile;
    $("#roomScareToggle").hidden = !profile || profile === "echo" || reducedMotion.matches;
    if (cueRound !== round) {
      cueRound = round;
      cueSeen = !!state?.ambience_cue;
      return;
    }
    if (!profile || !state.ambience_cue || cueSeen) return;
    cueSeen = true;
    if (ambienceRound && !document.hidden) playAmbienceCue(profile);
  }

  function playAmbienceCue(profile) {
    if (ambienceAudio?.state === "running" && ambienceGain) {
      const time = ambienceAudio.currentTime;
      ambienceGain.cancelScheduledValues(time);
      ambienceGain.setTargetAtTime(0.24, time, 0.3);
      ambienceGain.setTargetAtTime(0.18, time + 1.1, 0.6);
    }
    if (profile === "echo") return;
    glassStage = "waiting";
    syncTableGlass();
  }

  function syncTableGlass() {
    const glass = $("#tableGlass");
    const profile = $("#app").dataset.ambience;
    glass.hidden = !S.tableOpen || !profile || profile === "echo";
    if (glassStage === "motion" && (glass.hidden || document.hidden || reducedMotion.matches)) glassStage = "still";
    if (glassStage === "waiting" && !glass.hidden && !document.hidden) {
      glassStage = $("#app").dataset.strongScare && !reducedMotion.matches ? "motion" : "still";
    }
    if (glass.dataset.stage !== glassStage) glass.dataset.stage = glassStage;
  }

  function stopScare() {
    if (glassStage === "motion") glassStage = "still";
    delete $("#app").dataset.strongScare;
    $("#roomScareToggle").setAttribute("aria-pressed", "false");
    syncTableGlass();
  }

  function stopRoomAmbience() {
    stopScare();
    const audio = ambienceAudio;
    ambienceAudio = null;
    ambienceGain = null;
    ambienceRound = "";
    delete $("#app").dataset.ambience;
    glassStage = "quiet";
    syncTableGlass();
    $("#roomAmbienceToggle").setAttribute("aria-pressed", "false");
    if (audio) audio.close().catch(() => {});
  }

  function startRoomAmbience(profile) {
    ambienceRound = `${S.state.room}/${S.state.round_id}`;
    $("#app").dataset.ambience = profile;
    glassStage = S.state.ambience_cue ? "still" : "quiet";
    syncTableGlass();
    $("#roomAmbienceToggle").setAttribute("aria-pressed", "true");
    const Audio = window.AudioContext || window.webkitAudioContext;
    if (!Audio) return toast("当前浏览器无法播放氛围配乐");
    let audio;
    try {
      audio = new Audio();
      ambienceAudio = audio;
      const {notes, drift, filter} = ambienceProfiles[profile];
      const mix = audio.createGain();
      ambienceGain = mix.gain;
      mix.gain.setValueAtTime(0, audio.currentTime);
      mix.gain.linearRampToValueAtTime(0.18, audio.currentTime + 1.8);
      mix.connect(audio.destination);
      const lowpass = audio.createBiquadFilter();
      lowpass.type = "lowpass";
      lowpass.frequency.value = filter;
      lowpass.connect(mix);
      for (const [index, note] of notes.entries()) {
        const voice = audio.createOscillator();
        voice.type = index === 2 ? "sine" : "triangle";
        voice.frequency.value = note;
        const level = audio.createGain();
        level.gain.value = 0.13 / (index + 1);
        const pulse = audio.createOscillator();
        pulse.frequency.value = drift * (1 + index * 0.39);
        const depth = audio.createGain();
        depth.gain.value = level.gain.value * 0.72;
        pulse.connect(depth).connect(level.gain);
        voice.connect(level).connect(lowpass);
        pulse.start();
        voice.start();
      }
      audio.resume().catch(() => {
        if (ambienceAudio !== audio) return;
        ambienceAudio = null;
        ambienceGain = null;
        audio.close().catch(() => {});
        toast("配乐未能播放，画面氛围已开启");
      });
    } catch {
      ambienceAudio = null;
      ambienceGain = null;
      if (audio) audio.close().catch(() => {});
      toast("配乐未能播放，画面氛围已开启");
    }
  }

  $("#roomAmbienceToggle").onclick = () => {
    const profile = availableAmbience(S.state);
    if (!profile) return;
    if (ambienceRound) stopRoomAmbience();
    else startRoomAmbience(profile);
  };

  $("#roomScareToggle").onclick = () => {
    const profile = availableAmbience(S.state);
    if (!profile || profile === "echo" || reducedMotion.matches) return;
    if ($("#app").dataset.strongScare) {
      stopScare();
      return;
    }
    if (!ambienceRound) startRoomAmbience(profile);
    $("#app").dataset.strongScare = "on";
    $("#roomScareToggle").setAttribute("aria-pressed", "true");
  };

  reducedMotion.addEventListener("change", () => {
    if (reducedMotion.matches) stopScare();
    renderRoomAmbience(S.state);
  });
  document.addEventListener("visibilitychange", () => {
    syncTableGlass();
    const audio = ambienceAudio;
    if (audio) (document.hidden ? audio.suspend() : audio.resume()).catch(() => {});
  });
  window.addEventListener("pagehide", stopRoomAmbience);

  function show(view) {
    if (S.view !== view) $("#surfaceDialog").close();
    if (S.view !== view) $("#friendsDialog").close();
    S.view = view;
    if (view === "auth" || view === "home") {
      S.privateRound = {};
      renderRoundResult();
    }
    if (view !== "game") {
      cueRound = "";
      stopRoomAmbience();
      if (S.tableOpen) setTableMode(false);
      setRoomMenu(false);
      $("#roomSideDialog").close();
      $("#keyboardMembersDialog").close();
      $("#nextRoundDialog").close();
      $("#clueDialog").close();
      $("#starterDialog").close();
      $("#prankDialog").close();
      $("#roomInviteDialog").close();
      $("#roundAwardsDialog").close();
      $("#roundReviewDialog").close();
      clearPrankActions();
    }
    if (view !== "home") setHomeMenu(false);
    hidePuzzleTip();
    $("#boot").hidden = view !== "boot";
    $("#auth").hidden = view !== "auth";
    $("#home").hidden = view !== "home";
    $("#app").hidden = view !== "game";
    $("#admin").hidden = view !== "admin";
    $("#creator").hidden = view !== "creator";
    $("#profile").hidden = view !== "profile";
    document.body.classList.toggle("room-open", view === "game");
    updateRoomViewport();
  }

  let toastTimer = null;
  function toast(text) {
    const t = $("#toast");
    t.textContent = text;
    t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("show"), 2600);
  }

  /* ---------------- 认证 ---------------- */

  function setAuthMode(mode) {
    S.authMode = mode;
    $("#tabLogin").classList.toggle("on", mode === "login");
    $("#tabRegister").classList.toggle("on", mode === "register");
    $("#pass2Wrap").hidden = mode !== "register";
    $("#authGo").textContent = mode === "login" ? "登录" : "立即注册";
    $("#authPass").autocomplete = mode === "login" ? "current-password" : "new-password";
    $("#authMsg").textContent = "";
  }

  async function doAuth() {
    const button = $("#authGo");
    if (button.disabled) return;
    const username = $("#authUser").value.trim();
    const password = $("#authPass").value;
    const msg = $("#authMsg");
    msg.className = "msg";

    if (!username || !password) return (msg.textContent = "用户名和密码都要填");
    if (S.authMode === "register") {
      if (username.length < 3) return (msg.textContent = "用户名至少 3 个字符");
      if (password.length < 8) return (msg.textContent = "密码至少 8 位");
      if (password !== $("#authPass2").value) return (msg.textContent = "两次密码不一样");
      button.disabled = true;
      try {
        const r = await api("/api/register", { method: "POST", body: { username, password } });
        $("#authPass").value = "";
        $("#authPass2").value = "";
        setAuthMode("login");
        msg.className = "msg ok";
        msg.textContent = r.message;
      } catch (e) {
        msg.className = "msg bad";
        msg.textContent = e.message;
      } finally {
        button.disabled = false;
      }
      return;
    }

    try {
      const r = await api("/api/login", { method: "POST", body: { username, password } });
      S.token = r.token;
      S.me = r.user;
      localStorage.setItem("hgt.token", r.token);
      startWebPresence();
      $("#authPass").value = "";
      await enterHome(initialHomeMode());
    } catch (e) {
      msg.className = "msg bad";
      msg.textContent = e.message;
    }
  }

  async function logout() {
    try {
      await api("/api/logout", { method: "POST" });
    } catch {
      /* ignore */
    }
    forgetRoom();
    stopWebPresence();
    S.token = "";
    S.me = null;
    $("#feedbackDialog").close();
    localStorage.removeItem("hgt.token");
    closeWs();
    show("auth");
  }

  function showBoot(message, retry = false) {
    $("#bootStatus").textContent = message;
    $("#bootRetry").hidden = !retry;
    show("boot");
  }

  async function boot() {
    if (!S.token) return openInvite();
    showBoot("正在恢复登录…");
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    try {
      S.me = await api("/api/me", {signal: controller.signal});
    } catch (error) {
      if (error.status === 401 || error.status === 403) {
        S.token = "";
        localStorage.removeItem("hgt.token");
        await openInvite();
      } else {
        showBoot("暂时连不上服务器。", true);
      }
      return;
    } finally {
      clearTimeout(timeout);
    }

    const invite = new URL(location.href).searchParams.get("room");
    startWebPresence();
    const saved = /^[a-z0-9]{6}$/.test(invite) ? null : rememberedRoom();
    if (saved) {
      showBoot("正在回到上次的房间…");
      enterRoom(saved.code, "", saved.name, {reconnecting: true, proof: saved.proof, restoring: true});
    } else {
      await enterHome(initialHomeMode());
    }
  }

  $("#bootRetry").onclick = boot;

  function invitation() {
    const url = new URL(location.href);
    const code = url.searchParams.get("room")?.trim().toLowerCase();
    if (!/^[a-z0-9]{6}$/.test(code)) return null;
    return {code, invite: new URLSearchParams(url.hash.slice(1)).get("guest") || ""};
  }

  function clearInvitation() {
    const url = new URL(location.href);
    url.searchParams.delete("room");
    if (new URLSearchParams(url.hash.slice(1)).has("guest")) url.hash = "";
    history.replaceState(null, "", url);
  }

  function guestStatus(text) {
    $("#guestJoinStatus").textContent = text;
    $("#guestJoinStatus").hidden = !text;
  }

  async function openInvite({restore = true, message = ""} = {}) {
    const link = invitation();
    show("auth");
    $("#accountAuth").hidden = false;
    $("#guestJoinForm").hidden = true;
    guestStatus(message || (link ? "登录后可直接进入邀请的房间。" : ""));
    if (!link?.invite) return;
    if (restore) {
      try {
        const saved = JSON.parse(sessionStorage.getItem("hgt.guest"));
        if (saved?.code === link.code && saved.token) {
          S.guest = saved;
          enterRoom(link.code, "", "", {reconnecting: true});
          return;
        }
      } catch {
        sessionStorage.removeItem("hgt.guest");
      }
    }
    guestStatus(message || "正在检查邀请…");
    try {
      const room = await api(`/api/invites/${link.code}/preview`, {method: "POST", body: {invite: link.invite}});
      if (S.view !== "auth" || S.token) return;
      $("#guestJoinTitle").textContent = `加入「${room.name}」`;
      $("#guestPassword").value = "";
      $("#guestPasswordRow").hidden = !room.has_password;
      $("#guestPassword").required = room.has_password;
      $("#guestJoinForm").hidden = false;
      $("#accountAuth").hidden = true;
      guestStatus(message);
    } catch (error) {
      if (!S.token && S.view === "auth") guestStatus(error.message);
    }
  }

  function leaveGuest(message) {
    closeWs();
    S.guest = null;
    S.me = null;
    S.room = null;
    contentConsent(null);
    S.state = null;
    S.lastKey = "";
    sessionStorage.removeItem("hgt.guest");
    openInvite({restore: false, message});
  }

  $("#guestAccount").onclick = () => {
    $("#guestJoinForm").hidden = true;
    $("#accountAuth").hidden = false;
    $("#authUser").focus();
  };
  $("#guestJoinForm").onsubmit = async (event) => {
    event.preventDefault();
    const link = invitation();
    if (!link?.invite || S.token) return;
    const button = $("#guestJoinGo");
    button.disabled = true;
    guestStatus("正在加入…");
    try {
      const {token} = await api(`/api/invites/${link.code}/join`, {method: "POST", body: {
        invite: link.invite, nickname: $("#guestNickname").value.trim(), password: $("#guestPassword").value,
      }});
      if (S.token) return;
      S.guest = {code: link.code, token};
      sessionStorage.setItem("hgt.guest", JSON.stringify(S.guest));
      $("#guestPassword").value = "";
      enterRoom(link.code, "", "");
    } catch (error) {
      guestStatus(error.message);
    } finally {
      button.disabled = false;
    }
  };

  let presenceSocket = null;
  let presenceRetry = null;

  function startWebPresence() {
    if (!S.token || !S.me || presenceSocket) return;
    clearTimeout(presenceRetry);
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const socket = new WebSocket(`${proto}://${location.host}/ws/presence?token=${encodeURIComponent(S.token)}`);
    presenceSocket = socket;
    socket.onclose = (event) => {
      if (presenceSocket !== socket) return;
      presenceSocket = null;
      if (event.code !== 4401 && S.token) presenceRetry = setTimeout(startWebPresence, 2000);
    };
  }

  function stopWebPresence() {
    clearTimeout(presenceRetry);
    if (presenceSocket) presenceSocket.close();
    presenceSocket = null;
  }

  window.addEventListener("pagehide", stopWebPresence);
  window.addEventListener("pageshow", startWebPresence);

  function lastRoomKey() {
    return `hgt.last-room.${String(S.me.id).replace(/^u/, "")}`;
  }

  function rememberedRoom() {
    try {
      const room = JSON.parse(localStorage.getItem(lastRoomKey()));
      if (room && /^[a-z0-9]{6}$/.test(room.code)) return room;
    } catch { /* 无效的旧记录 */ }
    return null;
  }

  function forgetRoom() {
    if (S.me) localStorage.removeItem(lastRoomKey());
  }

  /* ---------------- 房间列表 ---------------- */

  function tutorialStorageKey() {
    return `hgt.tutorial-seen.${String(S.me.id).replace(/^u/, "")}`;
  }

  function initialHomeMode() {
    showTutorialStep(0, false);
    return localStorage.getItem(tutorialStorageKey()) ? "hall" : "tutorial";
  }

  async function enterHome(mode = "hall", rememberCurrentRoom = false) {
    if (!rememberCurrentRoom) forgetRoom();
    closeWs();
    contentConsent(null);
    S.state = null;
    S.room = null;
    clearInterval(voteClock);
    S.creatorRoom = null;
    S.puzzles = null;
    S.lastKey = "";
    S.lastSeq = 0;
    $("#feed").innerHTML = "";
    $("#whoTag").textContent = S.me.username + (S.me.role === "admin" ? " · 管理员" : "");
    $("#adminBtn").hidden = S.me.role !== "admin";
    const link = invitation();
    const invited = !!link;
    show("home");
    const loading = showHomeMode(invited ? "hall" : mode);
    if (invited) {
      S.invitedRoom = link.code;
      enterRoom(link.code, "", "", {invited: true});
    }
    await loading;
  }

  const catalogFilters = [
    ["Series", "series", "全部系列"],
    ["Tradition", "tradition", "本格 / 变格", ["本格", "变格"]],
    ["Tone", "tone", "全部汤色", ["清汤", "红汤", "黑汤"]],
    ["Difficulty", "difficulty", "全部难度", ["浅", "中", "深"]],
  ];

  function updateCatalogFilters(prefix, cards) {
    for (const [suffix, field, label, fixed] of catalogFilters) {
      const select = $(`#${prefix}${suffix}`);
      const previous = select.value;
      const options = fixed || [...new Set(cards.map((p) => p[field]).filter(Boolean))];
      select.replaceChildren(new Option(label, ""), ...options.map((value) => new Option(value, value)));
      select.value = options.includes(previous) ? previous : "";
    }
  }

  function filteredCards(prefix, cards) {
    const selected = catalogFilters.map(([suffix, field]) => [field, $(`#${prefix}${suffix}`).value]);
    return cards.filter((p) => selected.every(([field, value]) => !value || p[field] === value));
  }

  /* ---------------- 汤卡详情浮层 ----------------
     鼠标悬停 / 键盘聚焦卡片时显示完整汤面和元信息。
     只读 public_card 的公开字段，汤底永远不会进入浮层。 */

  let tipTimer = 0;
  const touchPuzzle = window.matchMedia("(hover: none)");

  function contentConsent(proposal) {
    const old = $("#adultPrompt");
    if (old && proposal && old.dataset.key === proposal.id + proposal.answered) return;
    old?.remove();
    if (!proposal) return;
    const box = el("dialog", "adult-prompt");
    box.id = "adultPrompt";
    box.dataset.key = proposal.id + proposal.answered;
    const details = el("details");
    details.append(el("summary", "", "展开内容提示"), (proposal.tags || []).join(" · ") || "成人主题");
    const decline = el("button", "btn", proposal.late ? "不加入" : "换一碗");
    decline.onclick = () => send({type:"adult_reply", id:proposal.id, adult:false});
    box.oncancel = e => { e.preventDefault(); decline.click(); };
    box.append(el("h3", "", "18+ 强烈内容 · " + proposal.title), details,
      el("p", "", proposal.late ? "本局已开始。经典版仅显示文字。" : "60 秒内全员同意才开局，拒绝匿名。经典版仅显示文字，新版可进入现场。"), decline);
    if (proposal.answered) box.append(el("p", "", "正在等待其他玩家…"));
    else {
      const agree = el("button", "btn primary", "我已满 18 岁，同意参加");
      agree.onclick = () => send({type:"adult_reply", id:proposal.id, adult:true, visual:false});
      box.append(agree);
    }
    document.body.append(box);
    box.showModal();
  }

  function tipNode() {
    let tip = $("#puzzleTip");
    if (!tip) {
      tip = el("div", "puzzle-tip");
      tip.id = "puzzleTip";
      tip.setAttribute("role", "tooltip");
      tip.hidden = true;
      document.body.appendChild(tip);
    }
    return tip;
  }

  function fillPuzzleDetails(tip, p, hint) {
    tip.replaceChildren(el("div", "pt-title", "《" + p.title + "》"));
    const meta = el("div", "pt-meta");
    [p.series, p.tradition, p.tone, p.difficulty].filter(Boolean)
      .forEach((text) => meta.appendChild(el("span", "chip", text)));
    if (p.per_player) meta.appendChild(el("span", "chip", `基准 ${p.per_player} 问`));
    tip.appendChild(meta);
    if (p.type) tip.appendChild(el("div", "pt-type", "类型 · " + p.type));
    if (isMature(p)) {
      tip.appendChild(el("div", "pt-warn", p.adult ? "强烈内容 · 满 18 岁并同意后显示" : "⚠ 题材偏重，可按同桌偏好换题。"));
    }
    const lines = Array.isArray(p.surface) ? p.surface : String(p.surface || "").split("\n");
    lines.filter((line) => String(line).trim())
      .forEach((line) => tip.appendChild(el("p", "pt-line", line)));
    if (hint) tip.appendChild(el("div", "pt-hint", hint));
  }

  function placeTip(card) {
    const tip = tipNode();
    const gap = 12;
    const r = card.getBoundingClientRect();
    const w = tip.offsetWidth;
    const h = tip.offsetHeight;
    let left = r.right + gap;
    if (left + w > window.innerWidth - gap) left = r.left - w - gap;
    if (left < gap) left = Math.max(gap, (window.innerWidth - w) / 2);
    let top = r.top;
    if (top + h > window.innerHeight - gap) top = Math.max(gap, window.innerHeight - h - gap);
    tip.style.left = Math.round(left) + "px";
    tip.style.top = Math.round(top) + "px";
  }

  function showPuzzleTip(card, p, hint) {
    const tip = tipNode();
    fillPuzzleDetails(tip, p, hint);
    tip.hidden = false;
    placeTip(card);
    requestAnimationFrame(() => tip.classList.add("on"));
  }

  function hidePuzzleTip() {
    clearTimeout(tipTimer);
    const tip = $("#puzzleTip");
    if (tip) {
      tip.classList.remove("on");
      tip.hidden = true;
    }
  }

  function bindPuzzleTip(card, p, hint) {
    card.addEventListener("mouseenter", () => {
      clearTimeout(tipTimer);
      tipTimer = setTimeout(() => showPuzzleTip(card, p, hint), 160);
    });
    card.addEventListener("mouseleave", hidePuzzleTip);
    card.addEventListener("focus", () => showPuzzleTip(card, p, hint));
    card.addEventListener("blur", hidePuzzleTip);
    card.addEventListener("click", hidePuzzleTip);
    card.addEventListener("keydown", (e) => {
      if (e.key === "Escape") hidePuzzleTip();
    });
  }

  window.addEventListener("scroll", hidePuzzleTip, true);
  window.addEventListener("resize", hidePuzzleTip);

  // 只公开「题材偏重」，不在界面点名死亡或超自然——那是谜底的一部分。
  function isMature(p) {
    return !!p.mature;
  }

  function puzzleCard(p, click, detail = "", tipHint = "", canAct = true) {
    const preview = touchPuzzle.matches;
    const card = el(click || preview ? "button" : "article", "pcard");
    if (card.tagName === "BUTTON") card.type = "button";
    card.appendChild(el("div", "t", p.title));
    const tags = [...(p.series === "新手教程" ? [p.series] : [p.tradition, p.tone]), p.difficulty, `基准 ${p.per_player} 问`];
    card.appendChild(el("div", "meta", tags.filter(Boolean).join(" · ")));
    if (isMature(p)) {
      const line = el("div", "pcard-warn");
      line.appendChild(el("span", "", p.adult ? "强烈内容" : "⚠ 题材偏重"));
      card.appendChild(line);
    }
    card.appendChild(el("div", "line", [].concat(p.surface || []).join(" ")));
    if (detail) card.appendChild(el("span", "puzzle-action", detail));
    if (preview) {
      card.setAttribute("aria-haspopup", "dialog");
      card.onclick = () => openPuzzlePreview(p, canAct ? click : null, detail);
    } else {
      if (click) card.onclick = click;
      if (!click) card.tabIndex = 0;
      if (click) card.disabled = !canAct;
      bindPuzzleTip(card, p, tipHint || (click ? "点击开始" : "想玩这碗？先建房或进房，再在房间里选它"));
    }
    return card;
  }

  function openPuzzlePreview(puzzle, action, label) {
    const dialog = $("#surfaceDialog");
    const body = $("#surfaceDialogBody");
    const button = $("#surfaceDialogAction");
    $("#surfaceDialogTitle").textContent = "汤面";
    fillPuzzleDetails(body, puzzle);
    button.hidden = !action;
    button.textContent = label;
    button.onclick = action ? () => {
      dialog.close();
      action();
    } : null;
    dialog.showModal();
    body.scrollTop = 0;
  }

  function renderCatalog() {
    const cards = filteredCards("hall", S.catalog?.hall || []).map((p) => puzzleCard(p));
    $("#hallCatalog").replaceChildren(...(cards.length ? cards : [el("p", "hint", "没有匹配的汤。")]));
  }

  async function showHomeMode(mode) {
    S.homeMode = mode;
    $("#tutorialHome").hidden = mode !== "tutorial";
    $("#hallHome").hidden = mode !== "hall";
    try {
      const catalog = api("/api/puzzles/catalog");
      const [result] = await Promise.all([catalog, mode === "hall" ? loadRooms() : null]);
      if (!S.token) return;
      S.catalog = result;
      $("#tutorialPuzzles").replaceChildren(...result.tutorials.map((p) =>
        puzzleCard(p, () => enterRoom("", "", "新手练习", {tutorialId: p.id}), "单人练习")));
      updateCatalogFilters("hall", result.hall);
      renderCatalog();
    } catch (error) {
      if (S.view === "home") toast(error.message);
    }
  }

  const tutorialSteps = [...document.querySelectorAll(".tutorial-step")];
  const tutorialTrack = [...document.querySelectorAll(".tutorial-track span")];
  let tutorialStep = 0;

  function showTutorialStep(index, focus = true) {
    tutorialStep = index;
    tutorialSteps.forEach((step, i) => {
      step.hidden = i !== index;
      tutorialTrack[i].classList.toggle("on", i <= index);
    });
    $("#tutorialProgress").textContent = `第 ${index + 1} 步，共 ${tutorialSteps.length} 步`;
    $("#tutorialPrevious").disabled = index === 0;
    $("#tutorialNext").textContent = index === tutorialSteps.length - 1 ? "进入海龟汤大厅" : "下一步";
    if (focus) tutorialSteps[index].querySelector("h3").focus();
  }

  function leaveTutorial() {
    localStorage.setItem(tutorialStorageKey(), "1");
    showHomeMode("hall");
    $("#hallTitle").focus();
  }

  tutorialTrack[0].classList.add("on");
  $("#tutorialPrevious").onclick = () => showTutorialStep(tutorialStep - 1);
  $("#tutorialNext").onclick = () => {
    if (tutorialStep === tutorialSteps.length - 1) leaveTutorial();
    else showTutorialStep(tutorialStep + 1);
  };
  $("#openSoupHall").onclick = leaveTutorial;
  $("#openTutorials").onclick = () => {
    showHomeMode("tutorial");
    showTutorialStep(0);
  };

  async function loadRooms() {
    try {
      const { rooms } = await api("/api/rooms");
      renderRooms(rooms);
    } catch (e) {
      toast(e.message);
    }
  }

  function renderRooms(rooms) {
    const box = $("#roomList");
    box.innerHTML = "";
    $("#newRoomBtn").disabled = S.me.role !== "admin" && rooms.some((r) => r.mine);
    if (!rooms.length) {
      box.appendChild(el("p", "empty", "你还没有自建房间。也可以用朋友给的房间码加入。"));
      return;
    }
    rooms.forEach((r) => {
      const card = el("button", "roomcard" + (r.status !== "active" ? " pending" : ""));
      const top = el("div", "rc-top");
      top.appendChild(el("span", "rc-name", r.name));
      if (r.mode === "mechanism") top.appendChild(el("span", "chip", "机制汤房"));
      if (r.mode === "guided") top.appendChild(el("span", "chip", "新人路线"));
      if (r.mine) top.appendChild(el("span", "chip amber", "我的"));
      if (r.has_password) top.appendChild(el("span", "chip", "🔒 口令"));
      card.appendChild(top);

      const meta = el("div", "rc-meta");
      meta.appendChild(el("span", "", "房主 " + r.host));
      meta.appendChild(el("span", "", r.online ? `${r.online} 人在玩` : "还没人进"));
      meta.appendChild(el("span", "rc-code", r.code));
      card.appendChild(meta);

      if (r.status !== "active") {
        card.appendChild(el("div", "rc-status", r.status === "banned" ? "房间已封禁" : "房间不可用"));
      }
      card.onclick = () => pickRoom(r);
      const room = el("div", "room-entry");
      room.appendChild(card);
      if (r.can_manage && r.status === "active") {
        const manage = el("button", "ghost", "管理房间");
        manage.onclick = () => openRoomManagement(r);
        room.appendChild(manage);
      }
      box.appendChild(room);
    });
  }

  function pickRoom(r) {
    if (r.status !== "active") {
      toast("这个房间暂不可用");
      return;
    }
    if (r.has_password) {
      openPwd(r);
    } else {
      enterRoom(r.code, "", r.name);
    }
  }

  function openPwd(r = null, code = "") {
    S.pendingRoom = r;
    $("#pwdTitle").textContent = r ? r.name : "加入房间";
    $("#pwdDesc").textContent = r ? "这个房间设有口令。" : "";
    $("#joinCode").hidden = !!r;
    $("#joinCode").value = code;
    $("#pwdInput").value = "";
    $("#pwdMsg").textContent = "";
    $("#pwdGo").disabled = false;
    $("#pwdModal").hidden = false;
    (r || code ? $("#pwdInput") : $("#joinCode")).focus();
  }

  function renderInviteLink(guestInvite) {
    const url = new URL("/", location.href);
    url.searchParams.set("room", S.room.code);
    if (guestInvite) url.hash = new URLSearchParams({guest: guestInvite});
    $("#roomInviteLink").value = url.href;
    $("#roomGuestEnabled").checked = !!guestInvite;
    $("#roomInviteAccess").textContent = guestInvite
      ? "朋友可以直接用昵称加入。有房间口令时仍需输入。"
      : "朋友使用正式账号加入；注册后即可登录。";
    $("#roomInviteShare").hidden = !navigator.share;
  }

  $("#roomInvite").onclick = async () => {
    const room = S.room;
    renderInviteLink(null);
    $("#roomInviteStatus").textContent = "";
    $("#roomGuestSetting").hidden = !room.canAuthor;
    $("#roomGuestEnabled").disabled = true;
    $("#roomInviteCopy").disabled = !!room.canAuthor;
    $("#roomInviteShare").disabled = !!room.canAuthor;
    $("#roomInviteDialog").showModal();
    if (!room.canAuthor) return;
    try {
      const {invite} = await api(`/api/rooms/${room.code}/guest-invite`);
      if (S.room?.code === room.code) renderInviteLink(invite);
    } catch (error) {
      $("#roomInviteStatus").textContent = error.message;
    } finally {
      $("#roomGuestEnabled").disabled = false;
      $("#roomInviteCopy").disabled = false;
      $("#roomInviteShare").disabled = false;
    }
  };

  $("#roomGuestEnabled").onchange = async (event) => {
    const box = event.target;
    box.disabled = true;
    $("#roomInviteCopy").disabled = true;
    $("#roomInviteShare").disabled = true;
    try {
      const {invite} = await api(`/api/rooms/${S.room.code}/guest-invite`, {method: "PUT", body: {enabled: box.checked}});
      renderInviteLink(invite);
      $("#roomInviteStatus").textContent = invite ? "访客链接已更新" : "访客已关闭";
    } catch (error) {
      box.checked = !box.checked;
      $("#roomInviteStatus").textContent = error.message;
    } finally {
      box.disabled = false;
      $("#roomInviteCopy").disabled = false;
      $("#roomInviteShare").disabled = false;
    }
  };

  $("#roomInviteShare").onclick = async () => {
    try {
      await navigator.share({title: "海龟汤 · 好友推理派对", url: $("#roomInviteLink").value});
    } catch (error) {
      if (error.name !== "AbortError") $("#roomInviteStatus").textContent = "可以改用复制链接";
    }
  };

  $("#roomInviteCopy").onclick = async () => {
    const link = $("#roomInviteLink");
    const status = $("#roomInviteStatus");
    try {
      await navigator.clipboard.writeText(link.value);
      status.textContent = "已复制";
    } catch {
      link.focus();
      link.select();
      status.textContent = "链接已选中，可手动复制";
    }
  };

  function submitPwd() {
    const r = S.pendingRoom;
    if ($("#pwdGo").disabled) return;
    const code = r?.code || $("#joinCode").value.trim().toLowerCase();
    if (!/^[a-z0-9]{6}$/.test(code)) {
      $("#pwdMsg").textContent = "请输入 6 位房间码";
      return;
    }
    const pwd = $("#pwdInput").value;
    $("#pwdGo").disabled = true;
    $("#pwdMsg").textContent = "正在加入…";
    enterRoom(code, pwd, r?.name || "");
  }

  /* ---------------- WebSocket ---------------- */

  function closeWs() {
    S.roomReady = false;
    $("#roomConnection").hidden = true;
    if (S.ws) {
      S.ws.onclose = null;
      S.ws.onmessage = null;
      try {
        S.ws.close();
      } catch {
        /* ignore */
      }
      S.ws = null;
    }
  }

  function enterRoom(code, password, name, {tutorialId = null, reconnecting = false, proof = "", restoring = false, invited = false} = {}) {
    closeWs();
    $("#roomConnection").hidden = !reconnecting;
    S.room = { code, password, name, tutorialId, proof, invited };
    S.leaving = false;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(
      `${proto}://${location.host}/ws?token=${encodeURIComponent(S.token || S.guest?.token || "")}`
    );
    S.ws = ws;
    const restoreTimeout = restoring ? setTimeout(() => {
      if (S.ws !== ws || S.view !== "boot") return;
      closeWs();
      showBoot("暂时无法回到房间。", true);
    }, 8000) : null;
    ws.onopen = () => ws.send(JSON.stringify(
      tutorialId ? { type: "tutorial", puzzle_id: tutorialId } : { type: "enter", room: code, password, resume: proof }
    ));
    ws.onmessage = (ev) => {
      if (S.ws !== ws) return;
      let msg;
      try {
        msg = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (msg.type === "state" || msg.type === "error") clearTimeout(restoreTimeout);
      onWs(msg, reconnecting, restoring);
    };
    ws.onclose = (event) => {
      if (S.ws !== ws) return;
      clearTimeout(restoreTimeout);
      S.ws = null;
      S.roomReady = false;
      if (S.guest && (!reconnecting && S.view === "auth" || event.code === 4002 || event.code === 4003 || event.code === 4401)) {
        leaveGuest("暂时未能进入房间，请检查邀请后重试。");
        return;
      }
      if (restoring && S.view === "boot") {
        showBoot("暂时无法回到房间。", true);
        return;
      }
      if (!$("#pwdModal").hidden) {
        $("#pwdGo").disabled = false;
        $("#pwdMsg").textContent = "连接中断，请重试";
      }
      const inRoom = () => S.view === "game" || (S.view === "creator" && S.creatorRoom?.back === "game");
      if (inRoom() && S.room?.practice) {
        toast("练习连接中断，可以重新开始单人练习");
        enterHome("tutorial");
        return;
      }
      if (inRoom() && event.code === 4002) {
        toast("此账号已在另一处打开房间");
        enterHome("hall", true);
        return;
      }
      if (inRoom() && S.room && !S.leaving) {
        $("#roomConnection").hidden = false;
        if (S.state) renderComposer(S.state);
        const room = S.room;
        setTimeout(() => {
          if (inRoom() && S.room === room && !S.ws && !S.leaving) {
            enterRoom(room.code, room.password, room.name, {reconnecting: true, proof: room.proof});
          }
        }, 2000);
      } else if (S.guest && S.view === "auth") {
        leaveGuest("上次访客会话已结束，可以重新加入。");
      } else if (invited && S.view === "home") {
        openPwd(null, code);
        $("#pwdMsg").textContent = "连接中断，请重试";
      }
    };
  }

  function onWs(msg, reconnecting, restoring) {
    switch (msg.type) {
      case "hello":
        S.me = { ...S.me, id: msg.player_id, name: msg.name, role: msg.role };
        break;
      case "adult_join":
        contentConsent(msg.proposal);
        break;
      case "entered":
        contentConsent(null);
        S.room = { ...S.room, code: msg.room, name: msg.name, practice: !!msg.practice, canAuthor: !!msg.can_author, proof: msg.resume || "" };
        if (!S.guest && !S.room.practice) {
          const { code, name, proof } = S.room;
          localStorage.setItem(lastRoomKey(), JSON.stringify({ code, name, proof }));
          if (invitation()?.code === code) clearInvitation();
        }
        S.puzzles = null;
        $("#puzzleList").replaceChildren();
        $("#roomRoster").hidden = true;
        if (!reconnecting) {
          $("#pzSearch").value = "";
          for (const [suffix] of catalogFilters) $(`#lobby${suffix}`).value = "";
        }
        $("#roomTag").textContent = " " + msg.name;
        $("#roomFriends").hidden = !!S.guest;
        $("#gameFeedbackBtn").hidden = !!S.guest;
        $("#pwdModal").hidden = true;
        if (!restoring && S.view !== "creator") show("game");
        break;
      case "state":
        contentConsent(msg.state.consent);
        if (!S.roomReady && S.tableOpen && S.tableRound === msg.state.round_id) {
          S.roomReady = true;
          send({type: "table_presence", round_id: S.tableRound, present: true});
        }
        S.roomReady = true;
        $("#roomConnection").hidden = true;
        if (msg.puzzles_changed) S.puzzles = null;
        S.privateRound = msg.private || {};
        if (restoring && S.view === "boot") show("game");
        render(msg.state);
        break;
      case "prank_action":
        if (S.view === "game" && S.state?.round_id === msg.round_id &&
            (S.state.pranks_enabled || msg.action === "slap")) {
          playPrankAction(msg);
        }
        break;
      case "prank_defense":
        if (prankFlightId === msg.flight_id && msg.round_id === S.state?.round_id) {
          $("#prankDefenseText").textContent = {
            reflected: "缩壳成功，准备反弹！", early: "缩壳太早了！", late: "错过缩壳时机了！",
          }[msg.result];
        }
        break;
      case "error":
        if (!S.roomReady) contentConsent(null);
        if (S.guest && !S.roomReady) {
          leaveGuest(msg.message);
          break;
        }
        if (S.room?.invited && !S.roomReady) {
          const code = S.room.code;
          closeWs();
          openPwd(null, code);
          $("#pwdMsg").textContent = msg.code === "room_password" ? "请输入朋友发来的房间口令" : msg.message;
          break;
        }
        if (reconnecting && !S.roomReady) {
          const code = S.room?.code;
          const requestPassword = restoring && msg.code === "room_password";
          toast("未能回到房间。" + msg.message);
          enterHome();
          if (requestPassword) openPwd(null, code);
          break;
        }
        if (!$("#pwdModal").hidden) {
          $("#pwdGo").disabled = false;
          $("#pwdMsg").textContent = msg.message;
        } else {
          toast(msg.message);
        }
        break;
      case "kicked":
        if (S.guest) {
          leaveGuest(msg.message || "访客会话已结束");
          break;
        }
        toast(msg.message || "你被移出了房间");
        S.leaving = true;
        closeWs();
        S.leaving = false;
        enterHome();
        break;
      case "left":
        if (S.guest) {
          leaveGuest("你已离开房间");
          break;
        }
        const mode = S.room?.practice ? "tutorial" : "hall";
        S.leaving = true;
        closeWs();
        S.leaving = false;
        enterHome(mode);
        break;
      default:
        break;
    }
  }

  /* ---------------- 游戏渲染 ---------------- */

  const compactRoom = window.matchMedia("(max-width: 860px)");
  const roomViewport = window.visualViewport;
  let restingHeight = 0;
  let viewportWidth = 0;

  function bindCompactMenu(button, keepOpen = () => false) {
    const menu = document.getElementById(button.getAttribute("aria-controls"));
    const expanded = () => button.getAttribute("aria-expanded") === "true";
    const set = (open) => button.setAttribute("aria-expanded", String(open));
    button.onclick = () => set(!expanded());
    menu.addEventListener("click", (event) => {
      const action = event.target.closest("button");
      if (action && !keepOpen(action)) set(false);
    });
    document.addEventListener("pointerdown", (event) => {
      if (!button.contains(event.target) && !menu.contains(event.target)) set(false);
    });
    button.closest("header").addEventListener("keydown", (event) => {
      if (event.key === "Escape" && expanded()) {
        set(false);
        button.focus();
      }
    });
    compactRoom.addEventListener("change", () => set(false));
    return set;
  }

  const setHomeMenu = bindCompactMenu($("#homeMenuOpen"));
  const setRoomMenu = bindCompactMenu($("#roomMenuOpen"), (button) => button.id === "leaveBtn" && S.leaveArmed);

  function layoutRoomPanels() {
    setRoomMenu(false);
    $("#roomSideDialog").close();
    $(compactRoom.matches ? "#roomSideBody" : "#app main").append($("#side"));
    $(compactRoom.matches || S.tableOpen ? "#mechanismComposer" : "#mechanismFormHome").append($("#mechanismForm"));
    $("#mechanismInput").placeholder = compactRoom.matches ? "输入你想说的话" : "比如「你是谁？」或「我想看看桌上的东西」";
    $("#mechanismComposer").hidden = !(compactRoom.matches || S.tableOpen) || !S.state?.mechanism || S.state.phase !== "playing";
    updateRoomViewport();
  }

  function growRoomInput(input) {
    if (!input.offsetWidth) return;
    input.style.height = "auto";
    input.style.height = `${input.scrollHeight + input.offsetHeight - input.clientHeight}px`;
    input.style.overflowY = input.scrollHeight > input.clientHeight + 1 ? "auto" : "hidden";
  }

  function updateRoomViewport() {
    const app = $("#app");
    if (!compactRoom.matches || S.view !== "game" || (roomViewport && roomViewport.scale > 1.05)) {
      app.style.removeProperty("--room-height");
      app.style.removeProperty("--room-top");
      app.classList.remove("room-keyboard");
      restingHeight = 0;
      return;
    }
    const input = document.activeElement;
    const typing = input?.matches("#askInput, #mechanismInput");
    const height = Math.round(roomViewport?.height ?? window.innerHeight);
    if (!typing || viewportWidth !== window.innerWidth) restingHeight = height;
    viewportWidth = window.innerWidth;
    const keyboard = typing && Math.max(restingHeight, window.innerHeight) - height > 100;
    const wasTyping = app.classList.contains("room-keyboard");
    const top = keyboard ? Math.max(0, Math.round(roomViewport?.offsetTop || 0)) : 0;
    const scroller = chatScroller();
    const follow = !S.readingReturn && nearBottom(scroller, 48);
    app.style.setProperty("--room-height", `${height}px`);
    app.style.setProperty("--room-top", `${top}px`);
    app.classList.toggle("room-keyboard", keyboard);
    if (wasTyping !== keyboard && tableCard) {
      tablePaperByType.get(tableCard).setAttribute("aria-expanded", String(!keyboard));
    }
    if (typing) growRoomInput(input);
    if (follow) scroller.scrollTop = scroller.scrollHeight;
  }

  $("#roomSideOpen").onclick = () => $("#roomSideDialog").showModal();
  $("#roomRefresh").onclick = () => {
    if (S.roomReady) {
      S.puzzles = null;
      send({type: "resync"});
    } else if (S.room) {
      const { code, password, name, tutorialId, proof } = S.room;
      enterRoom(code, password, name, {tutorialId, reconnecting: true, proof});
    }
  };
  compactRoom.addEventListener("change", layoutRoomPanels);
  for (const event of ["resize", "scroll"]) roomViewport?.addEventListener(event, updateRoomViewport);
  window.addEventListener("resize", updateRoomViewport);
  for (const event of ["focusin", "focusout"]) {
    $("#app").addEventListener(event, () => requestAnimationFrame(updateRoomViewport));
  }
  layoutRoomPanels();

  function nearBottom(node, threshold = 140) {
    return node.scrollHeight - node.scrollTop - node.clientHeight < threshold;
  }

  function roomScroller() {
    return $(compactRoom.matches ? "#app main" : "#center");
  }

  function chatScroller() {
    if (S.tableOpen) return $("#tableChatLog");
    return S.state?.mechanism && !compactRoom.matches ? $("#mechanismFeed") : roomScroller();
  }

  const tablePapers = [...document.querySelectorAll("[data-table-card]")];
  const tablePaperByType = new Map(tablePapers.map((paper) => [paper.dataset.tableCard, paper]));
  let tableCard = null;
  let tableCardMotion = null;

  function chatAnchor(feed, scroller) {
    if (nearBottom(scroller, 48)) return {latest: true};
    const edge = scroller.getBoundingClientRect().top;
    const item = [...feed.children].find((node) => node.getBoundingClientRect().bottom > edge);
    return {item, offset: item ? item.getBoundingClientRect().top - edge : 0};
  }

  function setTableMode(open, notify = true) {
    if (open === S.tableOpen) return;
    const round = open ? S.state?.round_id : S.tableRound;
    if (notify && S.roomReady && round && !send({type: "table_presence", round_id: round, present: open}) && open) return;
    if (open && (!round || !S.roomReady)) return;
    const mechanism = open ? !!S.state?.mechanism : !!$("#tableChatLog #mechanismFeed");
    const feed = $(mechanism ? "#mechanismFeed" : "#feed");
    const previousScroller = chatScroller();
    const anchor = chatAnchor(feed, previousScroller);
    S.tableOpen = open;
    S.tableRound = open ? round : null;
    S.readingReturn = null;
    renderReadingTools();
    $("#app").classList.toggle("table-mode", open);
    $("#deductionRoom").hidden = !open;
    syncTableGlass();
    const toggle = $("#tableToggle");
    toggle.setAttribute("aria-pressed", String(open));
    toggle.textContent = open ? "回到聊天" : "推理桌";
    $(open ? "#tableChatLog" : mechanism ? "#mechanismFeedHome" : "#chatHome").append(feed);
    if (mechanism) layoutRoomPanels();
    if (!open) putDownTableCard(false);
    if (open) renderDeductionRoom(S.state);
    const scroller = chatScroller();
    if (anchor.latest) scroller.scrollTop = scroller.scrollHeight;
    else if (anchor.item) {
      scroller.scrollTop += anchor.item.getBoundingClientRect().top - scroller.getBoundingClientRect().top - anchor.offset;
    }
  }

  function animateTableCard(paper, holding) {
    const card = $("#tableReadCard");
    tableCardMotion?.cancel();
    tableCardMotion = null;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || !card.animate) return null;
    const source = paper.getBoundingClientRect();
    const target = card.getBoundingClientRect();
    const rest = {
      transform: `translate(${source.left - target.left}px, ${source.top - target.top}px) scale(${source.width / target.width}, ${source.height / target.height}) rotate(-5deg)`,
      opacity: .4,
    };
    const held = {transform: "none", opacity: 1};
    tableCardMotion = card.animate(holding ? [rest, held] : [held, rest],
      {duration: holding ? 260 : 200, easing: "cubic-bezier(.2,.75,.22,1)", fill: "both"});
    return tableCardMotion;
  }

  function putDownTableCard(animate = true) {
    const card = $("#tableReadCard");
    if (!tableCard) {
      tableCardMotion?.cancel();
      card.hidden = true;
      return;
    }
    const paper = tablePaperByType.get(tableCard);
    tableCard = null;
    paper.setAttribute("aria-expanded", "false");
    const motion = animate ? animateTableCard(paper, false) : null;
    const finish = () => {
      if (tableCard) return;
      card.hidden = true;
      if (animate) paper.focus({preventScroll: true});
    };
    if (motion) motion.onfinish = finish;
    else {
      tableCardMotion?.cancel();
      finish();
    }
  }

  function renderTableCard(state) {
    if (!tableCard) return;
    const list = $("#tableReadList");
    const entries = state.table?.cards?.[tableCard] || [];
    const key = JSON.stringify([tableCard, entries]);
    if (list.dataset.key === key) return;
    const scroll = list.scrollTop;
    list.dataset.key = key;
    list.replaceChildren(...entries.map((entry) => {
      const row = el("li", "table-clue");
      const open = el("button", "ghost", "定位原消息");
      open.type = "button";
      open.onclick = () => jumpToClue(entry);
      row.append(el("p", "", entry.q || entry.text), el("small", "", [entry.name, entry.a, entry.split].filter(Boolean).join(" · ")), open);
      return row;
    }));
    if (!entries.length) list.append(el("li", "table-clue-empty", "这张卡暂无线索。"));
    list.scrollTop = scroll;
  }

  function renderDeductionRoom(state) {
    const seats = $("#tableSeats");
    const members = (state.table?.members || []).map((pid) => state.players.find((p) => p.id === pid)).filter(Boolean);
    const key = JSON.stringify(members.map(({id, name}) => [id, name]));
    if (seats.dataset.key !== key) {
      seats.dataset.key = key;
      seats.replaceChildren(...members.map((member, index) => {
        const seat = el("li", "table-seat");
        const slot = members.length === 1 ? .5 : index / (members.length - 1);
        seat.style.setProperty("--seat-x", `${8 + 84 * slot}%`);
        seat.style.setProperty("--seat-rise", `${Math.abs(slot - .5) * 31}%`);
        seat.style.setProperty("--seat-width", `${Math.min(26, 84 / members.length)}%`);
        seat.append(el("span", "table-figure"), el("span", "", member.id === S.me?.id ? `${member.name} · 我` : member.name));
        return seat;
      }));
    }
    $("#tableHostName").textContent = state.mechanism?.host_name || "主持人";
    for (const paper of tablePapers) {
      paper.lastElementChild.textContent = `${state.table?.cards?.[paper.dataset.tableCard]?.length || 0} 条`;
    }
    renderTableCard(state);
  }

  for (const paper of tablePapers) {
    paper.onclick = () => {
      const compact = $("#app").classList.contains("room-keyboard");
      if (compact) document.activeElement?.blur();
      if (tableCard === paper.dataset.tableCard) return;
      putDownTableCard(false);
      tableCard = paper.dataset.tableCard;
      paper.setAttribute("aria-expanded", String(!compact));
      $("#tableReadTitle").textContent = paper.firstElementChild.textContent;
      $("#tableReadCard").dataset.tone = tableCard;
      $("#tableReadCard").hidden = false;
      renderTableCard(S.state);
      $("#tableReadList").scrollTop = 0;
      if (!compact) animateTableCard(paper, true);
      $("#tableReadTitle").focus({preventScroll: true});
    };
  }
  $("#tablePutDown").onclick = () => putDownTableCard();
  $("#tableScene").addEventListener("keydown", (event) => {
    if (event.key === "Escape" && tableCard) {
      event.preventDefault();
      putDownTableCard();
    }
  });
  $("#tableToggle").onclick = () => setTableMode(!S.tableOpen);

  function renderReadingTools() {
    const back = $("#readingBack");
    const latest = $("#readingLatest");
    back.hidden = !S.readingReturn;
    latest.hidden = !S.newMessages;
    latest.textContent = `${S.newMessages} 条新消息 ↓`;
    $("#readingTools").hidden = back.hidden && latest.hidden;
  }

  function rememberReadingPlace() {
    const scroller = chatScroller();
    if (!S.readingReturn) {
      S.readingReturn = new Map([[roomScroller(), roomScroller().scrollTop], [scroller, scroller.scrollTop]]);
    }
    renderReadingTools();
  }

  function clearUnreadAtBottom() {
    if (!S.readingReturn && S.newMessages && nearBottom(chatScroller(), 48)) {
      S.newMessages = 0;
      renderReadingTools();
    }
  }

  $("#center").addEventListener("scroll", clearUnreadAtBottom, {passive: true});
  $("#app main").addEventListener("scroll", clearUnreadAtBottom, {passive: true});
  $("#mechanismFeed").addEventListener("scroll", clearUnreadAtBottom, {passive: true});
  $("#tableChatLog").addEventListener("scroll", clearUnreadAtBottom, {passive: true});
  $("#readingBack").onclick = () => {
    const previous = S.readingReturn;
    S.readingReturn = null;
    if (previous) for (const [scroller, top] of previous) scroller.scrollTop = top;
    renderReadingTools();
  };
  $("#readingLatest").onclick = () => {
    S.readingReturn = null;
    S.newMessages = 0;
    const scroller = chatScroller();
    if (S.state?.mechanism && !compactRoom.matches && !S.tableOpen) scroller.scrollIntoView({block: "nearest"});
    scroller.scrollTop = scroller.scrollHeight;
    renderReadingTools();
  };

  function render(s) {
    if (S.tableOpen && S.tableRound !== s.round_id) setTableMode(false, false);
    S.state = s;
    const mobile = compactRoom.matches;
    const scroller = chatScroller();
    const stick = !S.readingReturn && nearBottom(scroller, 48);
    const key = `${s.room}|${s.phase}|${s.round_id || ""}`;
    const changed = key !== S.lastKey;
    if (changed) {
      $("#surfaceDialog").close();
      $("#roomSideDialog").close();
      $("#keyboardMembersDialog").close();
      setRoomMenu(false);
      $("#nextRoundDialog").close();
      $("#roundReviewDialog").close();
      if ($("#clueDialog").open) $("#clueDialog").close();
      $("#questionTracker").open = false;
      if ($("#starterDialog").open) $("#starterDialog").close();
      hidePuzzleTip();
      clearPrankActions();
      $("#roomRoster").open = s.phase === "lobby";
      clearTimeout(S.giveUpTimer);
      S.giveUpTimer = null;
      S.lastKey = key;
      S.lastSeq = 0;
      $("#feed").innerHTML = "";
      $("#revealBox").hidden = true;
      S.composeMode = "ask";
      S.replyClue = null;
      S.discussionRefs = [];
      S.surfaceQuote = null;
      S.retryQuestion = null;
      S.mechanismMode = "ask";
      S.readingReturn = null;
      S.newMessages = 0;
      renderReadingTools();
      S.groupMode = false;
      S.teammates.clear();
    }

    $("#roomTag").textContent = " " + (S.room ? S.room.name : s.room);
    const budgetTag = $("#budgetTag");
    budgetTag.hidden = !s.budget;
    budgetTag.textContent = s.budget
      ? `${s.asks_used} / ${s.budget} 问${s.cap ? ` · 每人≤${s.cap}` : ""}`
      : "";
    if (s.guest_round) budgetTag.textContent += " · 休闲局";
    renderHeaderBtn();
    renderRoomRoster(s);
    renderRoomAmbience(s);
    renderQuestionTracker(s);
    renderGuidedRoute(s);
    renderNextRound(s);
    renderRoundReview(s);

    const isLobby = s.phase === "lobby";
    $("#tableToggle").hidden = !s.round_id || !!S.room?.practice;
    if (S.tableOpen) renderDeductionRoom(s);
    $("#surfaceOpen").hidden = isLobby || !(s.mechanism || s.card);
    const roundTitle = $("#roundTitle");
    roundTitle.hidden = $("#surfaceOpen").hidden;
    roundTitle.textContent = roundTitle.hidden ? "" : (s.mechanism || s.card).title;
    if (changed) {
      const firstQuestion = !ownSeat()?.asks && !(S.privateRound.questions || []).length;
      setRoundSurface(s.phase === "playing" && !s.mechanism && firstQuestion && (!!S.guest || s.room === S.invitedRoom));
    }
    $("#roundSurface").dataset.canCite = String(canCiteSurface());
    $("#roomSideOpen").hidden = !!s.mechanism;
    $("#roomSideOpen").textContent = s.exploration ? "本桌探索" : "积分榜";
    if (!s.mechanism) $("#mechanismComposer").hidden = true;
    $("#app").classList.toggle("mechanism-mode", !!s.mechanism);
    $("#mechanismRoom").hidden = !s.mechanism;
    $("#side").hidden = !!s.mechanism;
    if (s.mechanism) {
      clearInterval(voteClock);
      $("#budgetTag").hidden = false;
      $("#budgetTag").textContent = "不限问数";
      for (const id of ["lobby", "play", "composer", "roundResultOpen", "clueOpen"]) $("#" + id).hidden = true;
      renderRoundAwards(s.round_awards);
      renderMechanism(s);
      if (mobile && changed) {
        if (s.phase === "revealed") $("#mechanismEnding").scrollIntoView({block: "nearest"});
        else roomScroller().scrollTop = 0;
      }
      return;
    }
    if (!isLobby) clearInterval(voteClock);
    $("#lobby").hidden = !isLobby;
    $("#play").hidden = isLobby;

    if (isLobby) {
      renderReveal();
      if (!s.guided) renderLobby(s);
    } else {
      const arrived = appendHistory(s.history);
      renderReviews(s, $("#feed"), buildItem);
      if (!changed && !stick) S.newMessages += arrived;
      renderReveal();
    }

    renderRoundResult(s);
    renderRoundAwards(s.round_awards);
    renderSide(s);
    renderComposer(s);
    renderPranks(s);
    if (mobile && changed && s.phase === "playing") scroller.scrollTop = 0;
    else if (stick && !isLobby) {
      scroller.scrollTop = scroller.scrollHeight;
      S.newMessages = 0;
    }
    renderReadingTools();
  }

  function renderNextRound(state) {
    const available = !S.room?.practice && !state.guided && state.phase === "revealed";
    const launch = $("#nextRoundOpen");
    launch.hidden = !available;
    launch.textContent = state.vote ? `再来一局（${state.vote.voted}/${state.vote.eligible}）` : "再来一局";
    const dialog = $("#nextRoundDialog");
    if (!available || !dialog.open) return;
    const cards = state.next_cards || [];
    const vote = state.vote;
    $("#nextRoundStatus").textContent = state.notice || (vote
      ? `${vote.voted} / ${vote.eligible} 人已投票。同票看最早的有效票。`
      : cards.length ? "优先选还没看过汤底的题。" : "暂时没有可续的汤。");
    const choices = $("#nextRoundChoices");
    const selected = S.privateRound.voted_for;
    const online = state.players.filter((player) => player.online).length;
    const key = JSON.stringify([cards, vote?.counts, selected, online]);
    if (choices.dataset.key === key) return;
    choices.dataset.key = key;
    choices.replaceChildren(...sortByVotes(cards, vote?.counts).map((card) => {
      const button = el("button", "ghost next-round-card");
      button.type = "button";
      const own = selected === card.id;
      button.setAttribute("aria-pressed", String(own));
      button.disabled = (card.min_players || 0) > online;
      button.append(el("strong", "", `《${card.title}》`), el("span", "", card.summary),
        el("small", "", button.disabled ? `至少 ${card.min_players} 人` :
          `${card.seen ? `${card.seen} 人已看过` : "全桌未看过"}${vote ? ` · ${own ? "已投 · " : ""}${vote.counts[card.id] || 0} 票` : ""}`));
      button.onclick = () => send({type: "next_vote", round_id: state.round_id, puzzle_id: card.id});
      return button;
    }));
  }

  $("#nextRoundOpen").onclick = () => {
    $("#nextRoundDialog").showModal();
    $("#nextRoundChoices").replaceChildren();
    $("#nextRoundChoices").dataset.key = "";
    $("#nextRoundStatus").textContent = "正在选汤…";
    send({type: "next_suggest", round_id: S.state.round_id});
  };

  function renderGuidedRoute(s) {
    const route = s.guided;
    const lobby = s.phase === "lobby";
    const revealed = s.phase === "revealed";
    const host = S.me?.id === s.host;
    const complete = route && route.step === route.total;
    $("#lobbyCatalog").hidden = !!route;
    $("#guidedLobby").hidden = !route || !lobby;
    $("#guidedStart").hidden = !host;
    $("#guidedWaiting").hidden = host;
    $("#guidedProgress").hidden = !route || lobby;
    $("#guidedProgress").textContent = route ? `新人路线 · 第 ${route.step} / ${route.total} 碗` : "";
    $("#guidedReveal").hidden = !route || !host || s.phase !== "playing";
    $("#guidedEnding").hidden = !route || !revealed;
    $("#guidedEndingTitle").textContent = complete ? "新人路线已走完" : "这一碗结束了";
    $("#guidedNext").hidden = !host || complete;
    $("#guidedNextWaiting").hidden = host || complete;
    const recommendation = route?.recommendation;
    const detail = $("#guidedRecommendation");
    detail.hidden = !complete;
    detail.textContent = recommendation
      ? `普通房中汤 · 《${recommendation.title}》${recommendation.seen ? ` · ${recommendation.seen} 人已看过` : ""}${recommendation.mature ? " · 题材偏重" : ""}${host ? "" : " · 等房主开局"}`
      : "可以在原房间继续普通游玩。";
    $("#guidedContinue").hidden = !host || !complete;
    $("#guidedContinue").textContent = recommendation ? "开这碗中汤" : "进入普通选汤";
  }

  $("#guidedStart").onclick = $("#guidedNext").onclick = () =>
    send({type: "guided_advance", round_id: S.state.round_id});
  $("#guidedReveal").onclick = () => {
    if (confirm("现在向全桌公开汤底？")) send({type: "guided_reveal", round_id: S.state.round_id});
  };
  $("#guidedContinue").onclick = () => send({type: "guided_continue", round_id: S.state.round_id,
    puzzle_id: S.state.guided.recommendation?.id || null});

  function mechanismAction(action, extra = {}) {
    return send({ type: `mechanism_${action}`, round_id: S.state.round_id, ...extra });
  }

  let sceneTimeline = [];

  function renderSceneTimeline(playing) {
    const section = $("#mechanismTimeline");
    section.hidden = !playing || !sceneTimeline.length;
    if (section.hidden) return;
    $("#mechanismTimelineList").replaceChildren(...sceneTimeline.map((step, index) => {
      const row = el("li", "");
      row.append(el("span", "", step.label));
      for (const [offset, label] of [[-1, "上移"], [1, "下移"]]) {
        const button = el("button", "ghost", label);
        const destination = index + offset;
        button.type = "button";
        button.setAttribute("aria-label", `${label}「${step.label}」`);
        button.disabled = destination < 0 || destination >= sceneTimeline.length;
        button.onclick = () => {
          [sceneTimeline[index], sceneTimeline[destination]] = [sceneTimeline[destination], sceneTimeline[index]];
          renderSceneTimeline(true);
          const controls = $("#mechanismTimelineList").children[destination].querySelectorAll("button:not(:disabled)");
          controls[0]?.focus();
        };
        row.append(button);
      }
      return row;
    }));
  }

  $("#mechanismTimelineSubmit").onclick = () => mechanismAction("timeline", {order: sceneTimeline.map((step) => step.id)});

  function renderMechanism(s) {
    const { title, roles, holders, objects, pending, outcome, reveal, timeline = [], host_name: hostName } = s.mechanism;
    const mine = S.me.id;
    const isHost = s.host === mine;
    const lobby = s.phase === "lobby";
    const playing = s.phase === "playing";
    const online = s.players.filter((player) => player.online).length;
    const experimentKey = `${s.room}/${s.round_id || "lobby"}`;
    const room = $("#mechanismRoom");
    const feed = $("#mechanismFeed");
    const changed = room.dataset.scene !== experimentKey;
    if (changed) {
      room.dataset.scene = experimentKey;
      sceneTimeline = timeline.slice();
      renderSceneTimeline(playing);
      $("#mechanismTitle").textContent = lobby ? "机制汤房" : `《${title}》`;
      $("#mechanismInput").value = "";
      $("#mechanismInput").style.height = "";
      feed.replaceChildren();
      $("#mechanismPlates").replaceChildren(...roles.map(({id}) => {
        const button = el("button", "ghost");
        button.type = "button";
        button.onclick = () => mechanismAction("role", {role: id});
        return button;
      }));
      $("#mechanismObjects").replaceChildren(...objects.map(({id, label}) => {
        const button = el("button", "ghost", label);
        button.type = "button";
        button.onclick = () => mechanismAction("inspect", {target: id});
        return button;
      }));
    }
    room.dataset.canCite = String(canJoinConversation());
    room.dataset.phase = s.phase;
    $("#mechanismLobby").hidden = !lobby;
    if (lobby) renderMechanismLobby(s.mechanism.cases, isHost, online);
    if (!playing) $("#mechanismTimeline").hidden = true;
    $("#mechanismScene").hidden = lobby;
    $("#mechanismForm").hidden = !playing;
    $("#mechanismComposer").hidden = !playing || !(compactRoom.matches || S.tableOpen);
    $("#mechanismAbandon").hidden = !playing || !isHost;
    $("#mechanismEnding").hidden = !outcome;
    $("#mechanismReset").hidden = !isHost;
    $("#mechanismOutcome").textContent = outcome === "solved" ? "全队通关" : "本局揭底";
    $("#mechanismReveal").replaceChildren(...(reveal ? reveal.split("\n").map((line) => el("p", "", line)) : []));

    $("#mechanismRoleTools").hidden = !roles.length;
    $("#mechanismRoleTitle").textContent = s.mechanism.role_label;
    [...$("#mechanismPlates").children].forEach((button, index) => {
      const role = roles[index];
      const holder = s.players.find((player) => holders[player.id] === role.id);
      button.textContent = `${role.label} · ${holder ? holder.id === mine ? "我" : holder.name : "可领取"}`;
      button.disabled = !playing || !!holder;
      button.setAttribute("aria-pressed", String(holders[mine] === role.id));
    });
    $("#mechanismReturn").disabled = !playing || !holders[mine];
    const findings = S.privateRound.mechanism_evidence || [];
    const found = new Set(findings.map((item) => item.id));
    [...$("#mechanismObjects").children].forEach((button, index) => {
      button.disabled = !playing || !!objects[index].text || found.has(objects[index].id);
    });
    const findingsList = $("#mechanismFindings");
    const findingsKey = JSON.stringify([playing, findings]);
    if (findingsList.dataset.key !== findingsKey) {
      findingsList.dataset.key = findingsKey;
      $("#mechanismPrivateEvidence").hidden = !playing || !findings.length;
      findingsList.replaceChildren(...findings.map((finding) => {
        const card = el("article", "mechanism-finding");
        const share = el("button", "ghost", "分享给队友");
        share.type = "button";
        share.onclick = () => mechanismAction("share", {target: finding.id});
        card.append(el("strong", "", finding.label), el("p", "", finding.text), share);
        return card;
      }));
    }
    $("#mechanismEvidence").replaceChildren(...objects.filter(({text}) => text).flatMap(({label, text}) => [
      el("dt", "", label), el("dd", "", text),
    ]));
    const scroller = chatScroller();
    const follow = !S.readingReturn && nearBottom(scroller, 48);
    const last = Number(feed.lastElementChild?.dataset.seq || 0);
    let arrived = 0;
    for (const item of s.history) {
      if (item.seq <= last) continue;
      if (item.kind === "mechanism_line") arrived++;
      feed.appendChild(stampMessage(buildMechanismItem(item), item));
    }
    renderReviews(s, feed, buildMechanismItem);
    const mineFollows = new Set(S.privateRound.followed_clues || []);
    for (const mark of feed.querySelectorAll("[data-scene-follow]")) {
      const seq = Number(mark.dataset.sceneFollow);
      const count = s.mechanism.clue_followers[seq] || 0;
      mark.textContent = `${mineFollows.has(seq) ? "已关注" : "关注"}${count ? ` ${count}` : ""}`;
      mark.setAttribute("aria-pressed", String(mineFollows.has(seq)));
    }
    if (follow) {
      scroller.scrollTop = scroller.scrollHeight;
      S.newMessages = 0;
    } else if (!changed) S.newMessages += arrived;
    renderReadingTools();
    const waiting = pending.includes(mine);
    $("#mechanismPending").textContent = waiting ? `${hostName}正在回应你。你仍可操作场景或讨论。`
      : s.mechanism.explain_ending ? "提交结论时，写下你们的推理和依据。" : "";
    $("#mechanismForm button[value='ask']").textContent = `对${hostName}说`;
    $("#mechanismStarter").textContent = (S.privateRound.questions || []).length ? "怎么开口？" : "开始第一问";
    $("#mechanismForm button[value='submit']").textContent = s.mechanism.ending_button;
    $("#mechanismForm button[value='submit']").hidden = !!timeline.length;
    $("#mechanismTimelineSubmit").textContent = s.mechanism.ending_button;
    for (const button of $("#mechanismForm").querySelectorAll('button[type="submit"]')) {
      button.disabled = waiting && button.value !== "talk";
    }
    renderMechanismDraft();
  }

  function buildMechanismItem(item) {
    const entry = item.kind === "system" ? el("div", "system") : messageCard(item, "mechanism-message");
    if (item.name) {
      const target = S.state.players.find((player) => player.id === item.to);
      const heading = el("div", "top");
      heading.append(el("b", "who", target ? `${item.name} → ${target.name}` : item.name));
      if (item.activity) heading.append(el("span", "hint", item.activity));
      if (item.finder_name) heading.append(el("span", "hint", `${item.finder_name} 公开证物`));
      entry.append(heading);
    }
    if (item.reply) entry.append(quotedClue(item.reply));
    if (item.surface_quote) entry.append(quotedSurface(item.surface_quote));
    entry.appendChild(el("p", "", item.text));
    if (item.kind !== "mechanism_line") return entry;
    const actions = el("div", "clue-actions message-actions");
    const mark = el("button", "ghost scene-follow");
    mark.type = "button";
    mark.dataset.sceneFollow = item.seq;
    mark.onclick = () => mechanismAction("follow", {seq: item.seq, follow: !(S.privateRound.followed_clues || []).includes(item.seq)});
    actions.append(mark);
    if (item.reviewable) actions.append(reviewControl(item));
    actions.append(referenceMessage(item));
    entry.append(actions);
    return entry;
  }

  function renderMechanismDraft() {
    $("#mechanismReplyDraft").hidden = !S.replyClue;
    $("#mechanismReplyLabel").textContent = S.replyClue ? referenceLabel(S.replyClue) : "";
    $("#mechanismSurfaceDraft").hidden = !S.surfaceQuote;
    $("#mechanismSurfaceLabel").textContent = S.surfaceQuote ? `汤面 · ${S.surfaceQuote.text}` : "";
    for (const button of $("#mechanismForm").querySelectorAll('button[value="ask"], button[value="talk"]')) {
      button.classList.toggle("primary", S.mechanismMode === button.value);
      button.classList.toggle("ghost", S.mechanismMode !== button.value);
    }
  }

  function renderMechanismLobby(cases, isHost, online) {
    const select = $("#mechanismCase");
    const selected = select.value;
    const options = JSON.stringify(cases);
    if (options !== select.dataset.cases) {
      select.dataset.cases = options;
      select.replaceChildren(...cases.map((item) => new Option(item.title, item.id)));
      if (cases.some((item) => item.id === selected)) select.value = selected;
    }
    const chosen = cases.find((item) => item.id === select.value);
    $("#mechanismCaseSummary").textContent = chosen?.summary || "";
    $("#mechanismStart").hidden = !isHost;
    $("#mechanismStart").disabled = !chosen || online < chosen.min_players;
    $("#mechanismCreate").hidden = !S.room?.canAuthor;
    $("#mechanismLobbyStatus").textContent = !isHost ? "等房主选择并开局。" :
      chosen && online < chosen.min_players ? `等至少 ${chosen.min_players} 名玩家在线。` : "";
  }

  $("#mechanismCase").onchange = () => {
    const state = S.state;
    renderMechanismLobby(state.mechanism.cases, state.host === S.me.id, state.players.filter((player) => player.online).length);
  };
  $("#mechanismStart").onclick = () => mechanismAction("start", {case_id: $("#mechanismCase").value});
  $("#mechanismReturn").onclick = () => mechanismAction("role", {role: null});
  $("#mechanismReset").onclick = () => mechanismAction("reset");
  $("#mechanismAbandon").onclick = () => {
    if (confirm("结束本局并向全队公开汤底？")) mechanismAction("abandon");
  };
  $("#mechanismForm").onsubmit = (event) => {
    event.preventDefault();
    const input = $("#mechanismInput");
    const text = input.value.trim();
    const action = event.submitter?.value || S.mechanismMode;
    if (!text && (action !== "submit" || S.state.mechanism.explain_ending)) return toast("请填写你要说的话");
    if (text.length > (action === "submit" ? 650 : 400)) return toast("对话和讨论最多 400 字");
    const retryId = action === "ask" && text === S.retryQuestion?.text ? S.retryQuestion.id : undefined;
    if (mechanismAction(action, {text, reply_to: S.replyClue?.seq, surface_quote: S.surfaceQuote || undefined, retry_id: retryId})) {
      input.value = "";
      input.style.height = "";
      S.replyClue = null;
      S.surfaceQuote = null;
      S.retryQuestion = null;
      if (action !== "submit") S.mechanismMode = action;
      renderMechanismDraft();
    }
  };
  $("#mechanismInput").addEventListener("input", (event) => growRoomInput(event.target));
  $("#mechanismStarter").onclick = () => openStarter();
  $("#mechanismReplyClear").onclick = () => {
    S.replyClue = null;
    renderMechanismDraft();
    $("#mechanismInput").focus({preventScroll: compactRoom.matches});
  };
  $("#mechanismSurfaceClear").onclick = () => {
    S.surfaceQuote = null;
    renderMechanismDraft();
    $("#mechanismInput").focus({preventScroll: compactRoom.matches});
  };

  const mechanismExample = {
    id: "silent_clock", title: "停钟时的敲门声", summary: "先查钟背，再试着拨动指针。",
    surface: ["敲门声响起时，墙上的钟已经停了十年。守门人听见声音，反而把门闩扣了起来。"],
    intro: "守门人盯着钟面，没让你们进门。", host_name: "守门人", host_brief: "每年都来给同一个人留门，对追问很谨慎。",
    actions: {
      check: {label: "查看钟背", text: "钟背的字写着『把指针拨过缺口，再敲一次』。"},
      turn: {label: "拨过缺口后再敲门", intent: "按钟背指示转动指针，再敲门确认。", requires: ["check"], text: "门后的铃簧跟着响了。守门人把手放在门闩上。"},
    },
    dialogue: {wait: {intent: "问他等的是谁，或者为什么不肯开门。", branches: [
      {requires: ["turn"], lines: ["「那是她教我认人的办法。你们是来替她传话的？」"]},
      {lines: ["「我等的人知道怎么敲。」"]},
    ]}},
    ending: {button: "请守门人开门", requires: ["turn"], solved: "他拨开门闩，门后还摆着两双鞋。",
      truth: "敲门是守门人与妹妹约定的暗号。停着的钟靠拨过缺口来拉动内侧铃簧。敲门声单独出现时，他还无法确认来意。"},
  };

  async function loadMechanismDrafts(path) {
    const {cases} = await api(path);
    $("#mechanismSavedCases").replaceChildren(new Option("选择本房自定义机制汤", ""),
      ...cases.map((item) => new Option(item.title, item.id)));
  }

  $("#mechanismCreate").onclick = async () => {
    const editor = $("#mechanismEditor");
    const code = S.room.code;
    if (editor.dataset.room !== code) {
      editor.dataset.room = code;
      $("#mechanismConfig").value = "";
      $("#mechanismIdea").value = "";
    }
    $("#mechanismEditorStatus").textContent = "";
    editor.showModal();
    try {
      await loadMechanismDrafts(`/api/rooms/${code}/mechanisms`);
    } catch (error) {
      $("#mechanismEditorStatus").textContent = error.message;
    }
  };

  $("#mechanismTemplate").onclick = () => {
    $("#mechanismConfig").value = JSON.stringify(mechanismExample, null, 2);
  };

  $("#mechanismSavedCases").onchange = async (event) => {
    const id = event.target.value;
    if (!id) return;
    try {
      const {case: draft} = await api(`/api/rooms/${S.room.code}/mechanisms/${id}`);
      $("#mechanismConfig").value = JSON.stringify(draft, null, 2);
    } catch (error) {
      $("#mechanismEditorStatus").textContent = error.message;
    }
  };

  $("#mechanismGenerate").onclick = async (event) => {
    const button = event.currentTarget;
    const status = $("#mechanismEditorStatus");
    const idea = $("#mechanismIdea").value.trim();
    if (idea.length < 5) return void (status.textContent = "请写出至少 5 个字的玩法构想。");
    const code = S.room.code;
    button.disabled = true;
    status.textContent = "正在生成草稿…";
    try {
      const {case: draft} = await api(`/api/rooms/${code}/mechanisms/draft`, {method: "POST", body: {idea}});
      if ($("#mechanismEditor").dataset.room !== code) return;
      $("#mechanismConfig").value = JSON.stringify(draft, null, 2);
      status.textContent = "草稿已生成，可以修改后保存。";
    } catch (error) {
      status.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  };

  $("#mechanismSave").onclick = async (event) => {
    const button = event.currentTarget;
    const status = $("#mechanismEditorStatus");
    const path = `/api/rooms/${S.room.code}/mechanisms`;
    button.disabled = true;
    try {
      const draft = JSON.parse($("#mechanismConfig").value);
      const {saved} = await api(path, {method: "PUT", body: {cases: Array.isArray(draft) ? draft : [draft]}});
      status.textContent = `已保存 ${saved} 碗机制汤。`;
      await loadMechanismDrafts(path);
    } catch (error) {
      status.textContent = error instanceof SyntaxError ? "配置不是有效的 JSON。请检查逗号、括号和引号。" : error.message;
    } finally {
      button.disabled = false;
    }
  };

  const explorationLabels = {
    found: "确认线索", excluded: "排除方向", linked: "因果关联", hypotheses: "提出假设",
    revised: "修正假设", relays: "思路接力", organized: "共同整理",
  };
  const explorationCounts = (counts) => Object.entries(explorationLabels)
    .filter(([key]) => counts[key] > 0).map(([key, label]) => `${label} ${counts[key]}`).join(" · ");

  function renderExplorationReview(body, review, chain) {
    body.append(el("p", "round-result-label", review.title));
    body.append(el("p", "round-result-split", explorationCounts(review.totals) || "本桌还没有公开的探索成果。"));
    const people = el("ul", "hl");
    for (const player of review.people) {
      people.append(el("li", "", `${player.name} · ${explorationCounts(player.counts) || "尚无公开贡献"}`));
    }
    body.append(people);
    const cards = new Map((chain?.cards || []).filter(card => card.valid).map(card => [card.seq, card.text]));
    const links = (chain?.links || []).filter(link => cards.has(link.source) && cards.has(link.target))
      .map(link => `${cards.get(link.source)} → ${cards.get(link.target)} · ${link.reason}`);
    const sections = [
      ["确认的线索", review.discoveries.map(row => `${row.name} · ${row.text} · ${row.verdict}`)],
      ["排除的方向", review.exclusions.map(row => `${row.name} · ${row.text}`)],
      ["公开假设", review.hypotheses.map(row => `${row.author_name} · ${row.revises ? "修正 · " : ""}${row.text}`)],
      ["因果关联", links],
    ];
    for (const [label, rows] of sections) {
      if (!rows.length) continue;
      const detail = el("details", "");
      const items = el("ul", "hl");
      for (const text of rows) items.append(el("li", "", text));
      detail.append(el("summary", "", label), items);
      body.append(detail);
    }
  }

  function renderRoundResult(s) {
    const result = S.privateRound.round_result;
    const exploration = s?.exploration?.closed ? s.exploration : null;
    const finished = exploration || result;
    const box = $("#roundResult");
    const body = $("#roundResultBody");
    $("#roundResultOpen").hidden = !finished;
    $("#roundResultOpen").textContent = exploration ? "探索回顾" : "本局结算";
    $("#roundResultTitle").textContent = exploration ? "本桌探索回顾" : "本局结算";
    box.hidden = !finished;
    if (!finished) {
      if (body.dataset.roundId) {
        body.replaceChildren();
        delete body.dataset.roundId;
      }
      return;
    }
    const inLobby = s.phase === "lobby";
    const parent = $(inLobby ? "#lobby" : "#play");
    if (box.parentElement !== parent) {
      if (inLobby) {
        parent.prepend(box);
        $("#center").scrollTop = 0;
      } else {
        parent.appendChild(box);
      }
    }
    if (exploration && body.dataset.roundId !== exploration.round_id) {
      body.dataset.roundId = exploration.round_id;
      body.replaceChildren();
      renderExplorationReview(body, exploration, s.causal_chain || s.causal_review);
    } else if (result && body.dataset.roundId !== result.round_id) {
      body.dataset.roundId = result.round_id;
      body.replaceChildren(el("p", "round-result-label",
        `《${result.title}》 · ${result.solved ? "已通关 · " : ""}局内 ${result.score} 分`));
      if (result.assist_score) body.append(el("p", "round-result-label", `思路助攻 +${result.assist_score}`));
      if (result.status === "ranked") {
        const { current, before, avg } = result.rank;
        const advancement = before === current.name ? current.name : `${before} → ${current.name}`;
        const progress = current.remaining_rounds
          ? `${current.note}，还差 ${current.remaining_rounds} 局完成定段。`
          : current.next
            ? `场均 ${avg}，达到 ${current.next.at} 升为「${current.next.name}」。`
            : `场均 ${avg}，已达最高段位。`;
        body.append(
          el("strong", "round-result-total", `排位贡献 ${result.total} / 20`),
          el("p", "round-result-split", [
            `必解点 ${result.breakdown.discovery}`, `问法 ${result.breakdown.quality}`,
            `讨论与助攻 ${result.breakdown.talk}`, `完赛 ${result.breakdown.completion}`,
          ].join(" · ")),
          el("p", "round-result-rank", advancement),
          el("p", "round-result-label", progress),
        );
      } else {
        const reasons = {
          gave_up: "已结束个人推理。",
          guest: "访客积分仅在本局显示。",
          guest_round: "本桌有访客，已保存普通战绩。",
          replay: "已知汤底或作者复玩，本次只计局内积分。",
          no_contribution: "本局没有有效推理贡献，排位场次保持不变。",
          ended_early: "房主提前结束，本局只记普通战绩。",
          unavailable: "暂时无法确认战绩是否保存，可在个人主页查看。",
        };
        body.appendChild(el("p", "round-result-label", reasons[result.status]));
      }
    }
    const isHost = S.me?.id === s.host;
    $("#roundResultNext").hidden = inLobby || !isHost;
    $("#roundResultWait").hidden = inLobby || isHost;
  }

  $("#roundResultOpen").onclick = () => {
    $("#roundResult").scrollIntoView({block: "center"});
    $("#roundResultTitle").focus({preventScroll: true});
  };
  $("#roundResultNext").onclick = () => send({type: "end"});

  let roundReviewIndex = 0;

  function renderRoundReview(state) {
    const review = S.privateRound.round_review;
    $("#roundReviewOpen").hidden = !review;
    if (!review || !$("#roundReviewDialog").open) return;
    const pages = [
      ...review.story.map((entry) => ["故事经过", entry]),
      ...review.clues.map((entry) => ["关键发现", entry]),
      ...review.exclusions.map((entry) => ["排除的方向", {text: entry.detail, name: entry.name}]),
    ];
    const [heading, entry] = pages[roundReviewIndex];
    $("#roundReviewTitle").textContent = `${heading} · ${state.mechanism?.title || state.card.title}`;
    const step = $("#roundReviewStep");
    const key = `${state.round_id}:${roundReviewIndex}`;
    if (step.dataset.key !== key) {
      step.dataset.key = key;
      step.replaceChildren(el("p", "", entry.text));
      if (entry.name) step.append(el("p", "hint", `${entry.name}${entry.detail ? ` · ${entry.detail}` : ""}`));
      $("#roundReviewDialog").scrollTop = 0;
    }
    $("#roundReviewCount").textContent = `${roundReviewIndex + 1} / ${pages.length}`;
    $("#roundReviewPrev").disabled = roundReviewIndex === 0;
    $("#roundReviewNext").disabled = roundReviewIndex === pages.length - 1;
    $("#roundReviewAwards").hidden = !state.round_awards;
    $("#roundReviewVote").hidden = $("#nextRoundOpen").hidden;
  }

  function openRoundReview() {
    if (!S.privateRound.round_review) return;
    roundReviewIndex = 0;
    $("#roundReviewDialog").showModal();
    renderRoundReview(S.state);
  }

  $("#roundReviewOpen").onclick = openRoundReview;
  $("#mechanismReviewOpen").onclick = openRoundReview;
  $("#roundReviewPrev").onclick = () => { roundReviewIndex--; renderRoundReview(S.state); };
  $("#roundReviewNext").onclick = () => { roundReviewIndex++; renderRoundReview(S.state); };
  $("#roundReviewAwards").onclick = () => {
    $("#roundReviewDialog").close();
    $("#roundAwardsOpen").click();
  };
  $("#roundReviewVote").onclick = () => {
    $("#roundReviewDialog").close();
    $("#nextRoundOpen").click();
  };

  let awardRoundId = null;
  let revealedAwards = 0;
  let awardRenderKey = "";

  function renderRoundAwards(result) {
    $("#roundAwardsOpen").hidden = !result;
    if (!result) {
      $("#roundAwardsDialog").close();
      awardRoundId = null;
      return;
    }
    if (awardRoundId !== result.round_id) {
      awardRoundId = result.round_id;
      revealedAwards = 0;
    }
    const key = `${result.round_id}:${result.status}:${revealedAwards}`;
    if (awardRenderKey === key) return;
    awardRenderKey = key;
    const total = result.awards.length;
    $("#roundAwardsTitle").textContent = `《${result.title}》颁奖`;
    $("#roundAwardsStatus").textContent = result.status === "unavailable" ? "主持人暂未完成评选。" :
      result.status !== "complete" ? "主持人正在评选，可以继续选汤。" :
      total ? `已揭晓 ${revealedAwards} / ${total} 项` : "这一局奖项空缺。";
    const list = $("#roundAwardsList");
    const cards = result.awards.slice(0, revealedAwards).map((award) => {
      const card = el("li", "award-card");
      card.append(el("h4", "", award.name), el("strong", "", award.winner),
        el("blockquote", "", award.evidence), el("p", "", award.reason));
      return card;
    });
    list.replaceChildren(...cards);
    const next = $("#roundAwardsNext");
    next.hidden = result.status !== "complete" || !total;
    next.disabled = revealedAwards >= total;
    next.textContent = revealedAwards >= total ? "已全部揭晓" : `揭晓第 ${revealedAwards + 1} 项`;
  }

  $("#roundAwardsOpen").onclick = () => {
    renderRoundAwards(S.state.round_awards);
    $("#roundAwardsDialog").showModal();
  };
  $("#roundAwardsNext").onclick = () => {
    revealedAwards++;
    renderRoundAwards(S.state.round_awards);
    $("#roundAwardsList").lastElementChild?.scrollIntoView({block: "nearest"});
  };

  function renderRoomRoster(s) {
    const roster = $("#roomRoster");
    roster.hidden = !!S.room?.practice;
    $("#keyboardMembers").hidden = roster.hidden;
    if (roster.hidden) return;
    $("#prankSetting").hidden = !!s.mechanism || S.me?.id !== s.host;
    $("#roomInvite").hidden = !!S.guest;
    $("#prankEnabled").checked = !!s.pranks_enabled;
    const online = s.players.filter((p) => p.online);
    const label = `${online.length} 人在房`;
    const keyboardCount = $("#keyboardMembers");
    keyboardCount.textContent = `${online.length} 人`;
    keyboardCount.setAttribute("aria-label", `查看房间成员，${label}`);
    const count = $("#roomOnlineCount");
    if (count.textContent !== label) count.textContent = label;
    const players = [...s.players].sort((a, b) =>
      Number(b.id === s.host) - Number(a.id === s.host) || Number(b.online) - Number(a.online));
    $("#roomMembers").replaceChildren(...players.map((p) => {
      const member = el("li", "room-member");
      member.classList.toggle("offline", !p.online);
      member.appendChild(el("span", "room-member-name", p.name));
      const labels = [
        p.id === s.host && "房主",
        p.id === S.me?.id && "我",
        p.guest && "访客",
        !p.online && "未连接房间",
        p.online && p.watching && "旁观",
      ].filter(Boolean);
      if (labels.length) member.appendChild(el("span", "room-member-label", labels.join(" · ")));
      if (p.guest && S.me?.id === s.host && !S.guest) {
        const remove = el("button", "ghost", "移除");
        remove.type = "button";
        remove.dataset.removeGuest = p.id;
        remove.setAttribute("aria-label", `移除访客 ${p.name}`);
        member.append(remove);
      }
      return member;
    }));
    if ($("#keyboardMembersDialog").open) updateKeyboardMembers();
  }

  function updateKeyboardMembers() {
    $("#keyboardMembersList").replaceChildren(...[...$("#roomMembers").children].map((row) => row.cloneNode(true)));
  }

  for (const list of [$("#roomMembers"), $("#keyboardMembersList")]) {
    list.onclick = (event) => {
      const button = event.target.closest("[data-remove-guest]");
      if (button && send({type: "remove_guest", player_id: button.dataset.removeGuest})) {
        $("#roomInviteDialog").close();
      }
    };
  }

  $("#keyboardMembers").onclick = () => {
    updateKeyboardMembers();
    $("#keyboardMembersDialog").showModal();
  };

  const friendsDialog = $("#friendsDialog");
  let friendsTimer = null;
  let friendsRequest = 0;
  let friendsKey = "";

  function friendAction(label, action) {
    const button = el("button", "ghost", label);
    button.type = "button";
    button.onclick = () => changeFriends(button, action);
    return button;
  }

  function renderFriends(data) {
    const key = JSON.stringify(data);
    if (friendsKey === key) return;
    friendsKey = key;
    for (const [section, target] of [["friends", "#friendsList"], ["incoming", "#friendIncoming"], ["outgoing", "#friendOutgoing"]]) {
      const rows = data[section].map((friend) => {
        const row = el("li", "friend-row");
        row.append(el("strong", "", friend.username));
        const remove = () => api(`/api/friends/${friend.id}`, {method: "DELETE"});
        if (section === "friends") {
          row.append(el("span", friend.online ? "friend-online" : "dim", friend.online ? "在线" : "离线"), friendAction("移除", remove));
        } else if (section === "incoming") {
          row.append(friendAction("接受", () => api(`/api/friends/${friend.id}/accept`, {method: "POST"})), friendAction("拒绝", remove));
        } else {
          row.append(friendAction("取消申请", remove));
        }
        return row;
      });
      if (section === "friends" && !rows.length) rows.push(el("li", "dim", "还没有好友。"));
      $(target).replaceChildren(...rows);
    }
    $("#friendIncomingSection").hidden = !data.incoming.length;
    $("#friendOutgoingSection").hidden = !data.outgoing.length;
  }

  async function loadFriends({showError = false} = {}) {
    const request = ++friendsRequest;
    try {
      const data = await api("/api/friends");
      if (friendsDialog.open && request === friendsRequest) renderFriends(data);
    } catch (error) {
      if (showError && friendsDialog.open && request === friendsRequest) $("#friendsStatus").textContent = error.message;
    }
  }

  async function changeFriends(button, action) {
    if (button.disabled) return;
    button.disabled = true;
    $("#friendsStatus").textContent = "";
    try {
      await action();
      await loadFriends({showError: true});
    } catch (error) {
      $("#friendsStatus").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  }

  function openFriends() {
    friendsKey = "";
    $("#friendsList").replaceChildren();
    $("#friendIncomingSection").hidden = true;
    $("#friendOutgoingSection").hidden = true;
    $("#friendsStatus").textContent = "";
    friendsDialog.showModal();
    loadFriends({showError: true});
    friendsTimer = setInterval(loadFriends, 5000);
  }

  $("#homeFriends").onclick = openFriends;
  $("#roomFriends").onclick = openFriends;
  friendsDialog.addEventListener("close", () => {
    clearInterval(friendsTimer);
    friendsRequest++;
  });
  $("#friendAdd").onsubmit = (event) => {
    event.preventDefault();
    const input = $("#friendUsername");
    const username = input.value.trim();
    if (!username) return;
    changeFriends($("#friendAdd button"), async () => {
      await api("/api/friends", {method: "POST", body: {username}});
      input.value = "";
      $("#friendsStatus").textContent = "好友申请已发送。";
    });
  };

  async function loadPuzzles() {
    const code = S.room?.code;
    if (!code || S.puzzles) return;
    const data = await api(`/api/rooms/${code}/puzzles`);
    if (S.room?.code === code) S.puzzles = data.puzzles || [];
  }

  let voteClock;

  function sortByVotes(cards, counts) {
    return counts ? [...cards].sort((a, b) => (counts[b.id] || 0) - (counts[a.id] || 0)) : cards;
  }

  function renderVote(s) {
    const hint = $("#soupVoteStatus");
    const board = $("#soupVoteBoard");
    const choices = $("#soupVoteChoices");
    clearInterval(voteClock);
    board.hidden = !s.vote;
    hint.hidden = !!s.vote;
    if (!s.vote) {
      hint.textContent = s.notice || "点一碗发起投票。最高票开局，同票看最早的有效票。";
      choices.replaceChildren();
      delete choices.dataset.key;
      return;
    }

    const {counts, voted, eligible, expires_at} = s.vote;
    const own = S.privateRound.voted_for;
    const candidates = sortByVotes((S.puzzles || []).filter((p) => counts[p.id] > 0), counts);
    const key = JSON.stringify([candidates.map((p) => [p.id, p.title, counts[p.id]]), own]);
    if (choices.dataset.key !== key) {
      choices.dataset.key = key;
      const focused = choices.contains(document.activeElement) ? document.activeElement.dataset.puzzleId : null;
      choices.replaceChildren(...candidates.map((p) => {
        const item = el("li", "soup-vote-choice");
        const button = el("button", "ghost", own === p.id ? "已投" : own ? "改投" : "投这碗");
        button.type = "button";
        button.dataset.puzzleId = p.id;
        button.setAttribute("aria-pressed", String(own === p.id));
        button.setAttribute("aria-label", `${button.textContent}《${p.title}》`);
        button.onclick = () => send({type: "vote_soup", puzzle_id: p.id});
        item.append(el("span", "soup-vote-name", p.title), el("strong", "soup-vote-count", `${counts[p.id]} 票`), button);
        return item;
      }));
      if (focused) [...choices.querySelectorAll("button")].find((button) => button.dataset.puzzleId === focused)?.focus({preventScroll: true});
    }

    const progress = $("#soupVoteProgress");
    const update = () => {
      const seconds = Math.max(0, Math.ceil(expires_at - Date.now() / 1000));
      progress.textContent = `已投 ${voted}/${eligible} 人 · ${seconds} 秒后开局 · 同票看最早的有效票`;
      if (!seconds) clearInterval(voteClock);
    };
    voteClock = setInterval(update, 1000);
    update();
  }

  function renderPuzzles() {
    const s = S.state;
    if (s?.phase !== "lobby") return;
    const q = $("#pzSearch").value.trim().toLowerCase();
    const items = filteredCards("lobby", S.puzzles || []).filter((p) =>
      !q || [p.title, p.type, p.flavor, p.surface].join(" ").toLowerCase().includes(q));
    const cards = items.map((p) => {
      const shared = p.source === "builtin" || (p.room_scoped && p.status === "active");
      const count = s.vote?.counts[p.id] || 0;
      const own = S.privateRound.voted_for === p.id;
      const canAct = shared || (s.host === S.me?.id && !s.vote);
      const card = puzzleCard(p, () => {
        if (shared) send({type: "vote_soup", puzzle_id: p.id});
        else send({type: "start", puzzle_id: p.id});
      }, shared ? s.vote ? `${own ? "已投 · " : ""}${count} 票` : "发起投票" : "房主直接开局",
      shared ? (s.vote ? "点击投给这碗汤，截止前可改票" : "点击发起投票，票数最高自动开局") : "点击直接开局", canAct);
      if (shared && s.vote) card.setAttribute("aria-pressed", String(own));
      return card;
    });
    $("#puzzleList").replaceChildren(...(cards.length ? cards : [el("p", "hint", "没有匹配的汤。")]));
    renderVote(s);
  }

  async function renderLobby(s) {
    try {
      await loadPuzzles();
    } catch (e) {
      if (S.room?.code === s.room) toast("汤列表加载失败：" + e.message);
      return;
    }
    if (S.room?.code !== s.room || S.state?.phase !== "lobby") return;
    updateCatalogFilters("lobby", S.puzzles || []);
    renderPuzzles();
  }

  $("#pzSearch").oninput = renderPuzzles;
  for (const [suffix] of catalogFilters) {
    $(`#hall${suffix}`).onchange = renderCatalog;
    $(`#lobby${suffix}`).onchange = renderPuzzles;
  }

  function setRoundSurface(open, line) {
    const panel = $("#roundSurface");
    const toggle = $("#surfaceOpen");
    const scroller = chatScroller();
    const follow = panel.hidden === open && !S.readingReturn && nearBottom(scroller, 48);
    toggle.setAttribute("aria-expanded", String(open));
    toggle.textContent = open ? "收起汤面" : "汤面";
    panel.hidden = !open;
    if (!open) {
      if (follow) scroller.scrollTop = scroller.scrollHeight;
      return;
    }
    const card = S.state?.mechanism || S.state?.card;
    const body = $("#roundSurfaceBody");
    if (body.dataset.round !== S.state.round_id) {
      body.dataset.round = S.state.round_id;
      const lines = Array.isArray(card.surface) ? card.surface : String(card.surface || "").split("\n");
      body.replaceChildren(...lines.map(surfaceFragment));
      body.scrollTop = 0;
    }
    if (follow) scroller.scrollTop = scroller.scrollHeight;
    const paragraph = body.children[line];
    if (paragraph) {
      paragraph.tabIndex = -1;
      paragraph.focus({preventScroll: true});
      const offset = paragraph.getBoundingClientRect().top - body.getBoundingClientRect().top;
      body.scrollTop += offset - 8;
    }
  }

  $("#surfaceOpen").onclick = () => setRoundSurface($("#roundSurface").hidden);

  function surfaceFragment(text, line) {
    const paragraph = el("p", "surface-fragment");
    paragraph.dataset.surfaceLine = line;
    const body = el("span", "surface-text", text);
    const cite = el("button", "surface-cite", "引用");
    cite.type = "button";
    cite.setAttribute("aria-label", `引用汤面第 ${line + 1} 段`);
    cite.onpointerdown = () => { cite.selectedText = selectedSurfaceText(body); };
    cite.onpointercancel = () => { cite.selectedText = ""; };
    cite.onclick = () => {
      if (!canCiteSurface()) return;
      S.surfaceQuote = {line, text: selectedSurfaceText(body) || cite.selectedText || text};
      cite.selectedText = "";
      if (S.state.mechanism) {
        renderMechanismDraft();
        $("#mechanismInput").focus({preventScroll: compactRoom.matches});
      } else {
        setMode(S.composeMode === "talk" || !S.privateRound.asks_available ? "talk" : "ask");
      }
      window.getSelection()?.removeAllRanges();
    };
    paragraph.append(body, cite);
    return paragraph;
  }

  function selectedSurfaceText(body) {
    const selection = window.getSelection();
    if (!selection?.rangeCount || selection.isCollapsed) return "";
    const range = selection.getRangeAt(0);
    if (!body.contains(range.startContainer) || !body.contains(range.endContainer)) return "";
    return selection.toString().trim();
  }

  function appendHistory(history) {
    const feed = $("#feed");
    let arrived = 0;
    history.forEach((item) => {
      if (item.seq <= S.lastSeq) return;
      S.lastSeq = item.seq;
      const node = buildItem(item);
      if (node) {
        feed.appendChild(stampMessage(node, item));
        if (item.kind === "answer" || item.kind === "talk") arrived++;
      }
    });
    return arrived;
  }

  function stampMessage(node, item) {
    node.dataset.seq = item.seq;
    node.dataset.messageRevision = messageRevision(item);
    return node;
  }

  function messageRevision(item) {
    return JSON.stringify([item.review, item.text, item.new_facts, item.reply]);
  }

  function renderReviews(state, feed, build) {
    for (const item of state.reviews || []) {
      const previous = feed.querySelector(`[data-seq="${item.seq}"]`);
      if (!previous || previous.dataset.messageRevision === messageRevision(item)) continue;
      const next = stampMessage(build(item), item);
      const focused = previous.contains(document.activeElement);
      previous.replaceWith(next);
      if (focused) {
        next.tabIndex = -1;
        next.focus({preventScroll: true});
      }
    }
  }

  function reviewControl(item) {
    const status = {
      pending: "正在复核…", confirmed: "已复核", corrected: "已更正", closed: "本局已结束",
    }[item.review];
    if (status) {
      const previous = item.kind === "answer" && item.original_answer ? ` · 原答「${item.original_answer}」` : "";
      const tag = el("span", "review-status", item.review_note || status + previous);
      if (item.original_answer) tag.title = `原答：${item.original_answer}`;
      return tag;
    }
    const button = el("button", "ghost review-button", item.review === "failed" ? "重试复核" : "复核");
    button.type = "button";
    button.onclick = () => {
      if (canJoinConversation()) send({type: "review_answer", round_id: S.state.round_id, seq: item.seq});
    };
    return button;
  }

  function badge(a) {
    const map = { 是: "yes", 否: "no", 无关: "na", 一半对: "half" };
    return el("span", "badge " + (map[a] || "na"), a);
  }

  function referenceMessage(item) {
    const button = el("button", "ghost answer-reply", "引用");
    button.type = "button";
    button.onclick = () => openStarter(item);
    return button;
  }

  function appendMessageActions(box, item) {
    if (S.room?.practice) return;
    const actions = el("div", "message-actions");
    actions.append(referenceMessage(item));
    box.append(actions);
  }

  function buildItem(item) {
    if (item.kind === "answer") {
      const box = messageCard(item);
      const top = el("div", "top");
      top.appendChild(el("span", "who", item.name));
      top.appendChild(el("span", "", "第 " + (item.n || item.seq) + " 问"));
      if (item.repeat) top.appendChild(el("span", "dim small", "· 这条问过了"));
      box.appendChild(top);
      if (item.reply) box.appendChild(quotedClue(item.reply));
      for (const reference of item.discussion_refs || []) {
        if (reference.seq !== item.reply?.seq) box.appendChild(quotedClue(reference));
      }
      if (item.surface_quote) box.appendChild(quotedSurface(item.surface_quote));
      box.appendChild(el("div", "q", item.q));

      const row = el("div", "ansrow");
      row.appendChild(el("span", "host-reply-label", "AI 主持"));
      row.appendChild(badge(item.a));
      if (!S.state?.exploration) {
        row.appendChild(el("span", "delta" + (item.delta ? "" : " zero"), item.delta ? `+${item.delta}` : "0"));
      }
      if (item.new_facts && item.new_facts.length) {
        row.appendChild(el("span", "dim small", `钉住 ${item.new_facts.length} 条`));
      }
      if (!S.room?.practice) row.append(reviewControl(item));
      box.appendChild(row);
      if (!S.state?.exploration && item.discussion_credits?.length) {
        box.appendChild(el("div", "note", `思路助攻 · ${item.discussion_credits.map(credit => `${credit.name} +1`).join("、")}`));
      }

      if (item.split) box.appendChild(el("div", "split", item.split));
      if (item.comment) {
        const n = el("div", "note");
        n.appendChild(el("b", "", "问法 · "));
        n.appendChild(document.createTextNode(item.comment));
        box.appendChild(n);
      }
      if (item.coach) {
        const n = el("div", "note");
        n.appendChild(el("b", "", "引导 · "));
        n.appendChild(document.createTextNode(item.coach));
        box.appendChild(n);
      }
      appendMessageActions(box, item);
      return box;
    }

    if (item.kind === "talk") {
      const box = messageCard(item, "talk");
      const top = el("div", "top");
      top.appendChild(el("span", "who", item.name));
      top.appendChild(el("span", "dim small", "讨论"));
      if (item.pid && item.pid === S.me?.id) {
        const b = el("button", "judgebtn", "值得一判");
        b.type = "button";
        b.onclick = () => send({ type: "judge_talk", text: item.text });
        top.appendChild(b);
      }
      box.appendChild(top);
      if (item.reply) box.appendChild(quotedClue(item.reply));
      if (item.surface_quote) box.appendChild(quotedSurface(item.surface_quote));
      box.appendChild(el("div", "q", item.text));
      appendMessageActions(box, item);
      return box;
    }

    if (item.kind === "score") {
      return el("div", "system score", `${item.name} ${item.text}`);
    }

    if (item.kind === "coach") {
      return el("div", "system coach", `主持人 → ${item.to || ""}：${item.text}`);
    }

    if (item.kind === "prank") {
      const icon = {wash: "💧", slap: "✋", reflect: "🐢"}[item.action] || "💩";
      return el("div", "system prank-log", `${icon} ${item.text}`);
    }

    if (item.kind === "system" || item.kind === "hint") {
      return el("div", "system", item.text);
    }
    return null;
  }

  const chatHues = [209, 277, 40, 345, 184, 20, 238, 304, 59, 257];

  function messageCard(item, extra = "") {
    const box = el("div", `item ${extra}`.trim());
    const own = !!item.pid && item.pid === S.me?.id;
    if (own || Number.isInteger(item.chat_color)) {
      box.classList.add("player-message");
      box.classList.toggle("own-message", own);
      if (!own) {
        const hue = chatHues[item.chat_color] ?? (184 + Math.round(item.chat_color * 137.5) % 240) % 360;
        box.style.setProperty("--speaker-hue", hue);
      }
    }
    return box;
  }

  function renderReveal() {
    const box = $("#revealBox");
    const reveal = S.privateRound.reveal;
    if (!reveal) {
      box.replaceChildren();
      box.hidden = true;
      return;
    }
    box.hidden = false;
    box.innerHTML = "";
    box.appendChild(el("h3", "", "汤 底"));
    reveal.truth.split("\n").forEach((l) => box.appendChild(el("p", "", l)));
    if (reveal.core) box.appendChild(el("div", "core", "一句话：" + reveal.core));
  }

  function amWatching() {
    return !!ownSeat()?.watching;
  }

  function ownSeat() {
    return S.state?.players?.find((p) => p.id === S.me?.id);
  }

  function renderSide(s) {
    const rank = $("#rank");
    const team = s.exploration;
    $("#roomProgressTitle").textContent = team ? "本桌探索" : "积分榜";
    $("#teamProgress").hidden = !team;
    $("#teamProgress").textContent = team ? explorationCounts(team.totals) || "还没有确认的探索成果。" : "";
    rank.innerHTML = "";
    rank.hidden = !!team;
    (s.ranking || []).forEach((r) => {
      const li = el("li", r.online ? "" : "off");
      const nm = el("span", "nm");
      nm.appendChild(document.createTextNode(r.name));
      if (S.me && r.id === S.me.id) nm.appendChild(el("span", "me", "我"));
      li.appendChild(nm);
      li.appendChild(
        el("span", r.solved ? "st solved" : "st", r.solved ? "已通关" : r.gave_up ? "已结束推理" : !r.online ? "未连接房间" : r.watching ? "旁观" : `${r.hits}中/${r.asks}问`)
      );
      li.appendChild(el("span", "sc", String(r.score)));
      li.onclick = () => {
        $("#roomSideDialog").close();
        openPlayerCard(r);
      };
      rank.appendChild(li);
    });

    const board = s.board;
    $("#progNum").textContent = board ? (team ? String(team.totals.found) : `${board.confirmed.length} / ${board.total}`) : "";
    $("#progBar").parentElement.hidden = !!team;
    $("#progBar").style.width =
      board && board.total ? (board.confirmed.length / board.total) * 100 + "%" : "0";
    $("#progHint").textContent = board
      ? (team ? "一起验证过的线索" : `已确认 ${board.confirmed.length} 条关键事实，还差 ${board.total - board.confirmed.length} 条`)
      : "";
    $("#clueOpen").hidden = !board;
    const clues = board?.clues || [];
    $("#clueOpen").textContent = clues.length ? `线索 ${clues.length}` : "线索";
    renderClues($("#clueList"), s.round_id, clues);
    if ($("#clueDialog").open) renderClues($("#clueDialogList"), s.round_id, clues);

    const op = $("#openers");
    op.innerHTML = "";
    if (board && board.openers.length) {
      board.openers.forEach((text, i) => {
        const shown = (board.openers_shown || []).includes(i);
        op.appendChild(el("li", shown ? "on" : "", shown ? text : `方向 ${i + 1}（未解锁）`));
      });
    } else {
      op.appendChild(el("li", "", "开局后可用"));
    }

    const act = $("#actions");
    act.innerHTML = "";
    const isHost = !!(S.me && s.host === S.me.id);

    if (s.phase === "playing") {
      if (amWatching()) {
        const backIn = el("button", "", "回来玩");
        backIn.onclick = () => send({ type: "unwatch" });
        act.appendChild(backIn);
      }
      if (!ownSeat()?.solved && !ownSeat()?.gave_up && !amWatching()) {
        const cost = s.hint_cost ?? 2;
        const hint = el("button", "", cost ? `买一条方向（-${cost} 问）` : "领取一条方向（免费）");
        hint.disabled = S.privateRound.asks_available < cost || !board?.openers.some((opener) => !opener);
        hint.onclick = () => send({ type: "hint", cost });
        act.appendChild(hint);
      }

      if (isHost) {
        const endBtn = el("button", "", "结束本局 · 回大厅");
        endBtn.onclick = () => send({ type: "end" });
        if (!S.room?.practice && !s.guided) act.appendChild(endBtn);
      }
    } else if (s.phase === "revealed") {
      if (S.room?.practice) {
        const back = el("button", "", "返回新手教程");
        back.onclick = () => send({type: "leave"});
        act.appendChild(back);
      } else if (!s.guided && isHost && !team?.closed && !S.privateRound.round_result) {
        const again = el("button", "", "选下一碗");
        again.onclick = () => send({ type: "end" });
        act.appendChild(again);
      } else if (!s.guided && !team?.closed && !S.privateRound.round_result) {
        const wait = el("button", "", "等房主开下一碗");
        wait.disabled = true;
        act.appendChild(wait);
      }
    } else if (!s.guided) {
      const wait = el("button", "", "在上面选一碗投票");
      wait.disabled = true;
      act.appendChild(wait);
    }
  }

  function renderClues(list, round, clues) {
    const interactive = canJoinConversation();
    const counts = S.state?.board?.clue_followers || {};
    const mine = new Set(S.privateRound.followed_clues || []);
    const blocked = inputIsBlocked();
    const key = `${round}/${interactive}/${blocked}/${clues.map(({seq, a}) => `${seq}:${a}:${counts[seq] || 0}:${mine.has(seq)}`).join(",")}`;
    if (list.dataset.key === key) return;
    list.dataset.key = key;
    const focused = list.contains(document.activeElement) ? document.activeElement.dataset.clueFocus : "";
    const groups = [["已确认", clues.filter((clue) => clue.a !== "否")], ["已排除", clues.filter((clue) => clue.a === "否")]];
    list.replaceChildren();
    if (!clues.length) list.append(el("p", "hint", "高价值的问答会自动留在这里。"));
    for (const [label, entries] of groups) {
      if (!entries.length) continue;
      list.append(el("h4", "", `${label} ${entries.length}`));
      for (const clue of entries) {
        const entry = el("div", "clue-entry");
        const row = el("button", "clue-link");
        row.type = "button";
        row.dataset.clueFocus = `jump-${clue.seq}`;
        row.append(badge(clue.a), el("span", "", clue.q), el("small", "", clue.name));
        row.onclick = () => jumpToClue(clue);
        entry.append(row);
        const count = counts[clue.seq] || 0;
        if (interactive || count) {
          const actions = el("div", "clue-actions");
          if (interactive) {
            const follow = el("button", "ghost", `${mine.has(clue.seq) ? "已关注" : "关注"}${count ? ` ${count}` : ""}`);
            follow.type = "button";
            follow.dataset.clueFocus = `follow-${clue.seq}`;
            follow.setAttribute("aria-pressed", String(mine.has(clue.seq)));
            follow.onclick = () => send({type: "clue_follow", round_id: round, seq: clue.seq, follow: !mine.has(clue.seq)});
            const reply = el("button", "ghost", "接话");
            reply.type = "button";
            reply.dataset.clueFocus = `reply-${clue.seq}`;
            reply.disabled = blocked;
            reply.onclick = () => openStarter(clue);
            actions.append(follow, reply);
          } else {
            actions.append(el("span", "hint", `${count} 人关注`));
          }
          entry.append(actions);
        }
        list.append(entry);
      }
    }
    if (focused) [...list.querySelectorAll("[data-clue-focus]")].find((node) => node.dataset.clueFocus === focused)?.focus({preventScroll: true});
  }

  function canJoinConversation() {
    const seat = ownSeat();
    return !S.room?.practice && S.state?.phase === "playing" && seat?.online && !seat.watching && !seat.solved && !seat.gave_up;
  }

  function inputIsBlocked() {
    return !!S.privateRound.pranks?.splats;
  }

  function canCiteSurface() {
    return canJoinConversation() && !inputIsBlocked();
  }

  function quotedClue(clue) {
    const button = el("button", "quoted-clue", referenceLabel(clue));
    button.type = "button";
    button.onclick = () => jumpToClue(clue);
    return button;
  }

  function referenceLabel(message) {
    return message.q ? `${message.name} · ${message.a} · ${message.q}` : `${message.name} · ${message.text}`;
  }

  function quotedSurface(quote) {
    const button = el("button", "quoted-clue", `汤面 · ${quote.text}`);
    button.type = "button";
    button.onclick = () => setRoundSurface(true, quote.line);
    return button;
  }

  function openStarter(clue = null) {
    if (!canJoinConversation() || inputIsBlocked()) return;
    $("#clueDialog").close();
    $("#starterTitle").textContent = clue ? "回复这条消息" : "怎么开口？";
    const reference = $("#starterReference");
    reference.textContent = clue ? referenceLabel(clue) : "";
    reference.hidden = !clue;
    const mechanism = S.state.mechanism;
    const choices = clue ? [
      [mechanism ? `追问${mechanism.host_name}` : clue.kind === "talk" ? "引用讨论来提问" : "追问主持人", "ask", ""],
      ["和队友聊这条", "talk", ""],
    ] : mechanism ? [
      ["问眼前的角色是谁", "ask", "你是谁？"],
      ["问问在场能做什么", "ask", "我们可以先查看哪件东西？"],
      ["先跟队友聊想法", "talk", "我注意到"],
    ] : S.state.guided ? [
      ["从现场细节问起", "ask", S.state.guided.opening],
      ["先跟队友聊想法", "talk", "我注意到"],
    ] : [
      ["问发生的时间", "ask", "汤面里这些事发生的先后顺序重要吗？"],
      ["问人物的关系", "ask", "汤面中人物原本的关系重要吗？"],
      ["先跟队友聊想法", "talk", "我注意到"],
    ];
    $("#starterChoices").replaceChildren(...choices.map(([label, mode, sample]) => {
      const button = el("button", "ghost", label);
      button.type = "button";
      const waiting = mechanism?.pending.includes(S.me.id);
      button.disabled = mode === "ask" && (mechanism ? waiting : !S.privateRound.asks_available);
      button.onclick = () => {
        if (inputIsBlocked()) return;
        const citeDiscussion = !mechanism && mode === "ask" && clue?.kind === "talk";
        if (citeDiscussion && !S.discussionRefs.some(ref => ref.seq === clue.seq)) {
          if (S.discussionRefs.length >= 3) return toast("每问最多引用三条讨论");
          S.discussionRefs.push(clue);
        }
        $("#starterDialog").close();
        if (!citeDiscussion) S.replyClue = clue;
        const input = $(mechanism ? "#mechanismInput" : "#askInput");
        if (!input.value) input.value = sample;
        if (mechanism) {
          S.mechanismMode = mode;
          renderMechanismDraft();
          input.focus();
        } else setMode(mode);
        input.setSelectionRange(input.value.length, input.value.length);
      };
      return button;
    }));
    if (!clue && S.state.guided && S.state.board?.openers.some((opener) => !opener)) {
      const hint = el("button", "ghost", "给我一条方向");
      hint.type = "button";
      hint.onclick = () => {
        if (send({type: "hint", cost: S.state.hint_cost})) $("#starterDialog").close();
      };
      $("#starterChoices").append(hint);
    }
    $("#starterDialog").showModal();
  }

  $("#starterOpen").onclick = () => openStarter();
  $("#replyClear").onclick = () => {
    S.replyClue = null;
    renderComposer(S.state);
    $("#askInput").focus({preventScroll: compactRoom.matches});
  };
  $("#surfaceClear").onclick = () => {
    S.surfaceQuote = null;
    renderComposer(S.state);
    $("#askInput").focus();
  };

  function jumpToClue(clue) {
    if ($("#clueDialog").open) $("#clueDialog").close();
    rememberReadingPlace();
    const feed = $(S.state?.mechanism ? "#mechanismFeed" : "#feed");
    let target = feed.querySelector(`[data-seq="${clue.seq}"]`);
    if (!target) {
      target = messageCard(clue, clue.q ? "" : "talk");
      target.append(el("div", "who", clue.name), el("div", "q", clue.q || clue.text));
      if (clue.a) target.append(badge(clue.a));
      if (clue.split) target.append(el("div", "split", clue.split));
      target.dataset.seq = clue.seq;
      const next = [...feed.children].find((node) => Number(node.dataset.seq) > clue.seq);
      feed.insertBefore(target, next || null);
    }
    target.tabIndex = -1;
    target.focus({preventScroll: true});
    target.scrollIntoView({block: "center"});
  }

  $("#clueOpen").onclick = () => {
    renderClues($("#clueDialogList"), S.state.round_id, S.state.board?.clues || []);
    $("#clueDialog").showModal();
  };

  function headerMode() {
    if (S.room?.practice || S.state?.mechanism) return "leave";
    const phase = S.state && S.state.phase;
    if (!phase || phase === "lobby") return "leave";
    if (amWatching()) return "leave";
    const isHost = !!(S.me && S.state.host === S.me.id);
    if (isHost) return "back";
    if (ownSeat()?.solved || ownSeat()?.gave_up) return "leave";
    return phase === "playing" ? "watch" : "leave";
  }

  function renderHeaderBtn() {
    const btn = $("#leaveBtn");
    if (!btn) return;
    const mode = headerMode();
    if (S.room?.practice) {
      btn.textContent = S.leaveArmed ? "确认返回教程" : "返回教程";
      return;
    }
    if (S.leaveArmed) {
      btn.textContent =
        mode === "back" ? "确认结束本局?" : mode === "watch" ? "确认退出本局?" : "确认离开?";
      return;
    }
    btn.textContent = mode === "back" ? "回房间" : mode === "watch" ? "退出本局" : "离开房间";
  }

  let groupExpiryTimer;

  function renderGroupAnswer(proposal) {
    const box = $("#groupAnswer");
    clearTimeout(groupExpiryTimer);
    box.replaceChildren();
    box.hidden = !proposal || Date.now() >= proposal.expires_at * 1000;
    if (box.hidden) return;
    groupExpiryTimer = setTimeout(() => renderGroupAnswer(proposal), proposal.expires_at * 1000 - Date.now() + 20);

    const lead = el("div", "answer-slip-heading");
    lead.append(el("strong", "", `${proposal.author} 发起共同交答`),
      el("span", "dim", `${proposal.confirmed}/${proposal.members.length} 人已确认`));
    const names = el("p", "dim", proposal.members.join("、"));
    const answer = el("p", "answer-slip-text", proposal.text);
    const controls = el("div", "answer-slip-actions");
    const decline = el("button", "ghost", proposal.accepted ? "撤回确认" : "不参与");
    decline.onclick = () => send({ type: "group_answer_reply", id: proposal.id, accept: false });
    controls.append(decline);
    if (!proposal.accepted) {
      const accept = el("button", "ghost accept-answer", "确认这份答案");
      accept.onclick = () => {
        accept.disabled = true;
        accept.textContent = proposal.confirmed + 1 === proposal.members.length ? "主持人正在判定" : "已确认";
        decline.disabled = true;
        send({ type: "group_answer_reply", id: proposal.id, accept: true });
      };
      controls.append(accept);
    }
    box.append(lead, names, answer, controls);
  }

  function eligibleTeammates(s) {
    return s.players.filter((p) => p.id !== S.me?.id && p.online && !p.watching && !p.solved && !p.gave_up);
  }

  function renderQuestionTracker(s) {
    const tracker = $("#questionTracker");
    const questions = S.privateRound.questions || [];
    tracker.hidden = !s.round_id || !questions.length;
    if (tracker.hidden) return;
    const seat = ownSeat();
    const canRetry = s.phase === "playing" && seat?.online && !seat.watching && !seat.gave_up && !seat.solved && !inputIsBlocked();
    const pending = questions.filter((question) => question.status === "pending").length;
    const failed = questions.filter((question) => question.status === "failed").length;
    const summary = $("#questionTrackerSummary");
    const summaryText = ["我的提问", pending && `${pending} 条待回复`,
      failed && `${failed} 条未回复`].filter(Boolean).join(" · ");
    if (summary.textContent !== summaryText) summary.textContent = summaryText;
    const list = $("#questionTrackerList");
    const key = JSON.stringify([s.round_id, questions, canRetry]);
    if (list.dataset.key === key) return;
    list.dataset.key = key;
    const labels = {pending: "等待回复", answered: "已回复", failed: "回复失败，可重试", cancelled: "已结束等待", retried: "已重新提交"};
    list.replaceChildren(...questions.slice().reverse().map((question) => {
      const row = el("li", "question-tracker-row");
      row.dataset.status = question.status;
      row.append(el("span", "question-tracker-text", question.text),
        el("small", "question-tracker-state", labels[question.status] + (question.answer ? ` · ${question.answer}` : "")));
      if (question.status === "failed" && canRetry) {
        const retry = el("button", "ghost", "带回输入框");
        retry.type = "button";
        retry.onclick = () => {
          const input = $(s.mechanism ? "#mechanismInput" : "#askInput");
          if (input.value.trim()) return toast("输入框里还有草稿，先处理这条草稿");
          input.value = question.text;
          S.retryQuestion = question;
          S.replyClue = question.reply || null;
          S.discussionRefs = question.discussion_refs || [];
          S.surfaceQuote = question.surface_quote || null;
          tracker.open = false;
          if (s.mechanism) {
            S.mechanismMode = "ask";
            renderMechanismDraft();
            input.focus({preventScroll: true});
          } else setMode("ask");
          growRoomInput(input);
        };
        row.append(retry);
      }
      return row;
    }));
  }

  function renderComposer(s) {
    const composer = $("#composer");
    const playing = s.phase === "playing";
    composer.hidden = !playing;
    const seat = ownSeat();
    const canPlay = playing && seat && !seat.watching && !seat.solved && !seat.gave_up;
    const blocked = inputIsBlocked();
    $("#app").dataset.canPlay = !!canPlay;
    $("#app").dataset.canCite = canJoinConversation() && !blocked;
    $("#app").dataset.inputBlocked = blocked;
    renderGroupAnswer(canPlay ? S.privateRound.group_answer : null);
    const feedback = $("#guessFeedback");
    feedback.textContent = canPlay ? [S.privateRound.guess_feedback, S.privateRound.replay && "已知汤底，本局只计局内积分。"].filter(Boolean).join(" ") : "";
    feedback.hidden = !feedback.textContent;
    $("#composeInput").hidden = !canPlay;
    $("#composeActions").hidden = !canPlay;
    $("#starterOpen").hidden = !canJoinConversation() || blocked;
    $("#starterOpen").textContent = !seat?.asks && !(S.privateRound.questions || []).length ? "开始第一问" : "怎么开口？";
    $("#talkBtn").disabled = blocked;
    $("#guessBtn").disabled = blocked;
    $("#groupToggle").disabled = blocked;
    $("#replyDraft").hidden = !canPlay || !S.replyClue || S.composeMode === "guess";
    $("#replyDraftLabel").textContent = S.replyClue ? referenceLabel(S.replyClue) : "";
    const discussions = $("#discussionDraft");
    discussions.hidden = !canPlay || S.composeMode !== "ask" || !S.discussionRefs.length;
    const refsKey = JSON.stringify([s.round_id, S.discussionRefs.map(ref => ref.seq)]);
    if (discussions.dataset.key !== refsKey) {
      discussions.dataset.key = refsKey;
      discussions.replaceChildren(...S.discussionRefs.map(ref => {
        const draft = el("div", "reply-draft");
        const label = el("span", "", referenceLabel(ref));
        label.title = label.textContent;
        const remove = el("button", "ghost", "移除讨论");
        remove.type = "button";
        remove.setAttribute("aria-label", `移除 ${referenceLabel(ref)}`);
        remove.onclick = () => {
          S.discussionRefs = S.discussionRefs.filter(item => item.seq !== ref.seq);
          renderComposer(S.state);
          $("#askInput").focus({preventScroll: true});
        };
        draft.append(label, remove);
        return draft;
      }));
    }
    $("#surfaceDraft").hidden = !canPlay || !S.surfaceQuote || S.composeMode === "guess";
    $("#surfaceDraftLabel").textContent = S.surfaceQuote ? `汤面 · ${S.surfaceQuote.text}` : "";
    const giveUp = $("#giveUpBtn");
    giveUp.disabled = !S.privateRound.can_give_up;
    giveUp.textContent = S.giveUpTimer ? "确认查看（之后只能旁观）" : "结束我的推理并查看真相";
    $("#answerTeammates").hidden = true;
    if (!playing) return;

    const available = S.privateRound.asks_available;
    const line = $("#composeLine");
    $("#askInput").maxLength = S.composeMode === "guess" ? 1000 : S.composeMode === "talk" ? 200 : 400;
    line.innerHTML = "";

    if (!canPlay) {
      line.appendChild(el("b", "", seat?.solved ? "你已通关，留在房间观战。" : seat?.gave_up ? "你已结束个人推理，留在房间观战。" : "你在旁观这一局。"));
      return;
    }

    if (S.composeMode === "talk") {
      line.appendChild(el("b", "", "讨论区。"));
      line.appendChild(document.createTextNode("讨论不耗问数。队友引用你的思路问出新事实时，可以获得助攻。"));
      $("#askInput").disabled = blocked;
      $("#askBtn").disabled = blocked || !S.roomReady;
      $("#askInput").placeholder = compactRoom.matches ? "说说你的思路" : "说说你的思路，比如「这两条线索可能是一回事」";
      $("#askBtn").textContent = "讨论";
      $("#guessBtn").textContent = "尝试完整通关";
      $("#groupToggle").hidden = true;
      $("#talkBtn").textContent = "← 回到提问";
      return;
    }

    const guessing = S.composeMode === "guess";
    if (guessing) {
      line.textContent = "答案只交给主持人；共同作答时，受邀队友可以先确认。";
    } else if (available > 0) {
      line.textContent = !seat.asks && (S.guest || S.room.code === S.invitedRoom)
        ? "先读汤面，挑一个反常细节问「是不是」。"
        : `你还可提交 ${available} 问。`;
    } else {
      line.textContent = s.asks_pending ? "剩余问数正在判定。你也可以先讨论或交答案。" : "提问次数已用完，可以讨论或交答案。";
    }
    if (!guessing && S.privateRound.assist_score) {
      line.append(document.createTextNode(` 思路助攻 +${S.privateRound.assist_score}`));
    }

    const canSend = !blocked && (guessing || available > 0);
    $("#askInput").disabled = !canSend;
    $("#askBtn").disabled = !canSend || !S.roomReady;
    if (compactRoom.matches) {
      $("#askInput").placeholder = guessing ? "写下关键推理" : "输入是非题";
    } else {
      $("#askInput").placeholder = guessing ? "写下你认为能解释汤面的关键推理" : "问一个能用是／否回答的问题";
    }
    const teammates = guessing ? eligibleTeammates(s) : [];
    const group = guessing && S.groupMode && teammates.length > 0;
    $("#groupToggle").hidden = !teammates.length;
    $("#groupToggle").setAttribute("aria-pressed", String(group));
    $("#askBtn").textContent = group ? "发给队友确认" : guessing ? "单独提交" : "提问";
    $("#guessBtn").textContent = guessing ? "回到提问" : "尝试完整通关";
    $("#talkBtn").textContent = "讨论";
    if (group) {
      const panel = $("#answerTeammates");
      panel.replaceChildren();
      panel.hidden = false;
      for (const p of teammates) {
        const label = el("label");
        const check = el("input");
        check.type = "checkbox";
        check.checked = S.teammates.has(p.id);
        check.onchange = () => check.checked ? S.teammates.add(p.id) : S.teammates.delete(p.id);
        label.append(check, document.createTextNode(p.name));
        panel.append(label);
      }
    }
  }

  const prankEffects = new Set();
  let coverTimer;
  let unlockTimer;
  let prankFlightId = null;
  let attemptedFlight = null;
  let chargeStarted = null;
  let chargeFrame;
  let slapTimer;

  function clearPrankActions() {
    clearTimeout(unlockTimer);
    prankEffects.forEach(clearTimeout);
    prankEffects.clear();
    clearTimeout(coverTimer);
    $("#prankStage").replaceChildren();
    clearPrankFlight();
    resetPrankCharge();
    clearTimeout(slapTimer);
    $("#tableSlap").disabled = false;
    $("#prankCover").classList.remove("prank-cover-hit");
  }

  function clearPrankFlight() {
    prankFlightId = null;
    attemptedFlight = null;
    $("#prankFlightStage").replaceChildren();
    $("#prankDefense").hidden = true;
  }

  function prankActor(position, name, emoji, motion = "") {
    const actor = el("div", `prank-actor prank-${position}`);
    actor.append(el("span", motion, emoji), el("b", "", name));
    return actor;
  }

  function renderPrankFlights(flights, info) {
    const stage = $("#prankFlightStage");
    for (const scene of [...stage.children]) {
      if (!flights.some((flight) => flight.id === scene.dataset.flight)) scene.remove();
    }
    for (const flight of flights) {
      if (stage.querySelector(`[data-flight="${flight.id}"]`)) continue;
      const elapsed = flight.duration_ms - flight.remaining_ms;
      const scene = el("div", "prank-scene prank-incoming");
      scene.dataset.flight = flight.id;
      scene.style.setProperty("--flight-duration", `${flight.duration_ms}ms`);
      scene.style.setProperty("--flight-delay", `${-elapsed}ms`);
      scene.append(prankActor("thrower", flight.thrower, "✊", "prank-gesture"),
        prankActor("target", flight.target, "🐢"), el("span", "prank-flight", "💩"),
        el("span", "prank-trajectory-label", `力度 ${flight.power}%`));
      stage.appendChild(scene);
    }
    const flight = flights.find((item) => item.target_id === S.me?.id);
    if (prankFlightId !== (flight?.id || null)) {
      prankFlightId = flight?.id || null;
      attemptedFlight = null;
    }
    if (!flight) {
      $("#prankDefense").hidden = true;
      return;
    }
    const defense = $("#prankDefense");
    if (defense.dataset.flight !== flight.id) {
      defense.dataset.flight = flight.id;
      const elapsed = flight.duration_ms - flight.remaining_ms;
      defense.style.setProperty("--flight-duration", `${flight.duration_ms}ms`);
      defense.style.setProperty("--flight-delay", `${-elapsed}ms`);
      const light = el("span", "prank-window-light", "现在缩壳！");
      light.setAttribute("aria-hidden", "true");
      $(".prank-window-light").replaceWith(light);
      defense.style.setProperty("--window-delay", `${flight.opens_ms - elapsed}ms`);
      defense.style.setProperty("--window-duration", `${flight.window_ms}ms`);
      $("#prankDefenseText").textContent = `${flight.thrower} 朝你丢来了！绿灯亮时缩壳，每局一次。`;
    }
    const showDefense = info && !amWatching() && (!info.shell_used || attemptedFlight === flight.id);
    if (showDefense && $("#prankDialog").open) $("#prankDialog").close();
    $("#prankDefense").hidden = !showDefense;
    $("#prankReflect").disabled = !S.roomReady || attemptedFlight === flight.id;
  }

  function playPrankAction(action) {
    const wash = action.action === "wash";
    const reflect = action.action === "reflect";
    const slap = action.action === "slap";
    const scene = el("div", `prank-scene ${slap ? "table-slap-scene" : wash ? "prank-wash-scene" : reflect ? "prank-reflect-scene" : "prank-hit-scene"}`);
    if (slap) {
      scene.append(el("span", "table-slap-hand", "✋"), el("div", "table-slap-board"),
        el("strong", "table-slap-label", `${action.target}：这逻辑我服了！`));
    } else {
      if (!wash) scene.appendChild(prankActor(reflect ? "target" : "thrower", action.thrower, reflect ? "🐢" : "✊"));
      if (reflect) scene.appendChild(el("span", "prank-return", "💩"));
      scene.appendChild(prankActor(reflect ? "thrower" : "target", action.target, wash ? "✨" : "😳", "prank-recoil"));
      const burst = el("div", "prank-burst");
      burst.append(el("span", "", wash ? "💦" : "💥"), el("b", "", wash ? "清洗成功" : reflect ? "缩壳反弹！" : "命中"));
      const spray = el("div", "prank-spray");
      for (let index = 0; index < 8; index++) {
        const drop = el("i", "prank-drop");
        drop.style.setProperty("--angle", `${index * 45}deg`);
        drop.style.setProperty("--distance", `${25 + index % 3 * 9}px`);
        spray.appendChild(drop);
      }
      scene.append(spray, burst);
    }
    const stage = $("#prankStage");
    const cover = $("#prankCover");
    if (!wash && !slap && action.target_id === S.me?.id) {
      cover.classList.remove("prank-cover-hit");
      void cover.offsetWidth;
      cover.classList.add("prank-cover-hit");
      cover.classList.toggle("prank-cover-reflect", reflect);
      clearTimeout(coverTimer);
      coverTimer = setTimeout(() => cover.classList.remove("prank-cover-hit"), 1250);
    }
    stage.appendChild(scene);
    const timer = setTimeout(() => {
      scene.remove();
      prankEffects.delete(timer);
    }, 1250);
    prankEffects.add(timer);
  }

  function renderPranks(s) {
    const info = S.privateRound.pranks;
    const flights = (s.prank_flights || []).filter((flight) => flight.remaining_ms > 0);
    const targets = info ? eligibleTeammates(s).filter((player) => !flights.some((flight) => flight.target_id === player.id)) : [];
    const active = info && ownSeat()?.online && !amWatching();
    const available = S.privateRound.asks_available;
    const dirty = !!info?.splats;
    const dialog = $("#prankDialog");
    renderPrankFlights(flights, info);
    $("#tableSlap").hidden = S.room?.practice || s.phase !== "playing";
    $("#prankOpen").hidden = !active;
    $("#prankOpen").disabled = !info?.throw_cost || available < info.throw_cost || !targets.length;
    $("#prankOpen").title = !info?.throw_cost ? "每局最多丢 3 次" :
      !targets.length ? "没有空闲目标，等投掷落地后再试" : `这次消耗 ${info.throw_cost} 问`;
    $("#prankCover").hidden = !dirty;
    if (dirty && $("#starterDialog").open) $("#starterDialog").close();
    $("#prankNotice").hidden = !dirty;
    clearTimeout(unlockTimer);
    if (dirty) showInputCountdown(performance.now() + info.unlock_ms);
    else $("#prankStatus").textContent = "";
    $("#prankWash").hidden = !active;
    $("#prankWash").disabled = !active || available < info.wash_cost;
    if (!dialog.open) return;
    if (!active || !info.throw_cost) {
      dialog.close();
      return;
    }
    const select = $("#prankTarget");
    const previous = select.value;
    select.replaceChildren(...targets.map((p) => {
      const option = el("option", "", p.name);
      option.value = p.id;
      return option;
    }));
    if (targets.some((p) => p.id === previous)) select.value = previous;
    const choices = $("#prankTargetChoices");
    const targetKey = JSON.stringify(targets.map(({id, name}) => [id, name]));
    if (choices.dataset.targets !== targetKey) {
      choices.dataset.targets = targetKey;
      choices.replaceChildren(...targets.map(({id, name}) => {
        const button = el("button", "ghost", name);
        button.type = "button";
        button.dataset.target = id;
        button.onclick = () => {
          select.value = id;
          markPrankTarget();
        };
        return button;
      }));
    }
    markPrankTarget();
    $("#prankCost").textContent = `本次消耗 ${info.throw_cost} 次个人问数，你还可用 ${available} 问。`;
    $("#prankThrow").disabled = !targets.length || available < info.throw_cost;
    if ($("#prankThrow").disabled) resetPrankCharge();
  }

  function showInputCountdown(deadline) {
    const seconds = Math.max(0, Math.ceil((deadline - performance.now()) / 1000));
    const washes = S.privateRound.asks_available >= S.privateRound.pranks.wash_cost;
    $("#prankStatus").textContent = seconds
      ? `输入框被糊住 · ${seconds} 秒后自动恢复${washes ? "" : "，也可继续看聊天。"}`
      : "输入即将恢复…";
    if (seconds) unlockTimer = setTimeout(() => showInputCountdown(deadline), 1000);
  }

  function markPrankTarget() {
    const selected = $("#prankTarget").value;
    for (const button of $("#prankTargetChoices").children) {
      button.setAttribute("aria-pressed", String(button.dataset.target === selected));
    }
  }

  /* ---------------- 管理面板 ---------------- */

  async function openAdmin() {
    $("#usageDetail").hidden = true;
    show("admin");
    await Promise.all([loadAdmin(), loadFeedback()]);
  }

  async function loadAdmin() {
    try {
      const [d, library] = await Promise.all([api("/api/admin/overview"), api("/api/admin/puzzles")]);
      if (S.view !== "admin") return;
      if (!savingHintCost) {
        $("#adminHintCost").value = d.settings.hint_cost;
        setHintCostEnabled(true);
      }
      renderUsers(d.users);
      renderRoomTable(d.rooms);
      renderAudit(d.audit);
      renderBuiltinPuzzles(library.puzzles);
    } catch (e) {
      toast(e.message);
    }
  }

  let savingHintCost = false;

  function setHintCostEnabled(enabled) {
    $("#adminHintCost").disabled = !enabled;
    $("#adminHintCostForm button").disabled = !enabled;
  }

  $("#adminHintCostForm").onsubmit = async (event) => {
    event.preventDefault();
    if (savingHintCost) return;
    const input = $("#adminHintCost");
    const status = $("#adminHintCostStatus");
    const hint_cost = input.valueAsNumber;
    if (!input.reportValidity()) return;
    savingHintCost = true;
    setHintCostEnabled(false);
    status.hidden = true;
    try {
      const settings = await api("/api/admin/settings", {method: "PUT", body: {hint_cost}});
      input.value = settings.hint_cost;
      status.className = "msg ok";
      status.textContent = "方向费用已保存。";
    } catch (error) {
      status.className = "msg bad";
      status.textContent = error.message;
    } finally {
      savingHintCost = false;
      setHintCostEnabled(true);
      status.hidden = false;
    }
  };

  function renderBuiltinPuzzles(cards) {
    const rows = cards.map((p) => {
      const row = el("div", "trow");
      row.append(el("b", "tcell grow", p.title), el("span", "tcell dim", p.series));
      const actions = el("div", "tcell acts");
      actions.appendChild(mini("优化", "", () => {
        openCreator({code: "builtin", name: "内置题库", builtin: true}, "admin");
        startEdit(p);
      }));
      let armed = false;
      const remove = mini("下架", "danger", async () => {
        if (!armed) {
          armed = true;
          remove.textContent = "确认下架";
          setTimeout(() => {
            armed = false;
            remove.textContent = "下架";
          }, 3000);
          return;
        }
        remove.disabled = true;
        try {
          await api(`/api/puzzles/${p.id}`, {method: "DELETE"});
          await loadAdmin();
        } catch (error) {
          toast(error.message);
          remove.disabled = false;
        }
      });
      actions.appendChild(remove);
      row.appendChild(actions);
      return row;
    });
    $("#adminPuzzleList").replaceChildren(...rows);
  }

  function userAction(uid, action) {
    api(`/api/admin/user/${uid}/${action}`, { method: "POST" })
      .then(loadAdmin)
      .catch((e) => toast(e.message));
  }

  function renderUsers(users) {
    const box = $("#userTable");
    box.innerHTML = "";
    const totalTokens = users.reduce((s, u) => s + (u.tokens || 0), 0);
    const totalCalls = users.reduce((s, u) => s + (u.calls || 0), 0);
    $("#userCount").textContent = `${users.length} 个 · 共 ${totalCalls} 次调用 / ${fmtTok(totalTokens)}`;

    users.forEach((u) => {
      const row = el("div", "trow");

      const name = el("div", "tcell grow");
      const nameBtn = el("b", "linkname", u.username);
      nameBtn.onclick = () => showUsage(u.id, u.username);
      name.appendChild(nameBtn);
      if (u.role === "admin") name.appendChild(el("span", "chip amber", "管理员"));
      if (u.id === (S.me && S.me.id)) name.appendChild(el("span", "chip", "我"));
      row.appendChild(name);

      const st = { active: "正常", banned: "已封禁", rejected: "已拒绝" }[u.status] || u.status;
      row.appendChild(el("span", "tcell st-" + u.status, st));
      row.appendChild(el("span", "tcell dim", u.online ? "在线" : "离线"));
      row.appendChild(el("span", "tcell dim", `${u.calls || 0} 问`));
      row.appendChild(el("span", "tcell tok", fmtTok(u.tokens || 0)));

      const acts = el("div", "tcell acts");
      if (u.status === "active" && u.role !== "admin") {
        acts.appendChild(mini("封禁", "danger", () => userAction(u.id, "ban")));
      }
      if (u.status === "banned") {
        acts.appendChild(mini("解封", "ok", () => userAction(u.id, "unban")));
      }
      if (u.id !== (S.me && S.me.id)) {
        acts.appendChild(
          arm(mini("删除", "danger", null), "删除", () =>
            api(`/api/admin/user/${u.id}`, { method: "DELETE" })
              .then((r) => {
                toast(r.message);
                loadAdmin();
              })
              .catch((e) => toast(e.message))
          )
        );
      }
      if (acts.childNodes.length) row.appendChild(acts);
      box.appendChild(row);
    });
  }

  function fmtTok(n) {
    if (!n) return "0";
    if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
    if (n >= 1000) return (n / 1000).toFixed(1) + "k";
    return String(n);
  }

  function mini(text, cls, onClick) {
    const b = el("button", "mini " + (cls || ""), text);
    if (onClick) b.onclick = onClick;
    return b;
  }

  // 危险操作要点两次，避免误删
  function arm(b, label, onConfirm) {
    let armed = false;
    b.onclick = () => {
      if (!armed) {
        armed = true;
        b.textContent = "确认?";
        setTimeout(() => {
          armed = false;
          b.textContent = label;
        }, 3000);
        return;
      }
      armed = false;
      onConfirm();
    };
    return b;
  }

  async function showUsage(uid, username) {
    const box = $("#usageDetail");
    try {
      const { rows } = await api(`/api/admin/user/${uid}/usage`);
      box.hidden = false;
      box.innerHTML = "";
      const head = el("div", "uhead");
      head.appendChild(el("b", "", `${username} 的最近提问`));
      head.appendChild(el("span", "dim small", `${rows.length} 条`));
      const close = el("button", "mini", "收起");
      close.onclick = () => (box.hidden = true);
      head.appendChild(close);
      box.appendChild(head);

      if (!rows.length) {
        box.appendChild(el("div", "auditrow", "还没有提问记录"));
        return;
      }
      rows.forEach((r) => {
        const line = el("div", "urow");
        const when = new Date(r.at * 1000).toLocaleString("zh-CN", { hour12: false });
        line.appendChild(el("span", "utime", when));
        line.appendChild(el("span", "uq", r.question));
        line.appendChild(el("span", "ua", r.answer));
        line.appendChild(el("span", "utok", r.total + " tok"));
        box.appendChild(line);
      });
    } catch (e) {
      toast(e.message);
    }
  }

  function renderRoomTable(rooms) {
    const box = $("#roomTable");
    box.innerHTML = "";
    rooms.forEach((r) => {
      const row = el("div", "trow");
      const name = el("div", "tcell grow");
      name.appendChild(el("b", "", r.name));
      name.appendChild(el("span", "rc-code", r.code));
      if (r.mode === "mechanism") name.appendChild(el("span", "chip", "机制汤房"));
      if (r.has_password) name.appendChild(el("span", "chip", "🔒"));
      row.appendChild(name);
      row.appendChild(el("span", "tcell dim", "房主 " + r.host));
      row.appendChild(
        el("span", "tcell st-" + r.status, { banned: "已封禁", active: "开放", closed: "已关闭" }[r.status] || r.status)
      );
      row.appendChild(el("span", "tcell dim", r.online ? `${r.online} 人` : "-"));

      const acts = el("div", "tcell acts");
      const change = action => api('/api/admin/room/' + r.code + '/' + action, {method:"POST"})
        .then(loadAdmin).catch(e => toast(e.message));
      if (r.status === "active") acts.appendChild(mini("封禁","danger",()=>change("ban")));
      if (r.status === "banned") acts.appendChild(mini("解封","ok",()=>change("unban")));
      acts.appendChild(arm(mini("删除","danger",null),"永久删除",()=>change("delete")));
      if (acts.childNodes.length) row.appendChild(acts);
      box.appendChild(row);
    });
  }

  function renderAudit(list) {
    const box = $("#auditList");
    box.innerHTML = "";
    list.forEach((a) => {
      const when = new Date(a.at * 1000).toLocaleString("zh-CN", { hour12: false });
      box.appendChild(el("div", "auditrow", `${when}  ${a.who}  ${a.action}  ${a.detail || ""}`));
    });
  }

  /* ---------------- 玩家反馈 ---------------- */

  function openFeedback() {
    const form = $("#feedbackForm");
    const title = S.view === "game" ? S.state?.card?.title : "";
    form.reset();
    $("#feedbackMsg").hidden = true;
    if (title) {
      $("#feedbackCategory").value = "题目";
      $("#feedbackTopic").value = title;
    }
    $("#feedbackDialog").showModal();
    $("#feedbackMessage").focus();
  }

  async function submitFeedback(event) {
    event.preventDefault();
    const button = $("#feedbackSubmit");
    if (button.disabled) return;
    const message = $("#feedbackMessage").value.trim();
    const status = $("#feedbackMsg");
    status.hidden = true;
    if (!message) {
      status.textContent = "请填写反馈内容";
      status.hidden = false;
      $("#feedbackMessage").focus();
      return;
    }
    const token = S.token;
    button.disabled = true;
    $("#feedbackCancel").disabled = true;
    try {
      await api("/api/feedback", {
        method: "POST",
        body: {
          category: $("#feedbackCategory").value,
          topic: $("#feedbackTopic").value,
          message,
        },
      });
      if (S.token !== token) return;
      $("#feedbackDialog").close();
      toast("反馈已提交");
    } catch (error) {
      if (S.token !== token) return;
      status.textContent = error.message;
      status.hidden = false;
    } finally {
      button.disabled = false;
      $("#feedbackCancel").disabled = false;
    }
  }

  let feedbackRequest = 0;
  let nextFeedbackPage = null;

  async function loadFeedback(before = null) {
    const request = ++feedbackRequest;
    const list = $("#adminFeedbackList");
    const status = $("#adminFeedbackMsg");
    const more = $("#adminFeedbackMore");
    if (before === null) {
      nextFeedbackPage = null;
      list.replaceChildren();
      list.hidden = true;
      more.hidden = true;
    }
    status.className = "msg";
    status.textContent = "正在加载反馈…";
    more.disabled = true;
    try {
      const path = before === null ? "/api/admin/feedback" : `/api/admin/feedback?before=${before}`;
      const result = await api(path);
      if (request !== feedbackRequest || S.view !== "admin") return;
      for (const row of result.rows) {
        const item = el("li", "feedback-item");
        const meta = el("div", "feedback-meta");
        const date = new Date(row.created_at * 1000);
        const time = el("time", "dim small", date.toLocaleString("zh-CN", {hour12: false}));
        time.dateTime = date.toISOString();
        meta.append(el("b", "", row.category), el("span", "dim small", row.username), time);
        if (row.topic) meta.appendChild(el("span", "", row.topic));
        item.append(meta, el("p", "", row.message));
        list.appendChild(item);
      }
      nextFeedbackPage = result.next_before;
      more.hidden = nextFeedbackPage === null;
      list.hidden = !list.childElementCount;
      status.textContent = list.hidden ? "还没有玩家反馈。" : "";
    } catch (error) {
      if (request !== feedbackRequest || S.view !== "admin") return;
      status.className = "msg bad";
      status.textContent = error.message;
    } finally {
      if (request === feedbackRequest) more.disabled = false;
    }
  }

  /* ---------------- 交互绑定 ---------------- */

  $("#tabLogin").onclick = () => setAuthMode("login");
  $("#tabRegister").onclick = () => setAuthMode("register");
  $("#authGo").onclick = doAuth;
  $("#authPass").addEventListener("keydown", (e) => e.key === "Enter" && doAuth());
  $("#authPass2").addEventListener("keydown", (e) => e.key === "Enter" && doAuth());

  $("#logoutBtn").onclick = logout;
  $("#adminBtn").onclick = openAdmin;
  $("#homeFeedbackBtn").onclick = openFeedback;
  $("#gameFeedbackBtn").onclick = openFeedback;
  $("#feedbackForm").onsubmit = submitFeedback;
  $("#feedbackCancel").onclick = () => $("#feedbackDialog").close();
  $("#feedbackDialog").addEventListener("cancel", (event) => {
    if ($("#feedbackSubmit").disabled) event.preventDefault();
  });
  $("#adminFeedbackMore").onclick = () => loadFeedback(nextFeedbackPage);
  $("#prankEnabled").onchange = (event) => {
    send({type: "prank_toggle", enabled: event.target.checked});
  };
  $("#prankOpen").onclick = () => {
    resetPrankCharge();
    $("#prankDialog").showModal();
    renderPranks(S.state);
  };
  $("#prankCancel").onclick = () => $("#prankDialog").close();
  $("#prankTarget").onchange = markPrankTarget;
  $("#prankDialog").addEventListener("close", resetPrankCharge);
  $("#prankForm").onsubmit = (event) => event.preventDefault();

  const throwButton = $("#prankThrow");
  throwButton.oncontextmenu = (event) => event.preventDefault();
  const chargePower = () => Math.min(100, Math.round((performance.now() - chargeStarted) / 11));

  function resetPrankCharge() {
    cancelAnimationFrame(chargeFrame);
    chargeStarted = null;
    $("#prankPower").value = 0;
  }

  function updatePrankCharge() {
    const power = chargePower();
    $("#prankPower").value = power;
    if (power < 100) chargeFrame = requestAnimationFrame(updatePrankCharge);
  }

  function startPrankCharge() {
    if (chargeStarted !== null || throwButton.disabled) return;
    chargeStarted = performance.now();
    updatePrankCharge();
  }

  function releasePrankCharge(power) {
    resetPrankCharge();
    const target = $("#prankTarget").value;
    if (throwButton.disabled || !target) return;
    if (send({type: "prank_throw", target, cost: S.privateRound.pranks.throw_cost, power})) {
      $("#prankDialog").close();
    }
  }

  throwButton.addEventListener("pointerdown", (event) => {
    if (!event.isPrimary || event.button !== 0) return;
    throwButton.setPointerCapture(event.pointerId);
    startPrankCharge();
  });
  throwButton.addEventListener("pointerup", (event) => {
    if (event.isPrimary && chargeStarted !== null) releasePrankCharge(chargePower());
  });
  throwButton.addEventListener("lostpointercapture", resetPrankCharge);
  throwButton.addEventListener("pointercancel", resetPrankCharge);
  throwButton.addEventListener("blur", resetPrankCharge);
  throwButton.addEventListener("keydown", (event) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) startPrankCharge();
  });
  throwButton.addEventListener("keyup", (event) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (chargeStarted !== null) releasePrankCharge(chargePower());
  });
  throwButton.onclick = (event) => {
    if (event.detail === 0) releasePrankCharge(0);
  };
  $("#prankReflect").onclick = () => {
    if (!prankFlightId || !send({type: "prank_reflect", flight_id: prankFlightId})) return;
    attemptedFlight = prankFlightId;
    $("#prankReflect").disabled = true;
  };
  $("#tableSlap").onclick = () => {
    if (!send({type: "table_slap"})) return;
    $("#tableSlap").disabled = true;
    slapTimer = setTimeout(() => { $("#tableSlap").disabled = false; }, 8000);
  };
  $("#prankWash").onclick = () => send({type: "prank_wash"});

  $("#pwdBtn").onclick = () => {
    $("#oldPwd").value = "";
    $("#newPwd").value = "";
    $("#newPwd2").value = "";
    $("#chpwdMsg").textContent = "";
    $("#chpwdModal").hidden = false;
    setTimeout(() => $("#oldPwd").focus(), 50);
  };
  $("#chpwdCancel").onclick = () => {
    $("#chpwdModal").hidden = true;
  };
  $("#chpwdGo").onclick = async () => {
    const msg = $("#chpwdMsg");
    const oldp = $("#oldPwd").value;
    const np = $("#newPwd").value;
    if (np !== $("#newPwd2").value) {
      msg.className = "msg bad";
      msg.textContent = "两次新密码不一样";
      return;
    }
    if (np.length < 8) {
      msg.className = "msg bad";
      msg.textContent = "新密码至少 8 位";
      return;
    }
    try {
      const r = await api("/api/me/password", {
        method: "POST",
        body: { old_password: oldp, new_password: np },
      });
      $("#chpwdModal").hidden = true;
      toast(r.message || "密码已修改");
    } catch (e) {
      msg.className = "msg bad";
      msg.textContent = e.message;
    }
  };
  $("#adminClose").onclick = () => {
    show("home");
    loadRooms();
  };
  $("#adminRefresh").onclick = () => Promise.all([loadAdmin(), loadFeedback()]);
  $("#refreshBtn").onclick = loadRooms;
  $("#joinRoomBtn").onclick = () => openPwd();

  $("#newRoomBtn").onclick = () => {
    $("#newRoomForm").hidden = false;
    $("#roomHint").textContent = S.me.role === "admin" ? "" : "每位玩家可创建一个房间，建好就能邀请朋友。";
    $("#roomName").focus();
  };
  $("#cancelRoomBtn").onclick = () => {
    $("#newRoomForm").hidden = true;
  };
  $("#createRoomBtn").onclick = async () => {
    const name = $("#roomName").value.trim();
    const password = $("#roomPass").value;
    if (!name) return toast("先给房间起个名字");
    try {
      const mode = $("#roomMode").value;
      const r = await api("/api/rooms", { method: "POST", body: { name, password, mode } });
      toast(r.message);
      $("#newRoomForm").hidden = true;
      $("#roomName").value = "";
      $("#roomPass").value = "";
      $("#roomMode").value = "classic";
      await loadRooms();
    } catch (e) {
      toast(e.message);
    }
  };

  $("#pwdGo").onclick = submitPwd;
  $("#pwdInput").addEventListener("keydown", (e) => e.key === "Enter" && submitPwd());
  $("#joinCode").addEventListener("keydown", (e) => e.key === "Enter" && submitPwd());
  $("#pwdCancel").onclick = () => {
    if (!$("#pwdGo").disabled || S.view === "home") closeWs();
    $("#pwdModal").hidden = true;
    S.pendingRoom = null;
  };

  function openRoomManagement(room) {
    S.managedRoom = room;
    $("#managedRoomCode").textContent = `房间码 ${room.code}`;
    $("#managedRoomName").value = room.name;
    $("#managedRoomPassword").value = "";
    $("#clearRoomPassword").checked = false;
    $("#clearRoomPassword").disabled = !room.has_password;
    $("#managedRoomGuests").checked = !!room.guests_allowed;
    $("#managedRoomGuests").disabled = room.status !== "active";
    $("#roomManageMsg").textContent = "";
    $("#roomManageClose").textContent = "关闭房间";
    $("#roomManageCreator").hidden = room.mode === "mechanism";
    $("#roomManageModal").hidden = false;
  }

  function refreshManagedRooms() {
    if (S.view === "admin") loadAdmin();
    else loadRooms();
  }

  $("#managedRoomGuests").onchange = async (event) => {
    const box = event.target;
    const room = S.managedRoom;
    if (!room) return;
    box.disabled = true;
    try {
      const {invite} = await api(`/api/rooms/${room.code}/guest-invite`, {method: "PUT", body: {enabled: box.checked}});
      room.guests_allowed = !!invite;
      if (S.managedRoom === room) $("#roomManageMsg").textContent = invite ? "已开启访客加入" : "已关闭访客加入";
      refreshManagedRooms();
    } catch (error) {
      if (S.managedRoom === room) {
        box.checked = !!room.guests_allowed;
        $("#roomManageMsg").textContent = error.message;
      }
    } finally {
      if (S.managedRoom === room) box.disabled = false;
    }
  };

  $("#roomManageCancel").onclick = () => {
    $("#roomManageModal").hidden = true;
    S.managedRoom = null;
  };

  $("#roomManageSave").onclick = async () => {
    const room = S.managedRoom;
    if (!room) return;
    const name = $("#managedRoomName").value.trim();
    const password = $("#managedRoomPassword").value;
    const body = { name };
    if ($("#clearRoomPassword").checked) body.password = "";
    else if (password) body.password = password;
    try {
      const r = await api(`/api/rooms/${room.code}`, { method: "PATCH", body });
      if (S.managedRoom === room) {
        openRoomManagement(r.room);
        $("#roomManageMsg").textContent = r.message;
      }
      refreshManagedRooms();
    } catch (e) {
      if (S.managedRoom === room) $("#roomManageMsg").textContent = e.message;
    }
  };

  $("#roomManageClose").onclick = async () => {
    const room = S.managedRoom;
    if (!room) return;
    const button = $("#roomManageClose");
    if (button.textContent === "关闭房间") {
      button.textContent = "确认关闭";
      $("#roomManageMsg").textContent = "关闭后，房间码失效，已在房里的玩家会退出。";
      return;
    }
    button.disabled = true;
    try {
      await api(`/api/rooms/${room.code}/close`, { method: "POST" });
      if (S.managedRoom === room) $("#roomManageCancel").click();
      refreshManagedRooms();
    } catch (e) {
      if (S.managedRoom === room) $("#roomManageMsg").textContent = e.message;
    } finally {
      button.disabled = false;
    }
  };

  $("#roomManageCreator").onclick = () => {
    const room = S.managedRoom;
    if (!room) return;
    $("#roomManageCancel").click();
    openCreator(room, S.view);
  };

  $("#leaveBtn").onclick = () => {
    const mode = headerMode();
    if (mode === "watch") {
      send({ type: "watch" });
      return;
    }
    if (!S.leaveArmed) {
      S.leaveArmed = true;
      renderHeaderBtn();
      setTimeout(() => {
        S.leaveArmed = false;
        renderHeaderBtn();
      }, 3000);
      return;
    }
    S.leaveArmed = false;
    if (mode === "back") {
      send({ type: "end" });
      renderHeaderBtn();
      return;
    }
    // 离开房间：断开连接回房间列表
    S.leaving = true;
    send({ type: "leave" });
    setTimeout(() => {
      if (S.leaving) {
        closeWs();
        S.leaving = false;
        enterHome(S.room?.practice ? "tutorial" : "hall");
      }
    }, 800);
  };

  function setMode(m) {
    S.composeMode = m;
    if (m === "ask" && S.discussionRefs.length && S.replyClue?.kind === "talk") S.replyClue = null;
    if (m === "guess") {
      S.replyClue = null;
      S.discussionRefs = [];
      S.surfaceQuote = null;
    }
    if (m !== "guess") {
      S.groupMode = false;
      S.teammates.clear();
    }
    if (S.state) renderComposer(S.state);
    $("#askInput").focus();
  }

  function submitAsk() {
    if ($("#askBtn").disabled) return;
    const input = $("#askInput");
    const text = input.value.trim();
    if (!text) return;
    if (S.composeMode === "guess" && S.groupMode && eligibleTeammates(S.state).length) {
      const teammates = eligibleTeammates(S.state).map((p) => p.id).filter((id) => S.teammates.has(id));
      if (!teammates.length) return toast("选至少一位共同作答的队友");
      if (!send({ type: "group_answer", text, teammates })) return;
    } else {
      if (S.composeMode === "guess" && S.groupMode) return toast("当前没有可邀请的队友");
      const payload = {type: S.composeMode === "guess" ? "guess" : S.composeMode === "talk" ? "talk" : "ask", text};
      if (payload.type === "ask") {
        payload.round_id = S.state.round_id;
        if (text === S.retryQuestion?.text) payload.retry_id = S.retryQuestion.id;
        if (S.discussionRefs.length) payload.discussion_refs = S.discussionRefs.map(ref => ref.seq);
      }
      if (payload.type !== "guess" && S.replyClue) {
        payload.reply_to = S.replyClue.seq;
        payload.round_id = S.state.round_id;
      }
      if (payload.type !== "guess" && S.surfaceQuote) {
        payload.surface_quote = S.surfaceQuote;
        payload.round_id = S.state.round_id;
      }
      if (!send(payload)) return;
    }
    input.value = "";
    input.style.height = "auto";
    S.replyClue = null;
    S.discussionRefs = [];
    S.surfaceQuote = null;
    S.retryQuestion = null;
    $("#replyDraft").hidden = true;
    $("#discussionDraft").hidden = true;
    $("#surfaceDraft").hidden = true;
    if (S.composeMode === "guess") setMode("ask");
  }

  $("#askBtn").onclick = submitAsk;
  $("#askInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
      e.preventDefault();
      submitAsk();
    }
  });
  $("#askInput").addEventListener("input", (e) => {
    growRoomInput(e.target);
  });
  $("#guessBtn").onclick = () => setMode(S.composeMode === "guess" ? "ask" : "guess");
  $("#talkBtn").onclick = () => setMode(S.composeMode === "talk" ? "ask" : "talk");
  $("#giveUpBtn").onclick = () => {
    if (S.giveUpTimer) {
      clearTimeout(S.giveUpTimer);
      S.giveUpTimer = null;
      send({ type: "give_up" });
    } else {
      S.giveUpTimer = setTimeout(() => {
        S.giveUpTimer = null;
        renderComposer(S.state);
      }, 5000);
    }
    renderComposer(S.state);
  };
  $("#groupToggle").onclick = () => {
    S.groupMode = !S.groupMode;
    renderComposer(S.state);
  };

  /* ---------------- 自定义汤 ---------------- */

  const TYPE_HINT = {
    物理机制: "靠空间、温度、光、声、气味，玩家自己问得出来",
    身份错位: "叙述者的「我」不是玩家以为的那个存在",
    语义陷阱: "汤面里有个词有两种都成立的读法",
    数字诡计: "数量、时刻、次数有第二种算法",
    红汤现场: "有现场证据，可以按刑侦逻辑推",
    人心长期行为: "真相是一个人长期、有条理地把一件假事过下去",
  };

  const C = { mode: "import", revision: 0, draftReady: false, type: "", flavor: "", diff: "", pp: 6, facts: [], core: "", forbidden: [], openers: [], editingId: null, keystones: [], accepted: [], reject: [] };

  function setCreatorMode(mode) {
    C.mode = mode;
    C.revision++;
    const importing = mode === "import";
    for (const [selector, active] of [["#pzModeImport", importing], ["#pzModeInspire", !importing]]) {
      $(selector).classList.toggle("on", active);
      $(selector).setAttribute("aria-pressed", active);
    }
    $("#pzInspireFields").hidden = importing;
    $("#pzParams").hidden = !importing && !C.draftReady && !C.editingId;
    $("#pzImportKeys").hidden = !!S.creatorRoom?.builtin;
    $("#pzParamsTitle").textContent = importing ? "完整出题稿" : "确认出题稿";
  }

  $("#pzModeImport").onclick = () => setCreatorMode("import");
  $("#pzModeInspire").onclick = () => setCreatorMode("inspire");

  function segSet(id, value) {
    document.querySelectorAll(`#${id} button`).forEach((b) => {
      b.classList.toggle("on", b.dataset.v === value);
    });
  }

  function segBind(id, key, onChange) {
    document.querySelectorAll(`#${id} button`).forEach((b) => {
      b.onclick = () => {
        C[key] = b.dataset.v;
        invalidateTrial();
        segSet(id, b.dataset.v);
        if (onChange) onChange(b.dataset.v);
      };
    });
  }

  segBind("segType", "type", (v) => {
    $("#typeHint").textContent = TYPE_HINT[v] || "";
  });
  segBind("segFlavor", "flavor");
  segBind("segDiff", "diff", (v) => {
    const d = { 浅: 8, 中: 12, 深: 18 }[v];
    $("#pzTarget").value = v;
    if (d) {
      C.pp = d;
      $("#ppRange").value = d;
      $("#ppVal").textContent = d;
    }
  });

  $("#ppRange").oninput = (e) => {
    C.pp = Number(e.target.value);
    $("#ppVal").textContent = C.pp;
  };

  function openCreator(room, back) {
    if (room.builtin || S.creatorRoom?.code !== room.code) resetEditor();
    S.creatorRoom = { code: room.code, back, builtin: !!room.builtin };
    $("#creatorTitle").textContent = room.builtin ? "优化内置汤" : "提交新汤";
    $("#creatorRoomName").textContent = room.name;
    $("#builtinEditorFields").hidden = !room.builtin;
    $("#creatorMode").hidden = !!room.builtin;
    $("#myPuzzlesPanel").hidden = !!room.builtin;
    setCreatorMode(room.builtin ? "import" : C.mode);
    show("creator");
    if (!room.builtin) loadMyPuzzles();
  }

  $("#roomCreatorBtn").onclick = () => {
    if (S.room && S.state?.room === S.room.code) openCreator(S.room, "game");
  };

  $("#creatorBack").onclick = () => {
    const back = S.creatorRoom?.back;
    if (back === "game" && S.room?.code === S.creatorRoom.code) {
      show("game");
      if (S.state?.phase === "lobby") renderLobby(S.state);
    } else if (back === "admin") {
      show("admin");
      loadAdmin();
    } else {
      show("home");
      loadRooms();
    }
  };

  function invalidateTrial() {
    if ($("#pzTrial").hidden) return;
    $("#pzTrial").hidden = true;
    $("#pzTrialChanged").hidden = false;
  }

  $("#creator").addEventListener("input", invalidateTrial);

  function showTrial(trial, draft) {
    const box = $("#pzTrialPaths");
    box.replaceChildren();
    $("#pzTrial").hidden = !trial;
    $("#pzTrial").open = false;
    $("#pzTrialChanged").hidden = true;
    if (!trial) return;
    const facts = new Map(draft.facts.map((f) => [f.id, f.text]));
    const keys = new Set(draft.keystones);
    for (const path of trial.paths) {
      const steps = el("ol");
      for (const step of path.steps) {
        const row = el("li", "", step.question + "　" + step.answer);
        row.append(el("small", "", (keys.has(step.fact_id) ? "必解 · " : "") + facts.get(step.fact_id)));
        steps.append(row);
      }
      box.append(el("blockquote", "", path.quote), steps);
    }
    box.append(el("p", "", "另一种解释　" + trial.alternative),
      el("p", "", "反证　" + facts.get(trial.refuted_by)), el("p", "", trial.turn));
    const label = trial.revised ? "改稿后试推" : "试推记录";
    $("#pzTrialSummary").textContent = label + " · " + trial.paths.length + " 处切入，" + keys.size + " 个必解点";
  }

  function applyDraft(d, trial) {
    showTrial(trial, d);
    if (d.title && !$("#pzTitle").value.trim()) $("#pzTitle").value = d.title;
    $("#pzSurface").value = Array.isArray(d.surface) ? d.surface.join("\n") : d.surface || "";
    $("#pzTruth").value = d.truth || "";
    $("#pzTwist").value = d.twist || "";
    $("#pzHiddenInfo").value = d.hidden_info || "";
    C.type = d.type;
    segSet("segType", d.type);
    $("#typeHint").textContent = TYPE_HINT[d.type] || "";
    C.flavor = d.tone || d.flavor;
    segSet("segFlavor", C.flavor);
    C.diff = d.difficulty;
    segSet("segDiff", d.difficulty);
    C.pp = d.per_player;
    $("#ppRange").value = d.per_player;
    $("#ppVal").textContent = d.per_player;
    applyJudgingCriteria(d);
    C.draftReady = true;
    $("#pzParams").hidden = false;
    $("#pzParams").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function applyJudgingCriteria(d) {
    C.facts = d.facts || [];
    C.core = d.core || "";
    C.forbidden = d.forbidden || [];
    C.openers = d.openers || [];
    C.keystones = d.keystones || [];
    C.accepted = d.accepted || [];
    C.reject = d.reject || [];
    $("#pzKeyText").value = keyTexts().join("\n");
    if (S.creatorRoom?.builtin) {
      $("#builtinFacts").value = C.facts.map((fact) => `${fact.id} | ${fact.text}`).join("\n");
      $("#builtinKeys").value = C.keystones.join(", ");
      if (d.series) $("#editorSeries").value = d.series;
    }

    $("#factsList").innerHTML = "";
    C.facts.forEach((f) => {
      const li = document.createElement("li");
      li.textContent = (C.keystones.includes(f.id) ? "必解 · " : "") + f.text;
      $("#factsList").appendChild(li);
    });
    $("#factsCount").textContent = `· ${C.facts.length} 条`;
  }

  function keyTexts() {
    return C.keystones.map((id) => C.facts.find((fact) => fact.id === id)?.text).filter(Boolean);
  }

  function puzzleDraftInput() {
    return {
      title: $("#pzTitle").value.trim(),
      adult: $("#pzAdult").checked,
      inspiration: $("#pzInspiration").value.trim(),
      target_difficulty: C.mode === "import" ? C.diff : $("#pzTarget").value,
      direction: $("#pzDirection").value.trim(),
      surface: $("#pzSurface").value.trim(),
      truth: $("#pzTruth").value.trim(),
      twist: $("#pzTwist").value.trim(),
      hidden_info: $("#pzHiddenInfo").value.trim(),
    };
  }

  async function analyzeCreator(preserveText) {
    const body = puzzleDraftInput();
    if (preserveText) {
      body.inspiration = "";
      body.direction = "";
      body.target_difficulty = C.diff;
    }
    const snapshot = () => JSON.stringify([puzzleDraftInput(), C.diff, C.type, C.flavor, C.pp]);
    const input = snapshot();
    const keyText = $("#pzKeyText").value;
    const revision = C.revision;
    const code = S.creatorRoom?.code;
    const msg = $(preserveText ? "#pzExtractMsg" : "#pzMsg");
    if (preserveText ? Math.min(body.surface.length, body.truth.length) < 10 : Math.max(body.inspiration.length, body.truth.length) < 5) {
      msg.className = "msg bad";
      msg.textContent = preserveText ? "先填写汤面和汤底，各至少 10 个字。" : "先写一句五个字以上的灵感或草稿。";
      return;
    }
    const btn = $(preserveText ? "#pzExtract" : "#pzAnalyze");
    const buttonLabel = btn.textContent;
    $("#pzAnalyze").disabled = $("#pzExtract").disabled = true;
    btn.textContent = preserveText ? "正在提取判分依据…" : "正在写稿、试推和核对反证…";
    msg.className = "msg";
    msg.textContent = "";
    try {
      const r = await api("/api/puzzles/analyze", {
        method: "POST",
        body: { ...body, preserve_text: preserveText },
      });

      if (code !== S.creatorRoom?.code || revision !== C.revision) return;
      if (input !== snapshot() || keyText !== $("#pzKeyText").value) {
        toast("草稿已有新改动，请重新整理");
        return;
      }
      if (!r.ready) {
        msg.className = "msg bad";
        msg.innerHTML = "";
        if (r.feedback) {
          msg.append(el("div", "", (preserveText ? "未能提取通关点。" : "试推未通过，保留原稿。") + r.feedback));
          return;
        }
        msg.appendChild(el("div", "", "还有一处需要你决定："));
        (r.questions || []).forEach((q) =>
          msg.appendChild(el("div", "", "· " + q))
        );
        msg.appendChild(el("div", "dim small", preserveText ? "补清汤底的原因，或手动填写通关点。" : "把你的选择补到草稿或发展方向里，再点一次补全。"));
        return;
      }

      if (preserveText) {
        invalidateTrial();
        applyJudgingCriteria(r.draft);
      } else applyDraft(r.draft, r.trial);
      msg.className = "msg ok";
      msg.textContent =
        (preserveText ? "已提取通关点，可以核对后保存。" : "出题稿已整理，可以修改后保存。") +
        (r.draft.keystones
          ? `通关点 ${r.draft.keystones.length} 个，猜中说法 ${(r.draft.accepted || []).length} 种。`
          : "");
    } catch (e) {
      if (revision !== C.revision) return;
      msg.className = "msg bad";
      msg.textContent = e.message;
    } finally {
      $("#pzAnalyze").disabled = $("#pzExtract").disabled = false;
      btn.textContent = buttonLabel;
    }
  }

  $("#pzAnalyze").onclick = () => analyzeCreator(false);
  $("#pzExtract").onclick = () => analyzeCreator(true);

  function resetEditor() {
    C.editingId = null;
    C.draftReady = false;
    C.type = "人心长期行为";
    C.flavor = "清汤";
    C.diff = "中";
    C.pp = 6;
    segSet("segType", C.type);
    segSet("segFlavor", C.flavor);
    segSet("segDiff", C.diff);
    $("#typeHint").textContent = TYPE_HINT[C.type];
    $("#ppRange").value = $("#ppVal").textContent = C.pp;
    C.facts = [];
    C.core = "";
    C.forbidden = [];
    C.openers = [];
    C.keystones = [];
    C.accepted = [];
    C.reject = [];
    $("#pzAdult").checked = false;
    $("#pzTitle").value = "";
    $("#pzTarget").value = "";
    showTrial(null);
    $("#pzDirection").value = "";
    $("#pzInspiration").value = "";
    $("#pzSurface").value = "";
    $("#pzTruth").value = "";
    $("#pzTwist").value = "";
    $("#pzHiddenInfo").value = "";
    $("#pzKeyText").value = "";
    $("#pzExtractMsg").textContent = "";
    $("#factsList").replaceChildren();
    $("#factsCount").textContent = "";
    $("#pzMsg").textContent = "";
    $("#pzSaveMsg").textContent = "";
    setCreatorMode("import");
    $("#pzSave").textContent = "保存这碗汤";
  }

  async function startEdit(p) {
    const code = S.creatorRoom?.code;
    try {
      if (p.adult && !confirm("强烈内容。请确认已满 18 岁并同意查看。")) return;
      const r = await api(`/api/puzzles/${p.id}${p.adult ? "?adult=yes" : ""}`);
      $("#pzAdult").checked = !!p.adult;
      if (S.creatorRoom?.code !== code) return;
      const full = r.puzzle;
      resetEditor();
      C.editingId = p.id;
      $("#pzTitle").value = full.title;
      $("#pzDirection").value = full.direction || "";
      applyDraft(full);
      $("#pzSave").textContent = "保存修改";
      window.scrollTo({ top: 0, behavior: "smooth" });
      toast("改完点「保存修改」");
    } catch (e) {
      toast(e.message);
    }
  }

  $("#pzSave").onclick = async () => {
    if ($("#pzAnalyze").disabled || $("#pzExtract").disabled) return;
    const code = S.creatorRoom?.code;
    if (!code) return;
    const msg = $("#pzSaveMsg");
    const { title, surface, truth, direction, twist, hidden_info } = puzzleDraftInput();
    const body = {
      title, surface, truth, direction, twist, hidden_info, adult: $("#pzAdult").checked,
      type: C.type || "人心长期行为",
      flavor: C.flavor || "清汤",
      difficulty: C.diff || "中",
      per_player: C.pp || 6,
      core: C.core || "",
      facts: C.facts || [],
      forbidden: C.forbidden || [],
      openers: C.openers || [],
      keystones: C.keystones || [],
      accepted: C.accepted || [],
      reject: C.reject || [],
    };
    const keyLimit = body.difficulty === "深" ? 3 : 2;
    if (S.creatorRoom.builtin) {
      if (!C.editingId) return;
      body.series = $("#editorSeries").value;
      const facts = $("#builtinFacts").value.split("\n").filter((line) => line.trim())
        .map((line) => line.trim().match(/^(f\d+)\s*\|\s*(.+)$/));
      const keys = $("#builtinKeys").value.split(/[,，\s]+/).filter(Boolean);
      const ids = new Set(facts.map((fact) => fact?.[1]));
      if (!facts.length || facts.some((fact) => !fact) || ids.size !== facts.length ||
          !keys.length || keys.length > keyLimit || new Set(keys).size !== keys.length || keys.some((key) => !ids.has(key))) {
        msg.textContent = `事实需有不同编号，并选 1–${keyLimit} 个已列出的必解点。`;
        return;
      }
      body.facts = facts.map((fact) => ({id: fact[1], text: fact[2].trim()}));
      body.keystones = keys;
      body.core = keys.map((key) => body.facts.find((fact) => fact.id === key).text).join("；");
    }
    if (body.surface.length < 10 || body.truth.length < 10) {
      msg.className = "msg bad";
      msg.textContent = "汤面和汤底各自至少写 10 个字";
      return;
    }
    if (!S.creatorRoom.builtin) {
      const keys = $("#pzKeyText").value.split("\n").map((line) => line.trim()).filter(Boolean);
      if (!keys.length || keys.length > keyLimit || new Set(keys).size !== keys.length) {
        msg.className = "msg bad";
        msg.textContent = `填写 1–${keyLimit} 条不同的通关点，或请主持人提取。`;
        return;
      }
      if (keys.join("\n") !== keyTexts().join("\n")) {
        body.facts = keys.map((text, index) => ({ id: `f${index + 1}`, text }));
        body.keystones = body.facts.map((fact) => fact.id);
        body.core = keys.join("；");
        body.accepted = [];
        body.reject = [];
      }
    }
    const editing = C.editingId;
    const btn = $("#pzSave");
    btn.disabled = true;
    try {
      const r = await api(editing ? `/api/puzzles/${editing}` : `/api/rooms/${code}/puzzles`, {
        method: editing ? "PUT" : "POST",
        body,
      });
      if (S.creatorRoom?.code !== code) return;
      msg.className = "msg ok";
      msg.textContent = r.message || "已保存";
      if (S.creatorRoom.builtin) {
        toast("内置汤已更新");
        $("#creatorBack").click();
        return;
      }
      resetEditor();
      S.puzzles = null;
      loadMyPuzzles();
      toast(editing ? "改好了" : "加了一碗汤");
    } catch (e) {
      msg.className = "msg bad";
      msg.textContent = e.message;
    } finally {
      btn.disabled = false;
    }
  };

  async function loadMyPuzzles() {
    const box = $("#myPuzzles");
    const code = S.creatorRoom?.code;
    if (!code) return;
    box.innerHTML = "";
    try {
      const r = await api(`/api/rooms/${code}/puzzles`);
      if (S.creatorRoom?.code !== code) return;
      const mine = (r.puzzles || []).filter((p) => p.mine);
      if (!mine.length) {
        box.innerHTML = '<p class="hint">还没有。上面写一碗试试。</p>';
        return;
      }
      mine.forEach((p) => {
        const card = el("div", "mycard");
        const left = el("div");
        left.appendChild(el("div", "t", p.title));
        const isPub = p.room_scoped && p.status === "active";
        const meta = (pub) =>
          `${p.type} · ${p.flavor} · ${p.difficulty} · 每人 ${p.per_player} 问 · ${p.room_scoped ? (pub ? "房内可见" : "仅作者") : "旧汤 · 仅作者"}`;
        left.appendChild(el("div", "m", meta(isPub)));

        const right = el("div", "myacts");

        const vis = el("button", "vis", isPub ? "房内可见" : "仅作者");
        vis.classList.toggle("on", isPub);
        vis.title = isPub ? "收回为仅作者可见" : "让本房间可以选这碗汤";
        vis.onclick = async () => {
          const next = p.status !== "active";
          try {
            const r2 = await api(`/api/puzzles/${p.id}/visibility`, {
              method: "POST",
              body: { public: next },
            });
            p.status = r2.status;
            vis.textContent = next ? "房内可见" : "仅作者";
            vis.classList.toggle("on", next);
            left.querySelector(".m").textContent = meta(next);
            S.puzzles = null;
            toast(r2.message);
          } catch (e) {
            toast(e.message);
          }
        };

        const edit = el("button", "del", "编辑");
        edit.onclick = () => {
          show("creator");
          startEdit(p);
        };

        const del = el("button", "del", "删除");
        del.onclick = async () => {
          if (del.dataset.armed !== "1") {
            del.dataset.armed = "1";
            del.textContent = "确认？";
            setTimeout(() => {
              del.dataset.armed = "0";
              del.textContent = "删除";
            }, 3000);
            return;
          }
          try {
            await api(`/api/puzzles/${p.id}`, { method: "DELETE" });
            S.puzzles = null;
            if (C.editingId === p.id) resetEditor();
            card.remove();
            toast("已删除");
          } catch (e) {
            toast(e.message);
          }
        };

        if (p.room_scoped) right.appendChild(vis);
        right.appendChild(edit);
        right.appendChild(del);
        card.appendChild(left);
        card.appendChild(right);
        box.appendChild(card);
      });
    } catch (e) {
      box.innerHTML = `<p class="hint">${e.message}</p>`;
    }
  }

  /* ---------------- 玩家主页 ---------------- */

  $("#profileBtn").onclick = () => {
    show("profile");
    loadProfile();
  };

  $("#profileBack").onclick = () => {
    show("home");
    loadRooms();
  };

  async function loadProfile() {
    try {
      const r = await api("/api/me/profile");
      renderProfile(r.profile);
    } catch (e) {
      toast(e.message);
    }
  }

  function renderProfile(p) {
    const growth = p.exploration || {};
    $("#explorationStats").replaceChildren(...[["探索场次", "rounds"], ...Object.entries(explorationLabels)
      .map(([key, label]) => [label, key])].map(([label, key]) => {
      const stat = el("div", "stat");
      stat.append(el("b", "", String(growth[key] || 0)), el("span", "", label));
      return stat;
    }));
    const rk = p.rank || {};
    $("#rankName").textContent = rk.name || "还没定段";
    $("#rankNote").textContent = rk.note || "";
    $("#rankBar").style.width = Math.round((rk.progress || 0) * 100) + "%";
    $("#rankNext").textContent = rk.remaining_rounds
      ? `再打 ${rk.remaining_rounds} 局排位后定段`
      : rk.next
        ? `排位场均 ${p.rank_avg}，到 ${rk.next.at} 升为「${rk.next.name}」`
        : `排位场均 ${p.rank_avg}，已达最高段位`;

    const stats = $("#stats");
    stats.innerHTML = "";
    [
      ["排位场次", p.rank_rounds],
      ["排位场均", p.rank_avg],
      ["历史场次", p.rounds],
      ["历史最佳", p.best],
      ["历史场均", p.avg],
      ["历史累计", p.total],
      ["被丢大便", p.prank_hits],
    ].forEach(([k, v]) => {
      const d = el("div", "stat");
      d.appendChild(el("b", "", String(v)));
      d.appendChild(el("span", "", k));
      stats.appendChild(d);
    });

    const hl = $("#hlList");
    hl.innerHTML = "";
    if (!p.highlights || !p.highlights.length) {
      hl.appendChild(el("li", "dim", "还没有。问出 2 分以上的问题，就会记在这里。"));
    } else {
      p.highlights.forEach((q) => hl.appendChild(el("li", "", q)));
    }

    const awards = (p.awards || []).map((award) => {
      const row = el("li", "");
      row.append(el("strong", "", award.name), el("span", "dim", ` · 《${award.puzzle_title}》`));
      return row;
    });
    $("#profileAwards").replaceChildren(...(awards.length ? awards : [el("li", "dim", "还没有获得称号。")]));
    $("#bioText").textContent = p.bio || "还没有画像。打完一局让解说员看看你怎么问的。";
    $("#bioAt").textContent = p.bio_at
      ? `· ${new Date(p.bio_at * 1000).toLocaleDateString("zh-CN")}`
      : "";
  }

  $("#bioRefresh").onclick = async () => {
    const msg = $("#bioMsg");
    const btn = $("#bioRefresh");
    msg.className = "msg";
    msg.textContent = "";
    btn.disabled = true;
    btn.textContent = "解说员正在写…";
    try {
      const r = await api("/api/me/profile/bio", { method: "POST" });
      renderProfile(r.profile);
      msg.className = "msg ok";
      msg.textContent = "写好了";
    } catch (e) {
      msg.className = "msg bad";
      msg.textContent = e.message;
    } finally {
      btn.disabled = false;
      btn.textContent = "重新生成画像";
    }
  };

  /* ---------------- 房间内玩家简档 ---------------- */

  async function openPlayerCard(r) {
    const uid = Number(String(r.id || "").replace(/^u/, ""));
    if (!uid || uid < 0 || S.guest) return toast("访客模式不提供账号简档");
    try {
      const { profile } = await api(`/api/players/${uid}/profile`);
      $("#pmName").textContent = profile.username;
      $("#pmRank").textContent = profile.rank.name;
      $("#pmNote").textContent = profile.rank.note || "";

      const s = $("#pmStats");
      s.innerHTML = "";
      [
        ["排位场次", profile.rank_rounds],
        ["排位场均", profile.rank_avg],
        ["历史最佳", profile.best],
      ].forEach(([k, v]) => {
        const d = el("div", "stat");
        d.appendChild(el("b", "", String(v)));
        d.appendChild(el("span", "", k));
        s.appendChild(d);
      });

      const hl = $("#pmHl");
      hl.innerHTML = "";
      if (!profile.highlights || !profile.highlights.length) {
        hl.appendChild(el("li", "dim", "还没有高光"));
      } else {
        profile.highlights.forEach((q) => hl.appendChild(el("li", "", q)));
      }
      $("#playerModal").hidden = false;
    } catch (e) {
      toast(e.message);
    }
  }

  $("#pmClose").onclick = () => ($("#playerModal").hidden = true);
  $("#playerModal").onclick = (e) => {
    if (e.target.id === "playerModal") $("#playerModal").hidden = true;
  };

  /* ---------------- 启动 ---------------- */

  fetch("/api/status")
    .then((r) => r.json())
    .then((s) => {
      const tag = $("#llmTag");
      if (tag) {
        tag.textContent = s.llm_ready ? `主持人 ${s.model}` : "主持人未配置";
        tag.classList.add(s.llm_ready ? "live" : "dead");
      }
      // 管理员关掉自助注册后，登录页不再提供"注册"
      $("#tabRegister").hidden = !s.register_open;
    })
    .catch(() => {});

  boot();
})();
