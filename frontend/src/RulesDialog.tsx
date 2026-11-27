import { X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, errorMessage, priorities, priorityLabels, type Rules } from './api'

function ruleRows(rules: Rules): [string, string | number][] {
  return [
    ['Сильная срочность', rules.urgency.urgent.points],
    ['Умеренная срочность', rules.urgency.soon.points],
    ['Отложенность', rules.urgency.deferred.points],
    ['Отрицание срочности', rules.negated_urgency.points],
    ['Категория важности', `+${rules.importance.points_per_category}, до ${rules.importance.max_categories} категорий`],
    ['Просроченный дедлайн', rules.deadline.overdue],
    ['Дедлайн сегодня', rules.deadline.today],
    ['Дедлайн через 1–3 дня', rules.deadline.within_three_days],
    ['Дедлайн через 4–7 дней', rules.deadline.within_week],
    ['Дедлайн позже чем через неделю', rules.deadline.later],
    ['Восклицания, CAPS, усиление', Object.values(rules.style).map((points) => `+${points}`).join(' / ')],
    ['Короткая бытовая задача', rules.short_household.points],
  ]
}

export default function RulesDialog({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [rules, setRules] = useState<Rules>()
  const [error, setError] = useState('')

  useEffect(() => {
    const element = dialog.current
    const controller = new AbortController()
    element?.showModal()
    api.rules(controller.signal).then(setRules).catch((failure: unknown) => {
      if (!controller.signal.aborted) setError(errorMessage(failure))
    })
    return () => {
      controller.abort()
      element?.close()
    }
  }, [])

  return (
    <dialog ref={dialog} className="modal" aria-labelledby="rules-title"
      onCancel={(event) => { event.preventDefault(); onClose() }}>
      <div className="modal-header">
        <h2 id="rules-title">Правила приоритета</h2>
        <button type="button" className="icon-button" aria-label="Закрыть" onClick={onClose}><X size={20} /></button>
      </div>
      {error && <p className="error-banner" role="alert">{error}</p>}
      {!rules && !error && <p role="status">Загружаем правила…</p>}
      {rules && (
        <>
          <div className="rule-thresholds">
            {priorities.map((priority) => (
              <span className={`priority-pill ${priority}`} key={priority}>
                {priorityLabels[priority]} {rules.thresholds[priority] === null
                  ? `< ${rules.thresholds.medium}`
                  : `≥ ${rules.thresholds[priority]}`}
              </span>
            ))}
          </div>
          <table className="rule-table">
            <thead><tr><th scope="col">Сигнал</th><th scope="col">Баллы</th></tr></thead>
            <tbody>
              {ruleRows(rules).map(([label, value]) => (
                <tr key={label}><td>{label}</td><td>{typeof value === 'number' && value > 0 ? `+${value}` : value}</td></tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </dialog>
  )
}
