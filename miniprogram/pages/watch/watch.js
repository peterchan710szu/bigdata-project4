// 扩展观察层：与网页端同一份 data/watchlist_*.json 真实抓取结果
// 计数线索，非 0–100 评分；不参与 8 国 × 5 维归一化与综合分
const D = require('../../data/risk-data.js')
const GROUPS = ['全部', '高信号', '常见出海市场']

function color(v) {
  if (v >= 1000) return '#8f2c1f'
  if (v >= 400) return '#d9663d'
  if (v >= 150) return '#c9822b'
  if (v >= 50) return '#b8860b'
  return '#2f5597'
}

Page({
  data: { groups: GROUPS, cur: '全部', list: [], meta: {} },

  onLoad: function () {
    this.setData({ meta: D.watch_meta || {} })
    this.render('全部')
  },

  onTab: function (e) {
    const v = e.currentTarget.dataset.v
    this.setData({ cur: v })
    this.render(v)
  },

  render: function (g) {
    const rows = (D.watch || [])
      .filter(function (w) { return g === '全部' || w.group === g })
      .slice()
      .sort(function (a, b) { return b.total - a.total })
      .map(function (w, i) {
        return {
          iso2: w.iso2, iso2Upper: String(w.iso2).toUpperCase(),
          name: w.name, group: w.group, why: w.why, date: w.date,
          un: w.un, ofac: w.ofac, eu: w.eu, total: w.total,
          idx: i + 1, color: color(w.total),
        }
      })
    this.setData({ list: rows })
  },

  goIndex: function () { wx.redirectTo({ url: '/pages/index/index' }) },
  goAbout: function () { wx.navigateTo({ url: '/pages/about/about' }) },
})
