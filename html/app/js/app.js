/* 边狱巴士拉表工具 · 前端逻辑
 *
 * 与 Python 的唯一通道：window.pywebview.api.<方法>()，全部返回 Promise。
 * pywebview 会等页面加载完成后注入 window.pywebview 并触发 pywebviewready，
 * 所以初始化必须挂在这个事件上。
 *
 * 后端每个方法统一返回 {ok:true, data:...} 或 {ok:false, error, type, trace}，
 * 这里只判断 ok，不直接抛出异常。
 *
 * 全部 JS 共享同一全局作用域（无模块打包）。
 */

(function () {
  'use strict';

  /* ---------------- 基础 ---------------- */

  function $(id) { return document.getElementById(id); }

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  var toastTimer = null;
  function toast(msg, kind) {
    var box = $('toast');
    box.textContent = msg;
    box.className = 'toast show' + (kind ? ' ' + kind : '');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { box.className = 'toast'; }, 3200);
  }

  function setBridge(ok, text) {
    $('bridge-dot').className = 'dot ' + (ok ? 'ok' : 'bad');
    $('bridge-text').textContent = text;
  }

  function call(method) {
    var args = Array.prototype.slice.call(arguments, 1);
    var api = window.pywebview && window.pywebview.api;
    if (!api || typeof api[method] !== 'function') {
      return Promise.resolve({ ok: false, error: '后端没有暴露方法 ' + method });
    }
    return api[method].apply(api, args).then(function (res) {
      return res || { ok: false, error: '空响应' };
    }, function (err) {
      return { ok: false, error: String(err) };
    });
  }

  /* ---------------- 视图 ---------------- */

  function switchView(name) {
    if (name === 'lab' && typeof enterLab === 'function') enterLab();
    if (name === 'rank' && typeof enterRank === 'function') enterRank();
    var views = document.querySelectorAll('.view');
    for (var i = 0; i < views.length; i++) {
      views[i].classList.toggle('active', views[i].id === 'view-' + name);
    }
    var items = document.querySelectorAll('.nav-item');
    for (var j = 0; j < items.length; j++) {
      items[j].classList.toggle('active', items[j].getAttribute('data-view') === name);
    }
  }

  function bindNav() {
    var items = document.querySelectorAll('.nav-item');
    for (var i = 0; i < items.length; i++) {
      items[i].addEventListener('click', function () {
        switchView(this.getAttribute('data-view'));
      });
    }
  }

  /* ---------------- 设置（schema 驱动） ---------------- */

  var state = { items: {}, pages: [], info: null };

  function control(key, item) {
    var wrap = el('div', 'control');
    var row = el('div', 'row');
    var input;

    if (item.type === 'boolean') {
      input = el('input');
      input.type = 'checkbox';
      input.checked = !!item.value;
    } else if (item.type === 'combobox') {
      input = el('select');
      var opts = item.options || [];
      for (var i = 0; i < opts.length; i++) {
        var o = el('option', null, opts[i]);
        o.value = String(i);
        if (Number(item.value) === i) o.selected = true;
        input.appendChild(o);
      }
    } else if (item.type === 'number') {
      input = el('input');
      input.type = 'number';
      input.value = item.value;
    } else {
      input = el('input');
      input.type = 'text';
      input.value = item.value === undefined || item.value === null ? '' : item.value;
    }

    input.setAttribute('data-key', key);
    input.setAttribute('data-type', item.type);

    if (item.type === 'path') {
      input.style.flex = '1 1 auto';
      row.appendChild(input);
      var pick = el('button', 'btn small', '浏览…');
      pick.type = 'button';
      pick.addEventListener('click', function () {
        call('pick_directory', input.value || '').then(function (res) {
          if (res.ok && res.data) input.value = res.data;
          else if (!res.ok) toast('选择失败：' + res.error, 'bad');
        });
      });
      row.appendChild(pick);
    } else {
      row.appendChild(input);
    }

    wrap.appendChild(row);
    if (item.description) wrap.appendChild(el('div', 'desc', item.description));
    return wrap;
  }

  function renderSettings() {
    var host = $('settings-area');
    if (!host) return;
    host.innerHTML = '';

    var pages = state.pages || [];
    if (!pages.length) {
      host.appendChild(el('p', 'hint', '没有读到 config/settings.json。'));
      return;
    }

    pages.forEach(function (pageName) {
      var keys = Object.keys(state.items).filter(function (k) {
        return (state.items[k].page || '通用') === pageName;
      });
      if (!keys.length) return;

      var group = el('div', 'setting-group');
      group.appendChild(el('h2', null, pageName));
      keys.forEach(function (key) {
        var row = el('div', 'setting-row');
        row.appendChild(el('div', 'label', state.items[key].name || key));
        row.appendChild(control(key, state.items[key]));
        group.appendChild(row);
      });
      host.appendChild(group);
    });
  }

  function collectSettings() {
    var out = {};
    var inputs = document.querySelectorAll('#settings-area [data-key]');
    for (var i = 0; i < inputs.length; i++) {
      var n = inputs[i];
      var key = n.getAttribute('data-key');
      var type = n.getAttribute('data-type');
      if (type === 'boolean') out[key] = n.checked;
      else if (type === 'number' || type === 'combobox') out[key] = Number(n.value || 0);
      else out[key] = n.value;
    }
    return out;
  }

  function applyTheme() {
    var t = state.items.theme;
    var size = state.items.font_size;
    var light = t && Number(t.value) === 1;
    document.body.classList.toggle('light', !!light);
    if (size && size.value) {
      document.documentElement.style.setProperty('--font-size', Number(size.value) + 'px');
    }
  }

  function loadSettings() {
    return call('get_settings').then(function (res) {
      if (!res.ok) { toast('读取设置失败：' + res.error, 'bad'); return; }
      state.items = res.data.items || {};
      state.pages = res.data.pages || [];
      applyTheme();
      renderSettings();
    });
  }

  function bindSettingsButtons() {
    $('btn-save').addEventListener('click', function () {
      call('save_settings', collectSettings()).then(function (res) {
        if (!res.ok) { toast('保存失败：' + res.error, 'bad'); return; }
        toast('设置已保存', 'ok');
        loadSettings();
      });
    });

    $('btn-default').addEventListener('click', function () {
      call('reset_settings').then(function (res) {
        if (!res.ok) { toast('恢复失败：' + res.error, 'bad'); return; }
        toast('已恢复默认值', 'ok');
        loadSettings();
      });
    });

    $('btn-open-config').addEventListener('click', function () {
      call('open_folder', 'config').then(function (res) {
        if (!res.ok) toast('打开失败：' + res.error, 'bad');
      });
    });
  }

  /* ---------------- 关于 ---------------- */

  var ABOUT_LABELS = [
    ['name', '名称'],
    ['version', '版本'],
    ['python', 'Python'],
    ['platform', '系统'],
    ['webview', 'WebView 内核'],
    ['settings_file', '配置文件']
  ];

  function renderAbout() {
    var body = $('about-table').querySelector('tbody');
    body.innerHTML = '';
    var info = state.info || {};

    ABOUT_LABELS.forEach(function (pair) {
      var tr = el('tr');
      tr.appendChild(el('td', null, pair[1]));
      tr.appendChild(el('td', null, info[pair[0]] === undefined ? '—' : info[pair[0]]));
      body.appendChild(tr);
    });

    var paths = info.paths || {};
    Object.keys(paths).forEach(function (k) {
      var tr = el('tr');
      tr.appendChild(el('td', null, '路径 · ' + k));
      tr.appendChild(el('td', null, paths[k]));
      body.appendChild(tr);
    });
  }

  function bindAboutButtons() {
    var btns = document.querySelectorAll('[data-open]');
    for (var i = 0; i < btns.length; i++) {
      btns[i].addEventListener('click', function () {
        call('open_folder', this.getAttribute('data-open')).then(function (res) {
          if (!res.ok) toast('打开失败：' + res.error, 'bad');
        });
      });
    }
  }

  /* ---------------- 拉表 ---------------- */

  var SLOT_LABEL = { 1: '①', 2: '②', 3: '③', 4: '④', 5: '⑤', 6: '⑥' };

  function loadSinners() {
    return call('list_sinners').then(function (res) {
      var sel = $('in-sinner');
      sel.innerHTML = '';
      var list = (res.ok && res.data) || [];
      if (!list.length) {
        var o0 = el('option', null, '（还没抓到人格数据）');
        o0.value = '';
        sel.appendChild(o0);
        return;
      }
      list.forEach(function (s) {
        var o = el('option', null, s.sinner);
        o.value = s.sinner;
        sel.appendChild(o);
      });
      return loadIdentities(sel.value);
    });
  }

  function loadIdentities(sinner) {
    return call('list_identities').then(function (res) {
      var sel = $('in-identity');
      sel.innerHTML = '';
      var list = ((res.ok && res.data) || []).filter(function (it) {
        return !sinner || it.sinner === sinner;
      });
      if (!list.length) {
        var o = el('option', null, '（该罪人暂无数据）');
        o.value = '';
        sel.appendChild(o);
        return;
      }
      list.forEach(function (it) {
        // 后端已算好 short（去掉罪人前缀）
        var opt = el('option', null, it.short || it.name || it.id);
        opt.value = it.id;
        sel.appendChild(opt);
      });
    });
  }

  function dotText(dot) {
    if (!dot || !dot.length) return '—';
    return dot.map(function (d) {
      var t = d.name;
      if (d.layers) t += ' ' + d.layers + ' 层';
      if (d.intensity) t += (d.layers ? ' · ' : '') + d.intensity + ' 级';
      return t;
    }).join('，');
  }

  // 状态收支：这招打完，自身/目标身上的状态是赚层还是亏层
  function flowText(flow) {
    if (!flow) return el('span', 'hint', '—');
    var wrap = el('div', 'flow');
    var kind = flow.net > 0 ? 'earn' : (flow.net < 0 ? 'spend' : 'even');
    wrap.appendChild(el('div', 'flow-label ' + kind, flow.label || '—'));
    var parts = [];
    Object.keys(flow.gained || {}).forEach(function (k) {
      parts.push('得 ' + k + ' ' + flow.gained[k] + ' 层');
    });
    Object.keys(flow.spent || {}).forEach(function (k) {
      parts.push('耗 ' + k + ' ' + flow.spent[k] + ' 层');
    });
    Object.keys(flow.intensity || {}).forEach(function (k) {
      parts.push('强度 ' + k + ' +' + flow.intensity[k]);
    });
    if (parts.length) wrap.appendChild(el('div', 'flow-detail', parts.join(' · ')));
    return wrap;
  }

  function renderPassives(passives) {
    var card = $('passive-card');
    var area = $('passive-area');
    if (!card || !area) return;
    area.innerHTML = '';
    if (!passives || !passives.length) {
      card.style.display = '';
      area.appendChild(el('p', 'hint', 'wiki 还没有收录这个人格的被动。'));
      return;
    }
    card.style.display = '';
    passives.forEach(function (p) {
      var row = el('div', 'passive');
      var head = el('div', 'passive-head');
      head.appendChild(el('span', 'passive-where ' + (p.where === '支援' ? 'support' : 'battle'), p.where || '战斗'));
      head.appendChild(el('strong', 'passive-name', p.name || '—'));
      if (p.condition) head.appendChild(el('span', 'passive-cond', p.condition));
      row.appendChild(head);
      if (p.desc) row.appendChild(el('p', 'passive-desc', p.desc));
      area.appendChild(row);
    });
  }

  var SIN_KEYS = {
    '愤怒': 'wrath', '色欲': 'lust', '怠惰': 'sloth', '暴食': 'gluttony',
    '忧郁': 'gloom', '傲慢': 'pride', '嫉妒': 'envy'
  };
  function sinKey(sin) { return SIN_KEYS[sin] || 'none'; }

  // 硬币：内联 SVG，金环 + 点数，就是游戏里硬币的样子
  function coinNode(value) {
    var SVG = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(SVG, 'svg');
    svg.setAttribute('class', 'coin');
    svg.setAttribute('viewBox', '0 0 32 32');
    svg.setAttribute('width', '30');
    svg.setAttribute('height', '30');
    var use = document.createElementNS(SVG, 'use');
    use.setAttribute('href', '#coin-shape');
    svg.appendChild(use);
    var txt = document.createElementNS(SVG, 'text');
    txt.setAttribute('x', '16');
    txt.setAttribute('y', '17');
    txt.setAttribute('text-anchor', 'middle');
    txt.setAttribute('dominant-baseline', 'middle');
    txt.setAttribute('class', 'coin-num');
    txt.textContent = String(value);
    svg.appendChild(txt);
    var wrap = el('span', 'coin-wrap');
    wrap.title = '该枚硬币命中时的点数';
    wrap.appendChild(svg);
    return wrap;
  }

  function renderReport(data) {
    var host = $('result-area');
    var bar = $('summary-bar');
    host.className = 'result';
    host.innerHTML = '';

    renderPassives(data.passives);

    if (!data.rows || !data.rows.length) {
      bar.className = 'summary hidden';
      host.className = 'result empty';
      host.appendChild(el('span', 'hint', data.message || '没有可展示的结果。'));
      var bc = $('battle-card');
      if (bc) bc.style.display = 'none';
      return;
    }

    var stats = [
      ['人格', data.name],
      ['阶段', data.tier + ' 阶'],
      ['技能', data.attack_rows + ' 攻击 / ' + data.guard_rows + ' 守备'],
      ['乘区', '×' + data.multiplier],
      ['攻击合计', data.total_damage]
    ];
    bar.className = 'summary';
    bar.innerHTML = '';
    stats.forEach(function (kv) {
      var box = el('div', 'stat');
      box.appendChild(el('span', 'stat-k', kv[0]));
      box.appendChild(el('strong', 'stat-v', String(kv[1])));
      bar.appendChild(box);
    });

    if (data.value && data.value.type) {
      var typeBox = el('div', 'stat');
      typeBox.appendChild(el('span', 'stat-k', '类型'));
      typeBox.appendChild(typeBadge(data.value));
      bar.appendChild(typeBox);
      var tagBox = el('div', 'stat');
      tagBox.appendChild(el('span', 'stat-k', '标签'));
      tagBox.appendChild(tagList(data.value.tags));
      bar.appendChild(tagBox);
    } else if (data.role) {
      var roleBox = el('div', 'stat');
      roleBox.appendChild(el('span', 'stat-k', '定位'));
      roleBox.appendChild(roleBadge(data.role));
      bar.appendChild(roleBox);
    }

    var table = el('table', 'grid');
    var thead = el('thead');
    var trh = el('tr');
    [['槽', 1], ['技能（罪孽配色 · 硬币点数）', 0], ['硬币', 1],
     ['拼点', 1], ['点数总和', 1], ['伤害', 1], ['状态收支（赚层 / 亏层）', 0]].forEach(function (c) {
      trh.appendChild(el('th', c[1] ? 'num' : null, c[0]));
    });    thead.appendChild(trh);
    table.appendChild(thead);

    var tbody = el('tbody');
    data.rows.forEach(function (r) {
      var tr = el('tr');
      if (r.is_guard) tr.className = 'row-guard';
      tr.appendChild(el('td', 'num', SLOT_LABEL[r.slot] || r.slot));

      var nameTd = el('td', 'skill-cell sin-' + sinKey(r.sin));

      // ① 硬币一排（图片式 SVG），放在技能名上面
      var coins = el('div', 'coins');
      (r.coins || []).forEach(function (v) {
        coins.appendChild(coinNode(v));
      });
      if (!r.coins || !r.coins.length) coins.appendChild(el('span', 'hint', '—'));
      nameTd.appendChild(coins);

      // ② 技能名 + 硬币威力徽标 + 攻击容量
      var head = el('div', 'skill-name');
      head.title = r.name;
      head.appendChild(el('span', 'skill-text', r.name));
      if (r.coin_power !== null && r.coin_power !== undefined) {
        var cpText = '+' + r.coin_power;
        if (r.cond_bonus) cpText += '（条件 +' + r.cond_bonus + ' → ' + r.coin_power_eff + '）';
        var cpTag = el('span', 'coin-power', cpText);
        if (r.cond_text) cpTag.title = r.cond_text;
        head.appendChild(cpTag);
      }
      if (r.attack_weight && r.attack_weight > 1) {
        head.appendChild(el('span', 'tag', '容量 ×' + r.attack_weight));
      }
      if (r.is_guard) head.appendChild(el('span', 'tag', '守备'));
      nameTd.appendChild(head);

      // ③ 类型 + 罪孽
      var meta = el('div', 'skill-meta');
      meta.appendChild(el('span', 'type-tag', r.type || '—'));
      if (r.sin) meta.appendChild(el('span', 'sin-tag sin-' + sinKey(r.sin), r.sin));
      if (r.base !== null && r.base !== undefined) {
        var tag = '基础 ' + r.base;
        if (r.clash_mod) tag += '（威力 ' + r.power + ' ' + (r.clash_mod > 0 ? '+' : '') + r.clash_mod + '）';
        meta.appendChild(el('span', 'power-tag', tag));
      }
      nameTd.appendChild(meta);
      tr.appendChild(nameTd);

      tr.appendChild(el('td', 'num', r.coin_count));
      tr.appendChild(el('td', 'num', r.clash === null ? '—' : r.clash));
      tr.appendChild(el('td', 'num', r.sum));
      tr.appendChild(el('td', 'num strong', r.damage));
      var flowTd = el('td', 'flow-cell');
      flowTd.appendChild(flowText(r.flow));
      tr.appendChild(flowTd);
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    host.appendChild(table);

    host.appendChild(el('p', 'hint',
      '口径：基础点数 = 技能威力（wiki 的「修正值」只影响拼点，不加点数）；' +
      '硬币威力默认按「条件满足」加满（括号里是 wiki 原始值 → 生效值）；' +
      '第 i 枚硬币 = 基础 + i×硬币威力（硬币威力为负时首枚就是威力本身、逐枚递减）；' +
      '拼点取最高那枚（正面技能的最后一枚）；伤害 = 各枚之和 ×（1+静态）×（1+动态），逐枚四舍五入。' +
      '守备技能不计入伤害合计。状态收支只统计五个负面状态，DOT 触发伤害单列在下面的战斗模拟里。'));
    renderBattle(data.battle, data.value);
  }

  /* ---------------- 状态体系 ---------------- */

  var STATUS_PACK = null;

  // 每种状态的「强度 / 层数」各自代表什么——不能一句话糊过去
  var STATUS_AMOUNT = {
    '呼吸法': '强度 = 暴击率（×5%）/ 层数 = 能暴击几次',
    '充能': '强度 = 不参与结算 / 层数 = 资源存量（20 上限）',
    '震颤': '强度 = 混乱阈值前移量 / 层数 = 持续回合',
    '破裂': '强度 = 每次伤害 / 层数 = 还能触发几次',
    '沉沦': '强度 = 每次理智伤害 / 层数 = 还能触发几次',
    '烧伤': '强度 = 每回合伤害 / 层数 = 剩余回合',
    '流血': '强度 = 每次伤害 / 层数 = 还能触发几次'
  };

  function renderStatusRules(pack) {
    var host = $('status-modal-body');
    if (!host) return;
    host.innerHTML = '';
    if (!pack || !pack.rules || !pack.rules.length) {
      host.appendChild(el('span', 'hint', '没读到状态规则。'));
      return;
    }
    STATUS_PACK = pack;

    var table = el('table', 'grid status-table');
    var thead = el('thead'), trh = el('tr');
    [['状态', 0], ['极性', 0], ['强度 / 层数', 0], ['触发时机', 1],
     ['掉层', 0], ['伤害类型', 0], ['口径', 0]].forEach(function (c) {
      trh.appendChild(el('th', c[1] ? 'num' : null, c[0]));
    });
    thead.appendChild(trh);
    table.appendChild(thead);

    var tbody = el('tbody');
    pack.rules.forEach(function (r) {
      var tr = el('tr');
      var nameTd = el('td', 'status-name');
      nameTd.appendChild(el('span', 'status-key', r.key));
      nameTd.appendChild(el('span', 'status-en', r.en || ''));
      tr.appendChild(nameTd);
      tr.appendChild(el('td', null, r.polarity === '负面' ? '负面' : '正面'));
      tr.appendChild(el('td', null, STATUS_AMOUNT[r.key] || '强度 = 每次伤害 / 层数 = 次数'));
      tr.appendChild(el('td', 'num', r.trigger || '—'));
      tr.appendChild(el('td', null, r.decay + (r.cap ? '（上限 ' + r.cap + ' 层）' : '')));
      tr.appendChild(el('td', null, r.damage || '无'));
      tr.appendChild(el('td', 'status-desc', r.desc || ''));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    host.appendChild(table);
    host.appendChild(el('p', 'hint',
      '读法：强度（级）= 每次触发吃多少伤害，层数 = 还能触发几次。' +
      '震颤不打血，只压混乱阈值；沉沦在本项目按 DOT 计入持续伤害（没有理智值的目标按忧郁属性伤害结算）。'));
  }

  function loadStatusRules() {
    return call('status_rules').then(function (res) {
      if (!res.ok) {
        var host = $('status-modal-body');
        if (host) {
          host.innerHTML = '';
          host.appendChild(el('span', 'hint', '状态规则读取失败：' + res.error));
        }
        return;
      }
      renderStatusRules(res.data);
    });
  }

  /* ---------------- 六回合战斗模拟 ---------------- */

  var TYPE_CLASS = {
    '输出手': 'role-dps',
    '拼点手': 'role-clash',
    'dot手': 'role-dot',
    '辅助C': 'role-support'
  };

  function roleBadge(role) {
    var span = el('span', 'role-badge role-' + ((role && role.kind) || 'steady'),
      (role && role.label) || '—');
    if (role && role.reasons && role.reasons.length) {
      span.title = role.reasons.join('；');
    }
    return span;
  }

  function typeBadge(v) {
    if (!v || !v.type) return el('span', 'hint', '—');
    var span = el('span', 'role-badge ' + (TYPE_CLASS[v.type] || 'role-steady'), v.type);
    var note = v.type_note || '';
    if (v.support_names && v.support_names.length) {
      note += '（被动：' + v.support_names.join('、') + '）';
    }
    if (note) span.title = note;
    return span;
  }

  function tagList(tags) {
    var box = el('span', 'tag-list');
    (tags || []).forEach(function (t) {
      box.appendChild(el('span', 'mini-tag ' + (TYPE_CLASS[t] || ''), t));
    });
    return box;
  }

  function deltaText(delta) {
    if (!delta) return '—';
    var parts = [];
    Object.keys(delta).forEach(function (k) {
      var v = delta[k];
      if (!v) return;
      parts.push(k + (v > 0 ? ' +' : ' ') + v);
    });
    return parts.length ? parts.join('，') : '—';
  }

  function renderBattle(b, v) {
    var card = $('battle-card');
    var bar = $('battle-summary');
    var host = $('battle-body');
    if (!card || !bar || !host) return;

    if (!b) { card.style.display = 'none'; return; }
    card.style.display = '';
    bar.className = 'summary';
    bar.innerHTML = '';
    var stats = [
      ['6 回合总伤', b.total_damage],
      ['直伤', b.direct_damage],
      ['持续伤害', b.dot_damage + '（' + Math.round((b.dot_share || 0) * 100) + '%）'],
      ['回合均伤', b.avg_per_turn],
      ['挂层速度', (b.layers_per_turn || 0) + ' 层/回合'],
      ['被动追击', (b.followups || 0) + ' 次'],
      ['峰值层数', b.peak_layers],
      ['拼点失败', (b.clash_lost || 0) + ' 次']
    ];
    if (v) {
      if (v.startup_turn) stats.push(['启动', 'R' + v.startup_turn + '（' + Math.round((v.startup || 0) * 100) + '%）']);
      stats.push(['压力达成', Math.round((v.reach || 0) * 100) + '%']);
      stats.push(['综合分', v.score == null ? '—' : v.score]);
    }
    stats.forEach(function (kv) {
      var box = el('div', 'stat');
      box.appendChild(el('span', 'stat-k', kv[0]));
      box.appendChild(el('strong', 'stat-v', String(kv[1])));
      bar.appendChild(box);
    });

    host.innerHTML = '';
    var table = el('table', 'grid');
    var thead = el('thead'), trh = el('tr');
    [['回合', 1], ['技能', 0], ['拼点', 1], ['结果', 0],
     ['直伤', 1], ['持续', 1], ['本回合挂层', 0], ['敌人状态', 0]].forEach(function (c) {
      trh.appendChild(el('th', c[1] ? 'num' : null, c[0]));
    });
    thead.appendChild(trh);
    table.appendChild(thead);

    var tbody = el('tbody');
    (b.rows || []).forEach(function (r) {
      var tr = el('tr');
      if (r.win === false) tr.className = 'row-guard';
      tr.appendChild(el('td', 'num', 'R' + r.turn));
      tr.appendChild(el('td', null, r.name || '—'));
      tr.appendChild(el('td', 'num', r.clash === null ? '—' : r.clash));
      var res = r.skip ? r.skip : (r.win ? '拼点胜' : '拼点负');
      if (r.followup) res += '｜追击 ' + (r.followup_damage || 0);
      if (r.refill) res += '｜装填';
      tr.appendChild(el('td', null, res));
      tr.appendChild(el('td', 'num strong', r.direct || 0));
      tr.appendChild(el('td', 'num', r.dot || 0));
      tr.appendChild(el('td', null, deltaText(r.delta)));
      tr.appendChild(el('td', 'status-cell', statusLine(r.snapshot)));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    host.appendChild(table);

    var foot = el('p', 'hint',
      '判定：直伤 + 破裂/沉沦（命中触发）+ 烧伤（回合末）+ 流血（敌方掷币）= 持续伤害。' +
      '挂层速度按五个负面状态的总层数 / 回合数算。' +
      '被动追击按人格规则表算（余香·孤独：弹药≥1 时每回合 1 次「砰。砰。」单方面攻击，' +
      '弹药打空后「无尽的故事」+ 装填只记账、 wiki 没有该技能数值所以不计伤害）。' +
      '「技能转化」（守备转 3 技能之类）当前不建模。');
    host.appendChild(foot);

    var finalRow = el('div', 'final-line');
    finalRow.appendChild(el('span', 'final-k', '敌人收场状态'));
    finalRow.appendChild(el('span', 'final-v', statusLine(b.enemy_final)));
    finalRow.appendChild(el('span', 'final-k', '我方收场状态'));
    finalRow.appendChild(el('span', 'final-v', statusLine(b.self_final)));
    host.appendChild(finalRow);
  }

  function statusLine(state) {
    if (!state) return '—';
    var parts = [];
    Object.keys(state).forEach(function (name) {
      var v = state[name] || {};
      var layers = Number(v.layers || 0), level = Number(v.intensity || v.level || 0);
      if (!layers && !level) return;
      var bits = [];
      if (layers) bits.push(layers + '层');
      if (level) bits.push('强度' + level);
      parts.push(name + ' ' + bits.join(' '));
    });
    return parts.length ? parts.join(' / ') : '—';
  }

  /* ---------------- 全人格定位榜 ---------------- */

  var rankState = { loaded: false, rows: [] };

  function renderRank(pack) {
    rankState.rows = (pack && pack.rows) || [];
    var bar = $('rank-summary');
    var host = $('rank-area');
    bar.className = 'summary';
    bar.innerHTML = '';
    var counts = {};
    rankState.rows.forEach(function (r) {
      counts[r.role] = (counts[r.role] || 0) + 1;
    });
    var vcounts = {};
    var tcounts = {};
    rankState.rows.forEach(function (r) {
      var k = (r.verdict && r.verdict.label) || '—';
      vcounts[k] = (vcounts[k] || 0) + 1;
      if (r.type) tcounts[r.type] = (tcounts[r.type] || 0) + 1;
    });
    var best = rankState.rows[0];
    [
      ['人格数', pack.count],
      ['阶段', pack.tier + ' 阶'],
      ['综合分最高', best ? best.name + ' ' + best.score : '—'],
      ['输出手', (tcounts['输出手'] || 0) + ' 张'],
      ['拼点手', (tcounts['拼点手'] || 0) + ' 张'],
      ['dot 手', (tcounts['dot手'] || 0) + ' 张'],
      ['辅助 C', (tcounts['辅助C'] || 0) + ' 张'],
      ['稳吃满', (vcounts['稳吃满'] || 0) + ' 张']
    ].forEach(function (kv) {
      var box = el('div', 'stat');
      box.appendChild(el('span', 'stat-k', kv[0]));
      box.appendChild(el('strong', 'stat-v', String(kv[1])));
      bar.appendChild(box);
    });
    drawRankTable();
  }

  function drawRankTable() {
    var host = $('rank-area');
    if (!host) return;
    var key = ($('rank-filter').value || '').trim();
    var rows = rankState.rows.filter(function (r) {
      return !key || (r.name + r.sinner).indexOf(key) >= 0;
    });
    host.className = 'result';
    host.innerHTML = '';
    if (!rows.length) {
      host.className = 'result empty';
      host.appendChild(el('span', 'hint', '没有匹配的人格。'));
      return;
    }
    var table = el('table', 'grid rank-table');
    var thead = el('thead'), trh = el('tr');
    [['#', 1], ['人格', 0], ['罪人', 0], ['综合分', 1], ['类型', 0], ['判定', 0],
     ['拼点', 1], ['现实', 1], ['压力', 1], ['达成率', 1], ['启动', 1], ['持续', 1],
     ['挂层/回合', 1]].forEach(function (c) {
      trh.appendChild(el('th', c[1] ? 'num' : null, c[0]));
    });
    thead.appendChild(trh);
    table.appendChild(thead);

    var tbody = el('tbody');
    rows.forEach(function (r, i) {
      var tr = el('tr');
      tr.appendChild(el('td', 'num', i + 1));
      tr.appendChild(el('td', null, r.name));
      tr.appendChild(el('td', null, r.sinner || '—'));
      tr.appendChild(el('td', 'num strong', r.score == null ? '—' : r.score));
      var vTd = el('td');
      if (r.verdict) {
        var chip = el('span', 'score-chip ' + (r.verdict.kind || 'normal'), r.verdict.label);
        chip.title = r.verdict.note || '';
        vTd.appendChild(chip);
      } else {
        vTd.textContent = '—';
      }
      tr.appendChild(vTd);
      var typeTd = el('td');
      typeTd.appendChild(typeBadge(r));
      typeTd.appendChild(tagList((r.tags || []).filter(function (t) { return t !== r.type; })));
      tr.appendChild(typeTd);
      tr.appendChild(el('td', 'num', r.clash == null ? '—' : r.clash));
      tr.appendChild(el('td', 'num', r.damage));
      tr.appendChild(el('td', 'num', r.stress == null ? '—' : r.stress));
      tr.appendChild(el('td', 'num', r.reach == null ? '—' : Math.round(r.reach * 100) + '%'));
      tr.appendChild(el('td', 'num', r.startup_turn ? ('R' + r.startup_turn) : '—'));
      tr.appendChild(el('td', 'num', Math.round((r.dot_share || 0) * 100) + '%'));
      tr.appendChild(el('td', 'num', r.layers_per_turn));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    host.appendChild(table);
  }

  function loadRank() {
    var btn = $('btn-rank');
    if (btn) { btn.disabled = true; btn.textContent = '统计中…'; }
    var payload = {
      tier: $('rank-tier').value,
      static: Number($('rank-static').value || 0),
      cond: $('rank-cond').checked
    };
    return call('rank_identities', payload).then(function (res) {
      if (btn) { btn.disabled = false; btn.textContent = '刷新榜单'; }
      if (!res.ok) { toast('榜单失败：' + res.error, 'bad'); return; }
      rankState.loaded = true;
      renderRank(res.data);
    });
  }

  function enterRank() {
    if (!rankState.loaded) loadRank();
  }


  /* ---------------- 实战演练（排轴） ---------------- */

  var lab = {
    sinners: [],
    ids: [],
    detail: null,        // 当前人格完整 JSON（含 skills）
    identity: '',
    tier: '4',
    static: 0.15,
    turns: 6,
    sequence: [],
    enemyClash: 10,
    enemyHp: 2000,
    enemyCoins: 1,
    cond: true,
    decay: true,
    inited: false,
  };

  function labEl(id) { return document.getElementById(id); }

  function labSequence(len) {
    var out = [];
    for (var i = 0; i < len; i++) out.push(lab.sequence[i] === undefined ? null : lab.sequence[i]);
    return out;
  }

  function enterLab() {
    if (!lab.inited) {
      lab.inited = true;
      bindLab();
      call('list_sinners').then(function (res) {
        if (!res.ok) return toast('读取罪人失败：' + res.error, 'bad');
        lab.sinners = res.data || [];
        var sel = labEl('lab-sinner');
        sel.innerHTML = '';
        lab.sinners.forEach(function (s) {
          var o = el('option', null, s.sinner);
          o.value = s.sinner;
          sel.appendChild(o);
        });
        // 沿用拉表页当前选择
        var src = $('in-sinner');
        if (src && src.value) sel.value = src.value;
        return loadLabIdentities(sel.value);
      });
    } else {
      syncFromCalc();
    }
  }

  // 把「拉表」页当前选择带过来
  function syncFromCalc() {
    var s = $('in-sinner'), i = $('in-identity'), t = $('in-tier');
    if (s && s.value && labEl('lab-sinner').value !== s.value) {
      labEl('lab-sinner').value = s.value;
      loadLabIdentities(s.value).then(function () {
        if (i && i.value) { labEl('lab-identity').value = i.value; loadLabDetail(i.value); }
      });
    } else if (i && i.value && labEl('lab-identity').value !== i.value) {
      labEl('lab-identity').value = i.value;
      loadLabDetail(i.value);
    }
    if (t) labEl('lab-tier').value = t.value;
    lab.tier = labEl('lab-tier').value;
  }

  function loadLabIdentities(sinner, preferId) {
    var sel = labEl('lab-identity');
    sel.innerHTML = '<option value="">（载入中…）</option>';
    if (!sinner) { sel.innerHTML = '<option value="">先选罪人</option>'; return Promise.resolve(); }
    return call('list_identities').then(function (res) {
      if (!res.ok) return toast('读取人格失败：' + res.error, 'bad');
      lab.ids = (res.data || []).filter(function (x) { return x.sinner === sinner; });
      sel.innerHTML = '';
      if (!lab.ids.length) {
        sel.innerHTML = '<option value="">该罪人没有数据</option>';
        return;
      }
      lab.ids.forEach(function (x) {
        var o = el('option', null, x.short || x.name);
        o.value = x.id;
        sel.appendChild(o);
      });
      if (preferId) sel.value = preferId;
      return loadLabDetail(sel.value, preferId ? false : true);
    });
  }

  function loadLabDetail(id, resetSequence) {
    lab.identity = id || '';
    if (!id) { lab.detail = null; renderLabPool(); renderLabTimeline(); return Promise.resolve(); }
    return call('identity_detail', id).then(function (res) {
      if (!res.ok) { toast('读取人格详情失败：' + res.error, 'bad'); return; }
      lab.detail = res.data;
      if (resetSequence !== false) lab.sequence = [];
      renderLabSelf();
      renderLabPool();
      renderLabTimeline();
      runLab();
    });
  }

  function renderLabSelf() {
    var host = labEl('lab-self');
    if (!host) return;
    if (!lab.detail) { host.textContent = '—'; return; }
    host.innerHTML = '';
    var s = el('div', 'lab-self-name', lab.detail.name || lab.identity);
    host.appendChild(s);
    var meta = el('div', 'skill-meta');
    meta.appendChild(el('span', 'type-tag', '技能 ' + (lab.detail.skills || []).length + ' 个'));
    if (lab.detail.sinner) meta.appendChild(el('span', 'tag', lab.detail.sinner));
    host.appendChild(meta);
  }

  function labSkillChip(skill) {
    var slot = skill.slot;
    var chip = el('div', 'lab-chip sin-' + sinKey(skill.sin));
    chip.setAttribute('draggable', 'true');
    chip.setAttribute('data-slot', String(slot));
    chip.title = '拖到回合槽，或点一下自动填入';

    var top = el('div', 'lab-chip-top');
    top.appendChild(el('span', 'lab-chip-slot', 'S' + slot));
    top.appendChild(el('span', 'lab-chip-type', skill.type || '—'));
    chip.appendChild(top);

    chip.appendChild(el('div', 'lab-chip-name', skill.name || ''));

    var meta = el('div', 'lab-chip-meta');
    meta.appendChild(el('span', 'type-tag', (skill.coin_count || 0) + ' 硬币'));
    if (skill.sin) meta.appendChild(el('span', 'sin-tag sin-' + sinKey(skill.sin), skill.sin));
    chip.appendChild(meta);

    chip.addEventListener('dragstart', function (ev) {
      ev.dataTransfer.setData('text/plain', String(slot));
      ev.dataTransfer.effectAllowed = 'copy';
    });
    chip.addEventListener('click', function () {
      fillFirstEmpty(Number(slot));
    });
    return chip;
  }

  function renderLabPool() {
    var host = labEl('lab-pool');
    if (!host) return;
    host.innerHTML = '';
    if (!lab.detail || !(lab.detail.skills || []).length) {
      host.appendChild(el('span', 'hint', '先选人格。'));
      return;
    }
    lab.detail.skills.forEach(function (sk) { host.appendChild(labSkillChip(sk)); });
  }

  function fillFirstEmpty(slot) {
    var seq = labSequence(lab.turns);
    for (var i = 0; i < seq.length; i++) {
      if (seq[i] === null) { seq[i] = slot; lab.sequence = seq; renderLabTimeline(); runLab(); return; }
    }
    toast('回合已经排满了，先点掉一个再放。', 'bad');
  }

  function renderLabTimeline() {
    var host = labEl('lab-timeline');
    if (!host) return;
    host.innerHTML = '';
    var seq = labSequence(lab.turns);
    for (var i = 0; i < lab.turns; i++) {
      var cell = el('div', 'lab-slot');
      cell.setAttribute('data-index', String(i));
      var head = el('div', 'lab-slot-head');
      head.appendChild(el('span', 'lab-turn', 'R' + (i + 1)));
      cell.appendChild(head);

      var slot = seq[i];
      if (slot === null) {
        cell.appendChild(el('div', 'lab-slot-empty', '拖技能到这里'));
      } else {
        var skill = (lab.detail && lab.detail.skills || []).filter(function (x) { return Number(x.slot) === Number(slot); })[0];
        var body = el('div', 'lab-slot-body sin-' + sinKey(skill && skill.sin));
        body.appendChild(el('div', 'lab-slot-slot', 'S' + slot));
        body.appendChild(el('div', 'lab-slot-name', skill ? skill.name : '?'));
        cell.appendChild(body);
      }

      cell.addEventListener('dragover', function (ev) { ev.preventDefault(); this.classList.add('over'); });
      cell.addEventListener('dragleave', function () { this.classList.remove('over'); });
      cell.addEventListener('drop', function (ev) {
        ev.preventDefault();
        this.classList.remove('over');
        var idx = Number(this.getAttribute('data-index'));
        var s = Number(ev.dataTransfer.getData('text/plain'));
        if (!s) return;
        var arr = labSequence(lab.turns);
        arr[idx] = s;
        lab.sequence = arr;
        renderLabTimeline();
        runLab();
      });
      cell.addEventListener('click', function () {
        var idx = Number(this.getAttribute('data-index'));
        var arr = labSequence(lab.turns);
        if (arr[idx] === null) return;
        arr[idx] = null;
        lab.sequence = arr;
        renderLabTimeline();
        runLab();
      });
      host.appendChild(cell);
    }
  }

  function runLab() {
    if (!lab.detail) return;
    var payload = {
      identity: lab.identity,
      tier: lab.tier,
      dynamic: 0,
      sequence: labSequence(lab.turns),
      enemy_clash: lab.enemyClash,
      enemy_hp: lab.enemyHp,
      enemy_coins: lab.enemyCoins,
      cond: lab.cond !== false,
      decay: lab.decay !== false,
    };
    call('simulate', payload).then(function (res) {
      if (!res.ok) { toast('推演失败：' + res.error, 'bad'); return; }
      renderLabResult(res.data);
    });
  }

  function renderLabResult(d) {
    var bar = labEl('lab-summary');
    var host = labEl('lab-result');
    bar.className = 'summary';
    bar.innerHTML = '';
    [
      ['人格', d.name],
      ['阶段', d.tier + ' 阶'],
      ['已排', d.filled + ' / ' + d.turns + ' 回合'],
      ['拼点胜', (d.clash_wins || 0) + ' 次'],
      ['直伤', d.direct_damage === undefined ? d.total_damage : d.direct_damage],
      ['持续', d.dot_damage === undefined ? 0 : d.dot_damage],
      ['回合均伤', d.avg_per_turn],
      ['总伤害', d.total_damage],
      ['挂层', (d.layers_per_turn || 0) + ' 层/回合（峰值 ' + (d.peak_layers || 0) + '）'],
      ['击杀回合', d.kill_turn ? ('R' + d.kill_turn) : ('未击杀（剩 ' + d.hp_left + '）')],
    ].forEach(function (kv) {
      var box = el('div', 'stat');
      box.appendChild(el('span', 'stat-k', kv[0]));
      box.appendChild(el('strong', 'stat-v', String(kv[1])));
      bar.appendChild(box);
    });

    if (d.role) {
      var roleBox = el('div', 'stat');
      roleBox.appendChild(el('span', 'stat-k', '定位'));
      roleBox.appendChild(roleBadge(d.role));
      bar.appendChild(roleBox);
    }

    host.className = 'result';
    host.innerHTML = '';
    var table = el('table', 'grid');
    var thead = el('thead'); var trh = el('tr');
    [['回合', 1], ['技能', 0], ['硬币', 0], ['我方拼点', 1], ['敌方拼点', 1],
     ['结果', 0], ['直伤', 1], ['持续', 1], ['累计伤害', 1], ['敌人剩余', 1],
     ['本回合挂层', 0], ['敌人状态', 0]].forEach(function (c) {
      trh.appendChild(el('th', c[1] ? 'num' : null, c[0]));
    });
    thead.appendChild(trh); table.appendChild(thead);

    var tbody = el('tbody');
    var cum = 0;
    d.rows.forEach(function (r) {
      var tr = el('tr');
      if (r.note === '拼点负') tr.className = 'row-guard';
      tr.appendChild(el('td', 'num', 'R' + r.turn));
      var td = el('td');
      if (r.slot) {
        var head = el('div', 'skill-name sin-' + sinKey(r.sin));
        head.appendChild(el('span', 'skill-text', r.name));
        td.appendChild(head);
        if (r.coins && r.coins.length) {
          var coins = el('div', 'coins');
          r.coins.forEach(function (v) { coins.appendChild(coinNode(v)); });
          td.appendChild(coins);
        }
      } else {
        td.appendChild(el('span', 'hint', '空'));
      }
      tr.appendChild(td);
      tr.appendChild(el('td', 'num', r.slot ? (r.coins || []).length : '—'));
      tr.appendChild(el('td', 'num', r.clash === null ? '—' : r.clash));
      tr.appendChild(el('td', 'num', r.enemy_clash));
      tr.appendChild(el('td', null, r.note));
      tr.appendChild(el('td', 'num strong', r.damage));
      tr.appendChild(el('td', 'num', r.dot || 0));
      cum += (r.damage || 0) + (r.dot || 0);
      tr.appendChild(el('td', 'num', cum));
      tr.appendChild(el('td', 'num', r.hp_left));
      tr.appendChild(el('td', null, deltaText(r.delta)));
      tr.appendChild(el('td', 'status-cell', r.status || '—'));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    host.appendChild(table);
    host.appendChild(el('p', 'hint',
      '口径：拼点 = 最高那枚硬币的点数（正面技能就是最后一枚，负硬币威力技能是首枚）；' +
      '直伤 = 本回合各枚点数之和 × 乘区；持续 = 破裂/沉沦（命中触发）+ 烧伤（回合末）+ 流血（敌方掷币）。' +
      '「无法拼点」的技能直接结算。挂层只算五个负面状态。' +
      '未建模：反击转强化三、技能转化（守备转 3 技能）。'));
    renderEvents(d);
  }

  function bindLab() {
    labEl('lab-sinner').addEventListener('change', function () { loadLabIdentities(this.value); });
    labEl('lab-identity').addEventListener('change', function () { loadLabDetail(this.value); });
    labEl('lab-tier').addEventListener('change', function () {
      lab.tier = this.value; runLab();
    });
    labEl('lab-enemy-clash').addEventListener('change', function () {
      lab.enemyClash = parseInt(this.value, 10) || 0; runLab();
    });
    labEl('lab-enemy-hp').addEventListener('change', function () {
      lab.enemyHp = parseInt(this.value, 10) || 0; runLab();
    });
    labEl('lab-enemy-coins').addEventListener('change', function () {
      lab.enemyCoins = Math.max(0, Math.min(6, parseInt(this.value, 10) || 0)); runLab();
    });
    labEl('lab-turns').addEventListener('change', function () {
      lab.turns = parseInt(this.value, 10) || 6;
      lab.sequence = labSequence(lab.turns);
      renderLabTimeline(); runLab();
    });
    labEl('lab-cond').addEventListener('change', function () {
      lab.cond = this.checked; runLab();
    });
    labEl('lab-decay').addEventListener('change', function () {
      lab.decay = this.checked; runLab();
    });
    labEl('lab-save').addEventListener('click', saveLab);
    labEl('btn-sheet').addEventListener('click', exportSheet);
  }

  /* 一键导出一份「拉表」Excel：硬币数量/硬币数值/基础点数/点数总和 → 增伤 → 第一乘区 → 总伤害 */
  function exportSheet() {
    if (!lab.identity) return toast('先选人格再导表', 'bad');
    var btn = labEl('btn-sheet');
    if (btn) { btn.disabled = true; btn.textContent = '导表中…'; }
    call('export_sheet', {
      identity: lab.identity,
      tier: lab.tier,
      cond: lab.cond !== false,
      bonus: 0.35,
      attack_level: 0,
      burn_intensity: 15,
      burn_layers: 3,
      chase: 3
    }).then(function (d) {
      if (btn) { btn.disabled = false; btn.textContent = '导入人格能力表'; }
      if (!d || !d.ok) return toast((d && d.error) || '导出失败', 'bad');
      toast('已导出：' + d.data.file, 'good');
      var hint = $('lab-save-hint');
      if (hint) hint.textContent = '拉表已存到 ' + d.data.dir + '\\' + (d.data.name || '') + '-拉表.xlsx';
      call('open_folder', 'output');
    });
  }

  function saveLab() {
    if (!lab.identity) return toast('先选人格再保存', 'bad');
    var name = ((lab.detail && lab.detail.name) || lab.identity) + '-' + lab.turns + '回合';
    var payload = {
      name: name,
      identity: lab.identity,
      identity_name: (lab.detail && lab.detail.name) || lab.identity,
      tier: lab.tier,
      static: lab.static,
      cond: lab.cond !== false,
      decay: lab.decay !== false,
      enemy_clash: lab.enemyClash,
      enemy_hp: lab.enemyHp,
      enemy_coins: lab.enemyCoins,
      sequence: labSequence(lab.turns),
    };
    call('save_lab', payload).then(function (res) {
      if (!res.ok) return toast('保存失败：' + res.error, 'bad');
      toast('已保存：' + name);
      labEl('lab-save-hint').textContent = '已存到 ' + res.data.file;
    });
  }

  function loadLab(id) {
    call('load_lab', id).then(function (res) {
      if (!res.ok) return toast('载入失败：' + res.error, 'bad');
      var d = res.data || {};
      lab.tier = d.tier || '4';
      lab.cond = d.cond !== false;
      lab.decay = d.decay !== false;
      lab.enemyClash = d.enemy_clash || 10;
      lab.enemyHp = d.enemy_hp || 2000;
      lab.enemyCoins = d.enemy_coins === undefined ? 1 : d.enemy_coins;
      var seq = d.sequence || [];
      lab.turns = seq.length || 6;
      lab.sequence = seq;
      labEl('lab-tier').value = String(lab.tier);
      labEl('lab-cond').checked = lab.cond;
      labEl('lab-decay').checked = lab.decay;
      labEl('lab-enemy-clash').value = String(lab.enemyClash);
      labEl('lab-enemy-hp').value = String(lab.enemyHp);
      labEl('lab-enemy-coins').value = String(lab.enemyCoins);
      labEl('lab-turns').value = String(lab.turns);
      if (!/^(6|8|10)$/.test(String(lab.turns))) {
        var o = el('option', null, lab.turns + ' 回合');
        o.value = String(lab.turns);
        labEl('lab-turns').appendChild(o);
        labEl('lab-turns').value = String(lab.turns);
      }
      // 先切到存档里的人格，再重新画
      if (d.identity) {
        lab.identity = d.identity;
        call('identity_detail', d.identity).then(function (res2) {
          if (res2.ok) {
            lab.detail = res2.data;
            labEl('lab-sinner').value = (lab.detail.sinner || '');
            loadLabIdentities(lab.detail.sinner || '', d.identity);
          }
          renderLabTimeline(); renderLabPool(); runLab();
          toast('已载入：' + (d.title || id));
        });
      }
    });
  }

  // ---------------- 结算流水（回合轴实时推演） ----------------

  var EVENT_TAG = {
    clash: '拼点', coin: '硬币', status: '状态', ammo: '弹药',
    dot: '持续', followup: '追击', refill: '装填', turn_end: '回合末'
  };

  function eventText(e) {
    if (e.kind === 'clash') {
      return '拼点 ' + (e.clash === null ? '—' : e.clash) + ' vs ' + e.enemy + '：' +
        (e.unclashable ? '无法拼点，直接结算' : (e.win ? '胜，打满' : '负，本回合空过'));
    }
    if (e.kind === 'coin') {
      return (e.source ? e.source + '·' : '') + '第 ' + e.coin + ' 枚 ' + e.points +
        ' 点 → ' + e.damage + ' 伤' + (e.crit ? '（暴击 +' + e.crit + '）' : '');
    }
    if (e.kind === 'status') {
      var verb = e.op === 'apply' ? '施加' : (e.op === 'level' ? '增加' : '减少');
      var who = e.target === 'self' ? '自身' : '敌方';
      var unit = e.op === 'level' ? ' 级强度 ' : ' 层 ';
      return (e.coin === 0 ? '使用时：' : '') + who + verb + e.n + unit + e.name +
        (e.burst ? '｜引爆（层数 -1）' : '');
    }
    if (e.kind === 'ammo') return e.name + ' 剩 ' + e.left + ' 发';
    if (e.kind === 'dot') return '命中触发持续伤害 ' + e.damage;
    if (e.kind === 'followup') return '被动追击「' + e.name + '」' + e.damage + ' 伤';
    if (e.kind === 'refill') return '弹药打空 → 「' + e.name + '」装填至 ' + e.ammo;
    if (e.kind === 'turn_end') {
      var keys = Object.keys(e.enemy || {});
      var txt = keys.map(function (k) {
        return k + ' ' + e.enemy[k].layers + ' 层/' + e.enemy[k].intensity + ' 级';
      }).join('、');
      return '回合末' + (e.dot ? '（持续 ' + e.dot + ' 伤）' : '') + '：敌方 ' + (txt || '无状态');
    }
    return '';
  }

  function renderEvents(d) {
    var host = labEl('lab-events');
    if (!host) return;
    host.innerHTML = '';
    var rows = (d && d.rows) || [];
    if (!rows.length) {
      host.appendChild(el('span', 'hint', '空轴。把技能拖进回合槽，这里会逐步列出结算顺序。'));
      return;
    }
    rows.forEach(function (r) {
      var box = el('div', 'ev-turn');
      var head = el('div', 'ev-head');
      head.appendChild(el('span', 'ev-turn-no', 'R' + r.turn));
      head.appendChild(el('span', 'ev-turn-name', r.name || '（空槽）'));
      if (r.damage || r.dot) {
        head.appendChild(el('span', 'ev-turn-sum', '+' + ((r.damage || 0) + (r.dot || 0)) + ' 伤'));
      }
      box.appendChild(head);
      var list = el('ol', 'ev-list');
      (r.events || []).forEach(function (e) {
        var li = el('li', 'ev-item ev-' + e.kind);
        li.appendChild(el('span', 'ev-tag', EVENT_TAG[e.kind] || e.kind));
        li.appendChild(el('span', 'ev-text', eventText(e)));
        list.appendChild(li);
      });
      if (!(r.events || []).length) {
        list.appendChild(el('li', 'ev-item', r.note || '—'));
      }
      box.appendChild(list);
      host.appendChild(box);
    });
  }

  // ---------------- 折叠 / 体系总览弹层 ----------------

  function bindFolds() {
    var cards = document.querySelectorAll('#view-calc .card');
    Array.prototype.forEach.call(cards, function (card) {
      if (card.querySelector('.fold-btn')) return;
      var title = card.querySelector('.card-title');
      if (!title) return;
      var btn = el('button', 'fold-btn', '收起');
      btn.type = 'button';
      btn.addEventListener('click', function () {
        var folded = card.classList.toggle('folded');
        btn.textContent = folded ? '展开' : '收起';
      });
      title.appendChild(btn);
    });
  }

  function bindStatusModal() {
    var modal = $('status-modal');
    var open = $('btn-status-overview');
    var close = $('btn-status-close');
    if (!modal) return;
    if (open) open.addEventListener('click', function () { modal.hidden = false; });
    if (close) close.addEventListener('click', function () { modal.hidden = true; });
    modal.addEventListener('click', function (ev) {
      if (ev.target === modal) modal.hidden = true;
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') modal.hidden = true;
    });
  }

  function bindRankButtons() {
    var btn = $('btn-rank');
    if (btn) btn.addEventListener('click', loadRank);
    var filter = $('rank-filter');
    if (filter) filter.addEventListener('input', function () { drawRankTable(); });
    var tier = $('rank-tier');
    if (tier) tier.addEventListener('change', loadRank);
    var cond = $('rank-cond');
    if (cond) cond.addEventListener('change', loadRank);
  }

  function bindCalcButtons() {
    $('in-sinner').addEventListener('change', function () {
      loadIdentities(this.value);
    });

    $('btn-calc').addEventListener('click', function () {
      var identity = $('in-identity').value;
      if (!identity) {
        toast('先选一个罪人和人格', 'bad');
        return;
      }
      var payload = {
        identity: identity,
        tier: $('in-tier').value,
        cond: true
      };

      var btn = $('btn-calc');
      btn.disabled = true;
      btn.textContent = '体检中…';

      call('calc', payload).then(function (res) {
        btn.disabled = false;
        btn.textContent = '载入信息';
        if (!res.ok) {
          toast('计算失败：' + res.error, 'bad');
          renderReport({ message: '计算失败：' + res.error });
          return;
        }
        renderReport(res.data || {});
      });
    });

    $('btn-reset').addEventListener('click', function () {
      $('in-tier').value = '4';
      var host = $('result-area');
      host.className = 'result empty';
      host.innerHTML = '';
      host.appendChild(el('span', 'hint', '选好罪人与人格，点「载入信息」。'));
      $('summary-bar').className = 'summary hidden';
      var bc = $('battle-card');
      if (bc) bc.style.display = 'none';
    });
  }

  /* ---------------- 启动 ---------------- */

  var booted = false;

  function boot() {
    if (booted) return;
    booted = true;

    bindNav();
    bindSettingsButtons();
    bindAboutButtons();
    bindCalcButtons();
    bindRankButtons();

    call('app_info').then(function (res) {
      if (res.ok && res.data) {
        state.info = res.data;
        $('brand-version').textContent = 'v' + res.data.version;
        document.title = res.data.name + ' v' + res.data.version;
        renderAbout();
        setBridge(true, '内核已连接');
      } else {
        setBridge(false, '内核连接失败');
        toast('后端不可用：' + (res.error || '未知错误'), 'bad');
      }
    });

    loadSettings();
    loadStatusRules();
    bindFolds();
    bindStatusModal();
    loadSinners();
  }

  if (window.pywebview && window.pywebview.api) boot();
  else window.addEventListener('pywebviewready', boot);
})();
