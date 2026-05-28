import DistributionChart from '../components/DistributionChart'
import WordCloud from '../components/WordCloud'
import {
  formatCompactNumber,
  formatDateRange,
  formatDateTime,
  formatPercent,
  formatSentiment,
  formatSourceMode,
} from '../utils/formatters'

function DatasetsPage({ report }) {
  const authorDistribution = report.dashboard.author_distribution ?? {
    total_authors: 0,
    max_posts_per_author: 0,
    buckets: [],
  }
  const postKeywords = report.dashboard.post_keyword_stats ?? report.dashboard.keyword_stats ?? []
  const commentInsights = report.dashboard.comment_insights ?? {
    total: 0,
    sentiment_breakdown: [],
    keyword_stats: [],
  }
  const commentSentiments = commentInsights.sentiment_breakdown ?? []
  const commentKeywords = commentInsights.keyword_stats ?? []
  const dominantComment = commentSentiments.reduce(
    (best, item) => (item.count > best.count ? item : best),
    { label: 'neutral', count: 0, share: 0 },
  )
  const negativeCommentShare = commentSentiments.find((item) => item.label === 'negative')?.share ?? 0
  const commentSamples = report.dashboard.sample_comments ?? []

  return (
    <div className="page-content">
      <section className="two-column-grid">
        <section className="panel content-panel-large">
          <div className="section-heading">
            <h3>内容样本</h3>
            <span className="section-note">{report.summary.post_count} 条内容</span>
          </div>

          <div className="content-feed">
            {report.dashboard.top_posts.map((post) => (
              <article key={post.id} className="content-card">
                <div className="content-card-top">
                  <div>
                    <strong>{post.author}</strong>
                    <p>{post.keyword}</p>
                  </div>
                  <span>{formatDateTime(post.created_at)}</span>
                </div>
                <p className="content-body">{post.content}</p>
                <div className="signal-metrics">
                  <span>{formatSentiment(post.sentiment_label)}</span>
                  <span>互动 {formatCompactNumber(post.engagement)}</span>
                  <span>点赞 {formatCompactNumber(post.likes)}</span>
                  <span>评论 {formatCompactNumber(post.public_comment_count)}</span>
                </div>
              </article>
            ))}
          </div>
        </section>

        <div className="content-side-column">
          <div className="word-cloud-stack">
            <section className="panel">
              <div className="section-heading">
                <h3>正文词云</h3>
                <span className="section-note">仅帖子正文</span>
              </div>
              <WordCloud items={postKeywords} />
            </section>

            <section className="panel">
              <div className="section-heading">
                <h3>评论词云</h3>
                <span className="section-note">仅评论样本</span>
              </div>
              <WordCloud items={commentKeywords} />
            </section>
          </div>

          <section className="panel">
            <div className="section-heading">
              <h3>主题拆分</h3>
            </div>
            <div className="topic-list">
              {report.datasets.topic_breakdown.map((item) => (
                <article key={item.keyword} className="topic-card compact">
                  <div className="topic-line">
                    <strong>{item.keyword}</strong>
                    <span>{item.posts} 条</span>
                  </div>
                  <div className="signal-metrics">
                    <span>互动 {formatCompactNumber(item.engagement)}</span>
                    <span>情绪分 {item.avg_sentiment_score}</span>
                  </div>
                </article>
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
              <span>负向占比 {formatPercent(negativeCommentShare)}</span>
            </div>
            {commentKeywords.length ? (
              <ul className="bullet-list">
                {commentKeywords.slice(0, 6).map((item) => (
                  <li key={item.word}>
                    {item.word} · {item.count}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="section-note">暂无评论关键词</p>
            )}
          </section>

          <section className="panel">
            <div className="section-heading">
              <h3>评论样本</h3>
            </div>
            {commentSamples.length ? (
              <div className="comment-list">
                  {commentSamples.map((comment) => (
                  <article key={comment.id} className="content-card">
                    <div className="content-card-top">
                      <div>
                        <strong>{comment.author}</strong>
                        <p>{formatDateTime(comment.created_at)}</p>
                      </div>
                      <span>{formatSentiment(comment.sentiment_label)}</span>
                    </div>
                    <p className="content-body">{comment.content}</p>
                  </article>
                ))}
              </div>
            ) : (
              <div className="empty-state">暂无可展示的评论样本。</div>
            )}
          </section>

          <section className="panel">
            <div className="section-heading">
              <h3>批次信息</h3>
            </div>
            <div className="meta-stack">
              <span>{formatSourceMode(report.summary.source_mode)}</span>
              <span>{formatDateTime(report.summary.generated_at)}</span>
              <span>{formatDateRange(report.summary.date_range.start, report.summary.date_range.end)}</span>
            </div>
          </section>
        </div>
      </section>

      <DistributionChart distribution={authorDistribution} />
    </div>
  )
}

export default DatasetsPage
