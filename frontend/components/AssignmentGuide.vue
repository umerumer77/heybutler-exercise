<script setup lang="ts">
import { ArrowLeft, BedDouble } from '@lucide/vue'
import { marked } from 'marked'
import guide from '../../docs/assignment.md?raw'
import { boardLink } from '../api'

const backLink = new URLSearchParams(location.search).has('board') ? boardLink('/') : '/'
const guideHtml = marked.parse(guide, { async: false })

document.title = 'Roomline · Assignment guide'
</script>

<template>
  <header class="guest-header">
    <a :href="backLink" class="brand">
      <span class="brand-icon"><BedDouble :size="21" :stroke-width="1.75" /></span>
      <span>Roomline</span>
    </a>
    <a :href="backLink" class="button secondary"><ArrowLeft :size="17" /> Staff board</a>
  </header>
  <main class="guide">
    <article v-html="guideHtml" />
  </main>
</template>

<style scoped>
.guide { width: min(100%, 810px); margin: 0 auto; padding: clamp(28px, 6vw, 72px) clamp(18px, 4vw, 38px); }
.guide :deep(h1) { margin-bottom: 14px; }
.guide :deep(h2) { margin-top: 30px; font: 600 1.55rem/1.2 var(--serif); }
.guide :deep(p), .guide :deep(ul), .guide :deep(ol) { margin: 10px 0 0; color: var(--muted); line-height: 1.65; }
.guide :deep(ul), .guide :deep(ol) { padding-inline-start: 1.35em; }
.guide :deep(li + li) { margin-top: 7px; }
.guide :deep(strong) { color: var(--ink); }
.guide :deep(a) { color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }
.guide :deep(code) { border-radius: 4px; padding: 2px 4px; background: var(--cream); overflow-wrap: anywhere; }
.guide :deep(.guide-flows) {
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin: 14px 0;
}
.guide :deep(.guide-flow) { min-width: 0; padding: 14px; border: 1px solid var(--border); border-radius: 12px; background: var(--cream); }
.guide :deep(.guide-flow h3) { margin-bottom: 10px; font-size: 1rem; }
.guide :deep(.flow-steps), .guide :deep(.flow-outcomes) { margin: 0; padding: 0; list-style: none; }
.guide :deep(.flow-steps > li + li), .guide :deep(.flow-outcomes > li + li) { margin-top: 0; }
.guide :deep(.flow-node) {
  display: grid; align-content: start; gap: 4px; min-width: 0; padding: 9px;
  border: 1px solid var(--border); border-radius: 8px;
  background: var(--status-bg, var(--white)); color: var(--status-ink, var(--muted)); text-align: center;
}
.guide :deep(.flow-node strong) { color: var(--status-ink, var(--ink)); font-size: .9rem; }
.guide :deep(.flow-node span) { font-size: .8rem; line-height: 1.4; }
.guide :deep(.flow-arrow) {
  display: flex; justify-content: center; align-items: center; gap: 6px; min-height: 29px;
  color: var(--accent); font-size: .8rem; font-weight: 650;
}
.guide :deep(.flow-outcomes) {
  position: relative; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; padding-top: 18px;
}
.guide :deep(.flow-outcomes::before), .guide :deep(.flow-outcomes::after) { position: absolute; content: ''; }
.guide :deep(.flow-outcomes::before) {
  inset: 9px 25% auto; height: 9px; border: 1px solid var(--accent); border-bottom: 0;
}
.guide :deep(.flow-outcomes::after) { top: 0; left: 50%; width: 1px; height: 9px; background: var(--accent); }
@media (max-width: 580px) {
  .guide :deep(.guide-flows) { grid-template-columns: 1fr; }
}
</style>
