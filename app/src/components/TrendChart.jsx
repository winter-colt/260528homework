function TrendChart({ trends }) {
  const width = 760
  const height = 280
  const padding = 42
  const maxPosts = Math.max(...trends.map((item) => item.posts), 1)

  const points = trends.map((item, index) => {
    const x =
      trends.length === 1
        ? width / 2
        : padding + (index * (width - padding * 2)) / (trends.length - 1)
    const y = height - padding - (item.posts / maxPosts) * (height - padding * 2)
    return { ...item, x, y }
  })

  return (
    <section className="panel">
      <div className="section-heading">
        <div>
          <h3>热度趋势</h3>
          <p>按时间看讨论量变化，帮助判断热度是在升高、平稳还是回落。</p>
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} className="trend-chart" role="img" aria-label="热度趋势图">
        <line x1={padding} y1={height - padding} x2={width - padding} y2={height - padding} />
        <line x1={padding} y1={padding} x2={padding} y2={height - padding} />
        <polyline points={points.map((item) => `${item.x},${item.y}`).join(' ')} />
        {points.map((item) => (
          <g key={item.date}>
            <circle cx={item.x} cy={item.y} r="5" />
            <text x={item.x} y={height - 12} textAnchor="middle">
              {item.date.slice(5)}
            </text>
            <text x={item.x} y={item.y - 12} textAnchor="middle" className="chart-value">
              {item.posts}
            </text>
          </g>
        ))}
      </svg>
      <div className="chart-legend">
        {points.map((item) => (
          <div key={item.date} className="chart-legend-item">
            <strong>{item.date.slice(5)}</strong>
            <span>{item.posts} 条</span>
          </div>
        ))}
      </div>
    </section>
  )
}

export default TrendChart
