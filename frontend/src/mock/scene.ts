import type { ClueRow, GameState, HistoryItem, Me, PlayerPublic, PuzzleCard, RoomPublic } from "../types/game";

/**
 * 演示数据：字段与后端 snapshot() 完全一致，只把时间、进度这类
 * 截图需要但快照里没有的东西补成本地字段（前缀 ui_）。
 */

const players = (names: string[]): PlayerPublic[] =>
  names.map((name, i) => ({
    id: `u${i + 1}`,
    user_id: i + 1,
    name,
    guest: false,
    score: [128, 96, 74, 61, 40][i] ?? 0,
    asks: [7, 6, 4, 3, 2][i] ?? 0,
    hits: [3, 2, 1, 1, 0][i] ?? 0,
    best: 30,
    talk_score: 12,
    ask_score: 80,
    avg: 18.3,
    online: i !== 3,
    watching: false,
    solved: false,
    gave_up: false,
    chat_color: ["#c5b59a", "#7fa8d9", "#9ed4b3", "#d9a26c", "#b84848"][i] ?? "#c5b59a",
  }));

/* ---------------------------- 房间内（等待开局） ---------------------------- */

export const roomPublic: RoomPublic = {
  code: "7482",
  name: "雨夜的宿舍",
  host: "推理爱好者",
  status: "active",
  mode: "classic",
  has_password: false,
  guests_allowed: true,
  mine: true,
  can_manage: true,
  online: 4,
};

export const roomCard: PuzzleCard = {
  id: "p-rain-dorm",
  title: "雨夜的宿舍",
  type: "本格",
  flavor: "校园 / 密闭空间 / 反转",
  difficulty: 3,
  per_player: 15,
  surface:
    "深夜的宿舍楼里，值班的阿姨听到 4 楼传来敲门声。她上楼查看，却发现那间本应空着的寝室里，灯亮着，但屋内没有人……",
  series: "经典汤",
  tone: "清汤",
  tradition: "本格",
  mature: false,
};

export const roomPlayers = players(["推理爱好者", "乌托邦", "白噪音", "三明治", "雨夜漫谈"]);

export const roomChat: HistoryItem[] = [
  { seq: 1, kind: "system", text: "三明治 加入了房间", ui_time: "20:24" } as HistoryItem,
  { seq: 2, kind: "talk", name: "三明治", text: "来了来了，这个汤题看起来有点意思！", ui_time: "20:25" } as HistoryItem,
  { seq: 3, kind: "talk", name: "乌托邦", text: "经典模式三轮，大家都 OK 吗？", ui_time: "20:26" } as HistoryItem,
  { seq: 4, kind: "talk", name: "雨夜漫谈", text: "OK，准备好了就开吧。", ui_time: "20:26" } as HistoryItem,
];

export const roomReady: Record<string, boolean> = {
  u1: true, u2: true, u3: true, u4: false, u5: false,
};

/* ---------------------------- 推理桌（卡片墙 · 讨论） ---------------------------- */

const clue = (
  seq: number, q: string, a: string, label: string, extra: Partial<ClueRow> = {}
): ClueRow => ({ seq, q, a, label, n: seq, name: "玩家1", delta: 10, ...extra });

export const deskCard: PuzzleCard = {
  id: "p-rain-hotel",
  title: "雨夜旅馆",
  type: "本格",
  flavor: "密室 / 旅馆 / 心理",
  difficulty: 4,
  per_player: 20,
  surface:
    "一个男人在暴雨之夜入住了一家旧旅馆，第二天清晨，他被发现死在房间里。房门是从内反锁的，窗户也紧闭，但房间里却没有任何明显的凶器。他为什么会死？",
  series: "经典汤",
  tone: "黑汤",
  tradition: "本格",
  mature: true,
};

