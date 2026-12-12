<script setup lang="ts">
import {
  ArrowUpRight, BedDouble, BookOpen, CalendarClock, CalendarDays, CircleAlert, CircleCheck, Copy,
  DoorOpen, LayoutGrid, ListFilter, MessageSquareText, RefreshCw, Search, Sparkles, X,
} from '@lucide/vue'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import GuestView from './components/GuestView.vue'
import ReviewQueue from './components/ReviewQueue.vue'
import RoomCard from './components/RoomCard.vue'
import RoomDetails from './components/RoomDetails.vue'
import { api, boardLink, messageFrom } from './api'
import type { Board, RoomStatus, RoomUpdate } from './types'

const isGuest = location.pathname.replace(/\/$/, '') === '/guest'
const staffLink = boardLink('/')
const guestLink = boardLink('/guest')
const guideLink = boardLink('/docs')
const sections = [
  { key: 'board', label: 'Housekeeping', icon: LayoutGrid },
  { key: 'review', label: 'Needs review', icon: MessageSquareText },
] as const
const groups = [
  { id: 'occupied', label: 'Occupied', icon: DoorOpen },
  { id: 'dirty', label: 'Dirty', icon: Sparkles },
  { id: 'ready', label: 'Ready', icon: CircleCheck },
] as const
type Section = (typeof sections)[number]['key']

const section = ref<Section>('board')
const board = ref<Board | null>(null)
const loading = ref(false)
const loadError = ref('')
const actionError = ref('')
const notice = ref('')
const busy = ref(false)
const query = ref('')
const arrivalsOnly = ref(false)
const roomStatus = ref<'all' | RoomStatus>('all')
const selectedRoom = ref<string | null>(null)
const roomDetails = ref<InstanceType<typeof RoomDetails> | null>(null)
let refreshSequence = 0
const room = computed(() => board.value?.rooms.find((item) => item.number === selectedRoom.value))
const reviewCountsByRoom = computed(() => {
  const counts = new Map<string, number>()
  const activeStays = new Map(board.value?.rooms.filter((room) => room.status === 'occupied')
    .map((room) => [room.number, room.stay_id]))
  for (const review of board.value?.reviews ?? []) {
    if (activeStays.get(review.room) !== review.stay_id) continue
    counts.set(review.room, (counts.get(review.room) ?? 0) + 1)
  }
  return counts
})
const cleanerById = computed(() => new Map(board.value?.cleaners.map((cleaner) => [cleaner.id, cleaner])))
const counts = computed(() => ({
  occupied: board.value?.rooms.filter((item) => item.status === 'occupied').length ?? 0,
  dirty: board.value?.rooms.filter((item) => item.status === 'dirty').length ?? 0,
  ready: board.value?.rooms.filter((item) => item.status === 'ready').length ?? 0,
  arrivals: board.value?.rooms.filter((item) => item.arrives_today).length ?? 0,
}))
const visibleRooms = computed(() => {
  const filter = query.value.trim().toLowerCase()
  return (board.value?.rooms ?? []).filter((item) => {
    const assignee = item.cleaner_id ? cleanerById.value.get(item.cleaner_id)?.name ?? '' : ''
    return (!arrivalsOnly.value || item.arrives_today) &&
      `${item.number} ${item.category} ${assignee}`.toLowerCase().includes(filter)
  })
})
const displayedGroups = computed(() => groups.filter((group) => roomStatus.value === 'all' || group.id === roomStatus.value))
const hotelDate = computed(() => board.value && new Intl.DateTimeFormat('en', {
  weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC',
}).format(new Date(`${board.value.hotel_date}T12:00:00Z`)))
const pageTitle = computed(() => ({
  board: 'Housekeeping board',
  review: 'Needs review',
})[section.value])

function showSection(next: Section) {
  const changed = section.value !== next
  section.value = next
  notice.value = ''
  if (changed) window.scrollTo(0, 0)
  if (next === 'review') void refresh()
}

async function refresh(force = false) {
  if (loading.value && !force) return
  const sequence = ++refreshSequence
  loading.value = true
  loadError.value = ''
  try {
    const updated = await api<Board>('/board')
    if (sequence === refreshSequence) board.value = updated
  } catch (failure) {
    if (sequence === refreshSequence) loadError.value = messageFrom(failure)
  } finally {
    if (sequence === refreshSequence) loading.value = false
  }
}

function openRoom(number: string) {
  actionError.value = ''
  notice.value = ''
  selectedRoom.value = number
}

function updateRoom({ room: changedRoom, task }: RoomUpdate) {
  const currentBoard = board.value
  if (!currentBoard) return
  const index = currentBoard.rooms.findIndex((item) => item.number === changedRoom.number)
  const previous = currentBoard.rooms[index]
  if (!previous) return

  const tasks = previous.tasks.filter((item) => item.id !== task?.id)
  if (task) tasks.push(task)
  const hasActiveStay = changedRoom.status === 'occupied' && changedRoom.stay_id !== null
  currentBoard.rooms[index] = {
    ...changedRoom,
    arrives_today: changedRoom.arrival_date === currentBoard.hotel_date,
    tasks: tasks.filter((item) => item.kind === 'cleaning'
      ? item.id === changedRoom.cleaning_task_id
      : hasActiveStay && item.stay_id === changedRoom.stay_id),
  }
  currentBoard.rooms.sort((left, right) =>
    Number(right.arrives_today) - Number(left.arrives_today) || left.number.localeCompare(right.number),
  )
}

