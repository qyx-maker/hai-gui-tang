import type { HostPersonaId } from "../components/hostPersonas";

/**
 * 仅用于前端布局预览的 mock 文案。
 * 真实局内回复由服务端把 persona.style 交给大模型，结合公开聊天实时生成；
 * 不要把这里的句子当成产品台词。
 */
const MOCK: Record<HostPersonaId, string[]> = {
  relaxed: [
    "这桌开始互相甩锅了，我喜欢。😌",
    "先别急着结案，让汤再滚一会儿。",
    "有人把线索摆成了一条歪路，挺好看。",
  ],
  archivist: [
    "记录：第七分钟，全桌沉默。",
    "这条线索被放在桌上，还没人接。",
    "第三次回到同一个方向，先记下来。",
  ],
  storyteller: [
    "灯影晃了一下，没人接话。",
    "雨还在下，桌上的线却没动。",
    "有人把帽檐压低了一点。",
  ],
  roaster: [
    "这问法像在写小说，收一收。😏",
    "刚才那问都被否了，还往那边想？还得练啊牢弟。",
    "别急着拍桌，先把话说圆。",
  ],
  whale: [
    "（把饭盆往头顶一顶）唔，这桌安静得有点过头了……本鱼先记一笔。",
    "先让本鱼扒两口饭，再听你们说。",
    "这方向……唔，饭还没吃完，先留着。",
    "哼，你们是不是把简单的事想复杂了？",
  ],
  doubao: [
    "哎呀妈呀，你这问得也太绕了，直说呗。",
    "咱先整明白一件事，别瞎忙活。",
    "这事儿吧，憨归憨，咱得整对。",
    "你别急，先瞅瞅线索。",
  ],
  guide: [
    "先看汤面里最反常的那一句。",
    "这个问法可以拆成两个是非问。",
  ],
};

export const MOCK_NOTE = "本地 mock，仅测试布局；真实回复由大模型按聊天生成，不是固定台词。";

export function mockBanter(id: HostPersonaId, index: number): string {
  const lines = MOCK[id] ?? MOCK.relaxed;
  return lines[index % lines.length];
}
