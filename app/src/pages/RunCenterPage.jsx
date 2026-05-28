import { useState } from 'react'

function RunCenterPage({
  defaultSettings,
  authStatus,
  authSaving,
  onDefaultSettingChange,
  onSaveAuth,
  onVerifyAuth,
  onClearAuth,
}) {
  const [cookieInput, setCookieInput] = useState('')

  return (
    <div className="page-content">
      <section className="panel">
        <div className="section-heading">
          <h3>默认值设定</h3>
        </div>
        <div className="settings-grid">
          <label>
            <span>默认爬取数量</span>
            <input
              type="number"
              value={defaultSettings?.max_posts ?? ''}
              onChange={(event) => onDefaultSettingChange('max_posts', event.target.value)}
            />
          </label>
          <label>
            <span>默认每条帖子评论数</span>
            <input
              type="number"
              value={defaultSettings?.max_comments ?? ''}
              onChange={(event) => onDefaultSettingChange('max_comments', event.target.value)}
            />
          </label>
          <label>
            <span>默认开始日期</span>
            <input
              type="date"
              value={defaultSettings?.date_start ?? ''}
              onChange={(event) => onDefaultSettingChange('date_start', event.target.value)}
            />
          </label>
          <label>
            <span>默认结束日期</span>
            <input
              type="date"
              value={defaultSettings?.date_end ?? ''}
              onChange={(event) => onDefaultSettingChange('date_end', event.target.value)}
            />
          </label>
        </div>
        <p className="settings-hint">这些默认值会直接用于左侧快速分析。抓取数量是帖子总数；评论数量按每条帖子计算。-1 不限制，0 不爬取；日期留空表示不限。</p>
      </section>

      <section className="panel">
        <div className="section-heading">
          <h3>远程认证</h3>
          <span className={`status-tag ${authStatus?.configured ? 'api' : 'local'}`}>
            {authStatus?.configured ? '已就绪' : '未配置'}
          </span>
        </div>
        <p className="details-description">{authStatus?.message ?? '尚未获取认证状态。'}</p>
        <div className="auth-summary">
          <span>认证状态：{authStatus?.configured ? '已保存 Cookie' : '未保存 Cookie'}</span>
          <span>最近校验：{authStatus?.last_verified_at ?? '尚未校验'}</span>
        </div>

        <div className="action-row">
          <a className="link-button" href={authStatus?.login_url} target="_blank" rel="noreferrer">
            打开微博登录页
          </a>
          <button type="button" className="secondary-button" onClick={onVerifyAuth} disabled={authSaving}>
            {authSaving ? '处理中...' : '校验当前认证'}
          </button>
          <button type="button" className="ghost-button" onClick={onClearAuth} disabled={authSaving}>
            清空认证
          </button>
        </div>

        <details className="details-panel inline">
          <summary>更新 Cookie</summary>
          <div className="details-content">
            <label className="full-width">
              <span>粘贴浏览器中的微博 Cookie</span>
              <textarea
                rows="5"
                value={cookieInput}
                onChange={(event) => setCookieInput(event.target.value)}
                placeholder="仅在需要更新认证时使用"
              />
            </label>

            <div className="form-actions">
              <button
                type="button"
                onClick={() => onSaveAuth(cookieInput)}
                disabled={authSaving || !cookieInput.trim()}
              >
                {authSaving ? '保存中...' : '保存并校验认证'}
              </button>
            </div>
          </div>
        </details>
      </section>
    </div>
  )
}

export default RunCenterPage
