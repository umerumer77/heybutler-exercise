<script setup lang="ts">
import {
  BedDouble, CalendarClock, Check, CircleAlert, CircleCheck, ClipboardList, DoorOpen, LogIn, MessageSquareText, StickyNote, X,
} from '@lucide/vue'
import { computed, onMounted, ref, watch } from 'vue'
import type { Cleaner, Room } from '../types'

const props = defineProps<{
  room: Room
  cleaners: Cleaner[]
  busy: boolean
  saving: boolean
  reviewCount: number
  success: string
  error: string
}>()
const emit = defineEmits<{
  close: []
  review: []
  assign: [id: string | null]
  checkin: []
  checkout: []
  complete: [id: string]
}>()
const dialog = ref<HTMLDialogElement | null>(null)
const cleanerId = ref(props.room.cleaner_id ?? '')
const cleaningTask = computed(() => props.room.tasks.find((item) => item.id === props.room.cleaning_task_id))
const guestItems = computed(() => props.room.tasks.filter((item) => item.kind !== 'cleaning'))
onMounted(() => dialog.value?.showModal())
watch(() => props.busy, (isBusy) => {
  if (!isBusy) cleanerId.value = props.room.cleaner_id ?? ''
})

function assign(event: Event) {
  const select = event.currentTarget as HTMLSelectElement
  emit('assign', select.value || null)
}

function close() {
  dialog.value?.close()
}

function closeOnBackdrop(event: MouseEvent) {
  const box = dialog.value
  if (!box || event.target !== box) return
  const { left, right, top, bottom } = box.getBoundingClientRect()
  if (event.clientX < left || event.clientX >= right || event.clientY < top || event.clientY >= bottom) close()
}

function review() {
  close()
  emit('review')
}

defineExpose({ close })
</script>

<template>
  <dialog ref="dialog" class="room-dialog" aria-labelledby="room-title" @click="closeOnBackdrop" @close="emit('close')">
    <div class="room-dialog-header">
      <div class="room-icon"><BedDouble :size="22" /></div>
      <button class="icon-button" type="button" aria-label="Close room" @click="close"><X :size="21" /></button>
    </div>
    <header class="room-dialog-title">
      <div>
        <h2 id="room-title">Room {{ room.number }}</h2>
        <p>{{ room.category }} · Floor {{ room.floor }}</p>
      </div>
      <span class="status-badge" :class="room.status"><i />{{ room.status }}</span>
    </header>
    <div v-if="room.arrives_today" class="arrival-notice"><CalendarClock :size="17" /> A guest is arriving today.</div>
    <p v-if="error" class="error-box room-feedback" role="alert"><CircleAlert :size="18" /> {{ error }}</p>
    <p v-else-if="saving" class="room-feedback saving-box" role="status">Saving room changes…</p>
    <p v-else-if="success" class="success-box room-feedback" role="status"><CircleCheck :size="18" /> {{ success }}</p>

    <section class="room-dialog-section">
      <h3>Housekeeping</h3>
      <label for="cleaner">Assigned cleaner</label>
      <form @submit.prevent>
        <select id="cleaner" v-model="cleanerId" :disabled="busy" @change="assign">
          <option value="">Unassigned</option>
          <option v-for="cleaner in cleaners" :key="cleaner.id" :value="cleaner.id">{{ cleaner.name }}</option>
        </select>
      </form>
      <div v-if="cleaningTask" class="detail-item">
        <ClipboardList :size="18" />
        <span>{{ cleaningTask.title }}</span>
        <span v-if="cleaningTask.status === 'completed'" class="done-text"><Check :size="15" /> Done</span>
      </div>
    </section>

    <section v-if="room.status === 'occupied'" class="room-dialog-section">
      <h3>Guest tasks and notes</h3>
      <div v-if="reviewCount" class="room-review">
        <MessageSquareText :size="18" />
        <span>{{ reviewCount }} {{ reviewCount === 1 ? 'guest request needs' : 'guest requests need' }} review</span>
        <button class="text-button" type="button" @click="review">Open review queue</button>
      </div>
      <p v-if="!guestItems.length" class="muted">No guest tasks or notes for this stay.</p>
      <div v-for="item in guestItems" :key="item.id" class="detail-item">
        <StickyNote v-if="item.kind === 'note'" :size="17" />
        <ClipboardList v-else :size="17" />
        <span>
          {{ item.title }}
          <small v-if="item.kind === 'task'" class="task-assignee">
            {{ cleaners.find((cleaner) => cleaner.id === item.assignee_id)?.name ?? 'Unassigned' }}
          </small>
        </span>
        <button
          v-if="item.kind === 'task' && item.status === 'open'"
          class="text-button"
          type="button"
          :disabled="busy"
          @click="emit('complete', item.id)"
        >Complete</button>
        <span v-else-if="item.status === 'completed'" class="done-text"><Check :size="15" /> Done</span>
      </div>
    </section>

    <div class="room-dialog-footer">
      <button
        v-if="room.status === 'occupied'"
        class="button primary"
        type="button"
        :disabled="busy"
        @click="emit('checkout')"
      ><DoorOpen :size="18" /> Check out guest</button>
      <button
        v-if="room.status === 'dirty' && cleaningTask?.status === 'open'"
        class="button primary"
        type="button"
        :disabled="busy"
        @click="emit('complete', cleaningTask.id)"
      ><Check :size="18" /> Mark cleaned</button>
      <button
        v-if="room.status === 'ready'"
        class="button primary"
        type="button"
        :disabled="busy"
        @click="emit('checkin')"
      ><LogIn :size="18" /> Check in guest</button>
    </div>
  </dialog>
</template>
