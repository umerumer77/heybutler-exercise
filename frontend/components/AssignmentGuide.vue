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
</style>
