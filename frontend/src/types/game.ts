import type { HostPersonaId } from "../components/hostPersonas";

/**
 * 与 server/game.py Room.snapshot() / Player.public() / puzzles.public_card() 对齐的类型。
 * 字段名一律照抄后端，不做重命名，方便 Codex 直接接 WS 快照。
 */

export type Phase = "lobby" | "playing" | "revealed";
export type Verdict = "是" | "否" | "无关" | "一半对";

/** puzzles.public_card() */
export interface FilmState {
  frames: string[];
  descriptions: string[];
  task: string;
  choices: string[];
  found: { name: string; picks: number[]; note: string }[];
  missed: { picks: number[]; note: string }[];
  question: string;
}

export interface SceneState {
  ward?: import('../lib/ward/types').Layout;
  revision: number;
  objects: Record<string, number | boolean | string>;
  last: { name?: string; action?: string; note?: string };
  found: { name: string; note: string }[];
}

export interface PuzzleCard {
  adult?: boolean;
  tags?: string[];
  has_scene?: boolean;
  has_film?: boolean;
  id: string;
  title: string;
  type: string;
  flavor: string;
  difficulty: number | string;
  per_player: number;
  surface: string | string[];
  cover_url?: string | null;
  series: string;
  tone: "黑汤" | "红汤" | "清汤";
  tradition: string | null;
  mature: boolean;
  votable?: boolean;
}

/** Player.public() */
export interface PlayerPublic {
  id: string;
  user_id: number;
  name: string;
  guest: boolean;
  avatar_url?: string | null;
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
  concluded?: boolean;
  theory_submitted?: boolean;
  chat_color: number;
}

/** history 里的问答条目（kind === "answer"） */
export interface ClueRow {
  seq: number;
  kind?: string;
  q: string;
  a: string;
  label: string;
  text?: string;
  to?: string;
  activity?: string;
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
  openers_shown: number[];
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
  reviewable?: boolean;
  to?: string;
  pid?: string;
  persona?: HostPersonaId;
  created_at?: number;
  chat_color?: number;
  action?: string;
  phrase?: string;
}

/** 房间设置：房主可改，开局冻结到本局 */
export interface RoomSettings {
  rounds: number;
  hints_per_round: number;
  ruleset: "ranked" | "explore";
  persona?: HostPersonaId;
  banter_enabled?: boolean;
}

export type RoomSettingsUpdate = Omit<RoomSettings, "rounds">;

export interface RoomChatMessage {
  seq: number;
  pid: string;
  name: string;
  text: string;
  chat_color: number;
}

export interface PrankFlight {
  id: string;
  thrower: string;
  thrower_id: string;
  target: string;
  target_id: string;
  power: number;
  duration_ms: number;
  remaining_ms: number;
  opens_ms: number;
  window_ms: number;
  reflected_ms: number | null;
}

export interface PrankCue {
  action: "hit" | "reflect" | "slap" | "wash";
  target: string;
  target_id?: string;
  thrower?: string;
  phrase?: string;
  round_id: string;
  key: number;
}

export type TableSlap = "agree" | "speak" | "reset" | "pause";

export interface TableFlip {
  remaining_ms: number;
  card_count: number;
  picked_up: boolean | null;
}

export interface PrankDefense {
  round_id: string;
  flight_id: string;
  result: "early" | "late" | "reflected";
}

export interface MechanismState {
  case_id?: string;
  cases: Array<{ id: string; title: string; summary: string; min_players: number }>;
  title: string;
  surface: string | string[];
  host_name: string;
  role_label: string;
  roles: Array<{ id: string; label: string }>;
  holders: Record<string, string>;
  objects: Array<{ id: string; label: string; text: string }>;
  timeline: Array<{ id: string; label: string }>;
  pending: string[];
  ending_button: string;
  explain_ending: boolean;
  outcome: string | null;
  reveal: string;
  clue_followers: Record<string, number>;
}

export const causalStages = [
  { key: "cause", name: "起因" },
  { key: "action", name: "行动" },
  { key: "mechanism", name: "机制" },
  { key: "outcome", name: "结果" },
] as const;

export type CausalStage = typeof causalStages[number]["key"];
type Contributor = { id: string; name: string };

export interface EvidenceCard {
  seq: number;
  text: string;
  verdict: string;
  stage: CausalStage | null;
  valid: boolean;
  finder: Contributor;
  added_by: Contributor;
  organized_by: Contributor | null;
}

