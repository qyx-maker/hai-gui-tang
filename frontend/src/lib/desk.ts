import { ref } from 'vue'
import { S } from '../store'
import { request } from '../entry'

export type Page =
  '我的档案' | '好友' | '账号与反馈' | '练习与汤库' | '房间设置' | '创作' | '管理' | '玩家档案' | '机制创作'
export const desk = ref<{ page: Page; item?: any }>()
export function openDesk(page: Page, item?: any) {
  desk.value = { page, item }
}
export function api(path: string, body?: object, method?: string) {
  return request<any>('/api/' + path, body, S.token, method)
}
export function date(at: number) {
  return at ? new Date(at * 1000).toLocaleString('zh-CN', { hour12: false }) : '—'
}
