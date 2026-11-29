// 样例企业端到端报告：数值来自网页内嵌数据（同源台账）
const D = require('../../data/risk-data.js')
function fmt(v) { return (v === null || v === undefined) ? 'NA' : Number(v).toFixed(1) }

Page({
  data: { firms: [] },
  onLoad: function () {
    const firms = D.firms.map(function (f) {
      let topDim = '', topVal = -1
      Object.keys(f.byDim || {}).forEach(function (k) {
        const v = f.byDim[k]
        if (typeof v === 'number' && v > topVal) { topVal = v; topDim = k }
      })
      return {
        key: f.key, name: f.name, industry: f.industry, scope: f.scope,
        topics: f.topics, overallText: fmt(f.overall),
        marketText: f.markets.map(function (m) { return m.name + ' ' + fmt(m.score) }).join(' · '),
        topDim: topDim ? topDim + ' ' + fmt(topVal) : '无',
        firstIso: f.markets.length ? f.markets[0].iso3 : 'VNM',
        firstMarket: f.markets.length ? f.markets[0].name : '越南',
      }
    })
    this.setData({ firms: firms })
  },
  goCountry: function (e) {
    wx.navigateTo({ url: '/pages/detail/detail?iso=' + e.currentTarget.dataset.iso })
  },
  goIndex: function () { wx.navigateBack({ delta: 1 }) },
  goAbout: function () { wx.navigateTo({ url: '/pages/about/about' }) },
})
