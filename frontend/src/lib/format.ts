/** 汤面在库里是「逐行」数组，接口也可能给字符串。统一在这里收口。 */
export function surfaceLines(card: any): string[] {
  const raw = card?.surface
  if (Array.isArray(raw)) return raw.filter(Boolean)
  return String(raw ?? '')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
}

export function surfaceText(card: any): string {
  return surfaceLines(card).join(' ')
}

/** 难度 1–5 转文字，接口只给数字。 */
export function difficultyLabel(n: number | undefined): string {
  const v = n ?? 0
  if (v >= 5) return '噩梦'
  if (v >= 4) return '困难'
  if (v >= 3) return '中等'
  if (v >= 2) return '轻松'
  return '入门'
}
