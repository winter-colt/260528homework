function DistributionChart({ distribution }) {
  const buckets = distribution?.buckets ?? []
  const maxCount = Math.max(...buckets.map((item) => item.author_count), 1)

  if (!buckets.length) {
    return <div className="empty-state">当前没有可展示的发帖量分布。</div>
  }

  return (
    <section className="panel">
      <div className="section-heading">
        <div>
          <h3>发帖量分布</h3>
          <p>按作者发帖次数区间统计，观察讨论是否由少数高频账号主导。</p>
        </div>
      </div>

      <div className="metric-meta distribution-summary">
        <span>独立作者 {distribution.total_authors} 位</span>
        <span>单个作者最高发帖 {distribution.max_posts_per_author} 次</span>
      </div>

      <div className="distribution-list">
        {buckets.map((item) => (
          <div key={item.label} className="distribution-row">
            <div className="distribution-label">
              <strong>{item.label}</strong>
              <span>{item.author_count} 位作者</span>
            </div>
            <div className="distribution-bar-shell">
              <div
                className="distribution-bar-fill"
                style={{ width: `${Math.max((item.author_count / maxCount) * 100, item.author_count ? 10 : 0)}%` }}
              />
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}

export default DistributionChart
