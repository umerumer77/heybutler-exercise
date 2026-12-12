const storageKey = 'roomline.board.v1'
const boardIdPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i
let activeBoardId: string | undefined

function normalizeBoardId(value: string | null): string | undefined {
  return value && boardIdPattern.test(value) ? value.toLowerCase() : undefined
}

function boardId(): string {
  if (activeBoardId) return activeBoardId
  const url = new URL(location.href)
  const requestedBoard = normalizeBoardId(url.searchParams.get('board'))
  if (requestedBoard) {
    activeBoardId = requestedBoard
    return requestedBoard
  }

  let existingBoard: string | undefined
  try {
    existingBoard = normalizeBoardId(localStorage.getItem(storageKey))
  } catch {
    // The URL can identify this demo board when browser storage is unavailable.
  }
  const id = existingBoard ?? crypto.randomUUID()
  if (!existingBoard) {
    try {
      localStorage.setItem(storageKey, id)
    } catch {
      // Keep the board accessible through its URL.
    }
  }
  url.searchParams.set('board', id)
  history.replaceState(history.state, '', url)
  activeBoardId = id
  return activeBoardId
}

export function boardLink(path: '/' | '/guest' | '/docs'): string {
  return `${path}?board=${boardId()}`
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  try {
    const headers = new Headers({ 'X-Board-ID': boardId() })
    if (body !== undefined) headers.set('Content-Type', 'application/json')
    const response = await fetch(`/api${path}`, {
      method,
      headers,
      signal: AbortSignal.timeout(25_000),
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: 'no-store',
    })
    if (!response.ok) {
      const payload = await response.json().catch(() => null)
      const detail = payload && typeof payload.detail === 'string' ? payload.detail : null
      throw new Error(detail || 'The server could not complete the request. Try again.')
    }
    if (response.status === 204) return undefined as T
    return await response.json() as T
  } catch (error) {
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new Error('The connection took too long. Please try again.')
    }
    if (error instanceof TypeError) throw new Error('Could not connect to Roomline. Please try again.')
    throw error
  }
}

export function messageFrom(error: unknown): string {
  return error instanceof Error ? error.message : 'Something went wrong. Try again.'
}
