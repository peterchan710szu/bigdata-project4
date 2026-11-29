// 世界地图首页：微信原生 map 组件（腾讯地图，合规白名单）+ 维度切换 + 分数说明
const D = require('../../data/risk-data.js')

function band(v) {
  if (v === null || v === undefined) return 0
  if (v >= 80) return 5
  if (v >= 60) return 4
  if (v >= 40) return 3
  if (v >= 20) return 2
  return 1
}
const COLORS = ['#9aa6b3', '#2f855a', '#6b9b37', '#c9a227', '#d97706', '#b91c1c']
function fmt(v) { return (v === null || v === undefined) ? 'NA' : Number(v).toFixed(1) }

Page({
  data: {
    tabs: [], cur: '综合分', hint: '', scale: 2,
    center: { latitude: 25, longitude: 0 },
    markers: [], points: [], rank: [],
    meta: { fetch_stamp_short: '', last_update: '' },
  },

  onLoad: function () {
    const pts = D.countries.map(function (c) { return { latitude: c.lat, longitude: c.lng } })
    this.setData({
      tabs: ['综合分'].concat(D.dimensions),
      hint: '综合分 = 5 维等权平均（遇 NA 按有效维数平均）· 口径见台账',
      points: pts,
      meta: {
        fetch_stamp_short: String(D.meta.fetch_stamp || '').slice(0, 10),
        last_update: D.meta.last_update || '',
      },
    })
    this.render()
  },

  onTab: function (e) {
    const cur = e.currentTarget.dataset.v
    this.setData({
      cur: cur,
      hint: cur === '综合分'
        ? '综合分 = 5 维等权平均（遇 NA 按有效维数平均）· 口径见台账'
        : D.hints[cur],
    }, this.render)
  },

  valueOf: function (c) {
    return this.data.cur === '综合分' ? c.overall : c.scores[this.data.cur]
  },

  render: function () {
    const that = this
    const ranked = D.countries.slice().sort(function (a, b) {
      const x = that.valueOf(a), y = that.valueOf(b)
      return (y === null ? -1 : y) - (x === null ? -1 : x)
    })
    const rank = ranked.map(function (c, i) {
      const v = that.valueOf(c)
      return {
        iso3: c.iso3, name: c.name, idx: i + 1,
        scoreText: fmt(v), color: COLORS[band(v)],
      }
    })
    const markers = D.countries.map(function (c, i) {
      const v = that.valueOf(c)
      const b = band(v)
      return {
        id: i, latitude: c.lat, longitude: c.lng,
        iconPath: '/assets/pin_' + (b === 0 ? 1 : b) + '.png',
        width: 30, height: 30,
        callout: {
          content: c.name + ' ' + fmt(v),
          color: '#1c2733', fontSize: 11, bgColor: '#ffffff',
          padding: 6, borderRadius: 6, display: 'ALWAYS', textAlign: 'center',
        },
      }
    })
    this.setData({ rank: rank, markers: markers })
  },

  onMarkerTap: function (e) {
    const c = D.countries[e.markerId]
    if (c) this.goCountry(c.iso3)
  },

  goDetail: function (e) {
    const iso = (e && e.currentTarget.dataset.iso) || 'VNM'
    this.goCountry(iso)
  },
  goCountry: function (iso) {
    wx.navigateTo({ url: '/pages/detail/detail?iso=' + iso })
  },
  goFirms: function () { wx.navigateTo({ url: '/pages/firms/firms' }) },
  goAbout: function () { wx.navigateTo({ url: '/pages/about/about' }) },
  goWatch: function () { wx.navigateTo({ url: '/pages/watch/watch' }) },
  goIndex: function () { wx.showToast({ title: '已在首页', icon: 'none' }) },
})
