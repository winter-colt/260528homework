import { useEffect, useMemo, useRef } from 'react'
import renderWordCloud from 'wordcloud'

const CLOUD_HEIGHT = 236
const LOW_WEIGHT_COLORS = ['#8e8e93', '#7dd3fc', '#93c5fd', '#a7f3d0']
const MID_WEIGHT_COLORS = ['#64d2ff', '#0a84ff', '#5e5ce6', '#30d158']
const HIGH_WEIGHT_COLORS = ['#007aff', '#5856d6', '#ff375f', '#ff9f0a']

function hashWord(word) {
  return Array.from(word).reduce((total, char) => total + char.charCodeAt(0), 0)
}

function pickWordColor(word, weight, maxCount) {
  const ratio = maxCount > 0 ? weight / maxCount : 0
  const palette =
    ratio > 0.66 ? HIGH_WEIGHT_COLORS : ratio > 0.33 ? MID_WEIGHT_COLORS : LOW_WEIGHT_COLORS
  return palette[hashWord(word) % palette.length]
}

function WordCloud({ items }) {
  const canvasRef = useRef(null)
  const containerRef = useRef(null)

  const cloudItems = useMemo(
    () => items.filter((item) => item.word && item.count > 0).map((item) => [item.word, item.count]),
    [items],
  )
  const maxCount = useMemo(() => Math.max(...cloudItems.map(([, count]) => count), 1), [cloudItems])

  useEffect(() => {
    if (!cloudItems.length || !canvasRef.current || !containerRef.current) {
      return undefined
    }

    const canvas = canvasRef.current
    const container = containerRef.current

    const draw = () => {
      const width = Math.max(container.clientWidth, 280)
      canvas.width = width
      canvas.height = CLOUD_HEIGHT
      canvas.style.width = `${width}px`
      canvas.style.height = `${CLOUD_HEIGHT}px`

      renderWordCloud(canvas, {
        list: cloudItems,
        backgroundColor: 'rgba(255, 255, 255, 0)',
        clearCanvas: true,
        color: (word, weight) => pickWordColor(word, weight, maxCount),
        drawOutOfBound: false,
        ellipticity: 0.7,
        fontFamily:
          '"SF Pro Display", "PingFang SC", "Helvetica Neue", Arial, sans-serif',
        gridSize: Math.max(10, Math.round(width / 26)),
        minSize: 12,
        rotateRatio: 0.18,
        rotationSteps: 2,
        shape: 'circle',
        shuffle: false,
        shrinkToFit: true,
        weightFactor: (weight) => 14 + (weight / maxCount) * 34,
      })
    }

    draw()

    let resizeObserver
    const handleResize = () => {
      draw()
    }

    if (typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(handleResize)
      resizeObserver.observe(container)
    } else {
      window.addEventListener('resize', handleResize)
    }

    return () => {
      resizeObserver?.disconnect()
      window.removeEventListener('resize', handleResize)
      const context = canvas.getContext('2d')
      context?.clearRect(0, 0, canvas.width, canvas.height)
    }
  }, [cloudItems, maxCount])

  if (!cloudItems.length) {
    return <div className="empty-state">当前没有可展示的关键词。</div>
  }

  return (
    <div ref={containerRef} className="word-cloud">
      <canvas ref={canvasRef} className="word-cloud-canvas" />
      <p className="word-cloud-note">字号和颜色共同反映关键词权重</p>
    </div>
  )
}

export default WordCloud
