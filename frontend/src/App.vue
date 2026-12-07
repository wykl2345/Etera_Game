<script setup lang="ts">
import { onMounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useGameStore } from './stores/game'
import MainMenu from './components/MainMenu.vue'
import HubScreen from './components/HubScreen.vue'
import GameScreen from './components/GameScreen.vue'
import OverlayHost from './components/OverlayHost.vue'
import SaveScreen from './components/SaveScreen.vue'
import SettingsPanel from './components/SettingsPanel.vue'
import CharacterListModal from './components/CharacterListModal.vue'
import CharacterDetail from './components/CharacterDetail.vue'
import ShopModal from './components/ShopModal.vue'
import GiftModal from './components/GiftModal.vue'
import InventoryModal from './components/InventoryModal.vue'

const store = useGameStore()
const { uiMode, panel, detailChar, connectionLost } = storeToRefs(store)

onMounted(() => {
  store.connect()
})

function reconnect(): void {
  store.reconnectNow()
}

function reload(): void {
  window.location.reload()
}
</script>

<template>
  <div class="app-root">
    <MainMenu v-if="uiMode === 'main_menu'" />
    <!-- Hub = 行动枢纽（系统界面）；game = 叙事界面 -->
    <HubScreen v-else-if="uiMode === 'hub'" />
    <GameScreen v-else />

    <!-- 覆盖层模块（P3：小游戏等）；根界面保持挂载，不参与 uiMode 切换 -->
    <OverlayHost />

    <!-- 系统面板：悬浮在当前界面之上，不替换页面 -->
    <SaveScreen v-if="panel === 'save'" mode="save" />
    <SaveScreen v-else-if="panel === 'load'" mode="load" />
    <SettingsPanel v-if="panel === 'settings'" />
    <!-- 角色一览 → 点行进入详情（详情叠在列表之上） -->
    <CharacterListModal v-if="panel === 'characters'" />
    <CharacterDetail v-if="detailChar" />
    <ShopModal v-if="panel === 'shop'" />
    <GiftModal v-if="panel === 'gift'" />
    <InventoryModal v-if="panel === 'inventory'" />

    <!-- 后端崩溃/断线：支持原地重连恢复，也可刷新页面 -->
    <div v-if="connectionLost" class="conn-lost">
      <h2>与服务器断开连接</h2>
      <p>正在尝试自动重连；后端重启后可通过「立即重连」或刷新页面恢复进度。</p>
      <div class="conn-actions">
        <button class="btn" @click="reconnect">立即重连</button>
        <button class="btn" @click="reload">刷新页面</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.app-root {
  height: 100%;
  position: relative;   /* 悬浮面板的定位基准 */
}

.conn-lost {
  position: fixed;
  inset: 0;
  z-index: 200;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
  padding: 32px;
  text-align: center;
  background: rgba(5, 6, 8, 0.88);
  color: var(--fg-dim);
  font-family: var(--font-mono);
  backdrop-filter: blur(3px);
}
.conn-lost h2 {
  margin: 0;
  color: var(--fg);
  font-size: 20px;
  letter-spacing: 0.12em;
}
.conn-lost p {
  margin: 0;
  max-width: 420px;
  font-size: 12px;
  line-height: 1.8;
}
.conn-actions {
  display: flex;
  gap: 12px;
}
.conn-lost .btn {
  margin-top: 10px;
  padding: 9px 24px;
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 6px;
  color: var(--fg);
  font-family: var(--font-mono);
  cursor: pointer;
}
.conn-lost .btn:hover {
  border-color: var(--accent-dim);
  color: var(--accent);
}
</style>
