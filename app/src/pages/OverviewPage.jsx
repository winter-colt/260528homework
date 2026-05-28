import TrendChart from '../components/TrendChart'
import WordCloud from '../components/WordCloud'
import { formatCompactNumber, formatDateTime, formatPercent, formatSentiment, formatSourceMode } from '../utils/formatters'

function OverviewPage({ report, health }) {
  const topPost = report.dashboard.top_posts[0]
  const engagement = report.dashboard.engagement_breakdown ?? {
    likes: 0,
    reposts: 0,
    comments: 0,
    total: 0,
    like_share: 0,
    repost_share: 0,
    comment_share: 0,
  }
  const engagementItems = [
    { label: '点赞', value: engagement.likes, share: engagement.like_share, tone: 'likes' },
    { label: '转发', value: engagement.reposts, share: engagement.repost_share, tone: 'reposts' },
    { label: '评论', value: engagement.comments, share: engagement.comment_share, tone: 'comments' },
  ]
  const commentInsights = report.dashboard.comment_insights ?? {
    total: 0,
    sentiment_breakdown: [],
    keyword_stats: [],
  }
  const fullCloudKeywords = report.dashboard.keyword_stats ?? []
  const commentSentiments = commentInsights.sentiment_breakdown ?? []
  const dominantComment = commentSentiments.reduce(
    (best, item) => (item.count > best.count ? item : best),
    { label: 'neutral', count: 0, share: 0 },
  )

  return (
    <div className="page-content">
      <section className="summary-strip">
        <article className="summary-card">
          <span>热度</span>
          <strong>{report.dashboard.insight_cards[0]?.value ?? '暂无'}</strong>
          <p>{formatCompactNumber(report.summary.total_engagement)} 总互动</p>
        </article>
        <article className="summary-card">
          <span>样本量</span>
          <strong>{report.summary.post_count}</strong>
          <p>{report.summary.keywords.join(' / ')}</p>
        </article>
        <article className="summary-card">
          <span>主导情绪</span>
          <strong>{formatSentiment(report.dashboard.sentiment_breakdown[0]?.label ?? 'neutral')}</strong>
          <p>{formatPercent(report.dashboard.sentiment_breakdown[0]?.share ?? 0)}</p>
        </article>
        <article className="summary-card">
          <span>来源</span>
          <strong>{formatSourceMode(report.summary.source_mode)}</strong>
          <p>{health ? formatDateTime(report.summary.generated_at) : '本地回退中'}</p>
        </article>
      </section>

      <section className="insight-grid compact">
        {report.dashboard.insight_cards.map((item) => (
          <article key={item.title} className={`insight-card tone-${item.tone}`}>
            <span>{item.title}</span>
            <strong>{item.value}</strong>
            <p>{item.detail}</p>
          </article>
        ))}
      </section>

      <section className="two-column-grid">
        <TrendChart trends={report.dashboard.trends} />

        <section className="panel">
          <div className="section-heading">
            <h3>情绪结构</h3>
            <span className="section-note">{formatDateTime(report.summary.generated_at)}</span>
          </div>

          <div className="sentiment-list">
            {report.dashboard.sentiment_breakdown.map((item) => (
              <div key={item.label} className="sentiment-row">
                <div className="sentiment-meta">
                  <div>
                    <strong>{formatSentiment(item.label)}</strong>
                    <p>{item.count} 条表达</p>
                  </div>
                  <span>{formatPercent(item.share)}</span>
                </div>
                <div className="sentiment-bar">
                  <div className={`sentiment-fill ${item.label}`} style={{ width: `${Math.max(10, item.share * 100)}%` }} />
                </div>
              </div>
            ))}
          </div>
        </section>
      </section>

      <section className="two-column-grid">
        <section className="panel">
          <div className="section-heading">
            <h3>互动结构</h3>
            <span className="section-note">{formatCompactNumber(engagement.total)} 总互动</span>
          </div>
          <div className="metric-list">
            {engagementItems.map((item) => (
              <div key={item.label} className="metric-row">
                <div className="metric-meta">
                  <div>
                    <strong>{item.label}</strong>
                    <p>{formatCompactNumber(item.value)} 次</p>
                  </div>
                  <span>{formatPercent(item.share)}</span>
                </div>
                <div className="metric-bar">
                  <div
                    className={`metric-fill ${item.tone}`}
                    style={{ width: `${Math.max(10, item.share * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="panel">
          <div className="section-heading">
            <h3>评论洞察</h3>
          </div>
          <div className="meta-stack">
            <span>样本评论 {formatCompactNumber(commentInsights.total)} 条</span>
            <span>覆盖帖子 {formatCompactNumber(report.summary.sampled_comment_post_count ?? 0)} 条</span>
            <span>主导情绪 {formatSentiment(dominantComment.label)}</span>
            <span>占比 {formatPercent(dominantComment.share)}</span>
          </div>
          {commentInsights.keyword_stats?.length ? (
            <ul className="bullet-list">
              {commentInsights.keyword_stats.slice(0, 4).map((item) => (
                <li key={item.word}>
                  {item.word} · {item.count}
                </li>
              ))}
            </ul>
          ) : (
            <p className="section-note">暂无评论关键词</p>
          )}
        </section>
      </section>

      <section className="two-column-grid">
        <section className="panel">
          <div className="section-heading">
            <h3>结论</h3>
          </div>
          <div className="takeaway-grid">
            {report.dashboard.user_takeaways.map((item) => (
              <article key={item.title} className="takeaway-card">
                <strong>{item.title}</strong>
                <p>{item.detail}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="panel">
          <div className="section-heading">
            <h3>全量词云</h3>
            <span className="section-note">帖子正文 + 评论样本</span>
          </div>
          <WordCloud items={fullCloudKeywords} />
        </section>
      </section>

      <section className="two-column-grid">
        <section className="panel">
          <div className="section-heading">
            <h3>关键判断</h3>
          </div>
          <ul className="bullet-list">
            {report.dashboard.highlights.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>

        <section className="panel">
          <div className="section-heading">
            <h3>高互动内容</h3>
          </div>
          {topPost ? (
            <article className="focus-card">
              <div className="focus-card-top">
                <strong>{topPost.author}</strong>
                <span>{topPost.keyword}</span>
              </div>
              <p>{topPost.content}</p>
              <div className="signal-metrics">
                <span>互动量 {formatCompactNumber(topPost.engagement)}</span>
                <span>点赞 {formatCompactNumber(topPost.likes)}</span>
                <span>转发 {formatCompactNumber(topPost.reposts)}</span>
                <span>{formatSentiment(topPost.sentiment_label)}</span>
                <span>{formatDateTime(topPost.created_at)}</span>
              </div>
            </article>
          ) : (
            <div className="empty-state">当前还没有可展示的高互动样本。</div>
          )}
        </section>
      </section>
    </div>
  )
}

export default OverviewPage