async function action(path: string, method: string, message: string, body?: unknown): Promise<boolean> {
  if (busy.value || loading.value) return false
  actionError.value = ''
  notice.value = ''
  busy.value = true
  try {
    const update = await api<RoomUpdate | undefined>(`${path}?return_room=true`, method, body)
    if (update) updateRoom(update)
    else await refresh(true)
    notice.value = message
    return true
  } catch (failure) {
    actionError.value = messageFrom(failure)
    return false
  } finally {
    busy.value = false
  }
}

async function transitionRoom(path: string, message: string, body?: unknown) {
  const dialog = roomDetails.value
  const saved = await action(path, 'POST', message, body)
  if (saved && dialog === roomDetails.value) dialog?.close()
}

function assign(cleanerId: string | null) {
  if (room.value) void action(`/rooms/${room.value.number}/cleaner`, 'PATCH', 'Cleaner assignment updated.', { cleaner_id: cleanerId })
}

function checkin() {
  const currentRoom = room.value
  if (currentRoom?.status !== 'ready') return
  void transitionRoom(`/rooms/${currentRoom.number}/checkin`, `Guest checked in. Room ${currentRoom.number} is occupied.`, {
    request_id: crypto.randomUUID(),
    previous_stay_id: currentRoom.stay_id,
  })
}

function checkout() {
  const currentRoom = room.value
  if (!currentRoom?.stay_id) return
  void transitionRoom(`/rooms/${currentRoom.number}/checkout`, `Guest checked out. Room ${currentRoom.number} is awaiting cleaning.`, {
    stay_id: currentRoom.stay_id,
  })
}

function complete(id: string) {
  const currentRoom = room.value
  if (id === currentRoom?.cleaning_task_id) {
    void transitionRoom(`/tasks/${id}/complete`, `Room ${currentRoom.number} was marked clean and is ready.`)
  } else {
    void action(`/tasks/${id}/complete`, 'POST', 'Guest task completed.')
  }
}

function reviewed(message: string) {
  notice.value = message
  void refresh(true)
}

async function copyBoardLink() {
  try {
    await navigator.clipboard.writeText(new URL(staffLink, location.origin).href)
    notice.value = 'Board link copied.'
  } catch {
    notice.value = 'Copy the board link from your browser’s address bar.'
  }
}

function refreshOnFocus() {
  if (!busy.value) void refresh()
}

onMounted(() => {
  if (!isGuest) {
    void refresh()
    window.addEventListener('focus', refreshOnFocus)
  }
})
onUnmounted(() => window.removeEventListener('focus', refreshOnFocus))
</script>

