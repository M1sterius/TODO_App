import { CalendarClock, Check, ChevronDown, Hand, Pencil, RefreshCw, Trash2, WandSparkles } from 'lucide-react'
import { useState } from 'react'
import { priorityLabels, type Signal, type Task } from './api'

const deadlineFormat = new Intl.DateTimeFormat('ru', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

const ruleLabels: Record<string, string> = {
  urgent: 'Сильная срочность',
  soon: 'Умеренная срочность',
  deferred: 'Можно отложить',
  negated_urgency: 'Отрицание срочности',
  importance_education: 'Учёба',
  importance_finance: 'Финансы',
  importance_health: 'Здоровье',
  importance_work: 'Работа',
  importance_deadline: 'Упоминание дедлайна',
  deadline_overdue: 'Дедлайн просрочен',
  deadline_today: 'Дедлайн сегодня',
  deadline_within_three_days: 'Дедлайн через 1–3 дня',
  deadline_within_week: 'Дедлайн через 4–7 дней',
  deadline_later: 'Дедлайн больше чем через неделю',
  exclamations: 'Восклицания',
  caps: 'Заглавные буквы',
  repetition: 'Усиление или повтор',
  short_household: 'Короткая бытовая задача',
}

function signalLabel(signal: Signal): string {
  const label = ruleLabels[signal.rule] ?? signal.rule
  if (signal.rule.startsWith('deadline_')) return label
  return `${label} · «${signal.detail}»`
}

interface Props {
  task: Task
  pending: boolean
  onToggle: () => void
  onEdit: () => void
  onDelete: () => void
  onRecalculate: () => void
}

export default function TaskRow({ task, pending, onToggle, onEdit, onDelete, onRecalculate }: Props) {
  const [expanded, setExpanded] = useState(false)
  const deadline = task.effective_deadline ? new Date(task.effective_deadline) : null
  const overdue = deadline !== null && deadline.getTime() < Date.now() && !task.done

  return (
    <li className={`task-row${task.done ? ' done' : ''}`} aria-busy={pending}>
      <div className="task-main">
        <label className="task-check">
          <input type="checkbox" checked={task.done} onChange={onToggle} disabled={pending}
            aria-label={task.done ? `Вернуть в работу: ${task.title}` : `Выполнить: ${task.title}`} />
          <span><Check size={15} strokeWidth={3} /></span>
        </label>
        <div className="task-content">
          <h3>{task.title}</h3>
          {task.description && <p className="task-description">{task.description}</p>}
          <div className="task-meta">
            {deadline && (
              <span className={`deadline${overdue ? ' overdue' : ''}`}>
                <CalendarClock size={14} />
                <time dateTime={task.effective_deadline ?? undefined} title={deadline.toLocaleString('ru')}>
                  {deadlineFormat.format(deadline)}
                </time>
                {!task.deadline && <span className="inferred">из текста</span>}
              </span>
            )}
            <button
              type="button"
              className="explain-button"
              disabled={task.id < 0}
              aria-expanded={expanded}
              aria-controls={`explanation-${task.id}`}
              onClick={() => setExpanded(!expanded)}
            >
              {task.priority_source === 'auto' ? <WandSparkles size={14} /> : <Hand size={14} />}
              Почему такой приоритет?
              <ChevronDown size={14} className={expanded ? 'turned' : ''} />
            </button>
          </div>
        </div>
        <div className="task-right">
          {pending ? <span className="pending-label">Сохранение…</span> : (
            <span className={`priority-pill ${task.priority}`}>
              <span className="priority-dot" />
              {priorityLabels[task.priority]}
            </span>
          )}
          <div className="row-actions">
            <button type="button" className="icon-button" aria-label={`Редактировать: ${task.title}`}
              title="Редактировать" disabled={pending} onClick={onEdit}><Pencil size={16} /></button>
            <button type="button" className="icon-button danger" aria-label={`Удалить: ${task.title}`}
              title="Удалить" disabled={pending} onClick={onDelete}><Trash2 size={16} /></button>
          </div>
        </div>
      </div>
      {expanded && (
        <div className="explanation" id={`explanation-${task.id}`}>
          <div className="explanation-header">
            <strong>{task.priority_source === 'manual' ? 'Приоритет задан вручную' : 'Расчёт приоритета'}</strong>
            <button type="button" className="small-button" disabled={pending} onClick={onRecalculate}>
              <RefreshCw size={14} /> Пересчитать
            </button>
          </div>
          {task.priority_explanation.length > 0 ? (
            <ul>
              {task.priority_explanation.map((signal) => (
                <li key={signal.rule}>
                  <span>{signalLabel(signal)}</span>
                  <span className={`points${signal.points < 0 ? ' negative' : ''}`}>
                    {signal.points > 0 ? '+' : ''}{signal.points}
                  </span>
                </li>
              ))}
            </ul>
          ) : <p>Правила не сработали.</p>}
          <div className="explanation-total">
            <span>{task.priority_source === 'manual' ? 'Автоматический балл' : 'Итог'} <strong>{task.score}</strong></span>
            <span>{priorityLabels[task.priority]}</span>
          </div>
        </div>
      )}
    </li>
  )
}
