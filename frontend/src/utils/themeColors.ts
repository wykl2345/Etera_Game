/**
 * Etera_Game 统一 RGB 语义配色规范（按钮 / 提示框 / 角色卡徽章 / 预留边框扩展共用）。
 *
 * 每个语义色均绑定 `src/style.css` 中声明的 `--rgb-*` CSS 变量，
 * 组件层只需写入 `style="--item-rgb: var(--rgb-...)"`，即可统一渲染边框、底色与角标。
 */

export type SemanticColorKey =
  | 'main_story'
  | 'arc_story'
  | 'daily_story'
  | 'date'
  | 'rest'
  | 'action'
  | 'dialogue'
  | 'system'
  | 'warning'
  | 'danger'
  | 'mystery'
  | 'economy'

export interface SemanticColorSpec {
  key: SemanticColorKey
  /** 中文分类名 */
  label: string
  /** 按钮/提示框前缀短标签（无前缀则为空串） */
  tag: string
  /** 标准 RGB 三元组字符串（与 CSS `--rgb-*` 保持一致） */
  rgb: string
  /** CSS 变量名 */
  cssVar: string
}

export const SEMANTIC_COLORS: Record<SemanticColorKey, SemanticColorSpec> = {
  main_story: {
    key: 'main_story',
    label: '主线剧情',
    tag: '主线',
    rgb: '245, 185, 66',
    cssVar: '--rgb-main-story',
  },
  arc_story: {
    key: 'arc_story',
    label: '中长篇剧情',
    tag: '中篇',
    rgb: '176, 132, 245',
    cssVar: '--rgb-arc-story',
  },
  daily_story: {
    key: 'daily_story',
    label: '日常剧情',
    tag: '剧情',
    rgb: '78, 198, 214',
    cssVar: '--rgb-daily-story',
  },
  date: {
    key: 'date',
    label: '约会',
    tag: '约会',
    rgb: '244, 128, 168',
    cssVar: '--rgb-date',
  },
  rest: {
    key: 'rest',
    label: '休息恢复',
    tag: '休息',
    rgb: '92, 200, 138',
    cssVar: '--rgb-rest',
  },
  action: {
    key: 'action',
    label: '角色/地点行动',
    tag: '行动',
    rgb: '112, 168, 232',
    cssVar: '--rgb-action',
  },
  dialogue: {
    key: 'dialogue',
    label: '日常对话',
    tag: '对话',
    rgb: '148, 163, 184',
    cssVar: '--rgb-dialogue',
  },
  system: {
    key: 'system',
    label: '辅助/设置',
    tag: '服务',
    rgb: '74, 212, 184',
    cssVar: '--rgb-system',
  },
  warning: {
    key: 'warning',
    label: '限时提醒',
    tag: '限时',
    rgb: '245, 138, 72',
    cssVar: '--rgb-warning',
  },
  danger: {
    key: 'danger',
    label: '危机/冲突',
    tag: '危机',
    rgb: '239, 98, 108',
    cssVar: '--rgb-danger',
  },
  mystery: {
    key: 'mystery',
    label: '隐藏/彩蛋',
    tag: '隐藏',
    rgb: '120, 146, 255',
    cssVar: '--rgb-mystery',
  },
  economy: {
    key: 'economy',
    label: '商铺/收益',
    tag: '商铺',
    rgb: '230, 206, 108',
    cssVar: '--rgb-economy',
  },
}

export const STORY_CATEGORY_SET: ReadonlySet<string> = new Set([
  'main_story',
  'arc_story',
  'daily_story',
])

export function getSemanticColor(category?: string | null): SemanticColorSpec {
  if (category && category in SEMANTIC_COLORS) {
    return SEMANTIC_COLORS[category as SemanticColorKey]
  }
  return SEMANTIC_COLORS.action
}
