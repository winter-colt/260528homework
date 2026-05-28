import { useEffect, useState } from 'react'
import { formatDateTime, formatSourceMode } from '../utils/formatters'

function HistoryRunCards({ runs, activeRunId, onSelectRun, onDeleteRun, deletingRunId = '', compact = false }) {
  const [contextMenu, setContextMenu] = useState(null)

  useEffect(() => {
    if (!contextMenu) {
      return undefined
    }

    const closeMenu = () => setContextMenu(null)
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        closeMenu()
      }
    }

    window.addEventListener('click', closeMenu)
    window.addEventListener('scroll', closeMenu, true)
    window.addEventListener('resize', closeMenu)
    window.addEventListener('keydown', handleKeyDown)

    return () => {
      window.removeEventListener('click', closeMenu)
      window.removeEventListener('scroll', closeMenu, true)
      window.removeEventListener('resize', closeMenu)
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [contextMenu])

  const handleDeleteClick = () => {
    if (!contextMenu || !onDeleteRun || deletingRunId) {
      return
    }

    const target = contextMenu
    setContextMenu(null)
    if (window.confirm(`确定删除 ${target.label} 这条历史分析吗？`)) {
      void onDeleteRun(target.runId)
    }
  }

  if (!runs.length) {
    return <div className="empty-state">当前还没有历史分析结果。</div>
  }

  return (
    <div className="history-list-shell">
      <div className={compact ? 'history-list' : 'history-grid'}>
        {runs.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`history-card ${compact ? 'compact' : ''} ${item.id === activeRunId ? 'active' : ''} ${deletingRunId === item.id ? 'deleting' : ''}`}
            onClick={() => {
              setContextMenu(null)
              onSelectRun(item.id)
            }}
            onContextMenu={(event) => {
              event.preventDefault()
              if (!onDeleteRun || deletingRunId) {
                return
              }

              const menuWidth = 144
              const menuHeight = 52
              setContextMenu({
                runId: item.id,
                label: formatDateTime(item.created_at),
                x: Math.min(event.clientX, window.innerWidth - menuWidth - 12),
                y: Math.min(event.clientY, window.innerHeight - menuHeight - 12),
              })
            }}
            aria-busy={deletingRunId === item.id}
          >
            <div className="history-card-top">
              <strong>{formatDateTime(item.created_at)}</strong>
            </div>
            <p>{item.keywords.join(' / ')}</p>
            <div className="history-card-meta">
              <span>{formatSourceMode(item.source_mode)}</span>
              <span>{item.post_count} 条</span>
            </div>
          </button>
        ))}
      </div>

      {contextMenu ? (
        <div
          className="history-context-menu"
          style={{ left: `${contextMenu.x}px`, top: `${contextMenu.y}px` }}
          onClick={(event) => event.stopPropagation()}
        >
          <button type="button" className="history-context-menu-button danger" onClick={handleDeleteClick}>
            删除
          </button>
        </div>
      ) : null}
    </div>
  )
}

export default HistoryRunCards