export const deskState: GameState = {
  room: "7482",
  round_id: "r-417",
  phase: "playing",
  guest_round: false,
  host: "u1",
  card: deskCard,
  ambience: null,
  ambience_cue: false,
  players: players(["玩家1", "玩家2", "玩家3", "玩家4"]),
  ranking: [],
  asks_used: 9,
  asks_pending: 2,
  budget: 24,
  cap: 8,
  hint_cost: 3,
  pranks_enabled: false,
  settings: { rounds: 3, hints_per_round: 3, ruleset: "standard" },
  round_index: 1,
  ready: ["u2", "u3"],
  prank_flights: [],
  round_awards: null,
  board: { confirmed: ["f1", "f2", "f3"], total: 6, openers: [], openers_shown: 0, clues: [], clue_followers: {} },
  table: {
    members: ["u1", "u2", "u3", "u4"],
    cards: {
      confirmed: [
        clue(11, "死者昨夜确实入住了旅馆吗？", "是", "死者昨夜确实入住了旅馆"),
        clue(12, "房门是从内反锁的吗？", "是", "房门从内反锁"),
        clue(13, "窗户案发时是关着的吗？", "是", "窗户完好且紧闭"),
      ],
      excluded: [
        clue(14, "现场有发现凶器吗？", "否", "他杀（无凶器）"),
        clue(15, "有人在他死前进入过房间吗？", "否", "他人闯入（无痕迹）"),
      ],
      pending: [
        clue(16, "死因是否与药物有关？", "一半对", "死因是否与药物有关？"),
        clue(17, "房间里的异常气味从何而来？", "一半对", "房间里的异常气味从何而来？"),
        clue(18, "死亡时间是在午夜之前吗？", "一半对", "死亡时间是否在午夜前？"),
      ],
    },
  },
  history: [],
  notice: "",
  vote: null,
  next_cards: null,
  reviews: [],
};

export const deskTalk = [
  { id: "u2", name: "玩家2", time: "19:41", text: "我认为死因可能是中毒，房间里会不会有残留的药物？" },
  { id: "u3", name: "玩家3", time: "19:43", text: "但如果是自杀，为什么要反锁并且没有留下遗书？" },
  { id: "u1", name: "玩家1", time: "19:44", text: "也可能是心理因素导致的意外，比如惊吓或慢性病发作。" },
  { id: "u4", name: "主持人", time: "19:45", text: "好的，目前已整理三条已确认线索。请继续围绕「死因」「密室」两个方向补充推理与提问。" },
];

/* ---------------------------- 推理桌（问答对局） ---------------------------- */

export const quizCard: PuzzleCard = {
  id: "p-bathroom-smile",
  title: "她在浴室里微笑",
  type: "本格",
  flavor: "日常异化 / 心理惊悚",
  difficulty: 5,
  per_player: 35,
  surface:
    "深夜，我回到家，发现浴室的灯还亮着。我推开门，看见女友坐在浴缸里，水已经放满，她穿着衣服，湿透的头发贴在脸上，正对着我微笑。我愣住了，随即转身冲出家门，再也不敢回去。",
  series: "经典汤",
  tone: "黑汤",
  tradition: "本格",
  mature: true,
};

export const quizState: GameState = {
  room: "7482",
  round_id: "r-418",
  phase: "playing",
  guest_round: false,
  host: "u1",
  card: quizCard,
  ambience: null,
  ambience_cue: false,
  players: players(["夜行的档案员", "雨落书房", "白瓷", "第七封信"]),
  ranking: [],
  asks_used: 4,
  asks_pending: 0,
  budget: 12,
  cap: 4,
  hint_cost: 2,
  pranks_enabled: false,
  settings: { rounds: 3, hints_per_round: 3, ruleset: "standard" },
  round_index: 1,
  ready: ["u2", "u3"],
  prank_flights: [],
  round_awards: null,
  board: { confirmed: ["f1", "f2", "f3"], total: 8, openers: [], openers_shown: 0, clues: [], clue_followers: {} },
  table: null,
  history: [],
  notice: "",
  vote: null,
  next_cards: null,
  reviews: [],
};

export const quizQa = [
  { seq: 1, name: "我", self: true, time: "20:41", q: "她是已经死亡了吗？", a: "不是。" },
  { seq: 2, name: "雨落书房", self: false, time: "20:45", q: "浴缸里的水对事件关键吗？", a: "是。" },
  { seq: 3, name: "白瓷", self: false, time: "20:48", q: "女友是主动坐进浴缸的吗？", a: "不是。" },
  { seq: 4, name: "第七封信", self: false, time: "20:52", q: "她当时还活着吗？", a: "是。" },
];

export const quizClues = [
  { text: "线索 1：浴缸里的水很关键。", found: true },
  { text: "线索 2：她当时还活着。", found: true },
  { text: "线索 3：她并非主动进入浴缸。", found: true },
  { text: "线索 4：？？？", found: false },
  { text: "线索 5：？？？", found: false },
];

export const me: Me = { id: "u1", name: "夜行的档案员", level: 27 };

export const guests = { playerCount: 4, max: 4, round: 2, rounds: 3, left: "26:17" };
