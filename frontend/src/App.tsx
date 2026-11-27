import {
  AlertCircle, ArrowDownWideNarrow, CalendarDays, ChevronDown, Circle, CircleCheck,
  ClipboardList, Filter, Layers3, ListTodo, LoaderCircle, Plus, RefreshCw, SlidersHorizontal,
} from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  api, errorMessage, priorities, priorityLabels, type Priority, type Sort, type Task, type TaskDraft,
} from './api'
import RulesDialog from './RulesDialog'
import TaskEditor from './TaskEditor'
import TaskRow from './TaskRow'

const views = [
  { id: 'all', label: 'Все задачи', icon: ListTodo },
  { id: 'active', label: 'В работе', icon: Circle },
  { id: 'done', label: 'Выполненные', icon: CircleCheck },
] as const

type View = (typeof views)[number]['id']
type PriorityFilter = Priority | 'all'

const dateFormat = new Intl.DateTimeFormat('ru', { day: 'numeric', month: 'long', weekday: 'long' })

function visibleTasks(tasks: Task[], view: View) {
  if (view === 'all') return tasks
  return tasks.filter((task) => task.done === (view === 'done'))
}

function sortTasks(tasks: Task[], sort: Sort) {
  return [...tasks].sort((a, b) => {
    // Keep newly created tasks visible while their server score is being calculated.
    if (a.id < 0 || b.id < 0) return a.id - b.id
    if (sort === 'score' && a.score !== b.score) return b.score - a.score
    if (sort === 'deadline') {
      const aDeadline = a.effective_deadline ? Date.parse(a.effective_deadline) : Infinity
      const bDeadline = b.effective_deadline ? Date.parse(b.effective_deadline) : Infinity
      if (aDeadline !== bDeadline) return aDeadline - bDeadline
    }
    return Date.parse(b.created_at) - Date.parse(a.created_at) || b.id - a.id
  })
}