<template>
  <GuestView v-if="isGuest" />
  <div v-else class="workspace">
    <a class="skip-link" href="#main">Skip to workspace</a>
    <aside class="sidebar">
      <a :href="staffLink" class="brand">
        <span class="brand-icon"><BedDouble :size="21" :stroke-width="1.75" /></span>
        <span>Roomline</span>
      </a>
      <nav aria-label="Staff workspace" class="staff-nav">
        <button v-for="item in sections" :key="item.key" type="button" class="nav-item"
          :class="{ 'nav-active': section === item.key }"
          :aria-current="section === item.key ? 'page' : undefined"
          @click="showSection(item.key)"
        >
          <component :is="item.icon" :size="18" :stroke-width="1.7" />
          <span>{{ item.label }}</span>
          <span v-if="item.key === 'review' && board?.reviews.length" class="nav-count">{{ board.reviews.length }}</span>
        </button>
      </nav>
      <div class="property-label">
        <span class="property-icon"><BedDouble :size="17" /></span>
        <span><strong>The Linden Hotel</strong><small>Demo property</small></span>
      </div>
    </aside>

    <div class="workspace-content">
      <header class="topbar">
        <div class="topbar-date"><CalendarDays :size="17" /><span>{{ hotelDate ?? 'Hotel local date' }}</span></div>
        <div class="topbar-actions">
          <button class="icon-button" type="button" aria-label="Refresh board" :disabled="loading || busy" @click="refresh()">
            <RefreshCw :size="17" :class="{ spinning: loading }" />
          </button>
          <button class="icon-button" type="button" aria-label="Copy board link" title="Copy board link" @click="copyBoardLink">
            <Copy :size="16" />
          </button>
          <a :href="guideLink" class="icon-button" aria-label="Assignment guide" title="Assignment guide"><BookOpen :size="17" /></a>
          <a :href="guestLink" class="button secondary guest-link">Guest view <ArrowUpRight :size="16" /></a>
        </div>
      </header>
      <main id="main" class="page">
        <header class="page-header">
          <h1>{{ pageTitle }}</h1>
          <p v-if="section === 'board'" class="page-description">Track room readiness, cleaning assignments and guest requests.</p>
          <p v-else class="page-description">Review guest messages that need a staff decision.</p>
        </header>

        <div v-if="loadError" class="error-box load-error" role="alert">
          <CircleAlert :size="19" /><span>{{ loadError }}</span>
          <button type="button" class="text-button" @click="refresh()">Retry</button>
        </div>
        <p v-if="actionError && !room" class="error-box load-error" role="alert"><CircleAlert :size="17" /> {{ actionError }}</p>
        <div v-if="notice && !room" class="success-box board-notice">
          <CircleCheck :size="17" /><span role="status">{{ notice }}</span>
          <button class="icon-button" type="button" aria-label="Dismiss notice" @click="notice = ''"><X :size="17" /></button>
        </div>

        <template v-if="section === 'board'">
          <div v-if="!board && loading" class="loading-state" role="status"><RefreshCw :size="19" class="spinning" /> Loading rooms…</div>
          <template v-if="board">
            <div class="summary" aria-label="Room status summary">
              <div v-for="group in groups" :key="group.id" class="summary-card" :class="group.id">
                <span class="stat-icon"><component :is="group.icon" :size="19" :stroke-width="1.7" /></span>
                <div><span>{{ group.label }}</span><strong>{{ counts[group.id] }}</strong></div>
              </div>
              <button class="summary-card arrivals" type="button" :aria-pressed="arrivalsOnly" @click="arrivalsOnly = !arrivalsOnly; roomStatus = 'all'">
                <span class="stat-icon"><CalendarClock :size="19" :stroke-width="1.7" /></span>
                <span class="summary-value"><span>Arrivals today</span><strong>{{ counts.arrivals }}</strong></span>
              </button>
            </div>
            <div class="board-tools">
              <label class="search-box"><Search :size="18" /><input v-model="query" type="search" aria-label="Find a room" placeholder="Find a room…" /></label>
              <button class="button secondary filter-button" :class="{ 'active-filter': arrivalsOnly }" type="button"
                :aria-pressed="arrivalsOnly" @click="arrivalsOnly = !arrivalsOnly; roomStatus = 'all'">
                <ListFilter :size="17" /> Arrivals only
              </button>
              <span class="board-count">{{ visibleRooms.length }} {{ visibleRooms.length === 1 ? 'room' : 'rooms' }}</span>
            </div>
            <div class="status-filter" aria-label="Filter rooms by status">
              <button type="button" class="button secondary" :aria-pressed="roomStatus === 'all'" @click="roomStatus = 'all'">All</button>
              <button v-for="group in groups" :key="group.id" type="button" class="button secondary"
                :aria-pressed="roomStatus === group.id" @click="roomStatus = group.id">{{ group.label }}</button>
            </div>
            <div v-if="!visibleRooms.length" class="content-card empty-state">
              <span class="section-icon"><Search :size="22" /></span>
              <h2>No matching rooms</h2><p>Try another search or clear the filters.</p>
              <button type="button" class="button secondary" @click="query = ''; arrivalsOnly = false; roomStatus = 'all'">Clear filters</button>
            </div>
            <div v-else class="lanes">
              <section v-for="group in displayedGroups" :key="group.id" class="lane" :class="group.id" :aria-label="group.label">
                <header class="lane-heading">
                  <component :is="group.icon" :size="18" aria-hidden="true" />
                  <h2>{{ group.label }}</h2>
                  <span class="lane-count">{{ visibleRooms.filter((item) => item.status === group.id).length }}</span>
                </header>
                <RoomCard v-for="item in visibleRooms.filter((entry) => entry.status === group.id)" :key="item.number"
                  :room="item" :cleaner="item.cleaner_id ? cleanerById.get(item.cleaner_id) : undefined"
                  :review-count="reviewCountsByRoom.get(item.number) ?? 0" @open="openRoom(item.number)" />
                <p v-if="!visibleRooms.some((item) => item.status === group.id)" class="lane-empty">No {{ group.label.toLowerCase() }} rooms</p>
              </section>
            </div>
          </template>
        </template>
        <template v-else>
          <ReviewQueue v-if="board" :reviews="board.reviews" :rooms="board.rooms" :cleaners="board.cleaners" @changed="reviewed" />
          <div v-else-if="loading" class="loading-state" role="status">Loading guest requests…</div>
        </template>
      </main>
    </div>
    <RoomDetails v-if="room && board" ref="roomDetails" :key="room.number" :room="room" :cleaners="board.cleaners"
      :busy="busy || loading" :saving="busy" :review-count="reviewCountsByRoom.get(room.number) ?? 0" :success="notice"
      :error="actionError || (notice ? '' : loadError)"
      @close="selectedRoom = null" @review="showSection('review')"
      @assign="assign" @checkin="checkin" @checkout="checkout" @complete="complete" />
  </div>
</template>
