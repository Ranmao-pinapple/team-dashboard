#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成外协工厂月拉动计划网页 (宁波互盛/江苏诚丰) — CI 仓库内版本, 读 data/orders.json 本地生成"""
import json, os, datetime

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

# ---------- 读取数据 ----------
orders = json.load(open(f"{BASE}/orders.json"))
YEAR = orders.get("year", 2026)

# 客户物料号（51 开头那串），从订单台账 orders_data.json 的 part_code 取
# 键同时放「零件名(去掉末尾图号)」和「完整 part」，前端按零件名匹配
def _name_of(p):
    p = (p or "").strip()
    i = p.rfind(" ")
    return p[:i] if i > 0 else p

MAT_MAP = {}
try:
    _od = json.load(open(f"{BASE}/orders_data.json"))
    for _o in _od.get("orders", []):
        _p = (_o.get("part") or "").strip()
        _c = (_o.get("part_code") or "").strip()
        if _p and _c:
            MAT_MAP.setdefault(_name_of(_p), _c)
            MAT_MAP.setdefault(_p, _c)
except Exception:
    pass
# data/part_mat.json 是汇总过的「零件名→物料号」映射，优先级高于台账
try:
    _pm = json.load(open(f"{BASE}/part_mat.json"))
    for _k, _v in (_pm.get("norm") or {}).items():
        MAT_MAP.setdefault(_k, _v)
    for _k, _v in (_pm.get("exact") or {}).items():
        MAT_MAP.setdefault(_k, _v)
except Exception:
    pass


def _norm(s):
    s = (s or "").strip()
    for ch in " -_()（）·×*/　":
        s = s.replace(ch, "")
    return s.lower()


def mat_for(part):
    """零件名 → 客户物料号(51开头)；查不到返回空串"""
    p = (part or "").strip()
    i = p.rfind(" ")
    nm = p[:i] if i > 0 else p
    hit = MAT_MAP.get(nm) or MAT_MAP.get(p) or MAT_MAP.get(_norm(nm)) or MAT_MAP.get(_norm(p))
    if hit and hit.startswith("51"):
        return hit
    n = _norm(nm)
    for k, v in MAT_MAP.items():
        if not v.startswith("51"):
            continue
        nk = _norm(k)
        if nk and (nk == n or nk.startswith(n) or n in nk):
            return v
    return ""
BASE_MONTHS = ["6", "7", "8", "9"]      # 固定显示的基础月份(和看板一致)
MONTH_NAMES = {"6": "6月", "7": "7月", "8": "8月", "9": "9月"}

def months_for(rows):
    """基础 6-9 月 + 该页数据里真有量的月份(自动把10月等加上, 没数据不会多出空月份)"""
    extra = sorted({m for r in rows for m, arr in (r.get("daily") or {}).items()
                    if any(arr) and m not in BASE_MONTHS}, key=int)
    return BASE_MONTHS + extra

def supplier_rows(supplier):
    return [r for r in orders["rows"] if r.get("supplier") == supplier and r.get("makeType") == "外协"]

HUSHENG = supplier_rows("宁波互盛")
CHENGFENG = supplier_rows("江苏诚丰")
XINJIUYUE = supplier_rows("新久玥")
SHUNTUO = supplier_rows("常州顺拓")
# 自制件（上海泰瑞生产）→ 内部生产计划用页面, 与外协页同款表格但不带外协反馈区
TAIRUI = [r for r in orders["rows"] if r.get("makeType") == "自制"]

