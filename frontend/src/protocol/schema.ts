import rawSchema from '../../../protocol/ws_schema.json'

export interface RelationStageDef {
  lo: number
  hi: number
  label: string
  key: string
}

export const WS_SCHEMA = rawSchema

export const RELATION_STAGES: RelationStageDef[] = rawSchema.constants.relation_stages.map((s) => ({
  lo: s.lo === null ? -Infinity : s.lo,
  hi: s.hi === null ? Infinity : s.hi,
  label: s.label,
  key: s.key,
}))

export const GIFT_DAILY_CAP: number = rawSchema.constants.gift_daily_cap
export const TIME_ORDER: readonly string[] = rawSchema.constants.time_order
export const COMPANION_MIN_RELATION: number = rawSchema.constants.companion_min_relation
export const SLEEP_TOGETHER_MIN_RELATION: number = rawSchema.constants.sleep_together_min_relation

export type ClientMessageType = keyof typeof rawSchema.client_to_server
export type ServerMessageType = keyof typeof rawSchema.server_to_client
