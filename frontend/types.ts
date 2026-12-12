export type RoomStatus = 'occupied' | 'dirty' | 'ready'
export type RequestStatus = 'processing' | 'converted' | 'needs_review' | 'reviewed'

export interface Cleaner {
  id: string
  name: string
  initials: string
}

export interface Task {
  id: string
  kind: 'cleaning' | 'task' | 'note'
  title: string
  status: 'open' | 'completed' | 'cancelled'
  stay_id: string | null
  assignee_id: string | null
}

export interface Room {
  number: string
  floor: number
  category: string
  status: RoomStatus
  stay_id: string | null
  arrival_date: string | null
  arrives_today: boolean
  cleaner_id: string | null
  cleaning_task_id: string | null
  tasks: Task[]
}

export interface RoomUpdate {
  room: Omit<Room, 'arrives_today' | 'tasks'>
  task: Task | null
}

export interface Review {
  id: string
  room: string
  message: string
  reason: string | null
  created_at: string
  stay_id: string
}

export interface Board {
  hotel_date: string
  hotel_timezone: string
  rooms: Room[]
  cleaners: Cleaner[]
  reviews: Review[]
}

export interface GuestRoom {
  number: string
  category: string
}

export interface GuestReceipt {
  id: string
  status: RequestStatus
  created_items: number
}

