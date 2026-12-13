// 国别明细：五维分数 + 从原始值到得分的完整复算链（与台账 F→R 列一致）
const D = require('../../data/risk-data.js')
const CM = {}
D.cells.forEach(function (c) { CM[c.iso3 + '|' + c.dim] = c })
const COLORS = ['#9aa6b3', '#2f855a', '#6b9b37', '#c9a227', '#d97706', '#b91c1c']
function band(v) {
  if (v === null || v === undefined) return 0
  if (v >= 80) return 5
  if (v >= 60) return 4
  if (v >= 40) return 3
  if (v >= 20) return 2
  return 1
}
function fmt(v) { return (v === null || v === undefined) ? 'NA' : Number(v).toFixed(1) }

Page({
  data: {
    countryNames: [], pickIndex: 0,
    country: {}, overallText: 'NA', rows: [],
  },

  onLoad: function (options) {
    const iso = options.iso || 'VNM'
    this.setData({ countryNames: D.countries.map(function (c) { return c.name } ) })
    this.load(iso)
  },

  load: function (iso) {
    const idx = Math.max(0, D.countries.findIndex(function (c) { return c.iso3 === iso }))
    const c = D.countries[idx]
    const that = this
    const rows = D.dimensions.map(function (dim) {
      const x = CM[iso + '|' + dim]
      const v = c.scores[dim]
      let calc = ''
      if (x && typeof x.tvalue === 'number' && typeof x.tlo === 'number' && x.thi !== x.tlo) {
        const t = x.tvalue
        const lo = x.tlo
        const hi = x.thi
        const n = (t - lo) / (hi - lo)
        calc = '原始值 x = ' + x.value + ' ' + (x.unit || '') + '（' + x.metric + '）\n'
          + '极端值变换：' + (x.transform && x.transform !== '无' ? x.transform + ' = ' + t.toFixed(4) : '无') + '\n'
          + '变换后本批 min = ' + lo.toFixed(4) + '；max = ' + hi.toFixed(4) + '（同维度 8 国真实数据）\n'
          + '归一化 = (' + t.toFixed(4) + ' − ' + lo.toFixed(4) + ') / (' + hi.toFixed(4) + ' − ' + lo.toFixed(4) + ') = ' + n.toFixed(4) + '\n'
          + '方向 ' + x.direction + '：' + (x.direction === '负向' ? '翻转 → 1 − ' + n.toFixed(4) + ' = ' + (1 - n).toFixed(4) : '不翻转') + '\n'
          + '× 100 → ' + fmt(v) + ' 分（与台账 R 列一致）\n'
          + '来源：' + x.source + '\n许可：' + x.license + '\n更新：' + x.freq + '｜数据：' + x.period + '｜等级：' + x.grade
      } else {
        calc = '该国无此指标数据 → NA。不得解释为 0 分，报告须列明缺失原因。\n'
          + (x ? '来源：' + x.source + '\n许可：' + x.license : '')
      }
      return {
        dim: dim, scoreText: fmt(v), color: COLORS[band(v)],
        hint: D.hints[dim], calc: calc, open: dim === '贸易合规',
      }
    })
    this.setData({
      pickIndex: idx, country: c, overallText: fmt(c.overall), rows: rows,
    })
  },

  onPick: function (e) {
    const c = D.countries[Number(e.detail.value)]
    if (c) this.load(c.iso3)
  },
  toggle: function (e) {
    const i = Number(e.currentTarget.dataset.i)
    const key = 'rows[' + i + '].open'
    const obj = {}
    obj[key] = !this.data.rows[i].open
    this.setData(obj)
  },
  goIndex: function () { wx.navigateBack({ delta: 1 }) },
  goFirms: function () { wx.navigateTo({ url: '/pages/firms/firms' }) },
})
