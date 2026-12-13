/* 课程项目四 · web/map.html 交互脚本（由 code/build_map.py 内嵌进页面）
 *
 * 三个数据层次严格隔离：
 *   1) 评分层：唯一真源为 data/risk-score-ledger.xlsx「10 评分台账」40 行（8 国 × 5 维）；
 *   2) 观察层：OpenSanctions 官方 statistics.json 按国目标数（计数线索，非评分，不进台账）；
 *   3) 演示层：真实公告的历史重放，仅用于验证「事件 → 刷新 → 分数变化」链路。
 * 刷新会真实请求 World Bank keyless API 并逐键 diff 快照；网络不可达时如实标注离线。
 */
(function(){
'use strict';
const D = window.MD, $ = id => document.getElementById(id);
const EMBED = /[?&]embed=1/.test(location.search);
const DIMS = D.dimensions.concat(['综合分']);
const COLORS = ['#dcefe4','#eaf4dc','#fff3cf','#fbd9b8','#ef9a8e','#c0392b'];
// 观察层：计数跨度 0–2643，连续色阶会把多数国家压成同一档，改用官方真实计数分段
const WATCH_METRICS = [
  {key:'total',label:'三清单合计',unit:'个'},
  {key:'un',label:'UN 安理会清单',unit:'个'},
  {key:'ofac',label:'OFAC SDN 清单',unit:'个'},
  {key:'eu',label:'EU FSF 清单',unit:'个'}
];
const WATCH_PIECES = [
  {min:1000,label:'≥ 1000 个',color:'#8f2c1f'},
  {min:400,max:999,label:'400–999',color:'#d9663d'},
  {min:150,max:399,label:'150–399',color:'#f6b26b'},
  {min:50,max:149,label:'50–149',color:'#ffdc9c'},
  {min:1,max:49,label:'1–49',color:'#cfe0f3'},
  {max:0,label:'0（无记录）',color:'#eaf2fb'}
];
const metricLabel = k => (WATCH_METRICS.find(m=>m.key===k)||{}).label || k;
const charts = {};
let state = { A:'贸易合规', B:'地缘政治合规', same:false, focus:null,
              trend:['美国','巴西','印度','越南'], layer:'score',
              watchFilter:'全部', demo:null, logs:[] };

if(EMBED){
  document.querySelector('.brand').style.display='none';
  document.querySelector('.foot').style.display='none';
  document.querySelector('section.notes').style.display='none';
  const back=[...document.querySelectorAll('a')].find(a=>a.textContent.includes('平台主页'));
  if(back) back.style.display='none';
}

/* ---------- 数据访问：评分恒来自台账 40 行 ---------- */
const CELL = (iso,dim) => D.cells.find(c=>c.iso3===iso && c.dim===dim);
function score(iso,dim){
  // 演示态：贸易合规维度改用「截至该日累积公告」的真实重放分数
  if(state.demo && dim==='贸易合规'){
    const c=D.countries.find(x=>x.iso3===iso);
    const v=c? state.demo.scores[c.name] : undefined;
    if(typeof v==='number') return v;
  }
  if(dim==='综合分'){
    const v=D.dimensions.map(d=>score(iso,d)).filter(x=>typeof x==='number');
    return v.length? Math.round(v.reduce((a,b)=>a+b,0)/v.length*10)/10 : null;
  }
  const c=CELL(iso,dim); return c && typeof c.score==='number'? c.score : null;
}
const byName = n => D.countries.find(c=>c.name===n);
const byWatch = n => D.watch.find(w=>w.name_zh===n);
const isWatch = () => state.layer==='watch';
const fmt = v => (v===null||v===undefined||v==='NA')? 'NA' :
  (typeof v==='number'? (Math.round(v*100)/100).toString() : String(v));
const pad = n => String(n).padStart(2,'0');
function nowStr(d){
  d=d||new Date();
  return d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate())+' '+
         pad(d.getHours())+':'+pad(d.getMinutes())+':'+pad(d.getSeconds());
}

echarts.registerMap('world_compliant', window.WORLD_GEO);

/* ---------- 双地图：评分层 / 扩展观察层 ---------- */
function mapData(key){
  if(isWatch()){
    return D.watch.map(w=>({name:w.name_zh,value:w[key],iso2:w.iso2,watch:true}));
  }
  const rows=D.countries.map(c=>({name:c.name,value:score(c.iso3,key),iso3:c.iso3,target:true}));
  // 评分层下给 24 个观察国加「有线索」视觉标记，但不伪造任何分数
  D.watch.forEach(w=>rows.push({name:w.name_zh,value:null,watch:true,
    itemStyle:{areaColor:'#fdf5e2',borderColor:'#d3a03c',borderWidth:1.1}}));
  return rows;
}
function rangeOf(dims){
  const v=[];
  dims.forEach(dim=>D.countries.forEach(c=>{
    const s=score(c.iso3,dim); if(typeof s==='number') v.push(s);
  }));
  return v.length? [Math.min.apply(null,v), Math.max.apply(null,v)] : [0,100];
}
function mapOption(key){
  const w=isWatch();
  let visualMap;
  if(w){
    // 分段色阶：每档都是官方真实计数区间，不压缩、不截断任何数值
    visualMap={ type:'piecewise', pieces:WATCH_PIECES, left:10, bottom:12,
      orient:'vertical', itemWidth:13, itemHeight:9, itemGap:3,
      textStyle:{color:'#7b8798',fontSize:9.5}, showLabel:true };
  }else{
    const r=state.same? rangeOf([state.A,state.B]) : rangeOf([key]);
    const min=Math.max(0,Math.floor(r[0]/10)*10-10);
    const max=Math.min(100,Math.ceil(r[1]/10)*10+10);
    visualMap={ type:'continuous', min:min, max:max, left:12, bottom:18,
      itemWidth:12, itemHeight:96, calculable:false, precision:0,
      inRange:{color:COLORS}, text:[max+' 分',min+' 分'],
      textStyle:{color:'#7b8798',fontSize:10.5}, textGap:5 };
  }
  return {
    backgroundColor:'transparent',
    tooltip:{ trigger:'item', borderWidth:0, backgroundColor:'rgba(20,26,38,.94)',
      padding:[9,12], textStyle:{color:'#fff',fontSize:12},
      formatter:p=>tooltipHtml(p,key) },
    visualMap:visualMap,
    series:[{ type:'map', map:'world_compliant', roam:true, zoom:1.18,
      scaleLimit:{min:1,max:8}, selectedMode:false,
      label:{show:false},
      itemStyle:{areaColor:w?'#eef1f6':'#e9edf3',borderColor:'#c9d2de',borderWidth:.5},
      emphasis:{ label:{show:true,fontSize:11,color:'#1a2230',fontWeight:600},
        itemStyle:{areaColor:'#ffd166',borderColor:'#c99a1e',borderWidth:1} },
      data:mapData(key) }]
  };
}
function tooltipHtml(p,key){
  const w=byWatch(p.name), c=byName(p.name);
  if(isWatch()){
    if(!w) return '<b>'+p.name+'</b><br>非观察名单国家（仅作地理示意）';
    return '<b>'+w.name_zh+'</b> · '+w.group+'<br>'+metricLabel(key)+'：<b>'+w[key]+'</b> 个目标'+
      '<br>三清单分项：UN '+w.un+' ｜ OFAC SDN '+w.ofac+' ｜ EU FSF '+w.eu+'（合计 '+w.total+'）'+
      '<br>选入理由：'+w.why+'<br>来源：OpenSanctions 官方 statistics.json ｜ 数据日期 '+w.data_date+
      '<br><span style="opacity:.78">计数线索，非评分；0 ≠ 无风险</span>';
  }
  if(!c){
    if(w) return '<b>'+w.name_zh+'</b> · 扩展观察国（未纳入 8 国评分）'+
      '<br>地缘政治线索：三清单合计 <b>'+w.total+'</b> 个目标'+
      '<br>UN '+w.un+' / OFAC SDN '+w.ofac+' / EU FSF '+w.eu+
      '<br><span style="color:#ffd27f">该国无 0–100 分数，但存在可核验线索；切「扩展观察层」看全部 24 国</span>';
    return '<b>'+p.name+'</b><br>非目标市场、非观察名单（仅作地理示意）';
  }
  const cell=key==='综合分'? null : CELL(c.iso3,key);
  const s=score(c.iso3,key);
  let extra='';
  if(s===null){
    const geo=CELL(c.iso3,'地缘政治合规');
    extra='<br><span style="color:#ffd27f">NA ≠ 0 分 ≠ 无风险：该维无指标值，不填 0、不参与归一化'+
      (geo? '；该国地缘政治维度仍有 '+fmt(geo.value)+' 个制裁目标（线索）':'')+'。</span>';
  }
  return '<b>'+p.name+' ('+c.iso3+')</b><br>'+key+'：<b>'+
    (typeof s==='number'? s.toFixed(1)+' 分':'NA（无数据，≠ 0 分）')+'</b>'+
    (cell? '<br>原始值：'+fmt(cell.value)+' '+(cell.unit||'')+
           '<br>来源：'+(cell.source||'')+'<br>数据日期：'+(cell.date||''):'')+
    extra+'<br><span style="opacity:.75">点击联动下方雷达与复算</span>';
}
function statsHtml(key){
  if(isWatch()){
    const rows=D.watch.map(w=>({n:w.name_zh,s:w[key]}));
    const top=rows.reduce((a,b)=>a.s>=b.s?a:b), low=rows.reduce((a,b)=>a.s<=b.s?a:b);
    const avg=rows.reduce((a,b)=>a+b.s,0)/rows.length;
    return '<div class="ms"><b>'+top.n+'</b><span>最多 '+top.s+' 个</span></div>'+
           '<div class="ms"><b>'+low.n+'</b><span>最少 '+low.s+' 个</span></div>'+
           '<div class="ms"><b>'+avg.toFixed(1)+'</b><span>均值（个）</span></div>'+
           '<div class="ms"><b>'+rows.length+'</b><span>观察国</span></div>';
  }
  const rows=D.countries.map(c=>({n:c.name,s:score(c.iso3,key)})).filter(x=>typeof x.s==='number');
  const na=D.countries.length-rows.length;
  if(!rows.length) return '<div class="ms"><b>—</b><span>无有效分数</span></div>';
  const top=rows.reduce((a,b)=>a.s>=b.s?a:b), low=rows.reduce((a,b)=>a.s<=b.s?a:b);
  const avg=rows.reduce((a,b)=>a+b.s,0)/rows.length;
  return '<div class="ms"><b>'+top.n+'</b><span>最高 '+top.s.toFixed(1)+'</span></div>'+
         '<div class="ms"><b>'+low.n+'</b><span>最低 '+low.s.toFixed(1)+'</span></div>'+
         '<div class="ms"><b>'+avg.toFixed(1)+'</b><span>均值</span></div>'+
         '<div class="ms"><b>'+(na?'+'+na+' NA':'0')+'</b><span>缺失（≠0）</span></div>';
}
function syncDimSelects(){
  const opts = isWatch()
    ? WATCH_METRICS.map(m=>'<option value="'+m.key+'">'+m.label+'</option>').join('')
    : DIMS.map(d=>'<option value="'+d+'">'+d+'</option>').join('');
  ['selA','selB'].forEach(id=>{ $(id).innerHTML=opts; });
  $('selA').value=state.A; $('selB').value=state.B;
}
function switchLayer(v){
  if(v===state.layer) return;
  if(v==='watch'){ state.A='total'; state.B='ofac'; }
  else { state.A='贸易合规'; state.B='地缘政治合规'; }
  state.layer=v;
  syncDimSelects(); drawMaps(); drawRank();
}
function drawMaps(){
  ['A','B'].forEach(side=>{
    const key=state[side];
    charts['map'+side].setOption(mapOption(key),true);
    $('lab'+side).textContent='地图 '+side+' · '+(isWatch()? '观察层 · '+metricLabel(key) : key);
    $('stats'+side).innerHTML=statsHtml(key);
  });
  $('dimBadge').textContent = isWatch()
    ? '观察层：'+metricLabel(state.A)+' vs '+metricLabel(state.B)+' · 分段计数色阶（非评分）'
    : (state.same? '统一色阶：两图共用量程' : '各自色阶：按单维分布拉伸');
  document.querySelector('.sec-head h2').textContent = isWatch()
    ? '扩展观察层 · 24 国官方清单线索（计数，非评分）'
    : '风险维度对比 · 双地图（逐国填色）';
  $('mapHint').innerHTML = isWatch()
    ? '提示：本层颜色表示<b>官方清单按国目标数（个）</b>，不是 0–100 评分；分段色阶每档都是真实计数区间，'+
      '左右两张图可分别切换「三清单合计 / UN / OFAC SDN / EU FSF」四个指标做对比。'+
      '评分图层下这 24 国以<b>淡黄底＋金色描边</b>标出。<b>点击任一国家</b>看三清单分项；下方雷达与排行榜仍为 8 国评分台账，两者口径不同。'
    : '提示：颜色越红＝分数越高＝本批相对越不利；灰色＝非目标市场或该维度无数据（NA）。'+
      '<b>淡黄底＋金边</b>＝扩展观察国（有官方清单线索但无 0–100 分数）。'+
      '<b>点击任一国家</b>可联动下方五维雷达、复算过程与排行榜；两张地图可分别切换维度，勾选「统一色阶」后共用量程。';
}

/* ---------- 点击联动：雷达 / 复算 / 排行榜 ---------- */
function drawRadar(){
  const c=state.focus || D.countries[0];
  const vals=D.dimensions.map(d=>score(c.iso3,d));
  const overall=score(c.iso3,'综合分');
  $('radarTitle').textContent=c.name+' ('+c.iso3+') · 五维风险画像';
  $('radarBadge').textContent='综合分 '+(overall===null?'—':overall.toFixed(1));
  charts.radar.setOption({
    tooltip:{trigger:'item'},
    radar:{ indicator:D.dimensions.map(d=>({name:d,max:100})), radius:'62%',
      center:['50%','52%'], splitNumber:4,
      axisName:{color:'#4a5a70',fontSize:10.5},
      splitArea:{areaStyle:{color:['#fbfcfe','#f4f7fb']}},
      splitLine:{lineStyle:{color:'#dfe6ef'}}, axisLine:{lineStyle:{color:'#dfe6ef'}} },
    series:[{type:'radar', symbolSize:5,
      data:[{ value:vals.map(v=>v===null?0:v), name:c.name,
        itemStyle:{color:'#b0392f'}, areaStyle:{color:'rgba(176,57,47,.18)'} }] }]
  },true);
  let h='<b>逐维复算（与台账 F→Y 列一致）</b>';
  if(state.demo) h+='<div class="demo-inline">演示态：当前为 <b>'+state.demo.date+
    '</b> 真实公告的累积重放分数（截至该日口径）；下方复算过程仍是台账全量口径，两者不可混用。</div>';
  D.dimensions.forEach((d,i)=>{
    const cell=CELL(c.iso3,d);
    if(!cell) return;
    const s=vals[i];
    h+='<div class="formula">'+d+'　'+(D.dim_desc[d]||'')+'\n'+
       '原始值 '+fmt(cell.value)+' '+(cell.unit||'')+
       (cell.transform&&cell.transform!=='无'?' ｜ 变换 '+cell.transform+' = '+fmt(cell.tvalue):'')+
       ' ｜ 变换后同维 min '+fmt(cell.tlo)+' / max '+fmt(cell.thi)+'\n'+
       '归一化 '+fmt(cell.norm)+' ｜ 方向 '+(cell.direction||'')+' → 得分 '+
       (typeof s==='number'? '<b>'+s.toFixed(1)+' 分</b>':'<b>NA</b>')+
       '\n来源 '+(cell.source||'')+' ｜ 数据日期 '+(cell.date||'')+' ｜ 更新 '+(cell.freq||'')+'</div>';
    if(s===null){
      const peers=D.cells.filter(x=>x.iso3===c.iso3 && typeof x.score==='number');
      const geo=peers.find(x=>x.dim==='地缘政治合规');
      h+='<div class="na-tip"><b>NA 不等于 0 分，也不等于没有风险</b>：'+
         'World Bank 无该国该指标值，按口径不填 0、不参与归一化。'+
         (geo? '该国「地缘政治合规」仍有真实数据：三大制裁清单合计 <b>'+fmt(geo.value)+
              '</b> 个目标（得分 '+geo.score+' 分），属于值得提示的风险线索。'
            : '该国其余 '+peers.length+' 个维度仍有真实数据，可继续参考。')+
         '</div>';
    }
  });
  h+='<p style="color:#637083;font-size:11.5px;margin:6px 0 0">NA 表示该国无此指标值，不填 0；综合分按有效维数平均。'
     +'全部数值来自真实抓取，未经人工编造。</p>';
  $('calc').innerHTML=h;
}
function drawRank(){
  // 观察层下排行榜仍展示 8 国评分台账，固定用与制裁线索最相关的「地缘政治合规」维度
  const dim=isWatch()? '地缘政治合规' : state.A;
  const rows=D.countries.map(c=>{
    const cell=dim==='综合分'? null : CELL(c.iso3,dim);
    return {n:c.name,iso:c.iso3,s:score(c.iso3,dim),v:cell?cell.value:null,
            src:cell?cell.source:'五维等权平均',dt:cell?cell.date:D.meta.fetch};
  }).sort((a,b)=>(b.s===null?-1:b.s)-(a.s===null?-1:a.s));
  $('rankBadge').textContent=dim+' · 8 国降序'+(isWatch()? '（评分台账，口径不同于观察层）':'');
  $('rankTable').querySelector('tbody').innerHTML=rows.map((r,i)=>
    '<tr class="'+(state.focus&&state.focus.name===r.n?'on':'')+'" data-iso="'+r.iso+'">'+
    '<td>'+(i+1)+'</td><td><b>'+r.n+'</b> <span style="color:#8a95a5">'+r.iso+'</span></td>'+
    '<td class="num">'+fmt(r.v)+'</td>'+
    '<td class="num '+(typeof r.s==='number'?(r.s>=60?'risk-hi':'risk-lo'):'')+'">'+
      (typeof r.s==='number'? r.s.toFixed(1):'NA')+'</td>'+
    '<td style="font-size:11px">'+String(r.src||'').slice(0,26)+'</td>'+
    '<td style="font-size:11px">'+String(r.dt||'—')+'</td></tr>').join('');
  [...$('rankTable').querySelectorAll('tbody tr')].forEach(tr=>{
    tr.style.cursor='pointer';
    tr.addEventListener('click',()=>{ state.focus=D.countries.find(c=>c.iso3===tr.dataset.iso);
      drawRadar(); drawRank(); });
  });
}

/* ---------- 自动更新趋势（真实重放，不模拟） ---------- */
function drawTrend(){
  const days=D.replay, names=D.countries.map(c=>c.name);
  const set=new Set(state.trend);
  $('trendChips').innerHTML=names.map(n=>'<span class="chip'+(set.has(n)?' on':'')+'" data-n="'+n+'">'+n+'</span>').join('');
  [...$('trendChips').querySelectorAll('.chip')].forEach(ch=>ch.addEventListener('click',()=>{
    const n=ch.dataset.n;
    if(state.trend.includes(n)) state.trend=state.trend.filter(x=>x!==n);
    else state.trend.push(n);
    drawTrend();
  }));
  $('trendBadge').textContent='共 '+days.length+' 个有公告的日期 · 可点选国家';
  charts.trend.setOption({
    tooltip:{trigger:'axis'},
    legend:{show:false},
    grid:{left:44,right:16,top:14,bottom:30},
    xAxis:{type:'category',data:days.map(d=>d.date.slice(5)),
      axisLabel:{fontSize:10,rotate:38,color:'#7b8798'},axisLine:{lineStyle:{color:'#d9e0ea'}}},
    yAxis:{type:'value',min:0,max:100,name:'分数',nameTextStyle:{fontSize:10,color:'#7b8798'},
      axisLabel:{fontSize:10,color:'#7b8798'},splitLine:{lineStyle:{color:'#eef1f6'}}},
    series:names.filter(n=>set.has(n)).map((n,i)=>({
      name:n,type:'line',smooth:true,symbol:'circle',symbolSize:4,
      lineStyle:{width:2},itemStyle:{color:['#b0392f','#2f5597','#d18b20','#2c7a4b','#7b5ea7','#00838f','#a0522d','#556'][i%8]},
      data:days.map(d=>{const v=d.scores[n];return typeof v==='number'?v:null;}),
      connectNulls:true }))
  },true);
}

/* ---------- 扩展观察名单 ---------- */
function drawWatch(){
  const groups=['全部','高信号','常见出海市场'];
  $('watchChips').innerHTML=groups.map(g=>'<span class="chip'+(state.watchFilter===g?' on':'')+
    '" data-g="'+g+'">'+g+'</span>').join('');
  [...$('watchChips').querySelectorAll('.chip')].forEach(ch=>ch.addEventListener('click',()=>{
    state.watchFilter=ch.dataset.g; drawWatch();
  }));
  const rows=D.watch.filter(w=>state.watchFilter==='全部'||w.group===state.watchFilter)
    .slice().sort((a,b)=>b.total-a.total);
  const wm=D.watch_meta||{};
  $('watchBadge').textContent='官方 statistics.json · '+rows.length+' 国 · 抓取 '+
    String(wm.fetched_at||'').slice(0,10);
  $('watchTable').querySelector('tbody').innerHTML=rows.map((w,i)=>
    '<tr data-n="'+w.name_zh+'"><td>'+(i+1)+'</td><td><b>'+w.name_zh+'</b>'+
    ' <span style="color:#8a95a5">'+w.iso2.toUpperCase()+'</span></td>'+
    '<td>'+w.group+'</td><td class="num">'+w.un+'</td><td class="num">'+w.ofac+'</td>'+
    '<td class="num">'+w.eu+'</td><td class="num '+(w.total>=400?'risk-hi':'risk-lo')+'"><b>'+
    w.total+'</b></td><td style="font-size:11px">'+w.why+'</td>'+
    '<td style="font-size:11px">'+w.data_date+'</td></tr>').join('');
  [...$('watchTable').querySelectorAll('tbody tr')].forEach(tr=>tr.addEventListener('click',()=>{
    $('selLayer').value='watch'; switchLayer('watch');
    window.scrollTo({top:0,behavior:'smooth'});
  }));
  const cov=wm.coverage||{};
  $('watchNote').innerHTML='<b>这是什么 / 不是什么</b>：来自 OpenSanctions 三大清单官方 '+
    '<code>statistics.json</code> 的 <code>targets.countries</code> 按国聚合计数，'+
    'UN 78 / OFAC SDN 195 / EU FSF 114 个统计地区，去重 '+cov.statistics_regions+' 个，'+
    '从中选 <b>'+cov.watch_selected+'</b> 个主权国家（高信号 '+cov.group_a+' + 常见出海市场 '+cov.group_b+'）。'+
    '<br><b>不是 0–100 评分</b>：不归一化、不设权重、不算综合分、不进 40 行台账，'+
    '与左侧色阶（单位「分」）分属两套口径，本层单位为「个」。'+
    '<b>0 = 三大清单无该国记录，不等于无法律风险。</b>'+
    '<br>按国家版图合规要求，官方统计中的 <code>hk / mo / tw</code> 等条目'+
    '<b>整组排除</b>，不作为独立国家进入观察名单；观察层沿用同一份合规世界边界，未新增境外边界或瓦片服务。'+
    '<br>许可：'+String(wm.license||'').replace(/</g,'&lt;')+'　｜　点表格任一行可切到地图观察层。';
}

/* ---------- 说明区 ---------- */
function notesHtml(modal){
  const m=D.meta;
  let h='<h4>数据概况</h4><ul>'+
    '<li>台账 <b>40 行</b>（8 国 × 5 维）：<span class="tag ok">有分数 '+m.scored+'</span>'+
    '<span class="tag warn">NA '+m.na+'</span>'+(m.na?'（该国无该指标值，不填 0）':'（8 国 × 5 维均有真实数据）')+'</li>'+
    '<li>扩展观察层 <b>'+m.watch_count+' 国</b>官方清单线索（计数，非评分），与 40 行台账严格隔离</li>'+
    '<li>快照 <b>'+m.keys+'</b> 个键 · 公告按日重放 <b>'+m.replay_days+'</b> 个日期 · 抓取时间 <code>'+m.fetch+'</code></li>'+
    '<li>真实跳变案例：<b>'+m.jump_date+'</b> 新增公告后最大分数变化 <b>'+m.jump_delta+'</b> 分（同一口径重算，非模拟）</li></ul>';
  h+='<h4>五个维度的数据来源与可信度</h4><ul>'+
    '<li><b>贸易合规</b>：商务部贸易救济局公告结构化加权指数（B+ 级，仅首页样本，非全量公告库）</li>'+
    '<li><b>地缘政治合规</b>：OpenSanctions 官方 statistics.json 按国制裁目标数（A 级，每日更新＋官方 delta）</li>'+
    '<li><b>合同法务</b>：World Bank 法治指数（A− 级，年度数据，国别制度环境代理）</li>'+
    '<li><b>物流航运合规</b>：World Bank 物流绩效指数 LPI（A 级，2022 版有滞后；方向为负向）</li>'+
    '<li><b>资本流动及结算</b>：Chinn-Ito 资本账户开放度（B+ 级，年度数据，同档国家会同分）</li></ul>';
  h+='<h4>扩展观察层（回答「灰色 / NA 国家是否就没风险」）</h4><ul>'+
    '<li>8 国 × 5 维评分口径<b>不变</b>；另取同一批已实抓的 OpenSanctions 官方全量按国计数，选 24 个主权国家进入观察名单</li>'+
    '<li>观察层是<b>官方清单目标数（计数）</b>，不是 0–100 分：不归一化、不设权重、不算综合分、不进台账；'+
    '用<b>分段色阶</b>（≥1000 / 400–999 / 150–399 / 50–149 / 1–49 / 0），每档都是真实计数区间，避免极值把其余国家压成同色</li>'+
    '<li>评分图层下观察国以<b>淡黄底＋金色描边</b>标出，tooltip 给出三清单分项；'+
    '<b>NA ≠ 0 分 ≠ 无风险</b>，NA 格下方会列出该国其他维度的真实线索</li>'+
    '<li>官方统计含 hk / mo / tw 等条目，按国家版图标准<b>整组排除</b>，不作为独立国家出现</li></ul>';
  h+='<h4>刷新与「实时更新」如何验证</h4><ul>'+
    '<li><b>刷新数据</b>：并行请求 2 个 World Bank keyless 公开 API（响应头 '+
    '<code>Access-Control-Allow-Origin: *</code>），如实显示 HTTP 状态、耗时、源 <code>lastupdated</code>、'+
    '返回记录数、与台账基准值的数值差异</li>'+
    '<li>同时读取 <code>web/data/live-feed.json</code>（由 <code>build_map.py</code> 从真实快照写出）'+
    '与页面内嵌快照<b>逐键 diff</b>；<code>file://</code> 下不请求本地 JSON，降级为内嵌快照并如实标注</li>'+
    '<li>「上次更新时间」初值为真实快照生成时间，刷新后改为本机当前时间并写入 localStorage；日志保留最近 6 条</li>'+
    '<li><b>临时事件验证</b>：两个真实日期的公告重放（'+(D.events||[]).map(function(e){return e.date+' 最大变化 '+e.max_delta+' 分';}).join('；')+
    '）可注入重放，验证「事件 → 刷新 → 分数变化 → 时间戳」链路；'+
    '明确标注为历史重放，<b>不是实时新事件</b></li>'+
    '<li>网络不可达时<b>如实显示离线</b>，不伪造成功；生产环境由 <code>snapshot_pipeline.py</code> 定时重抓并重建 feed</li></ul>';
  h+='<h4>已知数据边界</h4><ul>'+
    '<li><span class="tag warn">低频</span>法治指数、LPI、资本账户开放度为年度数据，更新频率低于公告与制裁清单</li>'+
    '<li><span class="tag warn">限流</span>GDELT DOC 2.0 复测持续 429，只能服务端低频抓取并缓存，未接入实时调用</li>'+
    '<li><span class="tag warn">需 key</span>WTO API 需注册 key，本项目改用可免 key 的公开源</li>'+
    '<li>所有代理变量都不是法律风险的直接度量，结论只作相对排序，不得外推为法律判断或对外评级</li></ul>';
  h+='<h4>地图边界与合规</h4><ul><li>'+BOUNDARY+'</li>'+
    '<li>未使用 Google / OSM / Mapbox / 境外瓦片服务，未内置任何 API key；中国台湾省、香港、澳门与南海诸岛按国家标准画法绘制</li></ul>';
  if(modal){
    h+='<h4>使用提示</h4><ul>'+
      '<li><b>图层切换</b>：评分层看 8 国 5 维 0–100 分；观察层看 24 国官方清单计数线索，'+
      '左右两图可分别切换「三清单合计 / UN / OFAC SDN / EU FSF」，用分段色阶对比</li>'+
      '<li><b>双地图对比</b>：左右分别选维度，默认各自按单维分布拉伸色阶；勾选「统一色阶」后共用量程</li>'+
      '<li><b>点击联动</b>：点地图国家（或排行榜行）→ 更新五维雷达、逐维复算过程；维度切换后排行榜按地图 A 维度重排</li>'+
      '<li><b>趋势</b>：点国家标签增删曲线，观察真实公告更新后分数如何演化</li>'+
      '<li><b>复现</b>：<code>python code/fetch_watchlist.py</code> → <code>build_map.py</code>；'+
      '完整链路见 <code>README.md</code></li></ul>';
  }
  return h;
}
function drawNotes(){
  $('noteBody').innerHTML=notesHtml(false);
  $('modalBody').innerHTML=notesHtml(true);
  $('anomaly').innerHTML='<b>已知数据边界：</b>阿联酋 × 合同法务为 NA（无数据，≠ 0 分，≠ 无风险）；'+
    'GDELT 429 限流、法治指数 / LPI / 资本账户开放度为年度数据、贸易合规仅商务部首页样本。'+
    '<b>灰色国家不等于无风险</b>：切到「扩展观察层」可看 24 国官方清单线索（计数，非评分）。'+
    '以上均在「数据说明」与报告「局限与稳健性」中如实列明，未用推测值填充。';
}

/* ---------- 刷新：在线校验 + 快照逐键 diff + 时间戳 ---------- */
function setLastUpdate(t,tag){
  $('lastUpdate').textContent=t;
  $('updateTag').textContent=tag;
  try{ localStorage.setItem('p4_last_update',t);
       localStorage.setItem('p4_update_tag',tag); }catch(e){}
}
function addLog(text){
  state.logs.unshift({t:nowStr(),text:text});
  state.logs=state.logs.slice(0,6);
  $('refreshLog').innerHTML='<b>刷新日志（最近 '+state.logs.length+' 条）</b>'+
    state.logs.map(l=>'<div class="logrow"><span>'+l.t+'</span>'+l.text+'</div>').join('');
  $('refreshLog').hidden=false;
}
async function onlineCheck(chk){
  const s=performance.now();
  try{
    const r=await fetch(chk.url,{cache:'no-store'});
    if(!r.ok) throw new Error('HTTP '+r.status);
    const j=await r.json();
    const recs=(Array.isArray(j)&&Array.isArray(j[1]))?j[1]:[];
    const latest={};
    recs.forEach(x=>{
      const iso=x.countryiso3code,y=String(x.date);
      if(x.value!==null && x.value!==undefined && (!latest[iso]||y>latest[iso].year))
        latest[iso]={year:y,value:x.value};
    });
    const base={};
    D.cells.filter(c=>c.dim===chk.dim).forEach(c=>{base[c.iso3]=c.value;});
    let changed=0,matched=0;
    Object.keys(base).forEach(iso=>{
      const v=latest[iso]; if(!v) return; matched++;
      if(typeof base[iso]==='number' && Math.abs(v.value-base[iso])>1e-6) changed++;
    });
    return {ok:true,label:chk.label,status:r.status,ms:Math.round(performance.now()-s),
            lastupdated:(j[0]&&j[0].lastupdated)||'',records:recs.length,
            matched:matched,changed:changed};
  }catch(e){
    return {ok:false,label:chk.label,ms:Math.round(performance.now()-s),error:String(e)};
  }
}
async function feedDiff(){
  const base=D.feed;
  if(location.protocol==='file:'){
    return {mode:'内嵌快照',remote:false,keys:base.key_count,
            note:'file:// 下不读取本地 JSON，使用页面内嵌的 '+base.key_count+' 键快照'};
  }
  try{
    const r=await fetch('data/live-feed.json?t='+Date.now(),{cache:'no-store'});
    if(!r.ok) throw new Error('HTTP '+r.status);
    const j=await r.json();
    const a=base.keys||{}, b=j.keys||{};
    let add=0,del=0,chg=0;
    const ks=new Set(Object.keys(a).concat(Object.keys(b)));
    ks.forEach(k=>{
      if(!(k in a)) add++;
      else if(!(k in b)) del++;
      else if(JSON.stringify(a[k])!==JSON.stringify(b[k])) chg++;
    });
    return {mode:'服务端 feed',remote:true,keys:Object.keys(b).length,
            add:add,del:del,chg:chg,generated_at:j.generated_at};
  }catch(e){
    return {mode:'内嵌快照（服务端 feed 不可达）',remote:false,
            keys:base.key_count,error:String(e)};
  }
}
async function doRefresh(){
  const btn=$('btnRefresh');
  btn.disabled=true; btn.classList.add('busy');
  $('refreshResult').className='rb-result doing';
  $('refreshResult').textContent='正在校验公开源并逐键比对快照…';
  const t0=performance.now();
  const pair=await Promise.all([
    Promise.all(D.online_checks.map(onlineCheck)),
    feedDiff()
  ]);
  const checks=pair[0], feed=pair[1];
  const ms=Math.round(performance.now()-t0);
  const okCount=checks.filter(c=>c.ok).length;
  const parts=checks.map(c=>c.ok
    ? c.label+' <b class="ok">HTTP '+c.status+'</b>（'+c.ms+' ms · 源 lastupdated '+
      (c.lastupdated||'—')+' · 返回 '+c.records+' 条 · 可比 '+c.matched+' 国 · 与台账数值差异 '+c.changed+' 项）'
    : c.label+' <b class="bad">不可达</b>（'+c.ms+' ms · '+c.error+'）');
  const fd=feed.remote
    ? '快照逐键 diff（'+feed.mode+'，'+feed.keys+' 键）：新增 '+feed.add+' / 删除 '+feed.del+' / 变化 '+feed.chg
    : '快照 '+feed.keys+' 键（'+feed.mode+'；'+(feed.note||feed.error||'')+'）';
  const realtime=okCount>0;
  $('refreshResult').className='rb-result '+(realtime?'ok':'warn');
  $('refreshResult').innerHTML='<b>'+nowStr()+'</b> · 用时 '+ms+' ms · '+
    (realtime? '已联网校验 '+okCount+'/'+checks.length+' 个公开源'
             : '未取得在线响应（离线，本次不宣称实时数据变更）')+
    '<br>'+parts.join('<br>')+'<br>'+fd;
  $('netPill').textContent=realtime? '在线源 '+okCount+'/'+checks.length+' 可达':'离线 · 本地快照';
  $('netPill').className='pill '+(realtime?'ok':'off');
  setLastUpdate(nowStr(),realtime? '本次刷新 · 已联网校验':'本次刷新 · 离线快照');
  addLog('刷新 · '+(realtime?'在线':'离线')+' · HTTP '+checks.map(c=>c.ok?c.status:'—').join('/')+
         ' · '+(feed.remote? 'diff '+feed.add+'/'+feed.del+'/'+feed.chg : '内嵌快照')+
         ' · 上游数值变化 '+checks.reduce((a,c)=>a+(c.changed||0),0)+' 项 · '+ms+' ms');
  btn.disabled=false; btn.classList.remove('busy');
}

/* ---------- 临时事件验证（真实公告历史重放） ---------- */
function eventHtml(){
  let h='<p class="evtip">下面 '+(D.events||[]).length+' 个日期都来自 <b>真实抓取</b> 的商务部贸易救济局公告，按发布日期做历史重放，'+
    '用于验证「临时事件 → 点击验证 → 分数变化 → 上次更新时间刷新」这条链路。'+
    '它们<b>不是实时新事件</b>；重放分数为「截至该日累积公告」口径，与台账全量口径不同，不得混用。</p>';
  D.events.forEach((e,i)=>{
    h+='<div class="evcard"><div class="evhead"><b>'+e.date+' · '+e.title+'</b>'+
      '<span class="badge">'+(e.changed? '分数变化 '+e.changed+' 国 · 最大变化 '+e.max_delta+' 分' : '分数未变化（并非每次更新都触发跳变）')+
      '</span></div><ul>'+e.titles.map(t=>'<li>'+t+'</li>').join('')+'</ul>'+
      '<p style="font-size:11.5px;color:#637083;line-height:1.7;margin:6px 0">'+
      (e.changed
        ? '新增 '+e.new+' 条公告；公告结构化加权后按同一口径重算，'+e.top+'「贸易合规」相对前一日变化 '+e.top_delta+' 分。'
        : '新增 '+e.new+' 条公告，变更检测检出新增条目，但各国相对分数未变——说明变更检测不会凭空造出波动。')+
      '</p><button class="ghost evbtn" data-i="'+i+'">注入并刷新 →</button></div>';
  });
  h+='<p class="evtip">注入后自动切回「评分图层 · 贸易合规」显示重放分数，顶部出现演示态提示条，'+
    '「上次更新时间」与刷新日志同步写入；点「恢复台账基线」还原 40 行台账分数。</p>';
  return h;
}
function openEvents(){
  $('eventBody').innerHTML=eventHtml();
  $('eventModal').hidden=false;
  [...$('eventBody').querySelectorAll('.evbtn')].forEach(b=>b.addEventListener('click',()=>{
    applyEvent(D.events[+b.dataset.i]);
  }));
}
function applyEvent(ev){
  state.demo=ev;
  if(state.layer!=='score') switchLayer('score');
  state.A='贸易合规'; $('selLayer').value='score'; $('selA').value='贸易合规';
  setLastUpdate(nowStr(),'事件重放');
  addLog('临时事件重放 · '+ev.date+' · 新增 '+ev.new+' 条真实公告 · 分数变化 '+ev.changed+
         ' 国 · 最大 +'+ev.max_delta);
  $('demoBar').hidden=false;
  $('demoDesc').innerHTML='当前显示 <b>'+ev.date+'</b> 真实公告的累积重放分数（'+ev.title+
    '）；下方复算过程仍为台账全量口径，两者不可混用。';
  $('eventModal').hidden=true;
  drawMaps(); drawRadar(); drawRank(); drawTrend();
}
function restore(){
  state.demo=null;
  $('demoBar').hidden=true;
  setLastUpdate(nowStr(),'已恢复基线');
  addLog('恢复台账基线 · 40 行分数');
  drawMaps(); drawRadar(); drawRank(); drawTrend();
  window.MD_BASELINE = true;
}

/* ---------- 启动 ---------- */
function init(){
  const opt=DIMS.map(d=>'<option value="'+d+'">'+d+'</option>').join('');
  $('selA').innerHTML=opt; $('selB').innerHTML=opt;
  $('selA').value=state.A; $('selB').value=state.B;
  ['mapA','mapB','radar','trend'].forEach(id=>charts[id]=echarts.init($(id)));
  $('selA').addEventListener('change',e=>{state.A=e.target.value;drawMaps();drawRank();});
  $('selB').addEventListener('change',e=>{state.B=e.target.value;drawMaps();});
  $('selLayer').addEventListener('change',e=>switchLayer(e.target.value));
  $('sameScale').addEventListener('change',e=>{state.same=e.target.checked;drawMaps();});
  $('btnNote').addEventListener('click',()=>$('modal').hidden=false);
  $('btnClose').addEventListener('click',()=>$('modal').hidden=true);
  $('modal').addEventListener('click',e=>{if(e.target===$('modal'))$('modal').hidden=true;});
  $('btnRefresh').addEventListener('click',doRefresh);
  $('btnEvents').addEventListener('click',openEvents);
  $('btnEventClose').addEventListener('click',()=>$('eventModal').hidden=true);
  $('eventModal').addEventListener('click',e=>{if(e.target===$('eventModal'))$('eventModal').hidden=true;});
  $('btnRestore').addEventListener('click',restore);
  ['A','B'].forEach(side=>charts['map'+side].on('click',p=>{
    const c=byName(p.name); if(c){state.focus=c;drawRadar();drawRank();}
  }));
  window.addEventListener('resize',()=>Object.keys(charts).forEach(k=>charts[k].resize()));

  // 「上次更新时间」初值 = 真实快照生成时间；若本机有上次刷新记录则优先显示
  setLastUpdate(D.feed.last_update,'快照');
  try{
    const s=localStorage.getItem('p4_last_update');
    if(s) setLastUpdate(s,localStorage.getItem('p4_update_tag')||'本机上次刷新');
  }catch(e){}
  $('refreshSource').textContent='数据源：本地快照 '+D.feed.snapshot+' · '+D.feed.key_count+
    ' 个键 · 上游抓取 '+String(D.feed.source_fetched_at||'').slice(0,16).replace('T',' ');

  drawMaps(); drawRadar(); drawRank(); drawTrend(); drawWatch(); drawNotes();
  $('boot').style.display='none';
  window.MD_READY = true;
}
if(typeof echarts==='undefined'){
  $('boot').innerHTML='地图组件未载入（请检查同目录资产）；评分台账与报告不受影响。';
}else{ init(); }
})();