interface CausalVersion {
  cards: EvidenceCard[];
  links: Array<{ source: number; target: number; reason: string; by: Contributor }>;
  contributions: Array<Contributor & { found: number; added: number; organized: number; linked: number }>;
}

export interface CausalChain extends CausalVersion {
  title: string;
  revision: number;
  submission: (CausalVersion & { revision: number; by: Contributor }) | null;
}

export type CausalEdit =
  | { action: "add" | "remove"; seq: number }
  | { action: "stage"; seq: number; stage: CausalStage | null }
  | { action: "link"; source: number; target: number; reason: string }
  | { action: "unlink"; source: number; target: number }
  | { action: "submit" };

export interface TheorySubmission {
  author_id: string;
  author_name: string;
  text: string;
  round_id: string;
  version: number;
  submitted_at: number;
  public: boolean;
  revises?: number;
}

export type ExplorationCounts = Record<
  "found" | "excluded" | "linked" | "hypotheses" | "revised" | "relays" | "organized", number
>;

interface ExplorationClue {
  seq: number;
  author_id: string;
  name: string;
  text: string;
  verdict: Verdict;
  facts: number;
}

export interface ExplorationSummary {
  round_id: string;
  title: string;
  closed: boolean;
  outcome: "solved" | "open";
  totals: ExplorationCounts;
  people: Array<Contributor & {
    status: "playing" | "watching" | "concluded" | "solved" | "left";
    counts: ExplorationCounts;
  }>;
  discoveries: ExplorationClue[];
  exclusions: ExplorationClue[];
  hypotheses: TheorySubmission[];
  relays: Array<{
    source_seq: number; question_seq: number; from_name: string; to_name: string;
    source_text: string; question_text: string;
  }>;
}

/** Room.snapshot() */
export interface GameState {
  room: string;
  round_id: string;
  phase: Phase;
  guest_round: boolean;
  mechanism?: MechanismState;
  guided?: { step: number; total: number; opening: string; recommendation?: PuzzleCard | null };
  host: string;
  card: PuzzleCard | null;
  ambience: string | null;
  ambience_cue: boolean;
  findings?: SceneState["found"];
  scene?: SceneState | null;
  film?: FilmState | null;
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
  prank_flights: PrankFlight[];
  round_awards: RoundAwards | null;
  previous_round?: PreviousRound | null;
  board: Board | null;
  table: { members: string[]; cards: TableCards } | null;
  causal_chain?: CausalChain | null;
  causal_review?: CausalChain | null;
  earlier_answers?: HistoryItem[];
  history: HistoryItem[];
  room_chat?: RoomChatMessage[];
  theories?: TheorySubmission[];
  exploration?: ExplorationSummary | null;
  notice: string;
  vote: { id: string; expires_at: number; eligible: number; voted: number; counts: Record<string, number> } | null;
  next_cards: Array<{ id: string; title: string; summary: string; seen: number; min_players?: number; cover_url?: string | null }>;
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
export interface RoundAwards {
  round_id: string;
  title: string;
  status: "queued" | "pending" | "complete" | "unavailable";
  awards: { category: string; name: string; winner: string; evidence: string; reason: string }[];
}

export interface AnswerFit {
  round_id: string;
  has_guess: boolean;
  can_request: boolean;
  result: {
    version: number | null;
    status: "pending" | "complete" | "unavailable";
    percent?: number;
    criteria?: { id: string; fact: string; status: "matched" | "partial" | "missing" | "contradicted"; reason: string }[];
  } | null;
}

export interface PreviousRound {
  round_id: string;
  title: string;
  exploration: ExplorationSummary | null;
  chain: CausalChain | null;
  awards: RoundAwards | null;
}

export interface PreviousRoundPrivate {
  round_id: string;
  reveal: { truth: string; core?: string } | null;
  theories: TheorySubmission[];
  answer_fit: AnswerFit | null;
}

export interface PrivateView {
  questions: ClueRow[];
  can_give_up: boolean;
  can_submit_theory?: boolean;
  can_conclude?: boolean;
  theory_submitted?: boolean;
  theories?: TheorySubmission[];
  answer_fit?: AnswerFit | null;
  previous_round?: PreviousRoundPrivate | null;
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
