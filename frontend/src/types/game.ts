/**
 * 与 server/game.py Room.snapshot() / Player.public() / puzzles.public_card() 对齐的类型。
 * 字段名一律照抄后端，不做重命名，方便 Codex 直接接 WS 快照。
 */

export type Phase = "lobby" | "playing" | "revealed";
export type Verdict = "是" | "否" | "无关" | "一半对";

/** puzzles.public_card() */
export interface PuzzleCard {
  id: string;
  title: string;
  type: string;
  flavor: string;
  difficulty: number;
  per_player: number;
  surface: string | string[];
  series: string;
  tone: "黑汤" | "红汤" | "清汤";
  tradition: string | null;
  mature: boolean;
}

/** Player.public() */
export interface PlayerPublic {
  id: string;
  user_id: number;
  name: string;
  guest: boolean;
  score: number;
  asks: number;
  hits: number;
  best: number;
  talk_score: number;
  ask_score: number;
  avg: number;
  online: boolean;
  watching: boolean;
  solved: boolean;
  gave_up: boolean;
  chat_color: string;
}

/** history 里的问答条目（kind === "answer"） */
export interface ClueRow {
  seq: number;
  kind?: string;
  q: string;
  a: string;
  label: string;
  n?: number;
  name?: string;
  delta?: number;
  repeat?: number;
  new_facts?: string[];
  comment?: string;
  coach?: string;
  split?: string;
  reply?: ClueRow;
  surface_quote?: { line: number; text: string } | null;
}

/** Room.table_cards() */
export interface TableCards {
  confirmed: ClueRow[];
  excluded: ClueRow[];
  pending: ClueRow[];
}

export interface Board {
  confirmed: string[];
  total: number;
  openers: string[];
  openers_shown: number;
  clues: ClueRow[];
  clue_followers: Record<string, number>;
}

export interface HistoryItem {
  seq: number;
  kind: "answer" | "system" | "talk" | "score" | "hint" | "coach" | "prank" | string;
  text?: string;
  name?: string;
  q?: string;
  a?: string;
  n?: number;
  delta?: number;
  review?: unknown;
}

/** 房间设置：房主可改，开局冻结到本局 */
export interface RoomSettings {
  rounds: number;
  hints_per_round: number;
  ruleset: "standard" | "explore";
}

/** Room.snapshot() */
export interface GameState {
  room: string;
  round_id: string;
  phase: Phase;
  guest_round: boolean;
  host: string;
  card: PuzzleCard | null;
  ambience: string | null;
  ambience_cue: boolean;
  players: PlayerPublic[];
  ranking: Array<{ id: string; name: string; score: number }>;
  asks_used: number;
  asks_pending: number;
  budget: number | null;
  cap: number | null;
  hint_cost: number;
  pranks_enabled: boolean;
  settings: RoomSettings;
  round_index: number;
  ready: string[];
  prank_flights: unknown[];
  round_awards: unknown;
  board: Board | null;
  table: { members: string[]; cards: TableCards } | null;
  history: HistoryItem[];
  notice: string;
  vote: unknown;
  next_cards: unknown;
  reviews: HistoryItem[];
}

/** app.py _room_public() */
export interface RoomPublic {
  code: string;
  name: string;
  host: string;
  status: string;
  mode: string;
  has_password: boolean;
  guests_allowed: boolean;
  mine: boolean;
  can_manage: boolean;
  online: number;
}

/** 每个玩家私有的那部分（msg.private），截图里用得到的字段 */
export interface PrivateView {
  questions: ClueRow[];
  can_give_up: boolean;
  asks_available: number;
}

export interface Me {
  id: string;
  name: string;
  level?: number;
}

/** 仍然缺的后端能力（对应界面上的置灰项） */
export interface MissingBackend {
  channel: "voice_text" | "text_only";  // 没有语音链路
  discussionStage: boolean;             // 没有讨论阶段/倒计时/投票
}
