export function formatSentiment(label) {
  const mapping = {
    positive: '正向',
    neutral: '中性',
    negative: '负向',
  }

  return mapping[label] ?? label
}

export function formatSourceMode(mode) {
  const mapping = {
    remote: '远程采样',
  }

  return mapping[mode] ?? mode
}

export function formatDateTime(value) {
  return value ? value.replace('T', ' ') : '暂无'
}

export function formatPercent(value) {
  return `${Math.round((value ?? 0) * 100)}%`
}

export function formatCompactNumber(value) {
  return new Intl.NumberFormat('zh-CN', {
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(value ?? 0)
}

export function formatDateRange(start, end) {
  if (!start && !end) {
    return '日期不限'
  }

  if (start && end) {
    return `${start} - ${end}`
  }

  if (start) {
    return `${start} 起`
  }

  return `截至 ${end}`
}
