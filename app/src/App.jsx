import { useCallback, useEffect, useMemo, useState } from 'react'
import { BrowserRouter, NavLink, Route, Routes } from 'react-router-dom'
import HistoryRunCards from './components/HistoryRunCards'
import {
  clearPlatformAuthSession,
  deletePlatformHistoryRun,
  fetchPlatformAuthStatus,
  fetchPlatformHealth,
  fetchPlatformHistory,
  fetchPlatformReport,
  runPlatformPipeline,
  savePlatformAuthSession,
  verifyPlatformAuthSession,
} from './api'
import DatasetsPage from './pages/DatasetsPage'
import OverviewPage from './pages/OverviewPage'
import PlatformPage from './pages/PlatformPage'
import RunCenterPage from './pages/RunCenterPage'
import { formatDateTime } from './utils/formatters'
import './App.css'

const NAV_ITEMS = [
  { to: '/', label: '总览' },
  { to: '/datasets', label: '内容' },
  { to: '/run-center', label: '设置' },
]

function buildSlug(text) {
  return text
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9\u4e00-\u9fa5]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

function normalizeKeywords(text) {
  return text
    .split(/[，,\s]+/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function buildDefaultSettings(request) {
  return {
    max_posts: request?.max_posts ?? 18,
    max_comments: request?.max_comments ?? 0,
    date_start: request?.date_start ?? '',
    date_end: request?.date_end ?? '',
  }
}

function App() {
  const [report, setReport] = useState(null)
  const [health, setHealth] = useState(null)
  const [authStatus, setAuthStatus] = useState(null)
  const [historyRuns, setHistoryRuns] = useState([])
  const [currentRunId, setCurrentRunId] = useState('')
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [authSaving, setAuthSaving] = useState(false)
  const [deletingRunId, setDeletingRunId] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [quickKeyword, setQuickKeyword] = useState('#沈月向王鹤棣道歉#')
  const [defaultSettings, setDefaultSettings] = useState(buildDefaultSettings())

  const fetchPlatformState = useCallback(async (runId) => {
    const [healthResult, reportResult, authResult, historyResult] = await Promise.all([
      fetchPlatformHealth(),
      fetchPlatformReport(runId),
      fetchPlatformAuthStatus(),
      fetchPlatformHistory(),
    ])

    return { healthResult, reportResult, authResult, historyResult }
  }, [])

  const loadPlatform = useCallback(async (runId) => {
    setLoading(true)
    setError('')
    setNotice('')

    try {
      const { healthResult, reportResult, authResult, historyResult } = await fetchPlatformState(runId)
      setHealth(healthResult)
      setReport(reportResult.report)
      setAuthStatus(authResult)
      setHistoryRuns(historyResult)
      setCurrentRunId(reportResult.report.summary.run_id)
      setQuickKeyword((current) => current || reportResult.report.summary.keywords.join(' '))
      setDefaultSettings((current) => current ?? buildDefaultSettings(reportResult.report.operations.default_request))
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoading(false)
    }
  }, [fetchPlatformState])

  useEffect(() => {
    let active = true

    const initializePlatform = async () => {
      try {
        const { healthResult, reportResult, authResult, historyResult } = await fetchPlatformState()
        if (!active) {
          return
        }

        setHealth(healthResult)
        setReport(reportResult.report)
        setAuthStatus(authResult)
        setHistoryRuns(historyResult)
        setCurrentRunId(reportResult.report.summary.run_id)
        setQuickKeyword((current) => current || reportResult.report.summary.keywords.join(' '))
        setDefaultSettings((current) => current ?? buildDefaultSettings(reportResult.report.operations.default_request))
      } catch (loadError) {
        if (active) {
          setError(loadError.message)
        }
      } finally {
        if (active) {
          setLoading(false)
        }
      }
    }

    void initializePlatform()

    return () => {
      active = false
    }
  }, [fetchPlatformState])

  const handleRun = async (payload) => {
    setRunning(true)
    setError('')
    setNotice('')

    try {
      const result = await runPlatformPipeline(payload)
      await loadPlatform(result.summary.run_id)
      setNotice(result.message)
    } catch (runError) {
      if (runError.detail?.auth) {
        setAuthStatus(runError.detail.auth)
      }
      setError(runError.message)
    } finally {
      setRunning(false)
    }
  }

  const handleQuickRun = async (event) => {
    event.preventDefault()
    if (!defaultSettings) {
      return
    }

    const keywords = normalizeKeywords(quickKeyword)
    if (!keywords.length) {
      return
    }

    const primaryKeyword = keywords[0]
    await handleRun({
      profile_slug: buildSlug(primaryKeyword) || 'analysis-profile',
      profile_title: primaryKeyword,
      description: primaryKeyword,
      keywords,
      source: 'remote',
      max_posts: Number(defaultSettings.max_posts),
      max_comments: Number(defaultSettings.max_comments),
      sleep_min: report?.operations?.default_request?.sleep_min ?? 2.0,
      sleep_max: report?.operations?.default_request?.sleep_max ?? 4.0,
      date_start: defaultSettings.date_start || null,
      date_end: defaultSettings.date_end || null,
    })
  }

  const handleSaveAuth = async (cookieString) => {
    setAuthSaving(true)
    setError('')
    try {
      const status = await savePlatformAuthSession(cookieString)
      setAuthStatus(status)
    } catch (authError) {
      setError(authError.message)
    } finally {
      setAuthSaving(false)
    }
  }

  const handleVerifyAuth = async () => {
    setAuthSaving(true)
    setError('')
    try {
      const status = await verifyPlatformAuthSession()
      setAuthStatus(status)
    } catch (authError) {
      setError(authError.message)
    } finally {
      setAuthSaving(false)
    }
  }

  const handleClearAuth = async () => {
    setAuthSaving(true)
    setError('')
    try {
      const status = await clearPlatformAuthSession()
      setAuthStatus(status)
    } catch (authError) {
      setError(authError.message)
    } finally {
      setAuthSaving(false)
    }
  }

  const handleSelectRun = async (runId) => {
    if (!runId || runId === currentRunId) {
      return
    }
    await loadPlatform(runId)
  }

  const handleDefaultSettingChange = (name, value) => {
    setDefaultSettings((current) => ({
      ...(current ?? buildDefaultSettings(report?.operations?.default_request)),
      [name]: value,
    }))
  }

  const handleDeleteRun = async (runId) => {
    setDeletingRunId(runId)
    setError('')

    try {
      const result = await deletePlatformHistoryRun(runId)
      setHistoryRuns(result.recent_runs)

      if (runId === currentRunId) {
        if (result.fallback_run_id) {
          await loadPlatform(result.fallback_run_id)
        } else {
          setReport(null)
          setCurrentRunId('')
        }
      }
    } catch (deleteError) {
      setError(deleteError.message)
    } finally {
      setDeletingRunId('')
    }
  }

  const statusText = authStatus?.configured ? '远程采样已就绪' : '远程采样需先认证'
  const latestRunId = historyRuns[0]?.id ?? ''
  const viewingHistory = useMemo(
    () => Boolean(currentRunId && latestRunId && currentRunId !== latestRunId),
    [currentRunId, latestRunId],
  )

  return (
    <BrowserRouter>
      <div className="app-shell app-layout">
        <aside className="sidebar-shell">
          <div className="brand-block">
            <span className="brand-pill">Opinion Intelligence</span>
            <h1>舆论分析平台</h1>
            <p>聚焦热度、情绪和高互动内容。</p>
          </div>

          <section className="sidebar-panel">
            <div className="sidebar-panel-title">
              <strong>快速分析</strong>
              <span className={`header-chip ${authStatus?.configured ? 'ok' : 'warn'}`}>{statusText}</span>
            </div>
            <form className="sidebar-form" onSubmit={handleQuickRun}>
              <input
                value={quickKeyword}
                onChange={(event) => setQuickKeyword(event.target.value)}
                placeholder="输入话题关键词"
              />
              <div className="sidebar-action-row">
                <details className="mini-options">
                  <summary>更多</summary>
                  <div className="mini-options-panel">
                    <label>
                      <span>爬取数量</span>
                      <input
                        type="number"
                        value={defaultSettings?.max_posts ?? ''}
                        onChange={(event) => handleDefaultSettingChange('max_posts', event.target.value)}
                      />
                    </label>
                    <label>
                      <span>每条帖子评论数</span>
                      <input
                        type="number"
                        value={defaultSettings?.max_comments ?? ''}
                        onChange={(event) => handleDefaultSettingChange('max_comments', event.target.value)}
                      />
                    </label>
                    <label>
                      <span>开始日期</span>
                      <input
                        type="date"
                        value={defaultSettings?.date_start ?? ''}
                        onChange={(event) => handleDefaultSettingChange('date_start', event.target.value)}
                      />
                    </label>
                    <label>
                      <span>结束日期</span>
                      <input
                        type="date"
                        value={defaultSettings?.date_end ?? ''}
                        onChange={(event) => handleDefaultSettingChange('date_end', event.target.value)}
                      />
                    </label>
                    <p className="mini-options-hint">抓取数量是帖子总数；评论数量按每条帖子计算。-1 不限制，0 不爬取；日期留空表示不限。抓取始终单线程顺序执行，过大的帖子目标会按安全页数自动收敛。</p>
                  </div>
                </details>
                <button type="submit" disabled={!defaultSettings || loading || running || Boolean(deletingRunId)}>
                  {running ? '分析中...' : '开始分析'}
                </button>
              </div>
            </form>
          </section>

          <section className="sidebar-panel sidebar-history-panel">
            <div className="sidebar-panel-title">
              <strong>历史分析</strong>
              {viewingHistory ? (
                <button type="button" className="text-button" onClick={() => loadPlatform()} disabled={loading || running}>
                  最新
                </button>
              ) : null}
            </div>
            <HistoryRunCards
              runs={historyRuns}
              activeRunId={currentRunId}
              onSelectRun={handleSelectRun}
              onDeleteRun={handleDeleteRun}
              deletingRunId={deletingRunId}
              compact
            />
          </section>
        </aside>

        <main className="workspace-shell">
          <header className="workspace-header">
            <div className="workspace-title">
              <h2>{report ? `${formatDateTime(report.summary.generated_at)} 发起分析` : '暂无分析结果'}</h2>
              <p>{report?.summary?.keywords?.join(' / ') ?? '请在左侧发起新的分析'}</p>
            </div>

            <nav className="tab-nav">
              {NAV_ITEMS.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === '/'}
                  className={({ isActive }) => `tab-link ${isActive ? 'active' : ''}`}
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
          </header>

          <div className="main-shell">
            {error ? <div className="banner error-banner">{error}</div> : null}
            {!error && notice ? <div className="banner">{notice}</div> : null}
            {viewingHistory ? <div className="banner">当前正在查看历史分析结果，可随时回到最新分析。</div> : null}
            {loading ? <div className="banner">正在加载当前分析结果...</div> : null}

            {report ? (
              <Routes>
                <Route path="/" element={<OverviewPage report={report} health={health} />} />
                <Route path="/datasets" element={<DatasetsPage report={report} />} />
                <Route
                  path="/run-center"
                  element={
                    <RunCenterPage
                      defaultSettings={defaultSettings}
                      authStatus={authStatus}
                      authSaving={authSaving}
                      onDefaultSettingChange={handleDefaultSettingChange}
                      onSaveAuth={handleSaveAuth}
                      onVerifyAuth={handleVerifyAuth}
                      onClearAuth={handleClearAuth}
                    />
                  }
                />
                <Route path="/platform" element={<PlatformPage report={report} health={health} authStatus={authStatus} />} />
              </Routes>
            ) : !loading ? (
              <div className="empty-state workspace-empty-state">当前没有可查看的分析结果，请在左侧重新发起分析。</div>
            ) : null}
          </div>
        </main>
      </div>
    </BrowserRouter>
  )
}

export default App