# ---------- HTML 模板 ----------
TMPL = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>月拉动计划 · {supplier}</title>
<style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ font-family:"Microsoft YaHei","PingFang SC",sans-serif; background:#f5f6f8; color:#171a20; padding:20px; }}
  .wrap {{ max-width:1280px; margin:0 auto; background:#fff; border-radius:12px; box-shadow:0 2px 12px rgba(0,0,0,.06); padding:24px; }}
  .head {{ display:flex; justify-content:space-between; align-items:center; border-bottom:2px solid #e82127; padding-bottom:14px; margin-bottom:16px; }}
  h1 {{ font-size:20px; color:#171a20; }}
  h1 span {{ color:#e82127; }}
  .meta {{ font-size:12px; color:#8a8f98; }}
  .month-bar {{ display:flex; gap:8px; margin-bottom:14px; }}
  .month-bar button {{ padding:6px 18px; border:1px solid #d8dbe0; background:#fff; border-radius:8px; cursor:pointer; font-size:13px; }}
  .month-bar button.active {{ background:#e82127; color:#fff; border-color:#e82127; font-weight:700; }}
  .sum-line {{ font-size:13px; color:#555; margin-bottom:10px; }}
  .sum-line b {{ color:#e82127; font-size:16px; }}
  table {{ width:100%; border-collapse:collapse; font-size:11.5px; }}
  th, td {{ border:1px solid #e4e6ea; padding:4px 2px; text-align:center; white-space:nowrap; }}
  th {{ background:#f0f2f5; font-weight:600; position:sticky; top:0; }}
  td.part {{ text-align:left; min-width:220px; padding-left:8px; font-weight:600; background:#fff; position:sticky; left:0; }}
  tr.total-row td {{ background:#fff3cd; font-weight:700; }}
  td.weekend {{ background:#faf3f0; }}
  td.zero {{ color:#c8cbd0; }}
  .foot {{ margin-top:14px; font-size:11px; color:#8a8f98; text-align:right; }}
  .dn-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:8px; }}
  .dn-grid label {{ display:block; font-size:11.5px; color:#8a8f98; margin-bottom:2px; }}
  .dn-grid input {{ width:100%; padding:6px 8px; border:1px solid #dfe2e7; border-radius:6px; font-size:12px; }}
  #dnPaper h2 {{ font-size:20px; text-align:center; letter-spacing:4px; margin:0 0 2px; }}
  #dnPaper .en {{ font-size:11px; color:#8a8f98; text-align:center; letter-spacing:2px; margin-bottom:14px; }}
  #dnPaper .dmeta {{ display:grid; grid-template-columns:1fr 1fr; gap:4px 18px; font-size:12.5px; margin-bottom:12px; }}
  #dnPaper .dmeta div {{ border-bottom:1px dotted #d8dbe0; padding:3px 0; }}
  #dnPaper table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  #dnPaper th, #dnPaper td {{ border:1px solid #333; padding:6px 6px; text-align:center; }}
  #dnPaper th {{ background:#f2f2f2; }}
  #dnPaper td.nm {{ text-align:left; }}
  #dnPaper .sign {{ display:grid; grid-template-columns:1fr 1fr; gap:30px; margin-top:26px; font-size:12.5px; }}
  #dnPaper .sign div {{ border-top:1px solid #333; padding-top:6px; }}
  #dnPaper .dn-sheet + .dn-sheet {{ margin-top:26px; padding-top:18px; border-top:2px dashed #c8cdd4; }}
  @page {{ size: A4 landscape; margin: 7mm 6mm; }}
  @media print {{ body {{ padding:0; background:#fff; }} .wrap {{ box-shadow:none; border-radius:0; max-width:none !important; }} .month-bar {{ display:none; }}
    .no-print {{ display:none !important; }}
    div[style*="overflow-x"] {{ overflow:visible !important; }}
    th {{ position:static !important; }}
    td.part {{ position:static !important; min-width:0 !important; }}
    thead {{ display:table-header-group; }}
    tr {{ break-inside:avoid; page-break-inside:avoid; }}
    table#pt {{ min-width:0 !important; zoom:0.78; }}
    body.dn-print .wrap {{ display:none !important; }}
    body.dn-print #dnModal {{ position:static !important; display:block !important; background:#fff !important; padding:0 !important; }}
    body.dn-print #dnModal .noprint {{ display:none !important; }}
    body.dn-print #dnPaper {{ max-width:none !important; box-shadow:none !important; border:0 !important; padding:0 !important; }}
    body.dn-print #dnPaper .dn-sheet + .dn-sheet {{ page-break-before:always; break-before:page; border-top:0 !important; margin-top:0 !important; padding-top:0 !important; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <div class="head">
    <h1>📋 月拉动计划 · <span>{supplier}</span></h1>
    <div class="meta">臻畅/泰瑞 · 销售四部 &nbsp;|&nbsp; 数据更新：{updated}</div>
  </div>
  <div class="month-bar" id="monthBar"></div>
  <div class="no-print" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
    <button id="confirmBtn" onclick="openConfirm()" style="background:#e82127;color:#fff;border:none;border-radius:8px;padding:10px 22px;font-size:14px;font-weight:700;cursor:pointer;box-shadow:0 2px 6px rgba(232,33,39,.3)">✅ 能按期完成 · 可执行拉动</button>
    <button id="delayBtn" onclick="openDelay()" style="background:#fff;color:#b45309;border:1px solid #f0c36d;border-radius:8px;padding:10px 22px;font-size:14px;font-weight:700;cursor:pointer">⚠️ 无法按期完成 · 反馈交期</button>
    <button onclick="window.print()" style="background:#fff;color:#334155;border:1px solid #d6dae0;border-radius:8px;padding:10px 18px;font-size:14px;font-weight:700;cursor:pointer">🖨 打印 / 存PDF（A4横版·含全月）</button>
    <span id="confirmState" style="font-size:12px;color:#8a8f98"></span>
  </div>
  <div class="sum-line" id="sumLine"></div>
  <div style="overflow-x:auto"><table id="pt"><thead id="ptHead"></thead><tbody id="ptBody"></tbody></table></div>
  <div class="no-print" style="margin-top:18px;border:1px solid #f0d9a8;border-radius:10px;padding:12px 14px;background:#fffdf7">
    <h2 id="shipTitle" style="font-size:15px;margin:0 0 4px;color:#b45309">📦 本周发货情况填报</h2>
    <div style="font-size:12px;color:#8a8f98;margin-bottom:8px">请填写本周（周一~周日）<b>实际发货件数</b>；缺货/延期的在备注里写明原因与预计发货日。填完点「提交」，邮件会自动带好。</div>
    <div id="shipBox" style="overflow-x:auto"></div>
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:10px">
      <button onclick="submitShip()" style="background:#e82127;color:#fff;border:none;border-radius:8px;padding:9px 20px;font-size:14px;font-weight:700;cursor:pointer">📤 提交本周发货情况</button>
      <button onclick="copyShip()" style="background:#fff;color:#334155;border:1px solid #d6dae0;border-radius:8px;padding:9px 18px;font-size:13px;cursor:pointer">📋 复制表格</button>
      <span id="shipState" style="font-size:12px;color:#8a8f98"></span>
    </div>
    <div style="margin-top:12px;padding-top:10px;border-top:1px dashed #f0d9a8">
      <div style="font-size:13px;font-weight:700;color:#b45309;margin-bottom:6px">📎 签收单上传</div>
      <div style="font-size:12px;color:#8a8f98;margin-bottom:8px">选好本周签收单（照片可多张 / PDF）→ 点「📧 发邮件给臻畅」，会直接打开邮件编辑界面：<b>收件人 xufeng_cao@zhenchang.group 已填好，签收单已作为附件带上</b>，点发送即可。手机端也可点「📱 分享到微信」。照片会自动压缩，不影响看清。</div>
      <input id="podFiles" type="file" accept="image/*,application/pdf" multiple onchange="onPodPick(event)" style="font-size:12px">
      <div id="podList" style="font-size:12px;color:#334155;margin-top:6px;line-height:1.7"></div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:8px">
        <button onclick="mailPod()" style="background:#16a34a;color:#fff;border:none;border-radius:8px;padding:8px 16px;font-size:13px;font-weight:700;cursor:pointer">📧 发邮件给臻畅（已带附件）</button>
        <button onclick="sharePod()" style="background:#fff;color:#334155;border:1px solid #d6dae0;border-radius:8px;padding:8px 16px;font-size:13px;cursor:pointer">📱 分享到微信</button>
        <button onclick="downloadPod()" style="background:#fff;color:#334155;border:1px solid #d6dae0;border-radius:8px;padding:8px 16px;font-size:13px;cursor:pointer">⬇️ 下载签收单</button>
        <button onclick="copyMail()" style="background:#fff;color:#334155;border:1px solid #d6dae0;border-radius:8px;padding:8px 16px;font-size:13px;cursor:pointer">📧 复制我们的邮箱</button>
        <span id="podState" style="font-size:12px;color:#8a8f98"></span>
      </div>
    </div>
  </div>
  <div class="no-print" style="margin-top:18px;border:1px solid #cfe3d4;border-radius:10px;padding:12px 14px;background:#f7fdf9">
    <h2 style="font-size:15px;margin:0 0 4px;color:#0f7a3d">🧾 生成发货单</h2>
    <div style="font-size:12px;color:#8a8f98;margin-bottom:10px">固定信息已设好；每次只需在下面填 <b>本次发货数量</b> → 点「生成发货单」。<b style="color:#0f7a3d">若同时有凯华9000厂 / 济南厂 / 芜湖厂的件，会自动按工厂拆成多张发货单（各自单号/抬头/地址/收货人）。</b></div>
    <div class="dn-grid" style="margin-bottom:12px">
      <div><label>发货单位 <span style="color:#0f7a3d;font-size:11px">固定</span></label><input id="dnFrom" readonly style="background:#f2f4f6;color:#334155;cursor:not-allowed"></div>
      <div><label>发货联系人 / 电话 <span style="color:#0f7a3d;font-size:11px">固定</span></label><input id="dnFromContact" readonly style="background:#f2f4f6;color:#334155;cursor:not-allowed"></div>
      <div><label>默认收货工厂 <span style="color:#8a8f98;font-size:11px">未标注零件归此厂</span></label><select id="dnPlant" onchange="applyPlant()" style="width:100%;padding:6px 8px;border:1px solid #dfe2e7;border-radius:6px;font-size:12px;background:#fff"></select></div>
      <div><label>收货单位</label><input id="dnTo" readonly style="background:#f2f4f6;color:#334155;cursor:not-allowed"></div>
      <div><label>收货联系人 / 电话</label><input id="dnContact" readonly style="background:#f2f4f6;color:#334155;cursor:not-allowed"></div>
      <div><label>收货地址</label><input id="dnAddr" readonly style="background:#f2f4f6;color:#334155;cursor:not-allowed"></div>
      <div><label>单号前缀 <span style="color:#0f7a3d;font-size:11px">固定</span></label><input id="dnPrefix" readonly style="background:#f2f4f6;color:#334155;cursor:not-allowed"></div>
      <div><label>发货日期</label><input id="dnDate" type="date" onchange="saveDNMeta()"></div>
    </div>
    <div id="dnBox" style="overflow-x:auto"></div>
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:10px">
      <button onclick="genDN()" style="background:#0f7a3d;color:#fff;border:none;border-radius:8px;padding:9px 20px;font-size:14px;font-weight:700;cursor:pointer">🧾 生成发货单</button>
      <button onclick="copyDN()" style="background:#fff;color:#334155;border:1px solid #d6dae0;border-radius:8px;padding:9px 18px;font-size:13px;cursor:pointer">📋 复制文本</button>
      <button onclick="resetDN()" style="background:#fff;color:#8a8f98;border:1px solid #e4e6ea;border-radius:8px;padding:9px 14px;font-size:13px;cursor:pointer">清空数量</button>
      <span id="dnState" style="font-size:12px;color:#8a8f98"></span>
    </div>
  </div>
  <div id="dnModal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:9999;overflow:auto;padding:22px">
    <div style="max-width:820px;margin:0 auto;background:#fff;border-radius:10px;padding:24px 28px;box-shadow:0 10px 40px rgba(0,0,0,.3)" id="dnPaper"></div>
  </div>
  <div class="foot">※ 数量单位：件（pcs）· 按客户拉动计划排产，如有变动以最新通知为准</div>
</div>
<script>
const SUPPLIER = {supplier_json};
const MAT_MAP = {mat_map_json};   // 零件名 → 客户物料号(51开头)
const DATA = {rows_json};
const YEAR = {year};
const MONTHS = {months_json};
const MONTH_NAMES = {month_names_json};
const NOWM = String(new Date().getMonth() + 1);\nlet curMonth = (MONTHS.indexOf(NOWM) >= 0) ? NOWM : MONTHS[MONTHS.length - 1];
const dim = m => new Date(YEAR, parseInt(m), 0).getDate();
const fmt = n => (n||0).toLocaleString();
document.getElementById('monthBar').innerHTML = MONTHS.map(m =>
  `<button class="${{m===curMonth?'active':''}}" onclick="switchM('${{m}}')">${{MONTH_NAMES[m]}}</button>`).join('');
function switchM(m) {{ curMonth = m; render(); }}
function render() {{
  const dim = new Date(YEAR, parseInt(curMonth), 0).getDate();
  let head = '<tr><th>零件名称</th>';
  for (let d=1; d<=dim; d++) {{
    const dt = new Date(YEAR, parseInt(curMonth)-1, d);
    const wk = ['日','一','二','三','四','五','六'][dt.getDay()];
    const we = dt.getDay()===0 || dt.getDay()===6;
    head += `<th class="${{we?'weekend':''}}">${{d}}<br><span style="font-weight:400;font-size:10px;color:#8a8f98">${{wk}}</span></th>`;
  }}
  head += '<th>月合计</th></tr>';
  document.getElementById('ptHead').innerHTML = head;
  let body = '', grand = 0;
  DATA.forEach(r => {{
    const arr = r.daily[curMonth] || [];
    const wk = (r.wkPlan && r.wkPlan[curMonth]) || null;
    let sum = 0;
    let cells = '';
    for (let d=0; d<dim; d++) {{
      if (wk && (d+1)===wk.start) {{
        cells += `<td colspan="${{wk.end-wk.start+1}}" style="background:#e8f0fe;font-weight:700;color:#1f4e79">本周计划 ${{fmt(wk.qty)}}</td>`;
        sum += wk.qty;
        d = wk.end - 1;
        continue;
      }}
      const v = arr[d] || 0;
      sum += v;
      const dt = new Date(YEAR, parseInt(curMonth)-1, d+1);
      const we = dt.getDay()===0 || dt.getDay()===6;
      cells += `<td class="${{v===0?'zero':''}} ${{we?'weekend':''}}">${{v?fmt(v):''}}</td>`;
    }}
    grand += sum;
    body += `<tr><td class="part">${{r.part}}</td>${{cells}}<td style="font-weight:700">${{fmt(sum)}}</td></tr>`;
  }});
  body += `<tr class="total-row"><td>合计（{supplier}）</td>`;
  const arrs = DATA.map(r => r.daily[curMonth] || []);
  const wkRanges = {{}};
  DATA.forEach(r => {{ const w = (r.wkPlan && r.wkPlan[curMonth]) || null; if (w) wkRanges[w.start] = w; }});
  for (let d=0; d<dim; d++) {{
    const w = wkRanges[d+1];
    if (w) {{
      let s = 0;
      for (let i=d; i<=w.end-1; i++) {{ arrs.forEach(a => s += a[i]||0); }}
      DATA.forEach(r => {{ const ww=(r.wkPlan&&r.wkPlan[curMonth])||null; if (ww && ww.start===w.start) s += ww.qty; }});
      body += `<td colspan="${{w.end-w.start+1}}" style="background:#fff3cd;font-weight:700">${{s?fmt(s):''}}</td>`;
      d = w.end - 1;
      continue;
    }}
    let s = 0; arrs.forEach(a => s += a[d]||0);
    body += `<td>${{s?fmt(s):''}}</td>`;
  }}
  body += `<td>${{fmt(grand)}}</td></tr>`;
  document.getElementById('ptBody').innerHTML = body;
  document.getElementById('sumLine').innerHTML = `${{MONTH_NAMES[curMonth]}} 拉动总量：<b>${{fmt(grand)}}</b> 件 · 共 ${{DATA.length}} 个零件`;
}}
render();

// ===== 确认收到 · 一键回执 =====
const RECEIVER_EMAIL = 'xufeng_cao@zhenchang.group';
// ===== 直连提交：不依赖客户手机上的邮件客户端，点一次就到臻畅邮箱 =====
const FORM_ENDPOINT = 'https://formsubmit.co/ajax/xufeng_cao@zhenchang.group';
function sendMail(subjRaw, bodyText, cb) {{
  fetch(FORM_ENDPOINT, {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json', 'Accept': 'application/json'}},
    body: JSON.stringify({{_subject: subjRaw, _template: 'box', _captcha: 'false', 内容: bodyText}})
  }}).then(function (r) {{ return r.json(); }}).then(function (j) {{
    cb(String(j.success) === 'true', j.message || '');
  }}).catch(function (e) {{ cb(false, (e && e.message) ? e.message : '网络错误'); }});
}}
function mailtoFallback(subjRaw, bodyText) {{
  location.href = 'mailto:' + RECEIVER_EMAIL + '?subject=' + encodeURIComponent(subjRaw) + '&body=' + encodeURIComponent(bodyText);
}}
const CONFIRM_KEY = 'sup_confirm_' + SUPPLIER;
function grandTotal(m) {{
  return DATA.reduce((s,r)=>{{ const w=(r.wkPlan&&r.wkPlan[m])||null; return s+((r.daily[m]||[]).reduce((a,b)=>a+(b||0),0))+(w?w.qty:0); }},0);
}}
function renderConfirmState() {{
  const done = localStorage.getItem(CONFIRM_KEY);
  const btn = document.getElementById('confirmBtn');
  const st = document.getElementById('confirmState');
  if (done) {{
    btn.innerHTML = '✅ 已反馈（' + done + '）';
    btn.style.background = '#16a34a';
    btn.style.boxShadow = 'none';
    st.textContent = '已向臻畅发送反馈，如计划有变请重新点击';
  }} else {{
    st.textContent = '能按期完成点 ✅；做不到请点 ⚠️ 反馈交期（自动带上原因与预计完成日期）';
  }}
}}
function openConfirm() {{
  const total = grandTotal(curMonth);
  const now = new Date();
  const ts = now.getFullYear() + '-' + String(now.getMonth()+1).padStart(2,'0') + '-' + String(now.getDate()).padStart(2,'0') + ' ' + String(now.getHours()).padStart(2,'0') + ':' + String(now.getMinutes()).padStart(2,'0');
  const subject = encodeURIComponent('【外协确认】' + SUPPLIER + ' 能按期完成 ' + MONTH_NAMES[curMonth] + '月拉动计划');
  const body = encodeURIComponent(
    SUPPLIER + ' 确认收到 ' + MONTH_NAMES[curMonth] + ' 月拉动计划，可执行订单拉动。\\n\\n' +
    '■ 供应商：' + SUPPLIER + '\\n' +
    '■ 计划月份：' + MONTH_NAMES[curMonth] + '月\\n' +
    '■ 零件数：' + DATA.length + ' 件\\n' +
    '■ 拉动总量：' + total.toLocaleString() + ' 件\\n' +
    '■ 确认时间：' + ts + '\\n' +
    '■ 页面：' + location.href + '\\n\\n' +
    '如有疑问请联系臻畅销售四部。'
  );
  const subjRaw = decodeURIComponent(subject), bodyRaw = decodeURIComponent(body);
  if (confirm('确认【' + SUPPLIER + '】已收到 ' + MONTH_NAMES[curMonth] + ' 月拉动计划（共 ' + DATA.length + ' 个零件 / ' + total.toLocaleString() + ' 件），并通知臻畅可执行订单拉动？')) {{
    sendMail(subjRaw, bodyRaw, function (ok, msg) {{
      if (ok) {{ alert('✅ 已直接提交给臻畅，无需再发邮件。'); }}
      else {{ mailtoFallback(subjRaw, bodyRaw); alert('直连提交未成功（' + msg + '），已改用邮件方式，请点发送。'); }}
    }});
    localStorage.setItem(CONFIRM_KEY, MONTH_NAMES[curMonth] + '月 ' + ts);
    renderConfirmState();
  }}
}}
// ===== 无法按期完成 → 反馈原因与交期 =====
const NL = `
`;
function openDelay() {{
  const total = grandTotal(curMonth);
  const now = new Date();
  const ts = now.getFullYear() + '-' + String(now.getMonth()+1).padStart(2,'0') + '-' + String(now.getDate()).padStart(2,'0') + ' ' + String(now.getHours()).padStart(2,'0') + ':' + String(now.getMinutes()).padStart(2,'0');
  const why = prompt('请说明无法按期完成的原因（产能/模具/材料/交期等）：', '');
  if (why === null) return;
  const eta = prompt('预计什么时候可以完成？请填日期，例如 2026-10-08：', '');
  if (eta === null) return;
  const qty = prompt('本月计划 ' + total.toLocaleString() + ' 件，实际能完成多少件？（可留空）', '');
  if (qty === null) return;
  const subject = encodeURIComponent('【外协确认】' + SUPPLIER + ' 无法按期完成 ' + MONTH_NAMES[curMonth] + '月拉动计划');
  const body = encodeURIComponent(
    SUPPLIER + ' 反馈：' + MONTH_NAMES[curMonth] + ' 月拉动计划无法按期完成。' + NL + NL +
    '■ 供应商：' + SUPPLIER + NL +
    '■ 计划月份：' + MONTH_NAMES[curMonth] + ' 月' + NL +
    '■ 计划总量：' + total.toLocaleString() + ' 件 / ' + DATA.length + ' 个零件' + NL +
    '■ 实际可完成：' + (qty ? qty + ' 件' : '（未填）') + NL +
    '■ 原因：' + (why || '（未填）') + NL +
    '■ 预计完成日期：' + (eta || '（未填）') + NL +
    '■ 反馈时间：' + ts + NL +
    '■ 页面：' + location.href + NL + NL +
    '请臻畅确认调整后的拉动计划。'
  );
  const subjD = '【外协确认】' + SUPPLIER + ' 无法按期完成 ' + MONTH_NAMES[curMonth] + '月拉动计划';
  const bodyD = decodeURIComponent(body);
  sendMail(subjD, bodyD, function (ok, msg) {{
    if (ok) {{ alert('✅ 已直接提交给臻畅，无需再发邮件。'); }}
    else {{ mailtoFallback(subjD, bodyD); alert('直连提交未成功（' + msg + '），已改用邮件方式，请点发送。'); }}
  }});
  localStorage.setItem(CONFIRM_KEY, MONTH_NAMES[curMonth] + '月 需延期' + (eta ? ' 至 ' + eta : '') + ' (' + ts + ')');
  renderConfirmState();
}}
// ===== 本周发货情况填报 =====
function p2(n) {{ return String(n).padStart(2,'0'); }}
function dstr(d) {{ return d.getFullYear() + '-' + p2(d.getMonth()+1) + '-' + p2(d.getDate()); }}
function thisWeekRange() {{
  const today = new Date(); today.setHours(0,0,0,0);
  const day = today.getDay();                       // 0=周日
  const start = new Date(today); start.setDate(today.getDate() + (day === 0 ? -6 : 1 - day));  // 本周一
  const end = new Date(start); end.setDate(start.getDate() + 6);                               // 本周日
  return [start, end];
}}
function planFor(r, s0, e0) {{
  let s = 0; const d = new Date(s0);
  while (d <= e0) {{
    const arr = (r.daily && r.daily[String(d.getMonth()+1)]) || [];
    s += arr[d.getDate()-1] || 0;
    d.setDate(d.getDate() + 1);
  }}
  // 周计划：只有周总量、无具体日期 → 按交集天数比例计入
  if (r.wkPlan) {{
    Object.keys(r.wkPlan).forEach(function (m) {{
      const w = r.wkPlan[m], mi = parseInt(m) - 1;
      const ws = new Date(YEAR, mi, w.start), we = new Date(YEAR, mi, w.end);
      const a = new Date(Math.max(ws.getTime(), new Date(s0).getTime()));
      const b = new Date(Math.min(we.getTime(), new Date(e0).getTime()));
      if (a <= b) {{
        const tot = Math.round((we - ws) / 86400000) + 1;
        const hit = Math.round((b - a) / 86400000) + 1;
        s += Math.round(w.qty * hit / tot);
      }}
    }});
  }}
  return s;
}}
let SHIP_ROWS = [];
function monthPlanOf(r) {{
  const arr = (r.daily && r.daily[curMonth]) || [];
  let s = 0; for (let i = 0; i < arr.length; i++) s += (arr[i] || 0);
  const w = (r.wkPlan && r.wkPlan[curMonth]) || null;
  if (w) s += w.qty;
  return s;
}}
function renderShip() {{
  const rg = thisWeekRange(), s0 = rg[0], e0 = rg[1];
  const withPlan = DATA.filter(function (r) {{ return planFor(r, s0, e0) > 0; }}).length;
  document.getElementById('shipTitle').textContent = '📦 本周发货情况填报 · ' + dstr(s0) + ' ~ ' + dstr(e0) +
    '（本页 ' + DATA.length + ' 个零件，本周有计划 ' + withPlan + ' 个；无计划的也照列，有发就填）';
  SHIP_ROWS = [];
  DATA.forEach(function (r, i) {{
    SHIP_ROWS.push({{i: i, part: r.part, plan: planFor(r, s0, e0), mplan: monthPlanOf(r)}});
  }});
  let h = '<table><thead><tr><th>零件</th><th>本周计划(件)</th><th>' + MONTH_NAMES[curMonth] + '计划(件)</th><th>实际发货(件)</th><th>发货日期</th><th>备注(缺料/延期原因)</th></tr></thead><tbody>';
  SHIP_ROWS.forEach((x, k) => {{
    const pd = x.plan ? x.plan.toLocaleString() : '<span style="color:#c8cbd0">—</span>';
    const md = x.mplan ? x.mplan.toLocaleString() : '<span style="color:#c8cbd0">—</span>';
    h += '<tr><td class="part">' + x.part + '</td><td>' + pd + '</td><td>' + md + '</td>' +
      '<td><input class="shq" data-k="' + k + '" type="number" min="0" style="width:96px;padding:4px;border:1px solid #dfe2e7;border-radius:6px;text-align:right"></td>' +
      '<td><input class="shd" data-k="' + k + '" type="text" placeholder="如 9/16" style="width:80px;padding:4px;border:1px solid #dfe2e7;border-radius:6px"></td>' +
      '<td><input class="shr" data-k="' + k + '" type="text" placeholder="如 缺料延期至9/22" style="width:180px;padding:4px;border:1px solid #dfe2e7;border-radius:6px"></td></tr>';
  }});
  h += '</tbody></table>';
  document.getElementById('shipBox').innerHTML = h;
}}
function shipLines() {{
  const rg = thisWeekRange();
  let tp = 0, ta = 0, unfilled = 0, lines = [];
  SHIP_ROWS.forEach((x, k) => {{
    const q = document.querySelector('.shq[data-k="' + k + '"]');
    const dv = document.querySelector('.shd[data-k="' + k + '"]');
    const rv = document.querySelector('.shr[data-k="' + k + '"]');
    const act = (q && q.value !== '') ? parseInt(q.value, 10) : null;
    if (x.plan > 0) {{ tp += x.plan; if (act === null) unfilled++; }}
    ta += (act || 0);
    if (act === null && x.plan === 0 && !(rv && rv.value)) return;   // 无计划且没填的零件不进邮件
    lines.push('• ' + x.part + '｜本周计划 ' + x.plan + '｜' + MONTH_NAMES[curMonth] + '计划 ' + x.mplan + '｜实际 ' + (act === null ? '未填' : act) +
      (dv && dv.value ? '｜发货 ' + dv.value : '') + (rv && rv.value ? '｜' + rv.value : ''));
  }});
  const rate = tp ? Math.round(ta / tp * 1000) / 10 : 0;
  return {{lines: lines, tp: tp, ta: ta, rate: rate, unfilled: unfilled, rg: rg}};
}}
function submitShip() {{
  const d = shipLines();
  const now = new Date();
  const ts = dstr(now) + ' ' + p2(now.getHours()) + ':' + p2(now.getMinutes());
  const subject = encodeURIComponent('【外协发货】' + SUPPLIER + ' ' + dstr(d.rg[0]) + '~' + dstr(d.rg[1]) + ' 发货情况');
  const body = SUPPLIER + ' 本周发货情况反馈' + NL + NL +
    '■ 供应商：' + SUPPLIER + NL +
    '■ 周次：' + dstr(d.rg[0]) + ' ~ ' + dstr(d.rg[1]) + NL +
    '■ 计划总量：' + d.tp.toLocaleString() + ' 件' + NL +
    '■ 实际发货：' + d.ta.toLocaleString() + ' 件' + NL +
    '■ 达成率：' + d.rate + '%' + NL +
    '■ 未填零件：' + d.unfilled + ' 个' + NL +
    '■ 填报时间：' + ts + NL + NL + '明细：' + NL + d.lines.join(NL);
  const subjS = '【外协发货】' + SUPPLIER + ' ' + dstr(d.rg[0]) + '~' + dstr(d.rg[1]) + ' 发货情况';
  const st = document.getElementById('shipState');
  st.textContent = '提交中…';
  sendMail(subjS, body, function (ok, msg) {{
    if (ok) {{
      st.textContent = '✅ 已提交给臻畅（' + ts + '），无需再发邮件';
      alert('✅ 本周发货情况已直接提交给臻畅，不需要再转发或复制粘贴。');
    }} else {{
      mailtoFallback(subjS, body);
      st.textContent = '直连失败，已改用邮件方式（' + ts + '）';
      alert('直连提交未成功（' + msg + '），已改用邮件方式，请点发送。');
    }}
  }});
}}
function copyShip() {{
  const d = shipLines();
  const txt = '【' + SUPPLIER + '】本周发货情况 ' + dstr(d.rg[0]) + '~' + dstr(d.rg[1]) + NL +
    '计划 ' + d.tp + ' 件 / 实际 ' + d.ta + ' 件 / 达成率 ' + d.rate + '%' + NL + d.lines.join(NL);
  const st = document.getElementById('shipState');
  if (navigator.clipboard) {{ navigator.clipboard.writeText(txt).then(() => {{ st.textContent = '已复制，可直接粘贴到微信发给臻畅'; }}).catch(() => {{ window.prompt('复制以下内容：', txt); }}); }}
  else {{ window.prompt('复制以下内容：', txt); }}
}}
// ===== 签收单上传(静态页无服务器: 压缩后分享到微信/邮件 或 下载) =====
let POD = [];
function onPodPick(e) {{
  const fs = Array.from((e.target && e.target.files) || []);
  POD = [];
  const st = document.getElementById('podState');
  if (!fs.length) {{ document.getElementById('podList').textContent = ''; st.textContent = ''; return; }}
  st.textContent = '处理中…';
  let pending = fs.length;
  function done() {{ pending--; if (pending <= 0) renderPod(); }}
  fs.forEach(f => {{
    if (f.type && f.type.indexOf('image') === 0) {{
      compressImg(f).then(c => {{ POD.push({{name: f.name.replace(/\.[^.]+$/, '') + '.jpg', blob: c}}); done(); }});
    }} else {{ POD.push({{name: f.name, blob: f}}); done(); }}
  }});
}}
function compressImg(file) {{
  return new Promise(res => {{
    const img = new Image();
    img.onload = () => {{
      const maxW = 1600, sc = Math.min(1, maxW / img.width);
      const c = document.createElement('canvas');
      c.width = Math.round(img.width * sc); c.height = Math.round(img.height * sc);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      c.toBlob(b => res(b || file), 'image/jpeg', 0.82);
    }};
    img.onerror = () => res(file);
    img.src = URL.createObjectURL(file);
  }});
}}
function renderPod() {{
  let kb = 0;
  POD.forEach(x => {{ kb += (x.blob.size || 0); }});
  document.getElementById('podList').innerHTML = POD.map((x, i) => (i + 1) + '. ' + x.name + '（' + Math.round((x.blob.size || 0) / 1024) + 'KB）').join('<br>');
  document.getElementById('podState').textContent = '已选 ' + POD.length + ' 个文件，合计 ' + Math.round(kb / 1024) + 'KB';
}}
function b64u8(s) {{
  const bytes = new TextEncoder().encode(s);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}}
function wrap76(s) {{ return s.replace(/(.{{76}})/g, '$1\\r\\n'); }}
function blobToB64(blob) {{
  return new Promise(res => {{
    const fr = new FileReader();
    fr.onload = () => {{ const d = String(fr.result || ''); res(d.slice(d.indexOf(',') + 1)); }};
    fr.onerror = () => res('');
    fr.readAsDataURL(blob);
  }});
}}
// 点一下 → 生成 .eml 邮件文件(收件人/主题/正文/附件全填好) → 打开即进入邮件编辑界面
function mailPod() {{
  const st = document.getElementById('podState');
  if (!POD.length) {{ st.textContent = '请先选择签收单文件'; return; }}
  st.textContent = '正在生成邮件…';
  (async function () {{
    const now = new Date();
    const subj = '【签收单】' + SUPPLIER + ' ' + dstr(now) + ' 发货签收单（' + POD.length + ' 个文件）';
    const body = '臻畅你好：' + NL + NL + SUPPLIER + ' 本周发货签收单见附件，共 ' + POD.length + ' 个文件。' + NL +
      '发送时间：' + dstr(now) + ' ' + p2(now.getHours()) + ':' + p2(now.getMinutes()) + NL;
    const B = '----=_zc_' + Math.random().toString(36).slice(2);
    let eml = 'To: ' + RECEIVER_EMAIL + '\\r\\n' +
      'Subject: =?UTF-8?B?' + b64u8(subj) + '?=\\r\\n' +
      'MIME-Version: 1.0\\r\\n' +
      'Content-Type: multipart/mixed; boundary="' + B + '"\\r\\n\\r\\n';
    eml += '--' + B + '\\r\\nContent-Type: text/plain; charset=UTF-8\\r\\nContent-Transfer-Encoding: base64\\r\\n\\r\\n' +
      wrap76(b64u8(body)) + '\\r\\n\\r\\n';
    for (let i = 0; i < POD.length; i++) {{
      const x = POD[i];
      const b64 = await blobToB64(x.blob);
      if (!b64) continue;
      const ct = x.blob.type || 'application/octet-stream';
      const ext = (x.name.match(/\\.[^.]+$/) || [''])[0];
      const fn = 'receipt_' + (i + 1) + ext;   // 附件名用英文，避免个别邮件客户端乱码
      eml += '--' + B + '\\r\\nContent-Type: ' + ct + '; name="' + fn + '"\\r\\n' +
        'Content-Transfer-Encoding: base64\\r\\nContent-Disposition: attachment; filename="' + fn + '"\\r\\n\\r\\n' +
        wrap76(b64) + '\\r\\n\\r\\n';
    }}
    eml += '--' + B + '--\\r\\n';
    const url = URL.createObjectURL(new Blob([eml], {{type: 'message/rfc822'}}));
    const a = document.createElement('a');
    a.href = url; a.download = '签收单_' + SUPPLIER + '_' + dstr(now) + '.eml';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () {{ URL.revokeObjectURL(url); }}, 60000);
    st.textContent = '邮件已生成（收件人/主题/签收单附件都填好了）→ 打开刚下载的 .eml 文件即进入邮件编辑界面，直接点发送。';
  }})();
}}
function sharePod() {{
  const st = document.getElementById('podState');
  if (!POD.length) {{ st.textContent = '请先选择签收单文件'; return; }}
  const files = POD.map(x => new File([x.blob], x.name, {{type: x.blob.type || 'image/jpeg'}}));
  const txt = '【' + SUPPLIER + '】本周发货签收单 ' + POD.length + ' 个文件';
  if (navigator.canShare && navigator.canShare({{files: files}})) {{
    navigator.share({{files: files, title: txt, text: txt}})
      .then(() => {{ st.textContent = '已发送，谢谢！'; }})
      .catch(() => {{ st.textContent = '已取消。可改用「⬇️ 下载签收单」后在微信里发给我们'; }});
  }} else {{
    st.textContent = '当前浏览器不支持直接分享，请点「⬇️ 下载签收单」，再在微信里发给臻畅（或发 xufeng_cao@zhenchang.group）';
  }}
}}
function downloadPod() {{
  const st = document.getElementById('podState');
  if (!POD.length) {{ st.textContent = '请先选择签收单文件'; return; }}
  POD.forEach((x, i) => {{
    const a = document.createElement('a');
    a.href = URL.createObjectURL(x.blob); a.download = x.name;
    document.body.appendChild(a);
    setTimeout(() => {{ a.click(); }}, i * 500);
  }});
  st.textContent = '开始下载 → 下载后请在微信里发给臻畅对接人（或发 xufeng_cao@zhenchang.group）';
}}
function copyMail() {{
  const mail = 'xufeng_cao@zhenchang.group';
  const st = document.getElementById('podState');
  if (navigator.clipboard) {{ navigator.clipboard.writeText(mail).then(() => {{ st.textContent = '已复制邮箱：' + mail; }}); }}
  else {{ window.prompt('我们的邮箱：', mail); }}
}}

// ===== 发货单生成（所有供应商同一模板）=====
const DN_META_KEY = 'dn_meta_' + SUPPLIER;
const DN_PREFIX_FIXED = 'ZC';   // 统一用臻畅前缀，不暴露外协厂缩写
const DN_PREFIX = {{'宁波互盛': DN_PREFIX_FIXED, '江苏诚丰': DN_PREFIX_FIXED, '新久玥': DN_PREFIX_FIXED, '上海泰瑞·自制': DN_PREFIX_FIXED, '常州顺拓': DN_PREFIX_FIXED}};
const DN_SENDER = {{name: '常州臻畅汽车配件有限公司', contact: '曹旭锋 13671667491'}};
const DN_PLANTS = {{
  '凯华9000工厂': {{to: '浙江凯华汽车科技有限公司', addr: '浙江省台州市三门县兴港大道7号', contact: '李星星 19332067820'}},
  '凯华济南工厂': {{to: '浙江靖凯模塑科技有限公司济南分公司', addr: '山东省济南市济阳区同德街6号少海汇科创绿建产业园五号厂房三号门', contact: '马子航 19861918606'}},
  '凯华芜湖工厂': {{to: '凯华汽车科技（安徽）有限公司', addr: '安徽省芜湖市南陵县许镇龙潭产业园', contact: '朱心蓝 13155330153'}}
}};
const DN_DEFAULTS = {{plant: '凯华9000工厂', prefix: (DN_PREFIX[SUPPLIER] || 'DN')}};
let DN_META = null, DN_ROWS = [];
function dnEl(id) {{ return document.getElementById(id); }}
function applyPlant(key) {{
  var k = key || dnEl('dnPlant').value || '凯华9000工厂';
  var p = DN_PLANTS[k] || DN_PLANTS['凯华9000工厂'];
  dnEl('dnTo').value = p.to;
  dnEl('dnAddr').value = p.addr;
  dnEl('dnContact').value = p.contact;
}}
function loadDNMeta() {{
  try {{ DN_META = JSON.parse(localStorage.getItem(DN_META_KEY) || 'null'); }} catch (e) {{ DN_META = null; }}
  if (!DN_META) {{ DN_META = Object.assign({{}}, DN_DEFAULTS); }}
  dnEl('dnPlant').innerHTML = Object.keys(DN_PLANTS).map(function (k) {{
    return '<option value="' + k + '">' + k + '</option>';
  }}).join('');
  var pk = DN_PLANTS[DN_META.plant] ? DN_META.plant : '凯华9000工厂';
  dnEl('dnPlant').value = pk;
  dnEl('dnFrom').value = DN_SENDER.name;
  dnEl('dnFromContact').value = DN_SENDER.contact;
  dnEl('dnPrefix').value = DN_PREFIX_FIXED;
  dnEl('dnDate').value = DN_META.date || dstr(new Date());
  applyPlant(pk);
}}
function saveDNMeta() {{
  DN_META = {{plant: dnEl('dnPlant').value, prefix: DN_PREFIX_FIXED, date: dnEl('dnDate').value}};
  localStorage.setItem(DN_META_KEY, JSON.stringify(DN_META));
}}
function splitPart(p) {{
  var i = p.lastIndexOf(' ');
  return i < 0 ? {{name: p, code: ''}} : {{name: p.slice(0, i), code: p.slice(i + 1)}};
}}
function plantOf(name, def) {{
  if (name.indexOf('济南') >= 0) return '凯华济南工厂';
  if (name.indexOf('9000') >= 0) return '凯华9000工厂';
  if (name.indexOf('S56') >= 0) return '凯华芜湖工厂';
  return def || '凯华9000工厂';
}}
function renderDN() {{
  var rg = thisWeekRange();
  DN_ROWS = [];
  var def = dnEl('dnPlant').value || '凯华9000工厂';
  var h = '<table><thead><tr><th style="min-width:175px">物料号</th><th>零件名称</th><th>收货工厂</th><th>本周计划</th><th>本次发货数量</th><th style="min-width:130px">备注</th></tr></thead><tbody>';
  DATA.forEach(function (r, i) {{
    var sp = splitPart(r.part), plan = planFor(r, rg[0], rg[1]);
    var mat = r.mat || MAT_MAP[sp.name] || sp.code || '';
    var pl = plantOf(sp.name, def);
    DN_ROWS.push({{mat: mat, name: sp.name, plan: plan, plant: pl}});
    var tag = pl.indexOf('济南') >= 0 ? '<span style="color:#b45309;font-weight:600">济南厂</span>' : (pl.indexOf('芜湖') >= 0 ? '<span style="color:#0f7a3d;font-weight:600">芜湖厂</span>' : '<span style="color:#8a8f98">9000厂</span>');
    h += '<tr><td style="font-size:11px;font-family:monospace">' + mat + '</td><td class="part">' + sp.name + '</td>' +
      '<td>' + tag + '</td>' +
      '<td>' + (plan ? plan.toLocaleString() : '<span style="color:#c8cbd0">—</span>') + '</td>' +
      '<td><input class="dnq" data-k="' + i + '" type="number" min="0" placeholder="填发货数" style="width:100px;padding:4px;border:1px solid #dfe2e7;border-radius:6px;text-align:right"></td>' +
      '<td><input class="dnr" data-k="' + i + '" placeholder="备注(可选)" style="width:126px;padding:4px;border:1px solid #dfe2e7;border-radius:6px"></td></tr>';
  }});
  h += '</tbody></table>';
  dnEl('dnBox').innerHTML = h;
}}
function collectDN() {{
  var items = [];
  DN_ROWS.forEach(function (x, k) {{
    var el = document.querySelector('.dnq[data-k="' + k + '"]');
    var q = (el && el.value !== '') ? parseInt(el.value, 10) : 0;
    var er = document.querySelector('.dnr[data-k="' + k + '"]');
    var rm = (er && er.value) ? er.value.trim() : '';
    if (q > 0) {{ items.push({{mat: x.mat, name: x.name, qty: q, plant: x.plant, remark: rm}}); }}
  }});
  return items;
}}
function groupByPlant(items) {{
  var g = {{}}, order = [];
  items.forEach(function (x) {{
    var k = x.plant || '凯华9000工厂';
    if (!g[k]) {{ g[k] = []; order.push(k); }}
    g[k].push(x);
  }});
  order.sort(function (a, b) {{
    var ja = a.indexOf('济南') >= 0 ? 1 : 0, jb = b.indexOf('济南') >= 0 ? 1 : 0;
    return ja - jb;
  }});
  return order.map(function (k) {{ return {{plant: k, items: g[k]}}; }});
}}
function plantMeta(plant, base) {{
  var p = DN_PLANTS[plant] || DN_PLANTS['凯华9000工厂'];
  return {{from: base.from, fromContact: base.fromContact, plant: plant,
          to: p.to, addr: p.addr, contact: p.contact, date: base.date}};
}}
function dnNo() {{
  var d = new Date(), key = 'dn_seq_' + SUPPLIER + '_' + dstr(d);
  var n = parseInt(localStorage.getItem(key) || '0', 10) + 1;
  localStorage.setItem(key, String(n));
  var pre = (dnEl('dnPrefix').value || 'DN');
  return pre + '-' + dstr(d).replace(/-/g, '') + '-' + String(n).padStart(2, '0');
}}
function dnMetaNow() {{
  return {{from: DN_SENDER.name, fromContact: DN_SENDER.contact, plant: dnEl('dnPlant').value,
          to: dnEl('dnTo').value, addr: dnEl('dnAddr').value,
          contact: dnEl('dnContact').value, date: dnEl('dnDate').value || dstr(new Date())}};
}}
function buildSheet(m, no, items) {{
  var tot = items.reduce(function (s, x) {{ return s + x.qty; }}, 0);
  var rows = items.map(function (x, i) {{
    return '<tr><td>' + (i + 1) + '</td><td style="font-family:monospace;font-size:11.5px">' + x.mat + '</td>' +
      '<td class="nm">' + x.name + '</td><td>件</td><td style="text-align:right;font-weight:600">' + x.qty.toLocaleString() + '</td>' +
      '<td class="nm" style="font-size:11.5px">' + (x.remark || '') + '</td></tr>';
  }}).join('');
  return '<div class="dn-sheet">' +
    '<h2>发 货 单</h2><div class="en">DELIVERY NOTE</div>' +
    '<div class="dmeta">' +
      '<div><b>单号：</b>' + no + '</div><div><b>发货日期：</b>' + m.date + '</div>' +
      '<div><b>发货单位：</b>' + (m.from || '') + '</div><div><b>收货单位：</b>' + (m.to || '') + '</div>' +
      '<div><b>发货联系人/电话：</b>' + (m.fromContact || '—') + '</div><div><b>收货联系人/电话：</b>' + (m.contact || '—') + '</div>' +
      '<div style="grid-column:1 / -1"><b>收货地址：</b>' + (m.addr || '—') + '（' + (m.plant || '') + '）</div>' +
    '</div>' +
    '<table><thead><tr><th style="width:44px">序号</th><th style="width:190px">物料号</th><th>零件名称</th><th style="width:48px">单位</th><th style="width:84px">数量</th><th style="width:130px">备注</th></tr></thead><tbody>' +
    rows +
    '<tr><td colspan="5" style="text-align:right;font-weight:700">合计</td><td style="text-align:right;font-weight:700">' + tot.toLocaleString() + '</td></tr>' +
    '</tbody></table>' +
    '<div class="sign"><div>发货人（签字/盖章）：</div><div>收货人（签字/盖章）：</div></div>' +
    '</div>';
}}
function dnButtons() {{
  return '<div class="noprint" style="display:flex;gap:10px;justify-content:flex-end;margin-top:20px">' +
    '<button onclick="printDN()" style="background:#e82127;color:#fff;border:none;border-radius:8px;padding:9px 20px;font-size:14px;font-weight:700;cursor:pointer">🖨 打印 / 存PDF</button>' +
    '<button onclick="mailDN()" style="background:#fff;color:#334155;border:1px solid #d6dae0;border-radius:8px;padding:9px 18px;font-size:13px;cursor:pointer">📧 发邮件</button>' +
    '<button onclick="closeDN()" style="background:#fff;color:#8a8f98;border:1px solid #e4e6ea;border-radius:8px;padding:9px 16px;font-size:13px;cursor:pointer">关闭</button>' +
    '</div>';
}}
function genDN() {{
  var items = collectDN(), st = dnEl('dnState');
  if (!items.length) {{ st.textContent = '请先填本次发货数量（可只填有发的零件）'; return; }}
  var base = dnMetaNow(), groups = groupByPlant(items), sheets = [], info = [];
  groups.forEach(function (g) {{
    var m = plantMeta(g.plant, base), no = dnNo();
    sheets.push(buildSheet(m, no, g.items));
    var t = g.items.reduce(function (s, x) {{ return s + x.qty; }}, 0);
    var short = g.plant.indexOf('济南') >= 0 ? '济南厂' : '9000厂';
    info.push(short + ' ' + g.items.length + '项/' + t.toLocaleString() + '件 → ' + no);
  }});
  dnEl('dnPaper').innerHTML = sheets.join('') + dnButtons();
  dnEl('dnModal').style.display = 'block';
  st.textContent = '已生成 ' + groups.length + ' 张发货单：' + info.join('　｜　') +
    (groups.length > 1 ? '（打印时自动分页）' : '');
}}
function printDN() {{
  document.body.classList.add('dn-print');
  window.print();
}}
window.addEventListener('afterprint', function () {{ document.body.classList.remove('dn-print'); }});
function closeDN() {{ dnEl('dnModal').style.display = 'none'; }}
function copyDN() {{
  var items = collectDN(), st = dnEl('dnState');
  if (!items.length) {{ st.textContent = '请先填本次发货数量'; return; }}
  var base = dnMetaNow(), txt = '', groups = groupByPlant(items);
  groups.forEach(function (g, gi) {{
    var m = plantMeta(g.plant, base);
    var t = g.items.reduce(function (s, x) {{ return s + x.qty; }}, 0);
    if (gi) txt += NL + '════════' + NL;
    txt += '【发货单】' + (m.from || '') + ' → ' + (m.to || '') + '（' + (m.plant || '') + '）  ' + m.date + NL;
    txt += '收货地址：' + (m.addr || '—') + NL + '收货联系人：' + (m.contact || '—') + NL + '发货联系人：' + (m.fromContact || '—') + NL;
    g.items.forEach(function (x, i) {{ txt += (i + 1) + '. ' + x.mat + ' ' + x.name + '  ' + x.qty + ' 件' + (x.remark ? '（' + x.remark + '）' : '') + NL; }});
    txt += '合计：' + t + ' 件' + NL;
  }});
  if (navigator.clipboard) {{ navigator.clipboard.writeText(txt).then(function () {{ st.textContent = '已复制（' + groups.length + ' 张单），可直接粘贴到微信'; }}).catch(function () {{ window.prompt('复制以下内容：', txt); }}); }}
  else {{ window.prompt('复制以下内容：', txt); }}
}}
function mailDN() {{
  var items = collectDN(), base = dnMetaNow(), body = '', groups = groupByPlant(items);
  groups.forEach(function (g, gi) {{
    var m = plantMeta(g.plant, base);
    var t = g.items.reduce(function (s, x) {{ return s + x.qty; }}, 0);
    if (gi) body += NL + '════════' + NL + NL;
    body += '发货单明细：' + NL;
    g.items.forEach(function (x, i) {{ body += (i + 1) + '. ' + x.mat + ' ' + x.name + '  ' + x.qty + ' 件' + (x.remark ? '（' + x.remark + '）' : '') + NL; }});
    body += '合计 ' + t + ' 件' + NL + NL +
      '发货单位：' + (m.from || '') + '（' + (m.fromContact || '') + '）' + NL +
      '收货单位：' + (m.to || '') + '（' + (m.plant || '') + '）' + NL +
      '收货地址：' + (m.addr || '') + NL + '收货联系人：' + (m.contact || '') + NL +
      '发货日期：' + m.date + NL;
  }});
  body += NL + '（发货单原件请打印盖章后随货或拍照发送）';
  location.href = 'mailto:' + RECEIVER_EMAIL + '?subject=' + encodeURIComponent('【发货单】' + (base.from || '') + ' ' + base.date + (groups.length > 1 ? '（' + groups.length + '张）' : '')) + '&body=' + encodeURIComponent(body);
}}
function resetDN() {{
  document.querySelectorAll('.dnq').forEach(function (e) {{ e.value = ''; }});
  document.querySelectorAll('.dnr').forEach(function (e) {{ e.value = ''; }});
  dnEl('dnState').textContent = '';
  dnEl('dnModal').style.display = 'none';
}}
loadDNMeta();
renderDN();
renderShip();
renderConfirmState();
</script>
</body>
</html>"""

def make_page(supplier, rows):
    months = months_for(rows)
    names = {m: MONTH_NAMES.get(m, m + "月") for m in months}
    rows_data = [{
        "part": r["part"],
        "mat": mat_for(r["part"]),
        "daily": {m: r.get("daily", {}).get(m, [0]*31) for m in months},
        "wkPlan": r.get("wkPlan") or {},
    } for r in rows]
    html = TMPL.format(
        supplier=supplier,
        supplier_json=json.dumps(supplier, ensure_ascii=False),
        rows_json=json.dumps(rows_data, ensure_ascii=False),
        mat_map_json=json.dumps(MAT_MAP, ensure_ascii=False),
        year=YEAR,
        months_json=json.dumps(months),
        month_names_json=json.dumps(names, ensure_ascii=False),
        updated=datetime.date.today().isoformat(),
    )
    return html

pages = [
    ("supplier-husheng.html", "宁波互盛", HUSHENG),
    ("supplier-chengfeng.html", "江苏诚丰", CHENGFENG),
    ("supplier-xinjiuyue.html", "新久玥", XINJIUYUE),
    ("supplier-shuntuo.html", "常州顺拓", SHUNTUO),
]

OUT = os.path.dirname(BASE)  # 仓库根目录
for fname, sup, rows in pages:
    if not rows:
        print(f"{fname}: 无数据, 跳过")
        continue
    html = make_page(sup, rows)
    path = os.path.join(OUT, fname)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)

# 自制件页面（内部生产计划）— 复用外协同款模板, 全套确认/反馈/发货填报/签收单
if TAIRUI:
    with open(os.path.join(OUT, "pull-plan-tairui.html"), "w", encoding="utf-8") as f:
        f.write(make_page("上海泰瑞·自制", TAIRUI))
    print(f"pull-plan-tairui.html: {len(TAIRUI)} 个自制零件(含确认/反馈/发货填报/签收单) -> 已生成")
else:
    print("pull-plan-tairui.html: 无自制件数据, 跳过")
