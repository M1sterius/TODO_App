export const priorities = ['critical', 'high', 'medium', 'low'] as const
export type Priority = (typeof priorities)[number]
export type PrioritySource = 'auto' | 'manual'
export type Sort = 'score' | 'deadline' | 'created_at'

export const priorityLabels: Record<Priority, string> = {
  critical: 'Критический',
  high: 'Высокий',
  medium: 'Средний',
  low: 'Низкий',
}

export interface Signal {
  rule: string
  points: number
  detail: string
}

export interface Task {
  id: number
  title: string
  description: string | null
  created_at: string
  deadline: string | null
  effective_deadline: string | null
  done: boolean
  priority: Priority
  priority_source: PrioritySource
  priority_explanation: Signal[]
  score: number
}

export interface TaskDraft {
  title: string
  description: string | null
  deadline: string | null
  priority_source: PrioritySource
  priority: Priority | null
}

export interface Rules {
  urgency: Record<'urgent' | 'soon' | 'deferred', { points: number; words: string[] }>
  negated_urgency: { points: number }
  importance: { points_per_category: number; max_categories: number }
  deadline: Record<'overdue' | 'today' | 'within_three_days' | 'within_week' | 'later', number>
  style: Record<'exclamations' | 'caps' | 'repetition', number>
  short_household: { points: number }
  thresholds: Record<Priority, number | null>
}

const apiBase = import.meta.env.VITE_API_URL?.replace(/\/$/, '') ?? ''

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${apiBase}/api${path}`, {
      ...options,
      headers: options.body ? { 'Content-Type': 'application/json' } : undefined,
    })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new Error('Не удалось подключиться к серверу.')
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail: unknown = body?.detail
    const fallback = `Сервер вернул ошибку (${response.status}).`
    if (typeof detail === 'string') throw new Error(detail)
    if (Array.isArray(detail)) {
      const message = detail.map((item) => item.msg).filter(Boolean).join(' ')
      if (message) throw new Error(message)
    }
    throw new Error(fallback)
  }

  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  list: (signal?: AbortSignal) => request<Task[]>('/tasks', { signal }),
  create: (draft: TaskDraft) => request<Task>('/tasks', { method: 'POST', body: JSON.stringify(draft) }),
  update: (id: number, patch: Partial<TaskDraft> & { done?: boolean }) =>
    request<Task>(`/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  remove: (id: number) => request<void>(`/tasks/${id}`, { method: 'DELETE' }),
  recalculate: (id: number) => request<Task>(`/tasks/${id}/recalculate`, { method: 'POST' }),
  rules: (signal?: AbortSignal) => request<Rules>('/priority/rules', { signal }),
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Произошла ошибка. Попробуйте ещё раз.'
}
