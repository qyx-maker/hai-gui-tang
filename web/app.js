/* 海龟汤 · 联机版前端（无构建，原生 JS） */
(() => {
  const $ = (s) => document.querySelector(s);
  const qs = new URLSearchParams(location.search);

  let ws = null;
  let me = null;
  let state = null;
  let lastKey = "";
  let lastSeq = 0;
  let reconnectTimer = null;
  let revealArmed = false;
  let composeMode = "ask"; // ask | guess
  let leaveArmed = false;
  let leaving = false;

  /* ---------------- 会话 ---------------- */

  function clientId() {
    let id = localStorage.getItem("hgt.cid");
    if (!id) {
      id = Math.random().toString(36).slice(2, 10);
      localStorage.setItem("hgt.cid", id);
    }
    return id;
  }

  $("#nameInput").value = qs.get("name") || localStorage.getItem("hgt.name") || "";
  $("#roomInput").value = qs.get("room") || localStorage.getItem("hgt.room") || "lobby";

  function gateTip(msg) {
    $("#gateTip").textContent = msg || "";
  }

  function connect() {
    const name = $("#nameInput").value.trim();
    if (!name) return gateTip("先起个名字");
    gateTip("");
    localStorage.setItem("hgt.name", name);
    const room = ($("#roomInput").value.trim() || "lobby").slice(0, 24);
    localStorage.setItem("hgt.room", room);

    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);

    ws.onopen = () => {
      send({ type: "join", name, room, client_id: clientId() });
    };
    ws.onmessage = (ev) => {
      let msg;
      try {
        msg = JSON.parse(ev.data);
      } catch {
        return;
      }
      onMsg(msg);
    };
    ws.onclose = () => {
      if (!$("#app").hidden) {
        toast("连接断开，正在重连…");
        clearTimeout(reconnectTimer);
        reconnectTimer = setTimeout(connect, 2000);
      }
    };
  }

  function send(obj) {
    if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj));
  }

  function onMsg(msg) {
    switch (msg.type) {
      case "hello":
        me = { id: msg.player_id, name: msg.name };
        $("#gate").hidden = true;
        $("#app").hidden = false;
        break;
      case "state":
        render(msg.state);
        break;
      case "thinking":
        showThinking(msg.who, msg.text);
        break;
      case "error":
        toast(msg.message);
        break;
      case "left":
        finishLeave();
        break;
      default:
        break;
    }
  }

  /* ---------------- 小工具 ---------------- */

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  let toastTimer = null;
  function toast(text) {
    const t = $("#toast");
    t.textContent = text;
    t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("show"), 2600);
  }

  function scrollDown() {
    const c = $("#center");
    c.scrollTop = c.scrollHeight;
  }

  // 只在用户本来就贴着底部时才自动滚，否则会把他正在回看的历史顶走
  function nearBottom(el, threshold = 140) {
    return el.scrollHeight - el.scrollTop - el.clientHeight < threshold;
  }

  /* ---------------- 渲染 ---------------- */

  function render(s) {
    state = s;
    const tb = $("#thinkingBox");
    if (tb) tb.remove();
    const stick = nearBottom($("#center"));
    const key = `${s.room}|${s.phase}|${s.card ? s.card.id : ""}`;
    if (key !== lastKey) {
      lastKey = key;
      lastSeq = 0;
      $("#feed").innerHTML = "";
      $("#revealBox").hidden = true;
      const tb = $("#thinkingBox");
      if (tb) tb.remove();
    }

    $("#roomTag").textContent = "房间 " + s.room;
    $("#budgetTag").hidden = !s.budget;
    $("#budgetTag").textContent = s.budget ? `${s.asks_used} / ${s.budget} 问` : "";
    renderHeaderBtn();

    const isLobby = s.phase === "lobby";
    $("#lobby").hidden = !isLobby;
    $("#play").hidden = isLobby;

    if (isLobby) {
      renderLobby(s);
    } else {
      renderSurface(s);
      appendHistory(s.history);
      renderReveal(s);
    }

    renderSide(s);
    renderComposer(s);
    if (stick) scrollDown();
  }

  async function renderLobby(s) {
    const isHost = !!(me && s.host === me.id);
    const box = $("#puzzleList");

    if (!box.dataset.ready) {
      const res = await fetch("/api/puzzles");
      const data = await res.json();
      box.innerHTML = "";
      data.puzzles.forEach((p) => {
        const card = el("button", "pcard");
        card.dataset.id = p.id;
        card.appendChild(el("div", "t", p.title));
        const meta = el("div", "meta");
        meta.appendChild(el("span", "chip amber", p.difficulty + "汤"));
        meta.appendChild(el("span", "chip", p.type));
        meta.appendChild(el("span", "chip", p.flavor));
        meta.appendChild(el("span", "chip", `每人 ${p.per_player} 问`));
        card.appendChild(meta);
        card.appendChild(el("div", "line", p.surface[0]));
        card.onclick = () => {
          if (!(me && state && state.host === me.id)) return toast("只有房主能选汤");
          send({ type: "start", puzzle_id: p.id });
        };
        box.appendChild(card);
      });
      box.dataset.ready = "1";
    }
    box.querySelectorAll(".pcard").forEach((c) => {
      c.style.opacity = isHost ? "1" : ".55";
      c.style.cursor = isHost ? "pointer" : "not-allowed";
    });
  }

  function renderSurface(s) {
    const surf = $("#surface");
    if (surf.dataset.id !== (s.card && s.card.id)) {
      surf.innerHTML = "";
      surf.dataset.id = s.card.id;
      surf.appendChild(el("div", "stitle", "《" + s.card.title + "》"));
      s.card.surface.forEach((line) => surf.appendChild(el("p", "", line)));
    }
  }

  function appendHistory(history) {
    const feed = $("#feed");
    const tb = $("#thinkingBox");
    history.forEach((item) => {
      if (item.seq <= lastSeq) return;
      lastSeq = item.seq;
      const node = buildItem(item);
      if (node) feed.insertBefore(node, tb || null);
    });
  }

  function buildItem(item) {
    if (item.kind === "answer") {
      const box = el("div", "item");
      const top = el("div", "top");
      top.appendChild(el("span", "who", item.name));
      top.appendChild(el("span", "", "第 " + (item.n || item.seq) + " 问"));
      if (item.repeat) top.appendChild(el("span", "dim small", "· 这条问过了"));
      box.appendChild(top);
      box.appendChild(el("div", "q", item.q));

      const row = el("div", "ansrow");
      row.appendChild(badge(item.a));
      const d = el("span", "delta" + (item.delta ? "" : " zero"),
        item.delta ? `+${item.delta}` : "0");
      row.appendChild(d);
      if (item.new_facts && item.new_facts.length) {
        row.appendChild(el("span", "dim small", `钉住 ${item.new_facts.length} 条`));
      }
      box.appendChild(row);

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
      return box;
    }

    if (item.kind === "guess") {
      const box = el("div", "item");
      const top = el("div", "top");
      top.appendChild(el("span", "who", item.name));
      top.appendChild(el("span", "", item.correct ? "把汤底说破了" : "提交了答案"));
      box.appendChild(top);
      box.appendChild(el("div", "q", "「" + item.guess + "」"));
      const row = el("div", "ansrow");
      row.appendChild(badge(item.correct ? "是" : "否"));
      row.appendChild(el("span", "delta" + (item.correct ? "" : " zero"),
        item.correct ? "+10" : "-2"));
      box.appendChild(row);
      if (item.hit) box.appendChild(el("div", "split", "答对的部分：" + item.hit));
      if (item.missing) {
        const n = el("div", "note");
        n.appendChild(el("b", "", "还差 · "));
        n.appendChild(document.createTextNode(item.missing));
        box.appendChild(n);
      }
      if (item.comment) box.appendChild(el("div", "note", item.comment));
      return box;
    }

    if (item.kind === "system" || item.kind === "pass" || item.kind === "hint") {
      return el("div", "system", item.text);
    }
    return null;
  }

  function badge(a) {
    const map = { "是": "yes", "否": "no", "无关": "na", "一半对": "half" };
    return el("span", "badge " + (map[a] || "na"), a);
  }

  function renderReveal(s) {
    const box = $("#revealBox");
    if (!s.reveal) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    box.innerHTML = "";
    box.appendChild(el("h3", "", "汤 底"));
    s.card.surface.forEach(() => {});
    const lines = s.reveal.truth.split("\n");
    lines.forEach((l) => box.appendChild(el("p", "", l)));
    box.appendChild(el("div", "core", "一句话：" + s.reveal.core));
  }

  function renderSide(s) {
    const rank = $("#rank");
    rank.innerHTML = "";
    (s.ranking || []).forEach((r) => {
      const li = el("li", r.online ? "" : "off");
      const nm = el("span", "nm");
      nm.appendChild(document.createTextNode(r.name));
      if (me && r.id === me.id) nm.appendChild(el("span", "me", "我"));
      li.appendChild(nm);
      li.appendChild(el("span", "st", !r.online ? "离线" : r.watching ? "旁观" : `${r.hits}中/${r.asks}问`));
      li.appendChild(el("span", "sc", String(r.score)));
      rank.appendChild(li);
    });

    const board = s.board;
    $("#progNum").textContent = board ? `${board.confirmed.length} / ${board.total}` : "";
    $("#progBar").style.width = board && board.total ? (board.confirmed.length / board.total) * 100 + "%" : "0";
    $("#progHint").textContent = board
      ? `已确认 ${board.confirmed.length} 条关键事实，还差 ${board.total - board.confirmed.length} 条`
      : "";

    const op = $("#openers");
    op.innerHTML = "";
    if (board && board.openers.length) {
      board.openers.forEach((text, i) => {
        const shown = (board.openers_shown || []).includes(i);
        const li = el("li", shown ? "on" : "", shown ? text : `方向 ${i + 1}（未解锁）`);
        op.appendChild(li);
      });
    } else {
      op.appendChild(el("li", "", "开局后可用"));
    }

    const act = $("#actions");
    act.innerHTML = "";
    const isHost = !!(me && s.host === me.id);

    if (s.phase === "playing") {
      if (amWatching()) {
        const backIn = el("button", "", "回来玩");
        backIn.onclick = () => send({ type: "unwatch" });
        act.appendChild(backIn);
      }
      const hint = el("button", "", "买一条方向（-2 问）");
      hint.onclick = () => send({ type: "hint" });
      act.appendChild(hint);

      const skip = el("button", "", "我这轮跳过");
      skip.disabled = !(me && s.turn === me.id);
      skip.onclick = () => send({ type: "pass" });
      act.appendChild(skip);

      if (isHost) {
        const revealBtn = el("button", "danger", revealArmed ? "再点一次确认揭底" : "揭底并结束");
        revealBtn.onclick = () => {
          if (!revealArmed) {
            revealArmed = true;
            renderSide(state);
            setTimeout(() => {
              revealArmed = false;
              if (state) renderSide(state);
            }, 4000);
            return;
          }
          revealArmed = false;
          send({ type: "reveal" });
        };
        act.appendChild(revealBtn);

        const endBtn = el("button", "", "结束本局 · 回大厅");
        endBtn.onclick = () => send({ type: "end" });
        act.appendChild(endBtn);
      }
    } else if (s.phase === "revealed") {
      if (isHost) {
        const again = el("button", "", "再来一碗 · 回大厅");
        again.onclick = () => send({ type: "end" });
        act.appendChild(again);
      } else {
        const wait = el("button", "", "等房主开下一碗");
        wait.disabled = true;
        act.appendChild(wait);
      }
    } else {
      const wait = el("button", "", isHost ? "在上面选一碗汤" : "等房主选汤");
      wait.disabled = true;
      act.appendChild(wait);
    }
  }

  function renderComposer(s) {
    const composer = $("#composer");
    const playing = s.phase === "playing";
    composer.hidden = !playing;
    if (!playing) return;

    const myTurn = me && s.turn === me.id;
    const line = $("#turnLine");
    line.innerHTML = "";

    if (amWatching()) {
      line.appendChild(document.createTextNode("你在旁观这一局。点右侧「回来玩」加入。"));
      $("#askInput").disabled = true;
      $("#askBtn").disabled = true;
      $("#askInput").placeholder = "旁观中";
      $("#guessBtn").textContent = "我要说答案";
      return;
    }

    if (myTurn) {
      line.appendChild(el("b", "", "轮到你了。"));
      line.appendChild(document.createTextNode("问一个能被「是／否」回答的问题。"));
    } else if (s.turn_name) {
      line.appendChild(document.createTextNode("等 "));
      line.appendChild(el("b", "", s.turn_name));
      line.appendChild(document.createTextNode(" 提问。你也可以直接说答案。"));
    } else {
      line.appendChild(document.createTextNode("等一等…"));
    }

    const canSend = composeMode === "guess" ? true : !!myTurn;
    $("#askInput").disabled = !canSend;
    $("#askBtn").disabled = !canSend;
    $("#askInput").placeholder =
      composeMode === "guess"
        ? "说出你认为的完整真相（判对直接通关，判错 -2）"
        : myTurn
          ? "问一个能用是／否回答的问题"
          : "还没轮到你，可以先说答案";
    $("#askBtn").textContent = composeMode === "guess" ? "提交答案" : "提问";
    $("#guessBtn").textContent = composeMode === "guess" ? "← 回去提问" : "我要说答案";
    if (document.activeElement !== $("#askInput") && composeMode === "guess") {
      $("#askInput").focus();
    }
  }

  function showThinking(who, text) {
    let box = $("#thinkingBox");
    if (!box) {
      box = el("div", "thinking");
      box.id = "thinkingBox";
      $("#feed").appendChild(box);
    }
    box.textContent = `${who || "有人"} 正在想：${text || ""}`;
    if (nearBottom($("#center"))) scrollDown();
  }

  /* ---------------- 交互 ---------------- */

  /* ---------------- 退出房间 ---------------- */

  function finishLeave() {
    leaving = false;
    leaveArmed = false;
    const btn = $("#leaveBtn");
    if (btn) btn.textContent = "退出";
    if (ws) {
      try {
        ws.onclose = null;
        ws.close();
      } catch (e) {
        /* ignore */
      }
      ws = null;
    }
    state = null;
    me = null;
    lastKey = "";
    lastSeq = 0;
    $("#feed").innerHTML = "";
    $("#play").hidden = true;
    $("#lobby").hidden = true;
    $("#composer").hidden = true;
    $("#app").hidden = true;
    $("#gate").hidden = false;
    $("#gateTip").textContent = "";
  }

  function leaveRoom() {
    if (leaving) return;
    leaving = true;
    try {
      send({ type: "leave" });
    } catch (e) {
      /* ignore */
    }
    // 服务端没回（断网、进程卡住）也照样退回登录页
    setTimeout(() => {
      if (leaving) finishLeave();
    }, 800);
  }

  // 房主在局内点这里 = 结束本局、回到房间大厅（人留在房间）
  // 其他人点一次 = 退出本局但留在房间旁观
  // 大厅里点 = 真正离开房间
  function amWatching() {
    if (!state || !me) return false;
    const p = (state.players || []).find((x) => x.id === me.id);
    return !!(p && p.watching);
  }

  function headerMode() {
    const phase = state && state.phase;
    if (!phase || phase === "lobby") return "leave";
    if (amWatching()) return "leave";
    const isHost = !!(me && state.host === me.id);
    if (isHost) return "back";
    return phase === "playing" ? "watch" : "leave";
  }

  function renderHeaderBtn() {
    const btn = $("#leaveBtn");
    if (!btn) return;
    const mode = headerMode();
    if (leaving) {
      btn.textContent = "离开中…";
      return;
    }
    if (leaveArmed) {
      btn.textContent =
        mode === "back" ? "确认结束本局?" : mode === "watch" ? "确认退出本局?" : "确认离开?";
      return;
    }
    btn.textContent =
      mode === "back" ? "回房间" : mode === "watch" ? "退出本局" : "离开房间";
  }

  $("#leaveBtn").onclick = () => {
    if (leaving) return;
    const mode = headerMode();
    // 退出本局是可逆的（能回来玩），不用二次确认
    if (mode === "watch") {
      send({ type: "watch" });
      return;
    }
    if (!leaveArmed) {
      leaveArmed = true;
      renderHeaderBtn();
      setTimeout(() => {
        leaveArmed = false;
        renderHeaderBtn();
      }, 3000);
      return;
    }
    leaveArmed = false;
    if (mode === "back") {
      send({ type: "end" });
      renderHeaderBtn();
      return;
    }
    leaveRoom();
  };

  $("#enterBtn").onclick = connect;
  $("#nameInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") connect();
  });

  function setMode(m) {
    composeMode = m;
    if (state) renderComposer(state);
    $("#askInput").focus();
  }

  function submitAsk() {
    const input = $("#askInput");
    const text = input.value.trim();
    if (!text) return;
    send({ type: composeMode === "guess" ? "guess" : "ask", text });
    input.value = "";
    input.style.height = "auto";
    if (composeMode === "guess") setMode("ask");
  }

  $("#askBtn").onclick = submitAsk;
  $("#askInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitAsk();
    }
  });
  $("#askInput").addEventListener("input", (e) => {
    e.target.style.height = "auto";
    e.target.style.height = Math.min(e.target.scrollHeight, 120) + "px";
  });

  $("#guessBtn").onclick = () => setMode(composeMode === "guess" ? "ask" : "guess");

  /* ---------------- 启动 ---------------- */

  fetch("/api/status")
    .then((r) => r.json())
    .then((s) => {
      const tag = $("#llmTag");
      tag.textContent = s.llm_ready ? `主持人 ${s.model}` : "主持人未配置";
      tag.classList.add(s.llm_ready ? "live" : "dead");
    })
    .catch(() => {});

  const autoName = qs.get("name");
  if (autoName) connect();
})();
