<script setup lang="ts">
import { CircleCheck, MessageSquareText, Plus, X } from '@lucide/vue'
import { computed, ref } from 'vue'
import type { Cleaner, Review, Room } from '../types'
import { api, messageFrom } from '../api'

const props = defineProps<{ reviews: Review[]; rooms: Room[]; cleaners: Cleaner[] }>()
const emit = defineEmits<{ changed: [message: string] }>()
type ReviewDraft = { kind: 'task' | 'note'; title: string; assignee_id: string | null }
type PendingTask = { id: string; room: string; title: string }

const activeId = ref<string | null>(null)
const items = ref([newItem()])
const busy = ref(false)
const error = ref('')
const activeReview = computed(() => props.reviews.find((review) => review.id === activeId.value))
const canAdd = computed(() => props.rooms.some((room) =>
  room.number === activeReview.value?.room && room.status === 'occupied' && room.stay_id === activeReview.value?.stay_id,
))
const workloads = computed(() => {
  const byCleaner = new Map<string, PendingTask[]>(props.cleaners.map((cleaner) => [cleaner.id, []]))
  for (const room of props.rooms) {
    for (const task of room.tasks) {
      if (task.status !== 'open') continue
      let assigneeId = null
      if (task.kind === 'cleaning' && room.status === 'dirty') assigneeId = room.cleaner_id
      if (task.kind === 'task' && room.status === 'occupied') assigneeId = task.assignee_id
      if (assigneeId) byCleaner.get(assigneeId)?.push({ id: task.id, room: room.number, title: task.title })
    }
  }
  return byCleaner
})

function newItem(): ReviewDraft {
  return { kind: 'task', title: '', assignee_id: null }
}

function cleanerOption(cleaner: Cleaner) {
  const count = workloads.value.get(cleaner.id)?.length ?? 0
  return `${cleaner.name} · ${count} open ${count === 1 ? 'task' : 'tasks'}`
}

function open(id: string) {
  activeId.value = id
  items.value = [newItem()]
  error.value = ''
}

async function resolve(id: string, closeOnly = false) {
  error.value = ''
  busy.value = true
  try {
    await api(`/guest/requests/${id}/review`, 'POST', {
      items: closeOnly ? [] : items.value.map((item) => ({
        kind: item.kind,
        title: item.title.trim(),
        assignee_id: item.kind === 'task' ? item.assignee_id : null,
      })),
    })
    activeId.value = null
    emit('changed', closeOnly ? 'Request closed.' : 'Items added to the room.')
  } catch (failure) {
    error.value = messageFrom(failure)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div v-if="!reviews.length" class="content-card empty-state">
    <span class="section-icon"><CircleCheck :size="23" /></span>
    <h2>You're all caught up</h2>
    <p>Guest messages that need staff attention will appear here.</p>
  </div>
  <section v-for="review in reviews" :key="review.id" class="content-card review-card">
    <div class="section-heading">
      <span class="section-icon"><MessageSquareText :size="21" /></span>
      <div><h2>Room {{ review.room }}</h2><p>{{ review.reason }}</p></div>
    </div>
    <blockquote>{{ review.message }}</blockquote>
    <button v-if="activeId !== review.id" class="button secondary" type="button" :disabled="busy" @click="open(review.id)">
      Review request
    </button>
    <form v-else @submit.prevent="resolve(review.id)">
      <template v-if="canAdd">
        <div v-for="(item, index) in items" :key="index" class="review-item">
          <select v-model="item.kind" :aria-label="`Item ${index + 1} type`" :disabled="busy">
            <option value="task">Task</option><option value="note">Note</option>
          </select>
          <input v-model="item.title" :aria-label="`Item ${index + 1} description`"
            placeholder="What should staff do or know?" maxlength="160" required :disabled="busy" />
          <button v-if="items.length > 1" class="icon-button" type="button" :aria-label="`Remove item ${index + 1}`"
            :disabled="busy" @click="items.splice(index, 1)"><X :size="18" /></button>
          <div v-if="item.kind === 'task'" class="review-assignment">
            <label :for="`review-assignee-${index}`">Assign to</label>
            <select :id="`review-assignee-${index}`" v-model="item.assignee_id" :disabled="busy">
              <option :value="null">Unassigned</option>
              <option v-for="cleaner in cleaners" :key="cleaner.id" :value="cleaner.id">{{ cleanerOption(cleaner) }}</option>
            </select>
            <details v-if="item.assignee_id" class="workload-details">
              <summary>View pending tasks</summary>
              <ul v-if="workloads.get(item.assignee_id)?.length">
                <li v-for="pending in workloads.get(item.assignee_id)" :key="pending.id">
                  <strong>Room {{ pending.room }}</strong> · {{ pending.title }}
                </li>
              </ul>
              <p v-else class="muted">No open tasks.</p>
            </details>
          </div>
        </div>
        <button v-if="items.length < 5" class="text-button add-item" type="button" :disabled="busy"
          @click="items.push(newItem())"><Plus :size="15" /> Add another item</button>
      </template>
      <p v-else class="muted">This guest's stay has ended. You can close the request after reviewing the message.</p>
      <p v-if="error" class="error-box" role="alert">{{ error }}</p>
      <div class="form-actions">
        <button class="button secondary" type="button" :disabled="busy" @click="resolve(review.id, true)">
          Close without items
        </button>
        <button v-if="canAdd" class="button primary" type="submit" :disabled="busy || items.some((item) => !item.title.trim())">
          Add to room
        </button>
      </div>
    </form>
  </section>
</template>
