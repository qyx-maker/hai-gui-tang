/** 选择器和聊天气泡共享的主持人显示信息。 */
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
  /** 选择器上的语气示例，不是局内固定回复 */
  sample: string;
  emoji: string;
  accent: string;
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
  },
  {
    id: "archivist",
    name: "冷静档案员",
    tag: "冷",
    tagline: "只给事实和能判定的条件",
    sample: "记录：第三次回到同一个方向。",
    emoji: "🗂️",
    accent: "#8fa6b8",
  },
  {
    id: "storyteller",
    name: "说书人",
    tag: "氛围",
    tagline: "把沉默也讲成故事",
    sample: "灯影晃了一下，没人接话。",
    emoji: "🕯️",
    accent: "#c5b59a",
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
  },
  {
    id: "whale",
    name: "鲸鱼娘",
    tag: "DeepSeek",
    tagline: "头顶饭盆，吃大白饭",
    sample: "（把饭盆往头顶一顶）唔，先让本鱼扒两口饭，再听你们说。",
    emoji: "🐋",
    accent: "#6fa3a0",
    note: "社区二创，非官方；头顶饭盆/大白饭是社区印象；只借文字人设，不用官方素材。",
  },
  {
    id: "doubao",
    name: "豆包",
    tag: "东北",
    tagline: "豆包 × 奶娃，东北味，傻 der 憨厚",
    sample: "哎呀妈呀，你这问得也太绕了，直说呗。",
    emoji: "🥟",
    accent: "#d9a441",
    note: "社区印象：豆包 × 奶娃 + 东北味；不是字节产品；不指向真人；不人身攻击。",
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
};

const ALL: HostPersona[] = [...ROOM_PERSONAS, GUIDE_PERSONA];

export function personaById(id: string | null | undefined): HostPersona {
  return ALL.find((persona) => persona.id === id) ?? ROOM_PERSONAS[0];
}

export function isRoomPersona(id: string): boolean {
  return ROOM_PERSONAS.some((persona) => persona.id === id);
}
