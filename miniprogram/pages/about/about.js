// 方法 / 自动更新证据 / 合规 / AI 声明
const D = require('../../data/risk-data.js')

Page({
  data: { meta: {} },
  onLoad: function () {
    this.setData({
      meta: {
        fetch_stamp_short: String(D.meta.fetch_stamp || '').slice(0, 10),
        scored: D.meta.scored || 0,
        keys: D.meta.keys || 0,
        jump_date: D.meta.jump_date || '',
        jump_delta: D.meta.jump_delta || 0,
        model_version: D.meta.model_version || '',
        zero_note: D.meta.zero_note || '',
      },
    })
  },
  goIndex: function () { wx.navigateBack({ delta: 1 }) },
  goDetail: function () { wx.navigateTo({ url: '/pages/detail/detail?iso=VNM' }) },
})
