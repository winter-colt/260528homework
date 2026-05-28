function PlatformPage({ report, health, authStatus }) {
  return (
    <div className="page-content">
      <section className="two-column-grid">
        <section className="panel">
          <div className="section-heading">
            <h3>平台信息</h3>
          </div>
          <div className="meta-stack">
            <span>{report.platform.name}</span>
            <span>{report.platform.version}</span>
            <span>{report.platform.storage_backend}</span>
            <span>{report.platform.storage_location}</span>
          </div>
        </section>

        <section className="panel">
          <div className="section-heading">
            <h3>当前状态</h3>
          </div>
          <div className="meta-stack">
            <span>后端：{health ? health.status : '未连接'}</span>
            <span>认证：{authStatus?.configured ? '已配置' : '未配置'}</span>
            <span>默认主题：{report.active_profile.title}</span>
          </div>
        </section>
      </section>

      <section className="two-column-grid">
        <section className="panel">
          <div className="section-heading">
            <h3>平台说明</h3>
          </div>
          <ul className="bullet-list">
            {report.operations.platform_notes.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>

        <section className="panel">
          <div className="section-heading">
            <h3>采样边界</h3>
          </div>
          <ul className="bullet-list">
            {report.operations.risk_controls.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      </section>
    </div>
  )
}

export default PlatformPage
