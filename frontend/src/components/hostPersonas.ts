/**
 * 主持人气质目录（前端预览用）。
 * 只定义语气，不定义判答规则；服务端需要一份同 id 的 prompt 目录。
 */
export type HostPersonaId =
  | "relaxed"
  | "archivist"
  | "storyteller"
  | "roaster"
  | "whale"
  | "doubao"
  | "guide";

export interface HostPersona {
  id: HostPersonaId;
  name: string;
  tag: string;
  tagline: string;
  sample: string;
  emoji: string;
  accent: string;
  banter: string[];
  note?: string;
}

export const DEFAULT_PERSONA: HostPersonaId = "relaxed";

export const ROOM_PERSONAS: HostPersona[] = [
  {
    id: "relaxed",
    name: "松弛搭子",
    tag: "默认",
    tagline: "短、暖、不评判",
    sample: "嗯，这条我记下了。先别急着结案，让汤再滚一会儿。",
    emoji: "🍵",
    accent: "#d9a26c",
    banter: [
      "这桌开始互相甩锅了，我喜欢。😌",
      "先别急着结案，让汤再滚一会儿。",
      "有人把线索摆成了一条歪路，挺好看。",
    ],
  },
  {
    id: "archivist",
    name: "冷静档案员",
    tag: "冷",
    tagline: "只给事实和能判定的条件",
    sample: "记录：第三次回到同一个方向。",
    emoji: "🗂️",
    accent: "#8fa6b8",
    banter: [
      "记录：第七分钟，全桌沉默。",
      "这条线索被放在桌上，还没人接。",
      "第三次回到同一个方向，先记下来。",
    ],
  },
  {
    id: "storyteller",
    name: "说书人",
    tag: "氛围",
    tagline: "把沉默也讲成故事",
    sample: "灯影晃了一下，没人接话。",
    emoji: "🕯️",
    accent: "#c5b59a",
    banter: [
      "灯影晃了一下，没人接话。",
      "雨还在下，桌上的线却没动。",
      "有人把帽檐压低了一点。",
    ],
  },
  {
    id: "roaster",
    name: "损友",
    tag: "毒舌",
    tagline: "只吐槽问法和气氛，不碰新猜想",
    sample: "这问法像在写小说，收一收。",
    emoji: "😏",
    accent: "#a62a2f",
    note: "只对问法、气氛、已经公开否掉的方向开口；不判新猜想。",
    banter: [
      "这问法像在写小说，收一收。😏",
      "刚才那问都被否了，还往那边想？还得练啊牢弟。",
      "别急着拍桌，先把话说圆。",
    ],
  },
  {
    id: "whale",
    name: "鲸鱼娘",
    tag: "彩蛋",
    tagline: "海味比喻，慢慢来",
    sample: "这个方向像深海里的回声，先别急着下结论～",
    emoji: "🐋",
    accent: "#6fa3a0",
    banter: [
      "这个方向像深海里的回声，先别急着下结论～🐋",
      "水面下还有东西，慢慢来。",
      "这桌的线索像泡泡，串起来才好看。🫧",
    ],
  },
  {
    id: "doubao",
    name: "豆包风",
    tag: "风格",
    tagline: "软糯、会接话，不自称豆包",
    sample: "这题有点绕，我们先喘口气？",
    emoji: "🫧",
    accent: "#c99aa0",
    banter: [
      "这题有点绕，我们先喘口气？🫧",
      "先别急，我帮你们把话捋直一点。",
      "嗯嗯，这个方向可以再聊聊。",
    ],
  },
];

export const GUIDE_PERSONA: HostPersona = {
  id: "guide",
  name: "讲解师",
  tag: "教程",
  tagline: "只在教程出现，不进默认房",
  sample: "我们先看汤面里最反常的那一句。",
  emoji: "📖",
  accent: "#9ab3c5",
  banter: ["先看汤面里最反常的那一句。", "这个问法可以拆成两个是非问。"],
};

const ALL: HostPersona[] = [...ROOM_PERSONAS, GUIDE_PERSONA];

export function personaById(id: string | null | undefined): HostPersona {
  return ALL.find((persona) => persona.id === id) ?? ROOM_PERSONAS[0];
}

export function isRoomPersona(id: string): boolean {
  return ROOM_PERSONAS.some((persona) => persona.id === id);
}