export default function App() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [view, setView] = useState<View>('all')
  const [priority, setPriority] = useState<PriorityFilter>('all')
  const [sort, setSort] = useState<Sort>('score')
  const [editor, setEditor] = useState<{ task: Task | null }>()
  const [rulesOpen, setRulesOpen] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState('')
  const [pending, setPending] = useState<Set<number>>(new Set())
  const nextTemporaryId = useRef(-1)

  const loadTasks = useCallback(async (signal?: AbortSignal) => {
    setLoading(true)
    setError('')
    try {
      setTasks(await api.list(signal))
      setLoaded(true)
    } catch (failure) {
      if (!signal?.aborted) setError(errorMessage(failure))
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void loadTasks(controller.signal)
    return () => controller.abort()
  }, [loadTasks])

  function markPending(id: number, busy: boolean) {
    setPending((current) => {
      const next = new Set(current)
      if (busy) next.add(id)
      else next.delete(id)
      return next
    })
  }

  function replaceTask(id: number, replacement: Task | null) {
    setTasks((current) => current.flatMap((task) => {
      if (task.id !== id) return [task]
      return replacement ? [replacement] : []
    }))
  }

  async function mutateTask(task: Task, optimistic: Task, request: () => Promise<Task>) {
    markPending(task.id, true)
    replaceTask(task.id, optimistic)
    try {
      replaceTask(task.id, await request())
    } catch (failure) {
      replaceTask(task.id, task)
      throw failure
    } finally {
      markPending(task.id, false)
    }
  }

  async function saveTask(draft: TaskDraft) {
    const existing = editor?.task
    if (existing) {
      await mutateTask(existing, {
        ...existing,
        ...draft,
        priority: draft.priority ?? existing.priority,
        effective_deadline: draft.deadline ?? (existing.deadline ? null : existing.effective_deadline),
      }, () => api.update(existing.id, draft))
      return
    }

    const id = nextTemporaryId.current--
    const placeholder: Task = {
      ...draft,
      id,
      created_at: new Date().toISOString(),
      effective_deadline: draft.deadline,
      done: false,
      priority: draft.priority ?? 'low',
      score: 0,
      priority_explanation: [],
    }
    setPriority('all')
    if (view === 'done') setView('active')
    markPending(id, true)
    setTasks((current) => [...current, placeholder])
    try {
      replaceTask(id, await api.create(draft))
    } catch (failure) {
      replaceTask(id, null)
      throw failure
    } finally {
      markPending(id, false)
    }
  }

  async function removeTask(task: Task) {
    setError('')
    markPending(task.id, true)
    replaceTask(task.id, null)
    try {
      await api.remove(task.id)
    } catch (failure) {
      setTasks((current) => [...current, task])
      setError(errorMessage(failure))
    } finally {
      markPending(task.id, false)
    }
  }

  function runRowMutation(action: Promise<void>) {
    setError('')
    void action.catch((failure: unknown) => setError(errorMessage(failure)))
  }

  const scoped = visibleTasks(tasks, view)
  const filtered = sortTasks(scoped.filter((task) => priority === 'all' || task.priority === priority), sort)
  const activeCount = tasks.filter((task) => !task.done).length
  const viewCounts = { all: tasks.length, active: activeCount, done: tasks.length - activeCount }
  const heading = views.find((item) => item.id === view)?.label

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon"><Layers3 size={23} strokeWidth={2.3} /></div>
          <span>Приоритеты</span>
        </div>
        <nav className="sidebar-nav" aria-label="Разделы задач">
          {views.map(({ id, label, icon: Icon }) => (
            <button type="button" key={id} className={`nav-button${id === view ? ' selected' : ''}`}
              aria-pressed={id === view} onClick={() => setView(id)}>
              <Icon size={18} />
              <span>{label}</span>
              {loaded && <span className="nav-count">{viewCounts[id]}</span>}
            </button>
          ))}
        </nav>
        <button type="button" className="nav-button rules-button" onClick={() => setRulesOpen(true)}>
          <SlidersHorizontal size={18} /> Правила приоритета
        </button>
      </aside>

      <main className="main">
        <div className="workspace">
          <header className="page-header">
            <div>
              <div className="today"><CalendarDays size={15} /> {dateFormat.format(new Date())}</div>
              <h1>{heading}</h1>
            </div>
            <button type="button" className="button primary new-task" disabled={loading || !loaded}
              onClick={() => setEditor({ task: null })}>
              <Plus size={19} /> Новая задача
            </button>
          </header>

          <div className="priority-grid" role="group" aria-label="Фильтр по приоритету">
            {priorities.map((level) => (
              <button type="button" className={`priority-card ${level}${priority === level ? ' selected' : ''}`}
                key={level} aria-pressed={priority === level}
                onClick={() => setPriority(priority === level ? 'all' : level)}>
                <span className="card-indicator"><span className="priority-dot" /></span>
                <span className="card-content">
                  <span className="card-label">{priorityLabels[level]}</span>
                  <strong>{loaded ? scoped.filter((task) => task.priority === level && task.id > 0).length : '–'}</strong>
                </span>
              </button>
            ))}
          </div>

          <section className="task-panel" aria-labelledby="tasks-heading">
            <header className="panel-header">
              <div className="panel-title">
                <h2 id="tasks-heading">Список задач</h2>
                {loaded && <span className="result-count" aria-live="polite">{filtered.length}</span>}
              </div>
              <div className="toolbar">
                <label className="select-wrap">
                  <Filter size={15} />
                  <select aria-label="Приоритет" value={priority}
                    onChange={(event) => setPriority(event.target.value as PriorityFilter)}>
                    <option value="all">Все приоритеты</option>
                    {priorities.map((level) => <option key={level} value={level}>{priorityLabels[level]}</option>)}
                  </select>
                  <ChevronDown size={13} />
                </label>
                <label className="select-wrap">
                  <ArrowDownWideNarrow size={15} />
                  <select aria-label="Сортировка" value={sort} onChange={(event) => setSort(event.target.value as Sort)}>
                    <option value="score">По баллам</option>
                    <option value="deadline">По дедлайну</option>
                    <option value="created_at">По дате создания</option>
                  </select>
                  <ChevronDown size={13} />
                </label>
                <button type="button" className="icon-button refresh" aria-label="Обновить список" title="Обновить список"
                  disabled={loading || pending.size > 0} onClick={() => void loadTasks()}>
                  <RefreshCw size={16} className={loading ? 'spinning' : undefined} />
                </button>
              </div>
            </header>
            {error && (
              <div className="panel-error">
                <div className="error-banner" role="alert"><AlertCircle size={17} /> {error}</div>
              </div>
            )}
            {!loaded && loading && (
              <div className="empty-state" role="status"><LoaderCircle className="spinning" size={25} /> Загружаем задачи…</div>
            )}
            {!loaded && !loading && (
              <div className="empty-state">
                <button type="button" className="button secondary" onClick={() => void loadTasks()}>Повторить загрузку</button>
              </div>
            )}
            {loaded && (filtered.length ? (
              <ul className="task-list" aria-busy={loading}>
                {filtered.map((task) => (
                  <TaskRow key={task.id} task={task} pending={pending.has(task.id) || loading}
                    onToggle={() => runRowMutation(mutateTask(task, { ...task, done: !task.done },
                      () => api.update(task.id, { done: !task.done })))}
                    onEdit={() => setEditor({ task })}
                    onDelete={() => void removeTask(task)}
                    onRecalculate={() => runRowMutation(mutateTask(task, task, () => api.recalculate(task.id)))} />
                ))}
              </ul>
            ) : (
              <div className="empty-state">
                <div className="empty-icon"><ClipboardList size={27} /></div>
                <h3>{priority !== 'all' ? 'Задач с таким приоритетом нет' : 'Здесь пока нет задач'}</h3>
                {priority !== 'all' ? (
                  <button type="button" className="button secondary" onClick={() => setPriority('all')}>Сбросить фильтр</button>
                ) : view !== 'done' && (
                  <button type="button" className="button secondary" disabled={loading}
                    onClick={() => setEditor({ task: null })}>Добавить задачу</button>
                )}
              </div>
            ))}
          </section>
        </div>
      </main>
      {editor && <TaskEditor task={editor.task} onClose={() => setEditor(undefined)} onSave={saveTask} />}
      {rulesOpen && <RulesDialog onClose={() => setRulesOpen(false)} />}
    </div>
  )
}
