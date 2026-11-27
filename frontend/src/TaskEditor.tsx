import { CalendarDays, Hand, WandSparkles, X } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { errorMessage, priorities, priorityLabels, type Priority, type PrioritySource, type Task, type TaskDraft } from './api'

function asLocalInput(value: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}

interface Props {
  task: Task | null
  onClose: () => void
  onSave: (draft: TaskDraft) => Promise<void>
}

export default function TaskEditor({ task, onClose, onSave }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [title, setTitle] = useState(task?.title ?? '')
  const [description, setDescription] = useState(task?.description ?? '')
  const [deadline, setDeadline] = useState(asLocalInput(task?.deadline ?? null))
  const [source, setSource] = useState<PrioritySource>(task?.priority_source ?? 'auto')
  const [priority, setPriority] = useState<Priority>(task?.priority ?? 'medium')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!title.trim()) {
      setError('Введите название задачи.')
      return
    }
    setError('')
    setSaving(true)
    try {
      const unchangedDeadline = task && deadline === asLocalInput(task.deadline)
      await onSave({
        title: title.trim(),
        description: description.trim() || null,
        deadline: unchangedDeadline ? task.deadline : deadline ? new Date(deadline).toISOString() : null,
        priority_source: source,
        priority: source === 'manual' ? priority : null,
      })
      onClose()
    } catch (failure) {
      setError(errorMessage(failure))
      setSaving(false)
    }
  }

  return (
    <dialog
      ref={dialog}
      className="modal"
      aria-labelledby="editor-title"
      onCancel={(event) => {
        event.preventDefault()
        if (!saving) onClose()
      }}
    >
      <div className="modal-header">
        <h2 id="editor-title">{task ? 'Редактировать задачу' : 'Новая задача'}</h2>
        <button type="button" className="icon-button" aria-label="Закрыть" onClick={onClose} disabled={saving}>
          <X size={20} />
        </button>
      </div>
      <form onSubmit={submit}>
        <fieldset className="editor-fields" disabled={saving}>
          <label>
            Название
            <input required autoFocus maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)}
              placeholder="Например, срочно отправить отчёт" />
          </label>
          <label>
            Описание <span className="field-optional">необязательно</span>
            <textarea rows={3} maxLength={5000} value={description} onChange={(event) => setDescription(event.target.value)}
              placeholder="Добавьте детали задачи" />
          </label>
          <label>
            <span className="field-label"><CalendarDays size={15} /> Дедлайн</span>
            <input type="datetime-local" value={deadline} onChange={(event) => setDeadline(event.target.value)} />
            <span className="field-hint">Если поле пустое, приложение попробует найти дедлайн в тексте задачи.</span>
          </label>
          <div>
            <span className="field-label" id="priority-mode-label">Приоритет</span>
            <div className="mode-switch" role="group" aria-labelledby="priority-mode-label">
              <button type="button" aria-pressed={source === 'auto'} onClick={() => setSource('auto')}>
                <WandSparkles size={15} /> Авто
              </button>
              <button type="button" aria-pressed={source === 'manual'} onClick={() => setSource('manual')}>
                <Hand size={15} /> Вручную
              </button>
            </div>
            {source === 'manual' && (
              <select aria-label="Ручной приоритет" value={priority}
                onChange={(event) => setPriority(event.target.value as Priority)}>
                {priorities.map((value) => <option key={value} value={value}>{priorityLabels[value]}</option>)}
              </select>
            )}
          </div>
        </fieldset>
        {error && <p className="error-banner" role="alert">{error}</p>}
        <div className="modal-actions">
          <button type="button" className="button secondary" onClick={onClose} disabled={saving}>Отмена</button>
          <button type="submit" className="button primary" disabled={saving}>
            {saving ? 'Сохранение…' : task ? 'Сохранить' : 'Добавить задачу'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
