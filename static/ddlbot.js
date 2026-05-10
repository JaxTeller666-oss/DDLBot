// DDLBot - Main JavaScript
var currentResults = [];
var _historyCache = {};
var globalWindows = [];
var showWindows = [];


function showPage(page) {
    var navLink = document.querySelector('nav a[data-page="' + page + '"]');
    if (navLink) navLink.click();
}

// ─── Utilities ───────────────────────────────────────────────────────────────

function msg(text, isErr) {
  var b = document.getElementById('msgbar');
  if (!b) return;
  b.textContent = text;
  b.className = 'msgbar ' + (isErr ? 'err' : 'ok');
  b.style.display = 'block';
  setTimeout(function() { b.style.display = 'none'; }, 4000);
}

function pad(n) { return n < 10 ? '0' + n : '' + n; }

function closeEditPanel(btn) {
  var p = btn;
  while (p && !(p.id && p.id.indexOf('edit-panel-') === 0)) { p = p.parentElement; }
  if (p) p.remove();
}

function qBadge(q) {
  if (q === '2160p') return '<span class="badge b-4k">4K</span>';
  if (q === '1080p') return '<span class="badge b-1080">1080p</span>';
  if (q === '720p') return '<span class="badge b-720">720p</span>';
  return '-';
}

function sBadge(s, visibleFrom) {
  if (s === 'upgrade_monitoring') return '<span class="badge" style="background:#1e3a5f;color:#60a5fa;border:1px solid #2563eb">&#8593; Upgrading</span>';
  if (s === 'premiere_upcoming') return '<span class="badge" style="background:#0c2a2a;color:#22d3ee;border:1px solid #0e7490">&#11088; Premiere</span>';
  if (s === 'manual') return '<span class="badge" style="background:#0c1a2a;color:#60a5fa;border:1px solid #1e40af">\u{1F4CB} Manual</span>';
  if (visibleFrom && new Date(visibleFrom) > new Date()) {
    var vf = new Date(visibleFrom);
    var now = new Date();
    var timeStr = vf.toLocaleTimeString('en-GB', {hour:'2-digit', minute:'2-digit'});
    var diffHours = (vf - now) / 3600000;
    var label = diffHours > 20
      ? vf.toLocaleDateString('en-GB', {weekday:'short', day:'numeric', month:'short'}) + ' ' + timeStr
      : timeStr;
    return '<span class="badge" style="background:#111d30;color:#c8d4e8;border:1px solid #2d3f5a">&#128336; ' + label + '</span>';
  }
  var cls = 'b-searching';
  if (s === 'sent') cls = 'b-sent';
  else if (s === 'waiting') cls = 'b-waiting';
  else if (s === 'failed') cls = 'b-failed';
  else if (s === 'expired') cls = 'b-expired';
  else if (s === 'skipped') cls = 'b-expired';
  else if (s === 'not_found') cls = 'b-failed';
  return '<span class="badge ' + cls + '">' + s + '</span>';
}

// ─── Dashboard ───────────────────────────────────────────────────────────────

function timeSince(isoStr) {
  if (!isoStr) return '-';
  var diff = Math.floor((Date.now() - new Date(isoStr).getTime()) / 60000);
  if (diff < 60) return diff + 'm';
  if (diff < 1440) return Math.floor(diff/60) + 'h ' + (diff%60) + 'm';
  return Math.floor(diff/1440) + 'd';
}



function loadHealth() {
  fetch('/api/health').then(function(r) { return r.json(); }).then(function(d) {
    var jdDot = document.getElementById('h-jd-dot');
    var jdTxt = document.getElementById('h-jd-txt');
    var lastTxt = document.getElementById('h-last-txt');
    var rgDot = document.getElementById('h-rg-dot');
    var rgTxt = document.getElementById('h-rg-txt');
    if (jdDot) { jdDot.style.background = d.jd_connected ? '#4ade80' : '#f87171'; jdTxt.textContent = d.jd_connected ? 'Connected' : 'Disconnected'; }
    if (lastTxt) lastTxt.textContent = d.last_download ? timeSince(d.last_download) + ' ago' : 'Never';
    if (rgDot) {
      if (d.rapidgator_up === true) { rgDot.style.background = '#4ade80'; rgTxt.textContent = 'Up'; }
      else if (d.rapidgator_up === false) { rgDot.style.background = '#f87171'; rgTxt.textContent = 'Down'; }
      else { rgDot.style.background = '#555'; rgTxt.textContent = 'Unknown'; }
    }
  }).catch(function() {});

  // UserHD status
  fetch('/api/userhd-status').then(function(r) { return r.json(); }).then(function(d) {
    var dot = document.getElementById('h-userhd-dot');
    var txt = document.getElementById('h-userhd-txt');
    if (dot) { dot.style.background = d.mounted ? '#4ade80' : '#f87171'; txt.textContent = d.mounted ? 'Mounted' : 'Unmounted'; }
  }).catch(function() { var dot = document.getElementById('h-userhd-dot'); if (dot) { dot.style.background = '#f87171'; document.getElementById('h-userhd-txt').textContent = 'Error'; } });

  // xREL status
  fetch('/api/xrel-status').then(function(r) { return r.json(); }).then(function(d) {
    var dot = document.getElementById('h-xrel-dot');
    var txt = document.getElementById('h-xrel-txt');
    if (dot) {
      if (d.status === 'ok') { dot.style.background = '#4ade80'; txt.textContent = 'Online'; }
      else if (d.status === 'rate_limited') { dot.style.background = '#fbbf24'; txt.textContent = 'Rate Limited'; }
      else { dot.style.background = '#f87171'; txt.textContent = 'Down'; }
    }
  }).catch(function() { var dot = document.getElementById('h-xrel-dot'); if (dot) { dot.style.background = '#f87171'; document.getElementById('h-xrel-txt').textContent = 'Unreachable'; } });

  // Trakt status
  fetch('/api/trakt-status').then(function(r) { return r.json(); }).then(function(d) {
    var dot = document.getElementById('h-trakt-dot');
    var txt = document.getElementById('h-trakt-txt');
    if (dot) {
      if (d.connected) { dot.style.background = '#4ade80'; txt.textContent = d.username || 'Connected'; }
      else { dot.style.background = '#f87171'; txt.textContent = 'Disconnected'; }
    }
  }).catch(function() { var dot = document.getElementById('h-trakt-dot'); if (dot) { dot.style.background = '#f87171'; document.getElementById('h-trakt-txt').textContent = 'Error'; } });

  fetch('/api/stats').then(function(r) { return r.json(); }).then(function(d) {
    var sw = document.getElementById('s-week');
    var sm = document.getElementById('s-month');
    var sg = document.getElementById('s-weekgb');
    var smg = document.getElementById('s-monthgb');
    if (sw) sw.textContent = d.this_week;
    if (sm) sm.textContent = d.this_month;
    if (sg) sg.textContent = (d.week_gb || 0) + ' GB';
    if (smg) smg.textContent = (d.month_gb || 0) + ' GB';
  }).catch(function() {});
}

var _predictions = {};

function refreshDashboard() {
  fetch('/api/predicted-hours').then(function(r) { return r.json(); }).then(function(p) { _predictions = p; }).catch(function(){});
  fetch('/api/queue').then(function(r) { return r.json(); }).then(function(queue) {
    var now = new Date();
    var allItems = Object.values(queue);
    var activeItems = allItems.filter(function(i) {
      if (!i.visible_from) return true;
      if (i.status === 'sent' || i.status === 'not_found' || i.status === 'expired') return true;
      return new Date(i.visible_from) <= now;
    });
    var upcomingItems = allItems.filter(function(i) {
      if (!i.visible_from) return false;
      if (i.status === 'sent' || i.status === 'not_found' || i.status === 'expired') return false;
      return new Date(i.visible_from) > now;
    }).sort(function(a, b) { return new Date(a.visible_from) - new Date(b.visible_from); });
    var items = activeItems.concat(upcomingItems);
    document.getElementById('s-today').textContent = activeItems.length;
    document.getElementById('s-sent').textContent = items.filter(function(i) { return i.status === 'sent'; }).length;
    document.getElementById('s-waiting').textContent = items.filter(function(i) { return i.status === 'waiting' || i.status === 'searching'; }).length;
    fetch('/api/interval').then(function(r) { return r.json(); }).then(function(d) {
      document.getElementById('s-interval').textContent = d.interval;
    });
    var cardContainer = document.getElementById('queue-cards');
    if (!cardContainer) return;
    if (!items.length) {
      cardContainer.innerHTML = '<div class="empty">No items yet. Click Sync Today to start.</div>';
      return;
    }
    cardContainer.innerHTML = items.map(function(item) {
      var log = (item.log || []).slice(-1)[0] || 'No activity yet';
      var key = item.show_name + '|' + item.season + '|' + item.episode;
      var cbKey = encodeURIComponent(item.show_name) + ',' + item.season + ',' + item.episode;
      var searchingFor = item.added_at ? timeSince(item.added_at) : '-';

      // Warnings
      var warnings = '';
      var searchMins = item.added_at ? Math.floor((Date.now() - new Date(item.added_at).getTime()) / 60000) : 0;
      var searchDays = Math.floor(searchMins / 1440);
      if ((item.jd_fail_count || 0) >= 3) warnings += '<span class="badge b-failed" style="font-size:10px">JD &#x26A0;</span> ';
      if (searchDays >= 2 && item.status !== 'sent' && item.status !== 'skipped' && item.status !== 'expired') {
        warnings += '<span class="badge b-waiting" style="font-size:10px">Stuck ' + searchDays + 'd</span> ';
      }

      // ETA prediction
      var eta = '';
      if ((item.status === 'searching' || item.status === 'waiting') && _predictions[item.show_name]) {
        var predHours = _predictions[item.show_name];
        var hoursElapsed = item.added_at ? (Date.now() - new Date(item.added_at).getTime()) / 3600000 : 0;
        var hoursLeft = predHours - hoursElapsed;
        eta = '<span style="font-size:11px;color:#a78bfa">ETA ' + (hoursLeft > 0 ? (hoursLeft < 1 ? Math.round(hoursLeft*60)+'m' : hoursLeft.toFixed(1)+'h') : 'overdue') + '</span> ';
      }

      // xREL indicator
      var xrelBadge = item.xrel_release
        ? '<div style="font-size:11px;color:#4ade80;margin-bottom:6px">&#x2713; xREL: ' + item.xrel_release + '</div>'
        : '';

      // Actions
      var actions = '';
      if (item.status !== 'sent' && item.status !== 'skipped') {
        actions += '<button onclick="checkNowOne(\'' + encodeURIComponent(key) + '\')" style="font-size:11px;padding:3px 8px;border-radius:5px;cursor:pointer;border:1px solid #1e2d4a;background:#111d30;color:#c8d4e8">Check</button> ';
        actions += '<button onclick="downloadNow(\'' + encodeURIComponent(item.show_name) + '\',' + item.season + ',' + item.episode + ')" style="font-size:11px;padding:3px 8px;border-radius:5px;cursor:pointer;border:1px solid #166534;background:#065f46;color:#4ade80;font-weight:700">Now</button> ';
        actions += '<button onclick="skipQueueItem(\'' + encodeURIComponent(item.show_name) + '\',' + item.season + ',' + item.episode + ')" style="font-size:11px;padding:3px 8px;border-radius:5px;cursor:pointer;border:1px solid #1e2d4a;background:#111d30;color:#c8d4e8">Skip</button> ';
      }
      actions += '<button onclick="addToHistoryManual(\'' + encodeURIComponent(item.show_name) + '\',' + item.season + ',' + item.episode + ')" style="font-size:11px;padding:3px 8px;border-radius:5px;cursor:pointer;border:1px solid #1e2d4a;background:#111d30;color:#5a7099">Ignore</button>';

      var isUpcoming = item.visible_from && new Date(item.visible_from) > now;
      var borderColor = item.status === 'sent' ? '#166534' : item.status === 'searching' ? '#4338ca' : item.status === 'waiting' ? '#854d0e' : '#1e2d4a';
      if (isUpcoming) borderColor = '#1e2d4a';
      var cardOpacity = isUpcoming ? 'opacity:0.5;' : '';
      return '<div style="background:#0c1120;border:1px solid #1e2d4a;border-left:3px solid ' + borderColor + ';border-radius:10px;padding:14px 16px;margin-bottom:10px;' + cardOpacity + '">' +
        '<div style="display:flex;align-items:flex-start;justify-content:space-between;margin-bottom:8px">' +
          '<div style="flex:1">' +
            '<div style="font-size:15px;font-weight:600;color:#e2e8f0">' + item.show_name + '</div>' +
            '<div style="font-size:13px;color:#5a7099;margin-top:2px">S' + pad(item.season) + 'E' + pad(item.episode) +
              (item.quality_found ? ' &nbsp;&bull;&nbsp; <span style="color:#a78bfa">' + item.quality_found + '</span>' : '') +
              (item.host_used ? ' &nbsp;&bull;&nbsp; ' + item.host_used : '') +
            '</div>' +
          '</div>' +
          '<div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px">' +
            sBadge(item.status, item.visible_from) +
            (item.status !== 'sent' ? '<span style="font-size:11px;color:#5a7099">' + searchingFor + '</span>' : '') +
          '</div>' +
        '</div>' +
        (warnings || eta ? '<div style="margin-bottom:6px">' + warnings + eta + '</div>' : '') +
        xrelBadge +
        '<div style="font-size:11px;color:#3a5070;font-family:monospace;background:#080b14;border-radius:5px;padding:6px 8px;margin-bottom:10px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="' + log.replace(/"/g,"'") + '">' + log + '</div>' +
        '<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">' +
          '<input type="checkbox" class="queue-cb" data-key="' + cbKey + '" style="width:13px;height:13px" onchange="updateIgnoreSelected()" />' +
          actions +
        '</div>' +
      '</div>';
    }).join('');
  }).catch(function(e) { console.log('Queue fetch error:', e); });
}



function downloadNow(showName, season, episode) {
  showName = decodeURIComponent(showName);
  if (!confirm('Download Now: grab whatever is available for ' + showName + ' S' + pad(season) + 'E' + pad(episode) + '? This bypasses all quality and group preferences.')) return;
  fetch('/api/download-now', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({show_name: showName, season: season, episode: episode})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Sent to JDownloader: ' + showName + ' (' + d.quality + ')'); refreshDashboard(); }
      else msg('Failed: ' + (d.error || 'Nothing found on rlsbb'), true);
    });
}

function updateIgnoreSelected() {
  var cbs = document.querySelectorAll('.queue-cb:checked');
  var btn = document.getElementById('btn-ignore-selected');
  if (btn) btn.style.display = cbs.length > 0 ? 'inline-block' : 'none';
}

function ignoreSelected() {
  var cbs = document.querySelectorAll('.queue-cb:checked');
  if (!cbs.length) return;
  if (!confirm('Ignore ' + cbs.length + ' selected item(s)? They will be added to history and never re-queued.')) return;
  var promises = [];
  cbs.forEach(function(cb) {
    var parts = cb.getAttribute('data-key').split(',');
    var showName = decodeURIComponent(parts[0]);
    var season = parseInt(parts[1]);
    var episode = parseInt(parts[2]);
    promises.push(fetch('/api/add-to-history', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show_name: showName, season: season, episode: episode})}));
  });
  Promise.all(promises).then(function() {
    msg('Ignored ' + promises.length + ' item(s).');
    refreshDashboard();
  });
}

function redownload(showName, season, episode) {
  showName = decodeURIComponent(showName);
  if (!confirm('Re-queue ' + showName + ' S' + pad(season) + 'E' + pad(episode) + '? It will be removed from history and re-queued.')) return;
  fetch('/api/redownload', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show_name: showName, season: season, episode: episode})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Re-queued successfully.'); loadHistory(); }
      else msg('Failed: ' + d.error, true);
    });
}

function checkNowAll() {
  fetch('/api/check-now', {method: 'POST'}).then(function(r) { return r.json(); }).then(function(d) {
    if (d.success) { msg('Checking all shows now...'); setTimeout(refreshDashboard, 3000); }
    else msg('Failed: ' + d.error, true);
  });
}

function checkNowOne(key) {
  var parts = decodeURIComponent(key).split('|');
  var showName = parts[0];
  fetch('/api/check-now-show', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show_name: showName})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Checking ' + showName + ' now...'); setTimeout(refreshDashboard, 3000); }
      else msg('Failed: ' + d.error, true);
    });
}

function skipQueueItem(showName, season, episode) {
  showName = decodeURIComponent(showName);
  if (!confirm('Skip ' + showName + ' S' + pad(season) + 'E' + pad(episode) + '?')) return;
  fetch('/api/skip-episode', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show_name: showName, season: season, episode: episode})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Episode skipped.'); refreshDashboard(); }
      else msg('Failed: ' + d.error, true);
    });
}

function addToHistoryManual(showName, season, episode) {
  showName = decodeURIComponent(showName);
  if (!confirm('Mark ' + showName + ' S' + pad(season) + 'E' + pad(episode) + ' as already downloaded? It will never be queued again.')) return;
  fetch('/api/add-to-history', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show_name: showName, season: season, episode: episode})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Added to history - will not download again.'); refreshDashboard(); }
      else msg('Failed: ' + d.error, true);
    });
}





// ─── One-Off Search ───────────────────────────────────────────────────────────

function saveRecentSearch(term) {
  var searches = JSON.parse(localStorage.getItem('ddlbot-recent-searches') || '[]');
  searches = searches.filter(function(s) { return s !== term; });
  searches.unshift(term);
  if (searches.length > 10) searches = searches.slice(0, 10);
  localStorage.setItem('ddlbot-recent-searches', JSON.stringify(searches));
  renderRecentSearches();
}

function renderRecentSearches() {
  var container = document.getElementById('recent-searches');
  if (!container) return;
  var searches = JSON.parse(localStorage.getItem('ddlbot-recent-searches') || '[]');
  if (!searches.length) { container.style.display = 'none'; return; }
  container.style.display = 'flex';
  container.innerHTML = searches.map(function(s) {
    return '<span onclick="document.getElementById(\'oneoff-q\').value=\'' + s.replace(/'/g, "\\'") + '\';runOneOff()" ' +
      'style="background:#111d30;border:1px solid #1e2d4a;border-radius:20px;padding:3px 12px;font-size:12px;color:#5a7099;cursor:pointer;white-space:nowrap" ' +
      'onmouseover="this.style.color=\'#a78bfa\';this.style.borderColor=\'#4338ca\'" ' +
      'onmouseout="this.style.color=\'#5a7099\';this.style.borderColor=\'#1e2d4a\'">' + s + '</span>';
  }).join('');
}

function runOneOff() {
  var term = document.getElementById('oneoff-q').value.trim();
  if (!term) return;
  var container = document.getElementById('oneoff-results');
  document.getElementById('btn-oneoff-clear').style.display = 'inline-block';
  container.innerHTML = '<div style="padding:20px;text-align:center"><span class="spinner"></span> Searching...</div>';
  saveRecentSearch(term);
  fetch('/api/oneoff-search?q=' + encodeURIComponent(term)).then(function(r) { return r.json(); }).then(function(results) {
    currentResults = results;
    if (!results.length) { container.innerHTML = '<div class="empty">No results found.</div>'; return; }
    container.innerHTML = results.map(function(r, i) {
      var hosts = (r.links || []).map(function(l) { return '<span class="host-pill">' + l.host + '</span>'; }).join(' ');
      var size = r.file_size_mb ? (r.file_size_mb >= 1024 ? (r.file_size_mb/1024).toFixed(1) + ' GB' : Math.round(r.file_size_mb) + ' MB') : '';
      var sizeSpan = size ? '<span style="font-size:12px;color:#5a7099;margin-left:4px">' + size + '</span>' : '';
      return '<div class="result-row"><div class="result-title">' + r.title + '</div>' +
        '<div class="result-meta">' + qBadge(r.quality) + sizeSpan + ' ' + hosts +
        '<button onclick="sendOneOff(' + i + ')" style="margin-left:auto;padding:5px 12px;font-size:12px">Send to JDownloader</button></div></div>';
    }).join('');
  });
}

function sendOneOff(i) {
  var result = currentResults[i];
  var link = result.links && result.links[0] ? result.links[0].url : null;
  if (!link) { msg('No download link found.', true); return; }
  var host = result.links[0].host;
  fetch('/api/oneoff-send', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({url: link, title: result.title, file_size_mb: result.file_size_mb || 0, quality: result.quality, host: host})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) msg('Sent to JDownloader: ' + result.title);
      else msg('Failed: ' + d.error, true);
    });
}

// ─── Schedule ─────────────────────────────────────────────────────────────────

function renderWindows() {
  var c = document.getElementById('schedule-windows');
  c.innerHTML = globalWindows.map(function(w, i) {
    return '<div class="window-row">' +
      '<div><label>Start</label><input type="time" value="' + w.start_time + '" onchange="globalWindows[' + i + '].start_time=this.value" /></div>' +
      '<div><label>End</label><input type="time" value="' + w.end_time + '" onchange="globalWindows[' + i + '].end_time=this.value" /></div>' +
      '<div><label>Every (minutes)</label><input type="number" value="' + w.interval_minutes + '" min="1" onchange="globalWindows[' + i + '].interval_minutes=parseInt(this.value)" /></div>' +
      '<div><label>&nbsp;</label><button class="btn-red" onclick="removeWindow(' + i + ')">Remove</button></div></div>';
  }).join('');
}

function removeWindow(i) { globalWindows.splice(i, 1); renderWindows(); }

function loadSchedule() {
  fetch('/api/config').then(function(r) { return r.json(); }).then(function(config) {
    globalWindows = config.global_schedule.windows.slice();
    renderWindows();
    // Load active days (default all checked)
    var activeDays = config.active_days !== undefined ? config.active_days : [0,1,2,3,4,5,6];
    for (var d = 0; d <= 6; d++) {
      var cb = document.getElementById('day-' + d);
      if (cb) cb.checked = activeDays.indexOf(d) !== -1;
    }
    var fi = document.getElementById('inactive-interval');
    if (fi) fi.value = config.inactive_day_interval_minutes || 360;
  });
}

function saveActiveDays() {
  fetch('/api/config').then(function(r) { return r.json(); }).then(function(config) {
    var activeDays = [];
    for (var d = 0; d <= 6; d++) {
      var cb = document.getElementById('day-' + d);
      if (cb && cb.checked) activeDays.push(d);
    }
    var fi = document.getElementById('inactive-interval');
    config.active_days = activeDays;
    config.inactive_day_interval_minutes = parseInt(fi ? fi.value : 360) || 360;
    fetch('/api/save-config', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(config)})
      .then(function(r) { return r.json(); }).then(function(d) {
        if (d.success) msg('Active days saved.');
        else msg('Failed to save.', true);
      });
  });
}


// ─── Episode Schedule ─────────────────────────────────────────────────────────

function queueFromSchedule(showName, season, episode, airDate) {
  fetch('/api/sync-show', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({show_name: showName, season: season, episode: episode, air_date: airDate})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) msg('Queued: ' + showName + ' S' + pad(season) + 'E' + pad(episode));
      else msg('Failed: ' + (d.error || 'Unknown'), true);
    });
}


function toggleScheduleView() {
  var body = document.getElementById('schedule-body');
  var icon = document.getElementById('schedule-toggle-icon');
  if (!body) return;
  if (body.style.display === 'none') {
    body.style.display = 'block';
    if (icon) icon.style.transform = 'rotate(0deg)';
    // Load if not already loaded
    var content = document.getElementById('schedule-content');
    var loading = document.getElementById('schedule-loading');
    if (content && content.style.display === 'none' && loading && loading.style.display !== 'none') {
      loadScheduleView();
    }
  } else {
    body.style.display = 'none';
    if (icon) icon.style.transform = 'rotate(-90deg)';
  }
}

function loadScheduleView() {
  var loading = document.getElementById('schedule-loading');
  var content = document.getElementById('schedule-content');
  loading.style.display = 'block';
  content.style.display = 'none';

  fetch('/api/schedule').then(function(r) { return r.json(); }).then(function(d) {
    loading.style.display = 'none';
    content.style.display = 'block';

    var container = document.getElementById('week-days');
    if (!d.days || !d.days.length) {
      container.innerHTML = '<div class="empty">Could not load schedule.</div>';
      return;
    }

    container.innerHTML = d.days.map(function(day) {
      var labelStyle = day.is_today
        ? 'font-size:13px;font-weight:700;color:#a78bfa;margin-bottom:6px;text-transform:uppercase;letter-spacing:1px'
        : 'font-size:12px;font-weight:600;color:' + (day.is_past ? '#3a5070' : '#5a7099') + ';margin-bottom:6px;text-transform:uppercase;letter-spacing:1px';
      var todayMarker = day.is_today ? ' <span style="background:#a78bfa;color:#0c1120;font-size:10px;padding:2px 6px;border-radius:10px;margin-left:6px;vertical-align:middle">TODAY</span>' : '';
      var dayHtml = '<div style="margin-bottom:16px">';
      dayHtml += '<div style="' + labelStyle + '">' + day.label + todayMarker + '</div>';
      if (!day.shows || !day.shows.length) {
        dayHtml += '<div style="font-size:12px;color:#3a5070;padding:4px 0">No followed shows</div>';
      } else {
        dayHtml += day.shows.map(function(show) {
          var enc = encodeURIComponent(show.name);
          var dt = day.date;
          var daysUntil = Math.ceil((new Date(dt) - new Date()) / 86400000);
          var countdownStr = !day.is_past && daysUntil > 0 ? ' <span style="font-size:11px;color:#a78bfa">in ' + daysUntil + 'd</span>' : '';
          var qBtn = '<button class="btn-outline" onclick="queueFromSchedule(\'' + enc + '\',' + show.season + ',' + show.episode + ',\'' + dt + '\')" style="font-size:11px;padding:2px 8px;margin-left:8px">Queue</button>';
          return '<div class="show-row" style="padding:6px 0">' +
            '<span style="flex:1;font-size:13px;font-weight:500' + (day.is_past ? ';color:#3a5070' : '') + '">' + show.name + countdownStr + '</span>' +
            '<span style="font-size:12px;color:#5a7099;margin-right:8px">S' + pad(show.season) + 'E' + pad(show.episode) + '</span>' +
            qBtn + '</div>';
        }).join('');
      }
      dayHtml += '</div>';
      return dayHtml;
    }).join('<hr style="border:none;border-top:1px solid #1e2d4a;margin:4px 0 16px">');
  }).catch(function() {
    document.getElementById('schedule-loading').textContent = 'Could not load schedule.';
    document.getElementById('schedule-loading').style.display = 'block';
    document.getElementById('schedule-content').style.display = 'none';
  });
}

// ─── My Shows ─────────────────────────────────────────────────────────────────

function showStatusBtn(showName, status) {
  showName = decodeURIComponent(showName);
  fetch('/api/set-show-status', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show_name: showName, status: status})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) {
        var label = status === 'ended' ? ' marked as ended.' : ' moved to hiatus.';
        msg(showName + label);
        setTimeout(function() {
          fetch('/api/history').then(function(r){return r.json();}).then(function(h){_historyCache=h;loadShows();});
          loadHiatusShows();
        }, 500);
      } else msg('Failed: ' + d.error, true);
    });
}




function xrelScanAll() {
    if (!confirm('Scan xREL for all active shows? This may take 1-2 minutes.')) return;
    var btn = document.querySelector('button[onclick="xrelScanAll()"]');
    if (btn) { btn.textContent = 'Scanning...'; btn.disabled = true; }
    msg('xREL scan started — scanning all shows...');
    fetch('/api/xrel-scan-all', {method: 'POST'}).then(function(r) { return r.json(); }).then(function(d) {
        if (!d.success) {
            if (btn) { btn.textContent = 'xREL Scan All'; btn.disabled = false; }
            msg('Scan failed: ' + d.error, true);
            return;
        }
        // Poll for completion every 5 seconds
        var pollInterval = setInterval(function() {
            fetch('/api/xrel-scan-status').then(function(r) { return r.json(); }).then(function(s) {
                if (s.status === 'complete') {
                    clearInterval(pollInterval);
                    if (btn) { btn.textContent = 'xREL Scan All'; btn.disabled = false; }
                    msg('xREL scan complete! Updated ' + s.updated + '/' + s.total + ' shows. Reload Edit panels to see new groups.');
                } else if (s.status === 'error') {
                    clearInterval(pollInterval);
                    if (btn) { btn.textContent = 'xREL Scan All'; btn.disabled = false; }
                    msg('xREL scan failed: ' + (s.error || 'unknown error'), true);
                }
            }).catch(function() { clearInterval(pollInterval); });
        }, 5000);
    });
}


function runHealthCheck() {
    var btn = document.querySelector('button[onclick="runHealthCheck()"]');
    var el = document.getElementById('health-check-results');
    var countEl = document.getElementById('health-check-count');
    if (btn) { btn.textContent = 'Checking...'; btn.disabled = true; }
    if (el) el.innerHTML = '<div class="empty">Scanning shows...</div>';

    fetch('/api/show-health-check').then(function(r) { return r.json(); }).then(function(d) {
        if (btn) { btn.textContent = 'Run Health Check'; btn.disabled = false; }
        if (d.error) { if (el) el.innerHTML = '<div class="empty">Error: ' + d.error + '</div>'; return; }

        var issues = d.issues || [];
        if (countEl) countEl.textContent = issues.length ? '(' + issues.length + ' shows need attention)' : '(all clear!)';

        if (!issues.length) {
            if (el) el.innerHTML = '<div style="color:#4ade80;font-size:13px;padding:8px 0">All shows look good!</div>';
            return;
        }

        if (el) el.innerHTML = issues.map(function(show) {
            var hasWarning = show.issues.some(function(i) { return i.type === 'warning'; });
            var borderColor = hasWarning ? '#991b1b' : '#854d0e';
            var bgColor = hasWarning ? '#1a0505' : '#1a1005';
            var encName = encodeURIComponent(show.show);

            var issueHtml = show.issues.map(function(issue) {
                var color = issue.type === 'warning' ? '#f87171' : '#fbbf24';
                var icon = issue.type === 'warning' ? '&#9888;' : '&#9432;';
                return '<div style="font-size:12px;color:' + color + ';margin-top:4px">' + icon + ' ' + issue.msg + '</div>';
            }).join('');

            return '<div class="health-show-item" data-show="' + encName + '" style="background:' + bgColor + ';border:1px solid ' + borderColor + ';border-radius:8px;padding:10px 14px;margin-bottom:8px;cursor:pointer">' +
                '<div style="font-size:13px;font-weight:600;margin-bottom:2px">' + show.show + '</div>' +
                issueHtml +
                '</div>';
        }).join('');
    }).catch(function() {
        if (btn) { btn.textContent = 'Run Health Check'; btn.disabled = false; }
        if (el) el.innerHTML = '<div class="empty">Health check failed.</div>';
    });
}

function smartHiatusScan() {
  if (!confirm('Scan all active shows and move to Hiatus if no episode aired in the last 30 days?')) return;
  var btn = document.querySelector('button[onclick="smartHiatusScan()"]');
  if (btn) { btn.disabled = true; btn.textContent = 'Scanning...'; btn.style.opacity = '0.5'; }
  msg('Scanning... please wait and do not make any changes until complete.');
  fetch('/api/smart-hiatus-scan', {method: 'POST'}).then(function(r) { return r.json(); }).then(function(d) {
    if (btn) { btn.disabled = false; btn.textContent = 'Smart Hiatus Scan'; btn.style.opacity = '1'; }
    if (d.success) {
      var txt = d.moved.length > 0
        ? 'Done! Moved ' + d.moved.length + ' show(s) to Hiatus: ' + d.moved.join(', ')
        : 'All shows are active (episode in last 30 days).';
      msg(txt);
      fetch('/api/history').then(function(r){return r.json();}).then(function(h){_historyCache=h;loadShows();});
      loadHiatusShows();
    } else {
      msg('Scan failed: ' + d.error, true);
    }
  }).catch(function(e) {
    if (btn) { btn.disabled = false; btn.textContent = 'Smart Hiatus Scan'; btn.style.opacity = '1'; }
    msg('Scan failed', true);
  });
}

function updateBulkBar() {
  var cbs = document.querySelectorAll('.show-cb:checked');
  var bar = document.getElementById('bulk-action-bar');
  var count = document.getElementById('bulk-count');
  if (bar) bar.style.display = cbs.length > 0 ? 'flex' : 'none';
  if (count) count.textContent = cbs.length + ' selected';
}

function bulkAction(action) {
  var cbs = document.querySelectorAll('.show-cb:checked');
  if (!cbs.length) return;
  var names = Array.from(cbs).map(function(cb) { return decodeURIComponent(cb.getAttribute('data-show')); });
  var confirmMsg = action === 'pause' ? 'Pause ' + names.length + ' show(s)?' :
                   action === 'resume' ? 'Resume ' + names.length + ' show(s)?' :
                   action === 'hiatus' ? 'Move ' + names.length + ' show(s) to Hiatus?' :
                   'Mark ' + names.length + ' show(s) as Ended?';
  if (!confirm(confirmMsg)) return;

  // Sequential to avoid concurrent write conflicts
  var i = 0;
  function next() {
    if (i >= names.length) {
      msg('Done! Updated ' + names.length + ' show(s).');
      fetch('/api/history').then(function(r){return r.json();}).then(function(h){_historyCache=h;loadShows();});
      loadHiatusShows();
      return;
    }
    var name = names[i++];
    var url, body;
    if (action === 'pause' || action === 'resume') {
      fetch('/api/toggle-pause/' + encodeURIComponent(name), {method: 'POST'}).then(next);
    } else {
      fetch('/api/set-show-status', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({show_name: name, status: action})}).then(next);
    }
  }
  next();
}


function loadShows() {
  var c = document.getElementById('shows-list');
  c.innerHTML = '<div class="empty">Loading...</div>';
  fetch('/api/followed-shows').then(function(r) { return r.json(); }).then(function(shows) {
    fetch('/api/show-schedules').then(function(r) { return r.json(); }).then(function(schedules) {
      if (!shows.length) {
        c.innerHTML = '<div class="empty">Could not load shows.</div>';
        return;
      }
      var active = shows.filter(function(show) {
        var st = (schedules[show.name] || {}).status;
        return st !== 'hiatus' && st !== 'ended';
      });
      var countEl = document.getElementById('shows-count');
      if (countEl) countEl.textContent = active.length ? '(' + active.length + ')' : '';
      if (!active.length) {
        c.innerHTML = '<div class="empty">No active shows.</div>';
        return;
      }
      c.innerHTML = active.map(function(show) {
        var cfg = schedules[show.name] || {};
        var paused = cfg.paused ? true : false;
        var quality = cfg.quality || 'Global';
        var statusBadge = paused ? '<span class="badge b-expired">Paused</span>' : 
                          cfg.premiere_upcoming ? '<span class="badge" style="background:#0c2a2a;color:#22d3ee;border:1px solid #0e7490">&#11088; Premiere</span>' :
                          '<span class="badge b-sent">Active</span>';
      // Episode count from history
      var history = Object.values(_historyCache || {});
      var epCount = history.filter(function(h) { return h.show_name === show.name; }).length;
      // Season progress: count episodes this season
      var latestSeason = 0;
      history.filter(function(h) { return h.show_name === show.name; }).forEach(function(h) {
        if ((h.season || 0) > latestSeason) latestSeason = h.season;
      });
      var seasonCount = history.filter(function(h) { return h.show_name === show.name && h.season === latestSeason; }).length;
      var epBadge = epCount > 0
        ? '<span style="font-size:12px;color:#5a7099;margin-left:6px">S' + latestSeason + ': ' + seasonCount + ' ep' + (seasonCount !== 1 ? 's' : '') + ' | ' + epCount + ' total</span>'
        : '';
        var qualityPill = '<span class="host-pill">' + quality + '</span>';
        var editBtn = '<button class="btn-outline" onclick="editShow(\'' + encodeURIComponent(show.name) + '\')" style="font-size:12px;padding:5px 10px">Edit</button>';
        var checkBtn = '<button class="btn-outline" onclick="checkNowShow(\'' + encodeURIComponent(show.name) + '\')" style="font-size:12px;padding:5px 10px">Check</button>';
        var sn = show.name;
        var menuId = 'menu-' + sn.replace(/[^a-z0-9]/gi, '_');
        var pauseLabel = paused ? 'Resume' : 'Pause';
        var dropdownBtn = '<div style="position:relative;display:inline-block">' +
          '<button class="btn-outline" onclick="toggleShowMenu(\'' + menuId + '\')" style="font-size:12px;padding:5px 10px">&#8226;&#8226;&#8226;</button>' +
          '<div id="' + menuId + '" style="display:none;position:absolute;right:0;top:100%;background:#0c1120;border:1px solid #1e2d4a;border-radius:8px;min-width:120px;z-index:100;box-shadow:0 4px 16px rgba(0,0,0,0.4)">' +
          '<div onclick="togglePause(\'' + encodeURIComponent(sn) + '\', this);toggleShowMenu(\'' + menuId + '\')" style="padding:8px 14px;cursor:pointer;font-size:13px;color:#c8d4e8" onmouseover="this.style.background=\'#1e2d4a\'" onmouseout="this.style.background=\'transparent\'">' + pauseLabel + '</div>' +
          '<div onclick="if(confirm(\'Move to Hiatus?\'))showStatusBtn(\'' + encodeURIComponent(sn) + '\',\'hiatus\')" style="padding:8px 14px;cursor:pointer;font-size:13px;color:#fbbf24" onmouseover="this.style.background=\'#1e2d4a\'" onmouseout="this.style.background=\'transparent\'">Hiatus</div>' +
          '<div onclick="if(confirm(\'Mark as Ended?\'))showStatusBtn(\'' + encodeURIComponent(sn) + '\',\'ended\')" style="padding:8px 14px;cursor:pointer;font-size:13px;color:#fca5a5;border-top:1px solid #1e2d4a" onmouseover="this.style.background=\'#1e2d4a\'" onmouseout="this.style.background=\'transparent\'">Ended</div>' +
          '</div></div>';
        var cbKey = encodeURIComponent(sn);
        var imgId = 'poster-' + sn.replace(/[^a-z0-9]/gi, '_');
        setTimeout(function(n, id) { return function() {
          var img = document.getElementById(id);
          if (img) loadPoster(n, img);
        }; }(sn, imgId), 100);
        return '<div class="show-row" id="show-row-' + sn.replace(/[^a-z0-9]/gi, '_') + '">' +
          '<input type="checkbox" class="show-cb" data-show="' + cbKey + '" style="width:14px;height:14px;margin-right:8px;flex-shrink:0" onchange="updateBulkBar()" />' +
          '<img id="' + imgId + '" src="" style="width:32px;height:48px;border-radius:4px;object-fit:cover;display:none;flex-shrink:0" />' +
          '<span style="flex:1;font-size:14px;font-weight:500;min-width:150px"><span onclick="showShowDetail(\'' + encodeURIComponent(sn) + '\')" style="cursor:pointer;color:#e2e8f0" onmouseover="this.style.color=\'#a78bfa\'" onmouseout="this.style.color=\'#e2e8f0\'">' + sn + '</span>' + epBadge + '</span>' +
          statusBadge + qualityPill + checkBtn + editBtn + dropdownBtn +
          '</div>';
      }).join('');
    });
  });
}


var _hiatusSort = 'alpha';
var _hiatusShows = [];
var _hiatusLastAired = {};

function setHiatusSort(mode) {
  _hiatusSort = mode;
  // Update button styles
  ['alpha','newest','oldest'].forEach(function(m) {
    var btn = document.getElementById('hiatus-sort-' + m);
    if (btn) btn.style.fontWeight = m === mode ? '700' : 'normal';
  });
  renderHiatusList();
}

function renderHiatusList() {
  var c = document.getElementById('hiatus-list');
  if (!c || !_hiatusShows.length) return;
  var shows = _hiatusShows.slice();

  if (_hiatusSort === 'alpha') {
    shows.sort(function(a, b) { return a.name.localeCompare(b.name); });
  } else if (_hiatusSort === 'newest') {
    // Sort by last aired date descending (most recently aired first)
    shows.sort(function(a, b) {
      var da = _hiatusLastAired[a.name] || a.hiatus_since || '';
      var db = _hiatusLastAired[b.name] || b.hiatus_since || '';
      return db.localeCompare(da);
    });
  } else if (_hiatusSort === 'oldest') {
    // Sort by last aired date ascending (longest on hiatus first)
    shows.sort(function(a, b) {
      var da = _hiatusLastAired[a.name] || a.hiatus_since || '';
      var db = _hiatusLastAired[b.name] || b.hiatus_since || '';
      return da.localeCompare(db);
    });
  }

  c.innerHTML = shows.map(function(show) {
    var sn = show.name;
    var enc = encodeURIComponent(sn);
    var hiatusDays = '';
    var tmdbDate = _hiatusLastAired[sn];
    if (tmdbDate) {
      var days = Math.floor((Date.now() - new Date(tmdbDate).getTime()) / 86400000);
      if (days >= 0) hiatusDays = '<span style="font-size:13px;color:#a78bfa;margin-left:8px">' + days + 'd since last episode</span>';
    } else if (show.hiatus_since) {
      var days = Math.floor((Date.now() - new Date(show.hiatus_since).getTime()) / 86400000);
      if (days >= 0) hiatusDays = '<span style="font-size:13px;color:#a78bfa;margin-left:8px">' + days + 'd on hiatus</span>';
    }
    var hImgId = 'hposter-' + sn.replace(/[^a-z0-9]/gi, '_');
    setTimeout(function(n, id) { return function() { var img = document.getElementById(id); if (img) loadPoster(n, img); }; }(sn, hImgId), 100);
    var isPremiere = (show.cfg && show.cfg.premiere_upcoming) ? true : false;
    var hiatusBadge = isPremiere
      ? '<span class="badge" style="background:#0c2a2a;color:#22d3ee;border:1px solid #0e7490">&#11088; Premiere</span>'
      : '<span class="badge b-waiting">Hiatus</span>';
    var premiereDate = isPremiere && show.cfg && show.cfg.premiere_date
      ? '<span style="font-size:11px;color:#22d3ee;margin-left:8px">S01E01 ' + show.cfg.premiere_date + '</span>'
      : '';
    return '<div class="show-row">' +
      '<img id="' + hImgId + '" src="" style="width:28px;height:42px;border-radius:3px;object-fit:cover;display:none;flex-shrink:0" />' +
      '<span style="flex:1;font-size:14px;font-weight:500">' + sn + hiatusDays + premiereDate + '</span>' +
      hiatusBadge +
      '<button class="btn-outline" onclick="restoreShow(\'' + enc + '\')" style="font-size:12px;padding:5px 10px">Restore</button>' +
      '<button style="font-size:12px;padding:5px 10px;border-radius:6px;cursor:pointer;border:1px solid #991b1b;background:#7f1d1d;color:#fca5a5" onclick="if(confirm(\'Mark as Ended?\'))showStatusBtn(\'' + enc + '\',\'ended\')">Ended</button>' +
      '</div>';
  }).join('');
}

function loadHiatusShows() {
  var c = document.getElementById('hiatus-list');
  if (!c) return;
  c.innerHTML = '<div class="empty">Loading...</div>';
  fetch('/api/hiatus-shows').then(function(r) { return r.json(); }).then(function(shows) {
    var countEl = document.getElementById('hiatus-count');
    if (countEl) countEl.textContent = shows.length ? '(' + shows.length + ')' : '';
    if (!shows.length) { c.innerHTML = '<div class="empty">No shows on hiatus.</div>'; return; }
    // Auto-open accordion
    var body = document.getElementById('acc-hiatus-list');
    var arr = document.getElementById('arr-acc-hiatus-list');
    if (body && body.style.display === 'none') {
      body.style.display = 'block';
      if (arr) arr.style.transform = 'rotate(180deg)';
    }
    _hiatusShows = shows;
    renderHiatusList();
    fetch('/api/hiatus-last-aired').then(function(r) { return r.json(); }).then(function(lastAired) {
      _hiatusLastAired = lastAired;
      renderHiatusList();
    }).catch(function() {});
  }).catch(function() { c.innerHTML = '<div class="empty">Could not load hiatus shows.</div>'; });
}

function restoreShow(encodedName) {
  var showName = decodeURIComponent(encodedName);
  fetch('/api/set-show-status', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show_name: showName, status: 'active'})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg(showName + ' restored to active.'); loadHiatusShows(); fetch('/api/history').then(function(r){return r.json();}).then(function(h){_historyCache=h;loadShows();}); }
      else msg('Failed: ' + d.error, true);
    });
}

function togglePause(encodedName, btn) {
  var showName = decodeURIComponent(encodedName);
  fetch('/api/toggle-pause/' + encodedName, {method: 'POST'})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg(showName + (d.paused ? ' paused.' : ' resumed.')); loadShows(); }
      else msg('Failed.', true);
    });
}


function toggleShowMenu(menuId) {
  // Close all other open menus first
  document.querySelectorAll('[id^="menu-"]').forEach(function(m) {
    if (m.id !== menuId) m.style.display = 'none';
  });
  var menu = document.getElementById(menuId);
  if (menu) menu.style.display = menu.style.display === 'none' ? 'block' : 'none';
}

// Close menus when clicking outside
document.addEventListener('click', function(e) {
  if (!e.target.closest || !e.target.closest('[id^="menu-"]') && !e.target.textContent.includes('•••')) {
    document.querySelectorAll('[id^="menu-"]').forEach(function(m) { m.style.display = 'none'; });
  }
});

function checkNowShow(encodedName) {
  var showName = decodeURIComponent(encodedName);
  msg('Checking ' + showName + '...');
  fetch('/api/check-now-show', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show_name: showName})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) {
        setTimeout(function() {
          fetch('/api/queue').then(function(r) { return r.json(); }).then(function(q) {
            var items = Object.values(q).filter(function(i) { return i.show_name === showName; });
            if (items.length) {
              var item = items[0];
              if (item.status === 'sent') msg(showName + ': found and sent to JDownloader!');
              else if (item.quality_found) msg(showName + ': found ' + item.quality_found + ' - sending...');
              else msg(showName + ': still searching...');
            } else {
              msg(showName + ': nothing in queue.');
            }
          });
        }, 5000);
      } else msg('Failed: ' + d.error, true);
    });
}

function editShow(encodedName) {
  var showName = decodeURIComponent(encodedName);
  var panelId = 'edit-panel-' + showName.replace(/[^a-z0-9]/gi, '_');
  var existing = document.getElementById(panelId);
  if (existing) { existing.remove(); return; }

  fetch('/api/show-config/' + encodedName).then(function(r) { return r.json(); }).then(function(cfg) {
    var qualityOptions = [
      {val: 'global', label: 'Global setting (4K first)'},
      {val: '2160p', label: '4K / 2160p'},
      {val: '1080p', label: '1080p'},
      {val: '720p', label: '720p'}
    ];
    var currentQ = cfg.quality || 'global';
    var selectHtml = qualityOptions.map(function(o) {
      return '<option value="' + o.val + '"' + (currentQ === o.val ? ' selected' : '') + '>' + o.label + '</option>';
    }).join('');

    var panel = document.createElement('div');
    panel.id = panelId;
    panel.setAttribute('data-show', showName);
    panel.style.cssText = 'background:#060910;border:1px solid #4338ca;border-radius:8px;padding:16px;margin:4px 0;width:100%';

    var windowsHtml = '';
    if (cfg.windows && cfg.windows.length) {
      cfg.windows.forEach(function(w, i) {
        windowsHtml += renderShowWindow(w, i);
      });
      showWindows = cfg.windows.slice();
    } else {
      showWindows = [];
      windowsHtml = '<p style="font-size:13px;color:#5a7099;margin-bottom:8px">Using global schedule.</p>';
    }

    var advId = 'adv-' + showName.replace(/[^a-z0-9]/gi, '_');
    panel.innerHTML =
      '<div style="margin-bottom:12px"><label>Default quality</label>' +
      '<select class="show-q-select" style="background:#080b14;border:1px solid #1e2d4a;color:#c8d4e8;border-radius:7px;padding:6px 10px;font-size:13px;width:100%;margin-top:4px">' +
      selectHtml + '</select></div>' +
      '<div style="margin-bottom:12px"><label>Search Alias (if rlsbb uses a different name)</label><input type="text" class="show-alias-input" value="' + (cfg.search_alias || '') + '" placeholder="e.g. Greys Anatomy" style="margin-top:4px" /></div>' +
      '<div style="margin-bottom:12px"><label style="display:flex;align-items:center;gap:8px;cursor:pointer"><input type="checkbox" class="show-manual-input" ' + (cfg.manual_download ? 'checked' : '') + ' style="width:15px;height:15px" /> <span>Manual download' + (cfg.network ? ' — <span style=\'color:#a78bfa\'>' + cfg.network + ' show</span>' : '') + '</span></label><div style="font-size:11px;color:#3a5070;margin-top:4px">DDLBot won\'t search rlsbb — sends a reminder notification on air day instead.</div></div>' +
      '<div style="margin-bottom:8px"><label style="color:#a78bfa;font-weight:600">Preferred Release Groups</label><p style="font-size:11px;color:#3a5070;margin-top:2px">Groups are tried cumulatively. Group 1 only → Group 1+2 → All 3 → anything.</p></div>' +
      '<div style="display:grid;grid-template-columns:1fr 1fr 1fr 1fr;gap:8px;margin-bottom:16px">' +
      '<div><label>Group 1</label><input type="text" class="show-g1-input" value="' + (cfg.pref_group_1 || '') + '" placeholder="e.g. FLUX" style="margin-top:4px" /></div>' +
      '<div><label>Group 2</label><input type="text" class="show-g2-input" value="' + (cfg.pref_group_2 || '') + '" placeholder="optional" style="margin-top:4px" /></div>' +
      '<div><label>Group 3</label><input type="text" class="show-g3-input" value="' + (cfg.pref_group_3 || '') + '" placeholder="optional" style="margin-top:4px" /></div>' +
      '<div><label>Window (hours)</label><input type="number" class="show-gw-input" value="' + (cfg.group_window_hours !== undefined ? cfg.group_window_hours : '0') + '" min="0" max="24" placeholder="0" style="margin-top:4px" /></div>' +
      '</div>' +
      '<div style="margin-bottom:10px">' +
      '<button type="button" onclick="var el=document.getElementById(\'' + advId + '\');var arr=document.getElementById(\'arr-' + advId + '\');el.style.display=el.style.display===\'none\'?\'block\':\'none\';arr.textContent=el.style.display===\'none\'?\'▸\':\'▾\';" style="background:none;border:none;color:#5a7099;font-size:12px;cursor:pointer;padding:0;display:flex;align-items:center;gap:4px">' +
      '<span id="arr-' + advId + '">▸</span> Advanced settings</button>' +
      '</div>' +
      '<div id="' + advId + '" style="display:none;border-top:1px solid #1e2d4a;padding-top:12px;margin-bottom:12px">' +
      '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:12px">' +
      '<div><label>Fallback wait (min)</label><input type="number" class="show-fb-input" value="' + (cfg.fallback_wait_minutes || '') + '" placeholder="Global default" style="margin-top:4px" /></div>' +
      '<div><label>Search days after airing</label><input type="number" class="show-sd-input" value="' + (cfg.search_for_days_after_airing || '') + '" placeholder="Global default" style="margin-top:4px" /></div>' +
      '<div><label>Air day offset (+days)</label><input type="number" class="show-ado-input" value="' + (cfg.air_day_offset || '0') + '" min="0" max="3" placeholder="0" style="margin-top:4px" /></div>' +
      '</div>' +
      '<div style="margin-bottom:12px"><label>Air time (hour 0-23, local time)</label><input type="number" class="show-airhour-input" value="' + (cfg.air_hour !== undefined && cfg.air_hour !== null ? cfg.air_hour : '') + '" min="0" max="23" placeholder="e.g. 4" style="margin-top:4px" />' +
      (cfg.air_hour_is_local ? '<div style="font-size:11px;color:#a78bfa;margin-top:2px">&#x2713; Set from xREL</div>' : '') +
      '</div>' +
      '<div style="margin-bottom:12px"><label>xREL Release Profile</label>' +
      (cfg.xrel_profile ? '<div style="font-size:12px;color:#4ade80;margin-top:4px">Last scanned: ' + (cfg.xrel_profile.scanned_at || '').slice(0,10) + ' | ' + cfg.xrel_profile.typical_release_hour + 'h local | ' + (cfg.xrel_profile.qualities || []).join(', ') + ' | ' + Object.keys(cfg.xrel_profile.groups || {}).slice(0,3).join(', ') + '</div>' : '<div style="font-size:12px;color:#5a7099;margin-top:4px">Not yet scanned</div>') +
      '<button class="btn-outline xrel-scan-btn" data-show="' + encodedName + '" style="margin-top:6px;font-size:12px;padding:3px 8px">Scan xREL Now</button>' +
      '<span class="xrel-scan-result" style="font-size:12px;color:#5a7099;margin-left:8px"></span></div>' +
      '<div style="margin-bottom:12px"><label>TMDB ID override</label><input type="text" class="show-tmdbid-input" value="' + (cfg.tmdb_id_override || '') + '" placeholder="e.g. 118642" style="margin-top:4px" /><div style="font-size:11px;color:#5a7099;margin-top:4px">Find at themoviedb.org. Leave blank for auto-match.</div></div>' +
      '<div style="margin-bottom:12px"><label><input type="checkbox" class="show-finale-input" ' + (cfg.finale_detection !== false ? 'checked' : '') + ' style="margin-right:6px"/>Auto-detect season finale (move to Hiatus)</label></div>' +
      '<div style="margin-bottom:8px"><label style="display:block;margin-bottom:6px">Custom check schedule</label>' +
      '<div class="show-windows-container">' + windowsHtml + '</div>' +
      '<button class="btn-outline" onclick="addShowWindow(this)" style="font-size:12px;padding:4px 10px;margin-top:6px">+ Add Window</button>' +
      '</div>' +
      '</div>' +
      '<div style="display:flex;gap:8px;margin-top:4px">' +
      '<button onclick="saveShowCfg(this)" style="flex:1;font-size:12px;padding:6px">Save</button>' +
      '<button class="btn-outline" onclick="closeEditPanel(this)" style="flex:1;font-size:12px;padding:6px">Cancel</button>' +
      '</div>';
    var rowId = 'show-row-' + showName.replace(/[^a-z0-9]/gi, '_');
    var row = document.getElementById(rowId);
    if (row) row.after(panel);
  });
}

function renderShowWindow(w, i) {
  return '<div class="window-row show-window-row" style="margin-bottom:6px">' +
    '<div><label>Start</label><input type="time" value="' + w.start_time + '" class="sw-start" /></div>' +
    '<div><label>End</label><input type="time" value="' + w.end_time + '" class="sw-end" /></div>' +
    '<div><label>Every (min)</label><input type="number" value="' + w.interval_minutes + '" min="1" class="sw-interval" /></div>' +
    '<div><label>&nbsp;</label><button class="btn-red" onclick="this.closest(\'.show-window-row\').remove()" style="font-size:12px;padding:5px 8px">Remove</button></div>' +
    '</div>';
}

function addShowWindow(btn) {
  var container = btn.previousElementSibling;
  var div = document.createElement('div');
  div.innerHTML = renderShowWindow({start_time: '00:00', end_time: '23:59', interval_minutes: 60}, 0);
  container.appendChild(div.firstChild);
}

function saveShowCfg(btn) {
  var panel = btn.closest('[id^=edit-panel-]');
  var showName = panel.getAttribute('data-show');
  var quality = panel.querySelector('.show-q-select').value;
  var fallback = panel.querySelector('.show-fb-input').value;
  var searchDays = panel.querySelector('.show-sd-input').value;
  var windowRows = panel.querySelectorAll('.show-window-row');
  var windows = [];
  windowRows.forEach(function(row) {
    var start = row.querySelector('.sw-start').value;
    var end = row.querySelector('.sw-end').value;
    var interval = parseInt(row.querySelector('.sw-interval').value);
    if (start && end && interval) windows.push({start_time: start, end_time: end, interval_minutes: interval});
  });

  var cfg = {};
  if (quality !== 'global') cfg.quality = quality;
  if (fallback) cfg.fallback_wait_minutes = parseInt(fallback);
  if (searchDays) cfg.search_for_days_after_airing = parseInt(searchDays);
  if (windows.length) cfg.windows = windows;
  var ado = panel.querySelector('.show-ado-input');
  cfg.air_day_offset = parseInt(ado ? ado.value : 0) || 0;
  var g1 = panel.querySelector('.show-g1-input');
  var g2 = panel.querySelector('.show-g2-input');
  var g3 = panel.querySelector('.show-g3-input');
  var gw = panel.querySelector('.show-gw-input');
  var alias = panel.querySelector('.show-alias-input');
  cfg.search_alias = alias ? alias.value.trim() : '';
  var manualChk = panel.querySelector('.show-manual-input');
  cfg.manual_download = manualChk ? manualChk.checked : false;
  var airHour = panel.querySelector('.show-airhour-input');
  cfg.air_hour = airHour && airHour.value !== '' ? parseInt(airHour.value) : null;
  var tmdbId = panel.querySelector('.show-tmdbid-input');
  cfg.tmdb_id_override = tmdbId && tmdbId.value.trim() ? tmdbId.value.trim() : null;
  var finaleChk = panel.querySelector('.show-finale-input');
  cfg.finale_detection = finaleChk ? finaleChk.checked : true;
  cfg.pref_group_1 = g1 ? g1.value.trim() : '';
  cfg.pref_group_2 = g2 ? g2.value.trim() : '';
  cfg.pref_group_3 = g3 ? g3.value.trim() : '';
  cfg.group_window_hours = gw ? (parseInt(gw.value) || 0) : 2;

  fetch('/api/show-config/' + encodeURIComponent(showName), {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(cfg)
  }).then(function(r) { return r.json(); }).then(function(d) {
    if (d.success) { msg('Saved settings for ' + showName); panel.remove(); loadShows(); }
    else msg('Failed to save.', true);
  });
}


// ─── Theme ────────────────────────────────────────────────────────────────────

function applyWallpaper(isLight) {
  var mode = isLight ? 'light' : 'dark';
  var wp = localStorage.getItem('ddlbot-wallpaper-' + mode);
  if (wp) {
    document.body.style.backgroundImage = 'url(' + wp + ')';
    document.body.style.backgroundSize = 'cover';
    document.body.style.backgroundAttachment = 'fixed';
  } else {
    document.body.style.backgroundImage = '';
  }
}

function updateThemeToggleUI(isLight) {
  var knob = document.getElementById('theme-knob');
  var toggle = document.getElementById('theme-toggle');
  if (knob) knob.style.left = isLight ? '26px' : '2px';
  if (toggle) toggle.style.background = isLight ? '#a78bfa' : '#1e2d4a';
}

function toggleTheme() {
  var isLight = document.body.classList.toggle('light-mode');
  localStorage.setItem('ddlbot-theme', isLight ? 'light' : 'dark');
  updateThemeToggleUI(isLight);
  applyWallpaper(isLight);
}

function initTheme() {
  var saved = localStorage.getItem('ddlbot-theme');
  var isLight = saved === 'light';
  if (isLight) document.body.classList.add('light-mode');
  updateThemeToggleUI(isLight);
  applyWallpaper(isLight);
}

function uploadWallpaper(input, mode) {
  var file = input.files[0];
  if (!file) return;
  var reader = new FileReader();
  reader.onload = function(e) {
    var dataUrl = e.target.result;
    fetch('/api/upload-wallpaper', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({mode: mode, image: dataUrl})})
      .then(function(r) { return r.json(); }).then(function(d) {
        if (d.success) {
          localStorage.setItem('ddlbot-wallpaper-' + mode, d.url + '?t=' + Date.now());
          var isLight = document.body.classList.contains('light-mode');
          applyWallpaper(isLight);
          var preview = document.getElementById('wallpaper-' + mode + '-preview');
          if (preview) preview.textContent = file.name + ' uploaded';
          msg('Wallpaper saved for ' + mode + ' mode.');
        } else msg('Upload failed: ' + d.error, true);
      });
  };
  reader.readAsDataURL(file);
}

function clearWallpaper(mode) {
  fetch('/api/clear-wallpaper', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({mode: mode})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) {
        localStorage.removeItem('ddlbot-wallpaper-' + mode);
        var isLight = document.body.classList.contains('light-mode');
        applyWallpaper(isLight);
        var preview = document.getElementById('wallpaper-' + mode + '-preview');
        if (preview) preview.textContent = '';
        msg('Wallpaper cleared.');
      }
    });
}



// ─── Wrestling ────────────────────────────────────────────────────────────────

var _wrestlingData = null;

function loadWrestling() {
  fetch('/api/wrestling/scan').then(function(r) { return r.json(); }).then(function(d) {
    _wrestlingData = d;
    renderWrestlingResults(d.scan, d.config);
    renderPPVLists(d.config);
    var cfg = d.config || {};
    var shows = cfg.shows || {};
    var toggleMap = {'WWE Raw':'wr-raw','WWE NXT':'wr-nxt','WWE SmackDown':'wr-sd','AEW Dynamite':'wr-dynamite'};
    Object.keys(toggleMap).forEach(function(show) {
      var el = document.getElementById(toggleMap[show]);
      if (el && shows[show]) el.checked = shows[show].enabled !== false;
    });
    var thresh = document.getElementById('wr-threshold');
    if (thresh && cfg.size_threshold_gb) thresh.value = cfg.size_threshold_gb;
  }).catch(function() {});
}

function renderWrestlingResults(scan, cfg) {
  var el = document.getElementById('wrestling-results');
  if (!el) return;
  if (!scan || !Object.keys(scan).length) {
    el.innerHTML = '<div style="color:#3a5070;font-size:13px;padding:8px 0">No results yet. Click Scan Now to fetch latest releases.</div>';
    return;
  }
  var threshold = (cfg && cfg.size_threshold_gb) || 10;
  var wwe = [], aew = [], ppvs = [];
  Object.keys(scan).forEach(function(key) {
    var item = scan[key];
    if (key.startsWith('PPV_')) { ppvs.push({key: key, item: item}); return; }
    if (key.startsWith('WWE')) wwe.push({key: key, item: item});
    else aew.push({key: key, item: item});
  });
  function renderItem(key, item) {
    var sizeGb = item.size_mb / 1024;
    var overThreshold = sizeGb > threshold;
    var sizeColor = overThreshold ? '#fbbf24' : '#4ade80';
    var ppvBadge = item.is_ppv ? '<span style="font-size:10px;background:#3b0764;color:#c4b5fd;border:1px solid #7c3aed;border-radius:4px;padding:1px 5px;margin-left:6px">PPV</span>' : '';
    var showDate = '';
    var dateMatch = item.title.match(/(\d{4})\.(\d{2})\.(\d{2})/);
    if (dateMatch) {
      var months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
      showDate = months[parseInt(dateMatch[2])-1] + ' ' + parseInt(dateMatch[3]) + ', ' + dateMatch[1];
    }
    var actionBtn = item.downloaded
      ? '<span style="font-size:12px;color:#4ade80;font-weight:700;padding:4px 12px">\u2713 Sent to JD</span>'
      : '<button onclick="downloadWrestling(\'' + encodeURIComponent(key) + '\')" style="font-size:12px;padding:4px 12px;border:1px solid #166534;background:#065f46;color:#4ade80;border-radius:6px;cursor:pointer;font-weight:700;white-space:nowrap">\u25b6 Download</button>';
    var cardOpacity = item.downloaded ? 'opacity:0.6;' : '';
    return '<div style="display:flex;align-items:center;gap:10px;padding:8px;background:var(--card-bg,#0c1120);border:1px solid var(--border-color,#1e2d4a);border-radius:8px;margin-bottom:6px;flex-wrap:wrap;' + cardOpacity + '">' +
      '<span style="flex:1;font-size:13px;font-weight:500;min-width:200px;color:var(--text-color,#e2e8f0)">' + key.replace('PPV_','') + ppvBadge + '</span>' +
      qBadge(item.quality) +
      '<span style="font-size:12px;color:' + sizeColor + '">' + item.size_str + '</span>' +
      '<span class="host-pill" style="font-size:11px">' + (item.host||'?') + '</span>' +
      (showDate ? '<span style="font-size:12px;color:var(--muted-color,#a0aec0)">' + showDate + '</span>' : '') +
      actionBtn + '</div>';
  }
  var html = '';
  if (wwe.length) { html += '<div style="font-size:12px;font-weight:600;color:#a78bfa;margin-bottom:6px;margin-top:4px">WWE</div>'; wwe.forEach(function(x) { html += renderItem(x.key, x.item); }); }
  if (aew.length) { html += '<div style="font-size:12px;font-weight:600;color:#22d3ee;margin-bottom:6px;margin-top:10px">AEW</div>'; aew.forEach(function(x) { html += renderItem(x.key, x.item); }); }
  if (ppvs.length) { html += '<div style="font-size:12px;font-weight:600;color:#c4b5fd;margin-bottom:6px;margin-top:10px">PPVs</div>'; ppvs.forEach(function(x) { html += renderItem(x.key, x.item); }); }
  if (!html) html = '<div style="color:#3a5070;font-size:13px;padding:8px 0">No new releases found yet.</div>';
  el.innerHTML = html;
}

function renderPPVLists(cfg) {
  ['WWE','AEW'].forEach(function(promo) {
    var el = document.getElementById('ppv-' + promo.toLowerCase() + '-list');
    if (!el) return;
    var ppvs = (cfg && cfg.ppvs && cfg.ppvs[promo]) || [];
    if (!ppvs.length) { el.innerHTML = '<div style="font-size:12px;color:#3a5070">No PPVs added yet.</div>'; return; }
    el.innerHTML = ppvs.map(function(ppv, i) {
      var doneStyle = ppv.downloaded ? 'text-decoration:line-through;color:#3a5070' : '';
      return '<div style="display:flex;align-items:center;gap:6px;margin-bottom:4px">' +
        '<span style="flex:1;font-size:12px;' + doneStyle + '">' + ppv.name + ' <span style="color:#5a7099">(' + ppv.expected_date + ')</span></span>' +
        (ppv.downloaded ? '<span style="font-size:11px;color:#4ade80">\u2713</span>' : '') +
        '<button onclick="deletePPV(\'' + promo + '\',' + i + ')" style="font-size:11px;background:none;border:none;color:#f87171;cursor:pointer">\u2715</button>' +
        '</div>';
    }).join('');
  });
}

function downloadWrestling(encodedKey) {
  var key = decodeURIComponent(encodedKey);
  var btn = event && event.target ? event.target : null;
  if (btn) { btn.textContent = '\u27f3 Sending...'; btn.disabled = true; btn.style.opacity = '0.6'; }
  fetch('/api/wrestling/download', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({key: key})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Sent to JDownloader!'); loadWrestling(); }
      else { msg('Failed: ' + (d.error||''), true); if (btn) { btn.textContent = '\u25b6 Download'; btn.disabled = false; btn.style.opacity = '1'; } }
    });
}

function wrestlingClearResults() {
  if (!confirm('Clear all wrestling scan results?')) return;
  fetch('/api/wrestling/clear', {method:'POST'}).then(function(r) { return r.json(); }).then(function(d) {
    if (d.success) { msg('Results cleared'); loadWrestling(); } else msg('Failed: '+(d.error||''), true);
  });
}

function wrestlingScanNow() {
  var btn = document.querySelector('#acc-wrestling .btn-outline');
  var resultsEl = document.getElementById('wrestling-results');
  if (btn) { btn.textContent = '\u27f3 Scanning...'; btn.disabled = true; btn.style.opacity = '0.6'; }
  if (resultsEl) resultsEl.innerHTML = '<div style="color:#5a7099;font-size:13px;padding:8px 0">\u27f3 Scanning rlsbb for latest releases...</div>';
  fetch('/api/wrestling/scan-now', {method:'POST'}).then(function(r) { return r.json(); }).then(function() {
    setTimeout(function() { loadWrestling(); if (btn) { btn.textContent = '\u27f3 Scan Now'; btn.disabled = false; btn.style.opacity = '1'; } }, 20000);
  });
}

function saveWrestlingConfig() {
  var cfg = _wrestlingData && _wrestlingData.config ? _wrestlingData.config : {};
  var shows = {
    'WWE Raw': document.getElementById('wr-raw') ? document.getElementById('wr-raw').checked : true,
    'WWE NXT': document.getElementById('wr-nxt') ? document.getElementById('wr-nxt').checked : true,
    'WWE SmackDown': document.getElementById('wr-sd') ? document.getElementById('wr-sd').checked : true,
    'AEW Dynamite': document.getElementById('wr-dynamite') ? document.getElementById('wr-dynamite').checked : true,
  };
  var thresh = document.getElementById('wr-threshold');
  fetch('/api/wrestling/config', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({shows: shows, size_threshold_gb: thresh ? parseInt(thresh.value) : 10})}).then(function(r) { return r.json(); });
}

function addPPV(promotion) {
  var nameEl = document.getElementById('ppv-' + promotion.toLowerCase() + '-name');
  var dateEl = document.getElementById('ppv-' + promotion.toLowerCase() + '-date');
  if (!nameEl || !dateEl) return;
  var name = nameEl.value.trim();
  var date = dateEl.value;
  if (!name || !date) { msg('Enter name and date', true); return; }
  fetch('/api/wrestling/ppv', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({promotion: promotion, name: name, expected_date: date})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { nameEl.value=''; dateEl.value=''; msg(name + ' added!'); loadWrestling(); }
      else msg('Failed: '+(d.error||''), true);
    });
}

function deletePPV(promotion, idx) {
  fetch('/api/wrestling/ppv/' + promotion + '/' + idx, {method:'DELETE'})
    .then(function(r) { return r.json(); }).then(function(d) { if (d.success) loadWrestling(); });
}

// ─── Watch This List ──────────────────────────────────────────────────────────

function loadWatchThisList() {
  fetch('/api/watch-this').then(function(r) { return r.json(); }).then(function(items) {
    var el = document.getElementById('watchlist-items');
    if (!el) return;
    if (!items.length) {
      el.innerHTML = '<div style="color:#3a5070;font-size:13px;padding:12px 0">No items yet. Add something above.</div>';
      return;
    }
    items.sort(function(a, b) {
      var da = a.expected_date || '9999-99-99';
      var db = b.expected_date || '9999-99-99';
      return da < db ? -1 : da > db ? 1 : 0;
    });
    el.innerHTML = items.map(function(item) {
      var statusColor = item.status === 'sent' ? '#4ade80' : item.status === 'searching' ? '#60a5fa' : '#5a7099';
      var statusLabel = item.status === 'sent' ? '\u2713 Sent' : item.status === 'searching' ? '\u27f3 Searching' : '\u23f3 Waiting';
      var tmdbLink = item.tmdb_url ? '<a href="' + item.tmdb_url + '" target="_blank" style="font-size:11px;color:#60a5fa;margin-left:8px">TMDB \u2197</a>' : '';
      var dateStr = item.expected_date ? '<span style="font-size:11px;color:#5a7099;margin-left:8px">\ud83d\udcc5 ' + item.expected_date + '</span>' : '';
      var qualityBadge = item.quality ? '<span style="font-size:11px;background:#1a1040;color:#a78bfa;border-radius:4px;padding:1px 6px;margin-left:6px">' + item.quality + '</span>' : '';
      var searchBtn = item.status !== 'sent'
        ? '<button class="btn-outline" onclick="searchWatchThisNow(\'' + item.id + '\')" style="font-size:11px;padding:3px 8px">Search Now</button>'
        : '';
      return '<div style="display:flex;align-items:center;gap:10px;padding:10px;background:#080b14;border:1px solid #1e2d4a;border-radius:8px;margin-bottom:8px">' +
        '<span style="flex:1;font-size:14px;font-weight:500">' + item.title + qualityBadge + dateStr + tmdbLink + '</span>' +
        '<span style="font-size:12px;color:' + statusColor + '">' + statusLabel + '</span>' +
        searchBtn +
        '<button class="btn-outline" onclick="deleteWatchThisItem(\'' + item.id + '\')" style="font-size:11px;padding:3px 8px;color:#f87171;border-color:#991b1b">\u2715</button>' +
        '</div>';
    }).join('');
  }).catch(function() {});
}

function addWatchlistItem() {
  var title = document.getElementById('wl-title').value.trim();
  var date = document.getElementById('wl-date').value;
  var tmdb = document.getElementById('wl-tmdb').value.trim();
  if (!title) { msg('Please enter a title', true); return; }
  fetch('/api/watch-this', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({title: title, expected_date: date, tmdb_url: tmdb})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) {
        msg('Added: ' + title);
        document.getElementById('wl-title').value = '';
        document.getElementById('wl-date').value = '';
        document.getElementById('wl-tmdb').value = '';
        loadWatchThisList();
      } else msg('Failed: ' + (d.error || ''), true);
    });
}

function deleteWatchThisItem(id) {
  fetch('/api/watch-this/' + id, {method: 'DELETE'})
    .then(function(r) { return r.json(); }).then(function(d) { if (d.success) loadWatchThisList(); });
}

function searchWatchThisNow(id) {
  msg('Searching...');
  fetch('/api/watch-this/' + id + '/search', {method: 'POST'})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Found and sent: ' + (d.title || '') + ' (' + (d.quality || '') + ')'); loadWatchThisList(); }
      else msg('Not found: ' + (d.error || 'Nothing on rlsbb yet'), true);
    });
}

function loadRBBStatus() {
    var el = document.getElementById('rbb-list');
    if (!el) return;
    Promise.all([
        fetch('/api/rbb-status').then(function(r) { return r.json(); }),
        fetch('/api/rbb-shows').then(function(r) { return r.json(); })
    ]).then(function(results) {
        var state = results[0];
        var shows = results[1];
        var countEl = document.getElementById('rbb-count');
        var items = Object.values(state);
        var active = items.filter(function(i) { return i.status === 'searching'; });
        if (countEl) countEl.textContent = active.length ? '(' + active.length + ' searching)' : '';
        var STATUS_COLORS = {
            'searching': '#a78bfa', 'found': '#60a5fa',
            'sent': '#4ade80', 'moved': '#4ade80', 'not_found': '#f87171'
        };
        var searchHtml = items.length ? items.sort(function(a,b) {
            return (b.triggered_at||'').localeCompare(a.triggered_at||'');
        }).map(function(item) {
            var color = STATUS_COLORS[item.status] || '#5a7099';
            var giveUp = item.give_up_at ? new Date(item.give_up_at) : null;
            var now = new Date();
            var timeLeft = giveUp && item.status === 'searching'
                ? Math.max(0, Math.floor((giveUp - now) / 3600000)) + 'h left' : '';
            var lastCheck = item.last_checked ? timeSince(item.last_checked) + ' ago' : 'not yet';
            var destInfo = item.moved ? '<div style="font-size:11px;color:#4ade80;margin-top:2px">Moved to UserHD</div>' :
                item.status === 'sent' ? '<div style="font-size:11px;color:#fbbf24;margin-top:2px">Waiting for JD...</div>' : '';
            var rbbKey = item.show_name + '_S' + String(item.season).padStart(2,'0') + 'E' + String(item.episode).padStart(2,'0');
            var tryBtn = item.status === 'searching'
                ? '<button class="rbb-trigger-btn btn-outline" data-show="' + item.show_name + '" data-season="' + item.season + '" data-episode="' + item.episode + '" style="font-size:11px;padding:2px 8px;margin-top:4px">Try Now</button>'
                : item.status === 'found'
                ? '<button class="rbb-retry-btn btn-outline" data-key="' + rbbKey + '" style="font-size:11px;padding:2px 8px;margin-top:4px;color:#fbbf24;border-color:#92400e">Retry Send</button>'
                : (item.status === 'moved' || item.status === 'gave_up' || item.status === 'sent')
                ? '<button class="rbb-clear-btn btn-outline" data-key="' + rbbKey + '" style="font-size:11px;padding:2px 8px;margin-top:4px;color:#f87171;border-color:#7f1d1d">Clear</button>'
                : '';
            return '<div style="padding:8px 0;border-bottom:1px solid #111d30">' +
                '<div style="display:flex;align-items:center;justify-content:space-between">' +
                  '<div style="font-size:13px;font-weight:500">' + item.show_name +
                    ' <span style="color:#5a7099">S' + String(item.season).padStart(2,'0') + 'E' + String(item.episode).padStart(2,'0') + '</span></div>' +
                  '<span style="font-size:11px;color:' + color + ';font-weight:600">' + item.status.toUpperCase() + '</span>' +
                '</div>' +
                (item.release_title ? '<div style="font-size:11px;color:#5a7099;font-family:monospace;margin-top:2px">' + item.release_title + '</div>' : '') +
                destInfo +
                '<div style="font-size:11px;color:#3a5070;margin-top:2px">' + (timeLeft ? timeLeft + ' | ' : '') + 'Last checked: ' + lastCheck + '</div>' +
                tryBtn + '</div>';
        }).join('') : '<div class="empty" style="margin-bottom:16px">No active searches.</div>';
        var showsHtml = '<div style="margin-top:16px;padding-top:16px;border-top:1px solid #1e2d4a">' +
            '<div style="font-size:13px;font-weight:600;margin-bottom:10px;color:#a78bfa">Tracked Shows</div>' +
            Object.entries(shows).map(function(kv) {
                var name = kv[0], cfg = kv[1];
                return '<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid #111d30;flex-wrap:wrap">' +
                    '<div style="flex:1;min-width:0">' +
                      '<div style="font-size:13px;font-weight:500">' + name + '</div>' +
                      '<div style="font-size:11px;color:#5a7099;margin-top:2px">Group: <b>' + cfg.group + '</b>' + (cfg.match_string ? ' | Must contain: <b>' + cfg.match_string + '</b>' : '') + ' | Dest: ' + cfg.dest_base + '</div>' +
                    '</div>' +
                    '<button class="rbb-del-btn" data-show="' + encodeURIComponent(name) + '" style="font-size:11px;padding:2px 8px;border:1px solid #991b1b;background:#7f1d1d;color:#fca5a5;border-radius:6px;cursor:pointer">Remove</button>' +
                    '</div>';
            }).join('') +
            '<div style="margin-top:12px;display:grid;grid-template-columns:1fr 1fr 1fr 1fr auto;gap:6px;align-items:end">' +
              '<div><label style="font-size:11px;color:#5a7099">Show Name (exact)</label><input id="rbb-new-show" type="text" placeholder="e.g. The Rookie" style="margin-top:3px;font-size:12px" /></div>' +
              '<div><label style="font-size:11px;color:#5a7099">Release Group</label><input id="rbb-new-group" type="text" placeholder="e.g. MeGusta" style="margin-top:3px;font-size:12px" /></div>' +
              '<div><label style="font-size:11px;color:#5a7099">Must contain (optional)</label><input id="rbb-new-match" type="text" placeholder="e.g. HEVC" style="margin-top:3px;font-size:12px" /></div>' +
              '<div><label style="font-size:11px;color:#5a7099">Destination Folder</label><input id="rbb-new-dest" type="text" placeholder="/Volumes/UserHD/TV/Show" style="margin-top:3px;font-size:12px" /></div>' +
              '<button class="rbb-add-btn btn-outline" style="font-size:12px;padding:5px 10px;white-space:nowrap;align-self:end">+ Add</button>' +
            '</div></div>';
        el.innerHTML = searchHtml + showsHtml;
    }).catch(function() {
        if (el) el.innerHTML = '<div class="empty">Failed to load RBB status.</div>';
    });
}

function addRBBShow() {
    var name = document.getElementById('rbb-new-show').value.trim();
    var group = document.getElementById('rbb-new-group').value.trim();
    var dest = document.getElementById('rbb-new-dest').value.trim();
    if (!name || !group || !dest) { msg('Please fill in all fields', true); return; }
    var match = document.getElementById('rbb-new-match') ? document.getElementById('rbb-new-match').value.trim() : '';
    fetch('/api/rbb-shows').then(function(r) { return r.json(); }).then(function(shows) {
        shows[name] = {search_term: name, dest_base: dest, group: group, match_string: match};
        return fetch('/api/rbb-shows', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(shows)});
    }).then(function(r) { return r.json(); }).then(function(d) {
        if (d.success) { msg(name + ' added to RBB tracker!'); loadRBBStatus(); }
        else msg('Failed: ' + d.error, true);
    });
}

function deleteRBBShow(encodedName) {
    var name = decodeURIComponent(encodedName);
    if (!confirm('Remove ' + name + ' from RBB tracker?')) return;
    fetch('/api/rbb-shows/' + encodedName, {method: 'DELETE'})
        .then(function(r) { return r.json(); })
        .then(function(d) {
            if (d.success) { msg(name + ' removed.'); loadRBBStatus(); }
            else msg('Failed: ' + d.error, true);
        });
}

// ─── History Filter ───────────────────────────────────────────────────────────

var _historySortAsc = false;

function filterHistory() {
  var term = document.getElementById('history-search').value.toLowerCase().trim();
  var qualFilter = document.getElementById('history-quality-filter') ? document.getElementById('history-quality-filter').value : '';
  var tbody = document.getElementById('history-body');
  if (!_allHistoryItems.length) return;
  var sourceFilter = document.getElementById('history-source-filter') ? document.getElementById('history-source-filter').value : '';
  var filtered = _allHistoryItems.filter(function(item) {
    var matchTerm = !term ||
        item.show_name.toLowerCase().includes(term) ||
        (item.release_name || '').toLowerCase().includes(term) ||
        (item.quality || '').toLowerCase().includes(term) ||
        (item.host || '').toLowerCase().includes(term);
    var matchQual = !qualFilter || (item.quality || '').includes(qualFilter);
    var matchSource = !sourceFilter || (item.source || '') === sourceFilter;
    return matchTerm && matchQual && matchSource;
  });
  filtered.sort(function(a, b) {
    var da = a.downloaded_at || '';
    var db = b.downloaded_at || '';
    return _historySortAsc ? da.localeCompare(db) : db.localeCompare(da);
  });
  if (!filtered.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="empty">No results found.</td></tr>';
    return;
  }
  tbody.innerHTML = filtered.map(function(item) {
    var date = item.downloaded_at ? item.downloaded_at.substring(0, 16).replace('T', ' ') : '-';
    var rdBtn = '<button class="btn-outline" onclick="redownload(\'' + encodeURIComponent(item.show_name) + '\',' + item.season + ',' + item.episode + ')" style="font-size:11px;padding:3px 8px">Re-download</button>';
    var releaseName = item.release_name ? '<div style="font-size:10px;color:#3a5070;margin-top:2px;font-family:monospace">' + item.release_name + '</div>' : '';
    var sourceBadge = '';
    if (item.source === 'saved_version') sourceBadge = '<span style="font-size:10px;background:#0c2a2a;color:#22d3ee;border:1px solid #0e7490;border-radius:4px;padding:1px 5px;margin-left:4px">\u2605 Saved</span>';
    else if (item.source === 'oneoff') sourceBadge = '<span style="font-size:10px;background:#1a1040;color:#a78bfa;border:1px solid #4338ca;border-radius:4px;padding:1px 5px;margin-left:4px">One-Off</span>';
    else if (item.source === 'torrent') sourceBadge = '<span style="font-size:10px;background:#1a1040;color:#a78bfa;border:1px solid #4338ca;border-radius:4px;padding:1px 5px;margin-left:4px">Torrent</span>';
    var sizeStr = item.file_size_mb && item.file_size_mb > 1024 ? (Math.round(item.file_size_mb/102.4)/10) + 'GB' : (item.file_size_mb ? Math.round(item.file_size_mb) + 'MB' : '');
    var isWatched = item.trakt_watched || false;
    var watchedCell = item.source === 'saved_version'
      ? '<td></td>'
      : '<td style="text-align:center"><span onclick="markTraktWatched(this,\'' + encodeURIComponent(item.show_name) + '\',' + item.season + ',' + item.episode + ')" title="Mark as watched on Trakt" style="cursor:pointer;font-size:16px;user-select:none">' + (isWatched ? '\u2705' : '\u2b1c') + '</span></td>';
    return '<tr><td style="font-weight:500">' + item.show_name + sourceBadge + releaseName + '</td>' +
      '<td style="color:#5a7099">S' + pad(item.season) + 'E' + pad(item.episode) + '</td>' +
      '<td>' + qBadge(item.quality) + '</td>' +
      '<td><span class="host-pill">' + (item.host || 'manual') + '</span>' + (sizeStr ? '<div style="font-size:10px;color:#3a5070">' + sizeStr + '</div>' : '') + '</td>' +
      '<td style="font-size:12px;color:#5a7099">' + date + '</td>' +
      watchedCell +
      '<td>' + rdBtn + '</td></tr>';
  }).join('');
}

function toggleHistorySort() {
  _historySortAsc = !_historySortAsc;
  var btn = document.getElementById('btn-history-sort');
  if (btn) btn.textContent = _historySortAsc ? 'Oldest First' : 'Newest First';
  filterHistory();
}


function loadHistory() {
  fetch('/api/history').then(function(r) { return r.json(); }).then(function(history) {
    _historyCache = history;
    _allHistoryItems = Object.values(history).reverse();
    var searchBox = document.getElementById('history-search');
    if (searchBox) searchBox.value = '';
    var tbody = document.getElementById('history-body');
    if (!_allHistoryItems.length) {
      tbody.innerHTML = '<tr><td colspan="5" class="empty">No history yet.</td></tr>';
      return;
    }
    filterHistory();
  });
}


function loadEnhancedStats() {
    var el = document.getElementById('enhanced-stats-display');
    if (!el) return;
    el.innerHTML = '<div class="empty">Loading...</div>';
    fetch('/api/enhanced-stats').then(function(r) { return r.json(); }).then(function(d) {
        if (d.error) { el.innerHTML = '<div class="empty">Error: ' + d.error + '</div>'; return; }

        var html = '';

        // Quality distribution
        html += '<div style="margin-bottom:20px">';
        html += '<div style="font-size:13px;font-weight:600;color:#a78bfa;margin-bottom:8px">Quality Distribution</div>';
        var quals = d.quality_distribution || {};
        var totalQ = Object.values(quals).reduce(function(a,b){return a+b;},0);
        html += Object.entries(quals).sort(function(a,b){return b[1]-a[1];}).map(function(kv) {
            var pct = totalQ ? Math.round(kv[1]/totalQ*100) : 0;
            var color = kv[0].includes('2160') ? '#a78bfa' : kv[0].includes('1080') ? '#60a5fa' : '#fbbf24';
            return '<div style="display:flex;align-items:center;gap:8px;margin-bottom:4px">' +
                '<div style="width:60px;font-size:12px;color:' + color + '">' + kv[0] + '</div>' +
                '<div style="flex:1;background:#111d30;border-radius:4px;height:8px"><div style="background:' + color + ';width:' + pct + '%;height:100%;border-radius:4px"></div></div>' +
                '<div style="font-size:12px;color:#5a7099;width:50px;text-align:right">' + kv[1] + ' (' + pct + '%)</div>' +
                '</div>';
        }).join('');
        html += '</div>';

        // Top release groups
        html += '<div style="margin-bottom:20px">';
        html += '<div style="font-size:13px;font-weight:600;color:#a78bfa;margin-bottom:8px">Top Release Groups</div>';
        var groups = d.top_groups || [];
        var maxG = groups.length ? groups[0].count : 1;
        html += groups.map(function(g) {
            var pct = Math.round(g.count/maxG*100);
            return '<div style="display:flex;align-items:center;gap:8px;margin-bottom:4px">' +
                '<div style="width:70px;font-size:12px;color:#c8d4e8;font-family:monospace">' + g.group + '</div>' +
                '<div style="flex:1;background:#111d30;border-radius:4px;height:8px"><div style="background:#4ade80;width:' + pct + '%;height:100%;border-radius:4px"></div></div>' +
                '<div style="font-size:12px;color:#5a7099;width:40px;text-align:right">' + g.count + '</div>' +
                '</div>';
        }).join('');
        html += '</div>';

        // Downloads by day of week
        html += '<div style="margin-bottom:20px">';
        html += '<div style="font-size:13px;font-weight:600;color:#a78bfa;margin-bottom:8px">Downloads by Day</div>';
        var days = d.downloads_by_day || [];
        var maxD = Math.max.apply(null, days.map(function(d){return d.count;})) || 1;
        html += '<div style="display:flex;align-items:flex-end;gap:4px;height:60px">';
        html += days.map(function(day) {
            var h = maxD ? Math.max(4, Math.round(day.count/maxD*56)) : 4;
            return '<div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:2px">' +
                '<div style="font-size:10px;color:#5a7099">' + day.count + '</div>' +
                '<div style="width:100%;background:#a78bfa;border-radius:3px 3px 0 0;height:' + h + 'px"></div>' +
                '<div style="font-size:10px;color:#5a7099">' + day.day + '</div>' +
                '</div>';
        }).join('');
        html += '</div></div>';

        // Slowest/fastest shows
        html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">';
        html += '<div><div style="font-size:13px;font-weight:600;color:#f87171;margin-bottom:8px">Slowest to Pre</div>';
        html += (d.slowest_shows||[]).map(function(s) {
            return '<div style="font-size:12px;padding:3px 0;border-bottom:1px solid #111d30;display:flex;justify-content:space-between">' +
                '<span style="color:#c8d4e8;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:150px">' + s.show + '</span>' +
                '<span style="color:#f87171;flex-shrink:0;margin-left:8px">' + s.avg_hours + 'h</span></div>';
        }).join('') + '</div>';
        html += '<div><div style="font-size:13px;font-weight:600;color:#4ade80;margin-bottom:8px">Fastest to Pre</div>';
        html += (d.fastest_shows||[]).map(function(s) {
            return '<div style="font-size:12px;padding:3px 0;border-bottom:1px solid #111d30;display:flex;justify-content:space-between">' +
                '<span style="color:#c8d4e8;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:150px">' + s.show + '</span>' +
                '<span style="color:#4ade80;flex-shrink:0;margin-left:8px">' + s.avg_hours + 'h</span></div>';
        }).join('') + '</div>';
        html += '</div>';

        el.innerHTML = html;
    }).catch(function() {
        el.innerHTML = '<div class="empty">Failed to load analytics.</div>';
    });
}


// ─── Torrent Search ────────────────────────────────────────────────────────────

function checkQBStatus() {
    fetch('/api/qb-status').then(function(r) { return r.json(); }).then(function(d) {
        var dot = document.getElementById('qb-status-dot');
        if (!dot) return;
        if (d.connected) {
            dot.style.color = '#4ade80';
            dot.textContent = '● qBittorrent connected';
            dot.style.display = 'inline';
        } else if (d.configured) {
            dot.style.color = '#f87171';
            dot.textContent = '● qBittorrent offline';
            dot.style.display = 'inline';
        } else {
            dot.style.display = 'none';
        }
    }).catch(function() {});
}

function clearTorrentSearch() {
    var q = document.getElementById('torrent-q');
    var el = document.getElementById('torrent-results');
    if (q) q.value = '';
    if (el) el.innerHTML = '';
}

function searchTorrents() {
    var q = document.getElementById('torrent-q').value.trim();
    if (!q) return;
    var el = document.getElementById('torrent-results');
    if (el) el.innerHTML = '<div class="empty">Searching via Jackett...</div>';

    var allIndexers = document.getElementById('torrent-all-indexers');
    var indexer = allIndexers && allIndexers.checked ? 'all' : 'torrentleech';
    var loadingMsg = indexer === 'all' ? 'Searching all indexers (this may take up to 60 seconds)...' : 'Searching TorrentLeech...';
    if (el) el.innerHTML = '<div class="empty">' + loadingMsg + '</div>';
    fetch('/api/jackett-search?q=' + encodeURIComponent(q) + '&indexer=' + indexer)
        .then(function(r) { return r.json(); })
        .then(function(d) {
            var results = d.results || [];
            if (!results.length) {
                el.innerHTML = '<div class="empty">No results found. Check Jackett is running at localhost:9117.</div>';
                return;
            }
            el.innerHTML = results.map(function(r) {
                var seedColor = r.seeders > 50 ? '#4ade80' : r.seeders > 10 ? '#fbbf24' : '#f87171';
                var encMagnet = encodeURIComponent(r.magnet || r.link || '');
                var encTitle = encodeURIComponent(r.title);
                var trackerBadge = r.tracker ? '<span style="font-size:10px;background:#111d30;color:#60a5fa;border:1px solid #1e3a5f;border-radius:4px;padding:1px 5px">' + r.tracker + '</span>' : '';
                var qualityBadge = r.quality && r.quality !== 'unknown' ? qBadge(r.quality) : '';
                var sizeStr = r.size_gb ? r.size_gb + ' GB' : (r.size_mb ? Math.round(r.size_mb) + ' MB' : '?');
                return '<div style="background:#0c1120;border:1px solid #1e2d4a;border-radius:8px;padding:10px 14px;margin-bottom:8px">' +
                    '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px">' +
                      '<div style="flex:1;min-width:0">' +
                        '<div style="font-size:12px;font-weight:500;font-family:monospace;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="' + r.title + '">' + r.title + '</div>' +
                        '<div style="display:flex;gap:8px;margin-top:5px;align-items:center;flex-wrap:wrap">' +
                          trackerBadge +
                          qualityBadge +
                          '<span style="font-size:11px;color:' + seedColor + '">● ' + r.seeders + ' seeds</span>' +
                          '<span style="font-size:11px;color:#5a7099">' + sizeStr + '</span>' +
                        '</div>' +
                      '</div>' +
                      '<button class="torrent-send-btn btn-outline" data-magnet="' + encMagnet + '" data-name="' + encTitle + '" data-size="' + (r.size_mb || 0) + '" style="font-size:11px;padding:4px 10px;white-space:nowrap;flex-shrink:0">Send to qB</button>' +
                    '</div>' +
                    '</div>';
            }).join('');
        }).catch(function() {
            el.innerHTML = '<div class="empty">Search failed. Is Jackett running?</div>';
        });
}

// Enter key on torrent search
document.addEventListener('keydown', function(e) {
    if (e.key === 'Enter' && document.activeElement && document.activeElement.id === 'torrent-q') {
        searchTorrents();
    }
    if (e.key === 'Escape') closeShowDetail();
});

// Send torrent to qBittorrent
document.addEventListener('click', function(e) {
    var btn = e.target.closest('.torrent-send-btn');
    if (!btn) return;
    var magnet = decodeURIComponent(btn.getAttribute('data-magnet'));
    var name = decodeURIComponent(btn.getAttribute('data-name'));
    btn.textContent = 'Sending...';
    btn.disabled = true;
    fetch('/api/torrent-send', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({magnet: magnet, name: name, size_mb: parseFloat(btn.getAttribute('data-size') || 0)})
    }).then(function(r) { return r.json(); }).then(function(d) {
        if (d.success) {
            btn.textContent = 'Sent!';
            btn.style.color = '#4ade80';
            btn.style.borderColor = '#166534';
            msg('Sent to qBittorrent: ' + name.substring(0, 60));
        } else {
            btn.textContent = 'Failed';
            btn.disabled = false;
            msg('qBittorrent error: ' + d.error, true);
        }
    }).catch(function() {
        btn.textContent = 'Error';
        btn.disabled = false;
    });
});

// ─── RBB Button Handlers ─────────────────────────────────────────────────────

document.addEventListener('click', function(e) {
    // Try Now — trigger immediate RBB search
    var btn = e.target.closest('.rbb-trigger-btn');
    if (btn) {
        var show = btn.getAttribute('data-show');
        var season = btn.getAttribute('data-season');
        var episode = btn.getAttribute('data-episode');
        btn.textContent = 'Searching...'; btn.disabled = true;
        fetch('/api/rbb-trigger', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({show_name: show, season: parseInt(season), episode: parseInt(episode)})})
            .then(function(r) { return r.json(); }).then(function(d) {
                msg(d.success ? 'RBB search triggered!' : 'Failed: ' + (d.error||''), !d.success);
                setTimeout(loadRBBStatus, 3000);
            });
        return;
    }
    // Retry Send — reset found item back to searching
    btn = e.target.closest('.rbb-retry-btn');
    if (btn) {
        var key = btn.getAttribute('data-key');
        btn.textContent = 'Retrying...'; btn.disabled = true;
        fetch('/api/rbb-reset', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({key: key})})
            .then(function(r) { return r.json(); }).then(function(d) {
                msg(d.success ? 'Retrying send...' : 'Failed: ' + (d.error||''), !d.success);
                setTimeout(loadRBBStatus, 3000);
            });
        return;
    }
    // Clear — remove a completed/failed entry
    btn = e.target.closest('.rbb-clear-btn');
    if (btn) {
        var key = btn.getAttribute('data-key');
        fetch('/api/rbb-clear', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({key: key})})
            .then(function(r) { return r.json(); }).then(function() { loadRBBStatus(); });
        return;
    }
    // Add new RBB show
    btn = e.target.closest('.rbb-add-btn');
    if (btn) { addRBBShow(); return; }
    // Delete RBB show
    btn = e.target.closest('.rbb-del-btn');
    if (btn) { deleteRBBShow(btn.getAttribute('data-show')); return; }
});

// ─── Security ─────────────────────────────────────────────────────────────────

function loadSecurityStatus() {
  fetch('/api/auth-status').then(function(r) { return r.json(); }).then(function(d) {
    var el = document.getElementById('security-status');
    if (!el) return;
    var ipTag = d.ip_whitelisted
      ? '<span style="color:#4ade80">✓ Whitelisted (' + d.ip + ')</span>'
      : '<span style="color:#fbbf24">⚠ External IP (' + d.ip + ')</span>';
    var authTag = d.enabled
      ? '<span style="color:#4ade80">● Enabled</span>'
      : '<span style="color:#f87171">● Disabled</span>';
    el.innerHTML = 'Auth: ' + authTag + ' &nbsp;&bull;&nbsp; Your IP: ' + ipTag;
    var roSection = document.getElementById('readonly-url-section');
    var roUrl = document.getElementById('readonly-url');
    if (d.enabled && d.readonly_token && roSection && roUrl) {
      roSection.style.display = 'block';
      roUrl.value = window.location.origin + '/?token=' + d.readonly_token;
    } else if (roSection) {
      roSection.style.display = 'none';
    }
  }).catch(function() {});
}

function setDDLBotPassword() {
  var pw = document.getElementById('ddlbot-password').value.trim();
  if (!pw || pw.length < 4) { msg('Password must be at least 4 characters', true); return; }
  if (!confirm('Enable password protection for DDLBot?')) return;
  fetch('/api/auth-setup', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({password: pw})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) {
        msg('Password set! DDLBot is now protected.');
        document.getElementById('ddlbot-password').value = '';
        loadSecurityStatus();
      } else msg('Failed: ' + (d.error || 'unknown error'), true);
    });
}

function disableDDLBotAuth() {
  if (!confirm('Disable password protection? DDLBot will be accessible without a password.')) return;
  fetch('/api/auth-disable', {method: 'POST'})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Auth disabled.'); loadSecurityStatus(); }
      else msg('Failed: ' + (d.error || ''), true);
    });
}

function copyReadonlyUrl() {
  var el = document.getElementById('readonly-url');
  if (el) { navigator.clipboard.writeText(el.value); msg('Read-only URL copied!'); }
}

// ─── Settings ─────────────────────────────────────────────────────────────────

function loadSettings() {
  fetch('/api/config').then(function(r) { return r.json(); }).then(function(config) {
    // Populate JD fields
    var jdEmail = document.getElementById('jd-email');
    var jdDevice = document.getElementById('jd-device');
    if (jdEmail && config.myjdownloader) jdEmail.value = config.myjdownloader.email || '';
    if (jdDevice && config.myjdownloader) jdDevice.value = config.myjdownloader.device_name || '';
    // Populate quality fields
    var fallback = document.getElementById('fallback-mins');
    var searchDays = document.getElementById('search-days');
    var notFound = document.getElementById('not-found-hours');
    var autoSync = document.getElementById('auto-sync-time');
    var blacklist = document.getElementById('group-blacklist');
    var filterForeign = document.getElementById('filter-foreign');
    if (fallback && config.quality_priority) fallback.value = config.quality_priority.fallback_wait_minutes || 120;
    if (searchDays) searchDays.value = config.search_for_days_after_airing || 3;
    if (notFound) notFound.value = config.not_found_alert_hours || 0;
    if (autoSync) autoSync.value = config.auto_sync_time || '';
    if (blacklist) blacklist.value = (config.group_blacklist || []).join(', ');
    if (filterForeign) filterForeign.checked = config.filter_foreign_releases !== false;
  });
}

function saveSettings(section) {
  fetch('/api/config').then(function(r) { return r.json(); }).then(function(config) {
    if (section === 'jd') {
      config.myjdownloader.email = document.getElementById('jd-email').value;
      var p2 = document.getElementById('jd-pass').value;
      if (p2) config.myjdownloader.password = p2;
      config.myjdownloader.device_name = document.getElementById('jd-device').value;
    }
    if (section === 'quality') {
      config.quality_priority.fallback_wait_minutes = parseInt(document.getElementById('fallback-mins').value);
      config.search_for_days_after_airing = parseInt(document.getElementById('search-days').value);
      config.not_found_alert_hours = parseInt(document.getElementById('not-found-hours').value) || 0;
      var ast = document.getElementById('auto-sync-time');
      config.auto_sync_time = ast ? ast.value : '';
      var gbl = document.getElementById('group-blacklist');
      config.group_blacklist = gbl ? gbl.value.split(',').map(function(g){return g.trim();}).filter(function(g){return g;}) : [];
      var ff = document.getElementById('filter-foreign');
      config.filter_foreign_releases = ff ? ff.checked : true;
    }
    fetch('/api/save-config', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(config)})
      .then(function(r) { return r.json(); }).then(function(d) {
        if (d.success) {
          msg('Saved.');
          if (section === 'quality') fetch('/api/reschedule-sync', {method: 'POST'});
        } else msg('Failed to save.', true);
      });
  });
}


function setShowStatus(encodedName, status) {
  var showName = decodeURIComponent(encodedName);
  var confirmMsg = status === 'ended'
    ? 'Mark ' + showName + ' as ended? It will be removed from My Shows permanently (history kept).'
    : 'Move ' + showName + ' to Hiatus? It will stop being searched until restored.';
  if (!confirm(confirmMsg)) return;
  fetch('/api/set-show-status', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show_name: showName, status: status})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) {
        msg(showName + (status === 'ended' ? ' marked as ended.' : ' moved to hiatus.'));
        loadShows();
        if (status === 'hiatus') loadHiatusShows();
      } else msg('Failed: ' + d.error, true);
    });
}







function saveNotifications() {
  fetch('/api/config').then(function(r) { return r.json(); }).then(function(config) {
    config.pushover = {
      user_key: document.getElementById('pushover-user-key').value.trim(),
      api_token: document.getElementById('pushover-api-token').value.trim()
    };
    fetch('/api/save-config', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(config)})
      .then(function(r) { return r.json(); }).then(function(d) {
        if (d.success) msg('Notification settings saved.');
        else msg('Failed to save.', true);
      });
  });
}

// ─── Accordion ────────────────────────────────────────────────────────────────

function toggleAccordion(id) {
  var body = document.getElementById(id);
  var arrow = document.getElementById('arr-' + id);
  if (!body) return;
  var isOpen = body.style.display !== 'none';
  body.style.display = isOpen ? 'none' : 'block';
  if (arrow) arrow.style.transform = isOpen ? 'rotate(0deg)' : 'rotate(180deg)';
  if (!isOpen && id === 'acc-rbb') loadRBBStatus();
  if (!isOpen && id === 'acc-errors') loadErrorLog();
  if (!isOpen && id === 'acc-enhanced-stats') loadEnhancedStats();
  if (!isOpen && id === 'acc-show-stats') loadShowStatsWithSparklines();
  if (!isOpen && id === 'acc-search-analytics') loadSearchAnalytics();
  if (!isOpen && id === 'acc-uptime') loadUptimeHistory();
  if (!isOpen && id === 'acc-reliability') loadGroupReliability();
  if (!isOpen && id === 'acc-speed') loadSpeedHistory();
  if (!isOpen && id === 'acc-security') loadSecurityStatus();
  if (!isOpen && id === 'acc-watchlist') loadWatchThisList();
  if (!isOpen && id === 'acc-batch') { /* batch accordion opened */ }
  if (!isOpen && id === 'acc-episode-schedule') loadScheduleView();
}



// ─── Queue Templates ─────────────────────────────────────────────────────────

var _templates = [];




function viewReputationFeed() {
  fetch('/api/reputation-feed').then(function(r) { return r.json(); }).then(function(groups) {
    if (!groups.length) { msg('No reputation feed data yet.', true); return; }
    alert('Known bad groups (' + groups.length + '):\n\n' + groups.join(', '));
  });
}




function backupNow() {
  var result = document.getElementById('backup-result');
  if (result) result.textContent = 'Backing up...';
  fetch('/api/backup-now', {method: 'POST'}).then(function(r) { return r.json(); }).then(function(d) {
    if (d.success) {
      if (result) result.textContent = 'Backup started!';
      setTimeout(function() { if (result) result.textContent = ''; }, 4000);
    } else {
      if (result) result.textContent = 'Failed: ' + d.error;
    }
  });
}

function saveTmdbKey() {
  var key = document.getElementById('tmdb-key');
  if (!key || !key.value.trim()) { msg('No key entered', true); return; }
  fetch('/api/tmdb-key', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({key: key.value.trim()})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) msg('TMDB key saved!');
      else msg('Failed: ' + d.error, true);
    });
}

function loadPoster(showName, imgEl) {
  fetch('/api/tmdb-poster/' + encodeURIComponent(showName))
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.poster && imgEl) {
        imgEl.src = d.poster;
        imgEl.style.display = 'block';
      }
    }).catch(function() {});
}

function loadTemplates() {
  fetch('/api/queue-templates').then(function(r) { return r.json(); }).then(function(t) {
    _templates = t;
    renderTemplates();
  });
}

function renderTemplates() {
  var el = document.getElementById('templates-list');
  if (!el) return;
  if (!_templates.length) { el.innerHTML = '<div class="empty" style="font-size:13px">No templates yet.</div>'; return; }
  el.innerHTML = _templates.map(function(t) {
    var pills = [];
    if (t.quality) pills.push(qBadge(t.quality));
    if (t.pref_group_1) pills.push('<span class="host-pill">' + t.pref_group_1 + '</span>');
    if (t.pref_group_2) pills.push('<span class="host-pill">' + t.pref_group_2 + '</span>');
    if (t.pref_group_3) pills.push('<span class="host-pill">' + t.pref_group_3 + '</span>');
    return '<div class="show-row" style="flex-wrap:wrap;gap:6px">' +
      '<span style="font-weight:500;flex:1">' + t.name + '</span>' +
      pills.join(' ') +
      '<button class="btn-outline" onclick="applyTemplatePrompt(' + JSON.stringify(t.name) + ')" style="font-size:11px;padding:3px 8px">Apply</button>' +
      '<button class="btn-red" onclick="deleteTemplate(' + JSON.stringify(t.name) + ')" style="font-size:11px;padding:3px 8px">Delete</button>' +
      '</div>';
  }).join('');
}

function saveTemplate() {
  var name = document.getElementById('tpl-name');
  var quality = document.getElementById('tpl-quality');
  var g1 = document.getElementById('tpl-g1');
  var g2 = document.getElementById('tpl-g2');
  var g3 = document.getElementById('tpl-g3');
  var gw = document.getElementById('tpl-gw');
  if (!name || !name.value.trim()) { msg('Template name required', true); return; }
  var tpl = {
    name: name.value.trim(),
    quality: quality ? quality.value : '',
    pref_group_1: g1 ? g1.value.trim() : '',
    pref_group_2: g2 ? g2.value.trim() : '',
    pref_group_3: g3 ? g3.value.trim() : '',
    group_window_hours: parseInt(gw ? gw.value : 2) || 2
  };
  fetch('/api/queue-templates', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(tpl)})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Template saved!'); loadTemplates(); if (name) name.value = ''; }
      else msg('Failed: ' + d.error, true);
    });
}

function deleteTemplate(name) {
  if (!confirm('Delete template "' + name + '"?')) return;
  fetch('/api/queue-templates/' + encodeURIComponent(name), {method: 'DELETE'})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Deleted.'); loadTemplates(); }
    });
}

function applyTemplatePrompt(tplName) {
  var tpl = _templates.find(function(t) { return t.name === tplName; });
  if (!tpl) return;
  var showName = prompt('Apply template "' + tplName + '" to which show? (exact name)');
  if (!showName) return;
  fetch('/api/apply-template', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({show_name: showName, template: tpl})})
    .then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) msg('Template applied to ' + showName + '!');
      else msg('Failed: ' + d.error, true);
    });
}

// ─── Stats ────────────────────────────────────────────────────────────────────


function loadGroupReliability() {
  fetch('/api/group-reliability').then(function(r) { return r.json(); }).then(function(data) {
    var el = document.getElementById('reliability-list');
    if (!el) return;
    var groups = Object.entries(data).sort(function(a, b) { return b[1].total - a[1].total; });
    if (!groups.length) { el.innerHTML = '<div class="empty">No data yet. Will populate as episodes download.</div>'; return; }
    el.innerHTML = '<table><thead><tr><th>Group</th><th>Downloads</th><th>Success Rate</th></tr></thead><tbody>' +
      groups.map(function(g) {
        var rate = Math.round(g[1].success / g[1].total * 100);
        var color = rate >= 90 ? '#4ade80' : rate >= 70 ? '#fbbf24' : '#f87171';
        return '<tr><td style="font-weight:500">' + g[0] + '</td>' +
          '<td style="color:#5a7099">' + g[1].total + '</td>' +
          '<td><span style="color:' + color + ';font-weight:600">' + rate + '%</span></td></tr>';
      }).join('') + '</tbody></table>';
  }).catch(function() {});
}


function drawSparkline(canvasId, data, color) {
  var canvas = document.getElementById(canvasId);
  if (!canvas || !data.length) return;
  var ctx = canvas.getContext('2d');
  var w = canvas.width, h = canvas.height;
  var max = Math.max.apply(null, data) || 1;
  ctx.clearRect(0, 0, w, h);
  ctx.beginPath();
  ctx.strokeStyle = color || '#a78bfa';
  ctx.lineWidth = 2;
  data.forEach(function(val, i) {
    var x = (i / (data.length - 1)) * w;
    var y = h - (val / max) * (h - 4) - 2;
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();
  // Fill under line
  ctx.lineTo(w, h); ctx.lineTo(0, h); ctx.closePath();
  ctx.fillStyle = (color || '#a78bfa') + '22';
  ctx.fill();
}

function loadShowStatsWithSparklines() {
  loadShowStats();
  // Download activity sparkline (last 30 days)
  fetch('/api/history').then(function(r) { return r.json(); }).then(function(history) {
    var days = {};
    var today = new Date();
    for (var i = 29; i >= 0; i--) {
      var d = new Date(today);
      d.setDate(d.getDate() - i);
      days[d.toISOString().slice(0,10)] = 0;
    }
    Object.values(history).forEach(function(item) {
      var date = (item.downloaded_at || '').slice(0,10);
      if (date in days) days[date]++;
    });
    var sparkData = Object.values(days);
    // Create sparkline canvas if not exists
    var el = document.getElementById('download-sparkline-container');
    if (el) {
      el.innerHTML = '<div style="margin-bottom:8px;font-size:13px;color:#5a7099">Downloads per day (last 30 days)</div>' +
        '<canvas id="dl-sparkline" width="400" height="60" style="width:100%;height:60px"></canvas>';
      setTimeout(function() { drawSparkline('dl-sparkline', sparkData, '#4ade80'); }, 50);
    }
  }).catch(function() {});
}

function loadShowStats() {
  fetch('/api/show-stats').then(function(r) { return r.json(); }).then(function(stats) {
    var el = document.getElementById('show-stats-list');
    if (!el) return;
    if (!stats.length) { el.innerHTML = '<div class="empty">No history yet.</div>'; return; }
    el.innerHTML = '<table><thead><tr><th>Show</th><th>Episodes</th><th>Total GB</th><th>Top Quality</th><th>Avg Hours to Appear</th></tr></thead><tbody>' +
      stats.map(function(s) {
        return '<tr>' +
          '<td style="font-weight:500">' + s.show + '</td>' +
          '<td style="color:#a78bfa">' + s.episodes + '</td>' +
          '<td style="color:#5a7099">' + (s.total_gb || 0) + ' GB</td>' +
          '<td>' + qBadge(s.top_quality) + '</td>' +
          '<td style="color:#5a7099">' + (s.avg_hours !== null ? s.avg_hours + 'h' : '-') + '</td>' +
          '</tr>';
      }).join('') + '</tbody></table>';
  }).catch(function() {});
}

function loadSearchAnalytics() {
  fetch('/api/search-analytics').then(function(r) { return r.json(); }).then(function(data) {
    var el = document.getElementById('search-analytics-list');
    if (!el) return;
    if (!data.length) { el.innerHTML = '<div class="empty">No data yet.</div>'; return; }
    el.innerHTML = '<table><thead><tr><th>Show</th><th>Success</th><th>Failed</th><th>Rate</th><th>Avg Hours</th></tr></thead><tbody>' +
      data.map(function(s) {
        var rateColor = s.success_rate >= 80 ? '#4ade80' : s.success_rate >= 50 ? '#fbbf24' : '#f87171';
        return '<tr>' +
          '<td style="font-weight:500">' + s.show + '</td>' +
          '<td style="color:#4ade80">' + s.success + '</td>' +
          '<td style="color:#f87171">' + s.expired + '</td>' +
          '<td><span style="color:' + rateColor + ';font-weight:600">' + s.success_rate + '%</span></td>' +
          '<td style="color:#5a7099">' + (s.avg_hours !== null ? s.avg_hours + 'h' : '-') + '</td>' +
          '</tr>';
      }).join('') + '</tbody></table>';
  }).catch(function() {});

}


function loadSpeedHistory() {
  fetch('/api/speed-history').then(function(r) { return r.json(); }).then(function(data) {
    var el = document.getElementById('speed-history-display');
    if (!el) return;
    if (!data.length) { el.innerHTML = '<div class="empty">No speed data yet. Will populate as JDownloader completes downloads.</div>'; return; }
    var avg = data.reduce(function(a, d) { return a + d.speed_mbps; }, 0) / data.length;
    var max = Math.max.apply(null, data.map(function(d) { return d.speed_mbps; }));
    el.innerHTML = '<div style="display:flex;gap:24px;flex-wrap:wrap;margin-bottom:16px">' +
      '<div><div style="font-size:28px;font-weight:700;color:#4ade80">' + avg.toFixed(1) + ' MB/s</div><div style="font-size:12px;color:#5a7099">Avg speed</div></div>' +
      '<div><div style="font-size:28px;font-weight:700;color:#a78bfa">' + max.toFixed(1) + ' MB/s</div><div style="font-size:12px;color:#5a7099">Peak speed</div></div>' +
      '<div><div style="font-size:28px;font-weight:700;color:#60a5fa">' + data.length + '</div><div style="font-size:12px;color:#5a7099">Downloads tracked</div></div>' +
      '</div>' +
      '<table><thead><tr><th>Package</th><th>Size</th><th>Time</th><th>Speed</th></tr></thead><tbody>' +
      data.slice(-20).reverse().map(function(d) {
        var speedColor = d.speed_mbps >= 5 ? '#4ade80' : d.speed_mbps >= 2 ? '#fbbf24' : '#f87171';
        return '<tr>' +
          '<td style="font-size:12px;max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + d.name + '</td>' +
          '<td style="color:#5a7099">' + d.size_mb + ' MB</td>' +
          '<td style="color:#5a7099">' + d.elapsed_mins + ' min</td>' +
          '<td><span style="color:' + speedColor + ';font-weight:600">' + d.speed_mbps + ' MB/s</span></td>' +
          '</tr>';
      }).join('') + '</tbody></table>';
  }).catch(function() {});
}

function loadUptimeHistory() {
  fetch('/api/health-history').then(function(r) { return r.json(); }).then(function(pings) {
    var el = document.getElementById('health-history-display');
    if (!el) return;
    if (!pings.length) { el.innerHTML = '<div class="empty" style="font-size:13px">No pings recorded yet. Will start accumulating every 30 minutes.</div>'; return; }
    var first = new Date(pings[0].ts);
    var last = new Date(pings[pings.length-1].ts);
    var expectedPings = Math.floor((last - first) / (30 * 60 * 1000)) + 1;
    var uptimePct = Math.min(100, Math.round(pings.length / expectedPings * 100));
    var uptimeColor = uptimePct >= 95 ? '#4ade80' : uptimePct >= 80 ? '#fbbf24' : '#f87171';
    el.innerHTML = '<div style="display:flex;gap:24px;flex-wrap:wrap">' +
      '<div><div style="font-size:28px;font-weight:700;color:' + uptimeColor + '">' + uptimePct + '%</div><div style="font-size:12px;color:#5a7099">Uptime</div></div>' +
      '<div><div style="font-size:28px;font-weight:700;color:#a78bfa">' + pings.length + '</div><div style="font-size:12px;color:#5a7099">Pings recorded</div></div>' +
      '<div><div style="font-size:14px;font-weight:500;color:#e2e8f0;margin-top:6px">' + first.toLocaleDateString() + '</div><div style="font-size:12px;color:#5a7099">Tracking since</div></div>' +
      '</div>';
  }).catch(function() {});
}


// ─── Navigation & Init ───────────────────────────────────────────────────────


function markTraktWatched(el, showNameEncoded, season, episode) {
  var showName = decodeURIComponent(showNameEncoded);
  fetch('/api/trakt-watched', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({show_name: showName, season: season, episode: episode})
  }).then(function(r) { return r.json(); }).then(function(d) {
    if (d.success) {
      el.textContent = '\u2705';
    } else {
      console.warn('Trakt mark watched failed:', d.error);
    }
  }).catch(function(e) { console.warn('Trakt error:', e); });
}

document.addEventListener('DOMContentLoaded', function() {

  // Nav clicks
  document.getElementById('nav').addEventListener('click', function(e) {
    var a = e.target.closest('a');
    if (!a) return;
    e.preventDefault();
    document.querySelectorAll('nav a').forEach(function(x) { x.classList.remove('active'); });
    document.querySelectorAll('.page').forEach(function(x) { x.classList.remove('active'); });
    a.classList.add('active');
    var page = a.getAttribute('data-page');
    document.getElementById('page-' + page).classList.add('active');
    window.location.hash = page;
    if (page === 'dashboard') { refreshDashboard(); loadHealth(); }

    if (page === 'shows') { fetch('/api/history').then(function(r){return r.json();}).then(function(h){_historyCache=h;loadShows();});loadTemplates(); }
    if (page === 'history') loadHistory();
    if (page === 'hiatus') loadHiatusShows();
    if (page === 'wrestling') loadWrestling();
        if (page === 'settings') loadSettings();
    if (page === 'oneoff') setTimeout(checkQBStatus, 300);
    // Auto-clear one-off searches when navigating away
    if (page !== 'oneoff') {
      var tq = document.getElementById('torrent-q');
      var tr = document.getElementById('torrent-results');
      var oq = document.getElementById('oneoff-q');
      var ores = document.getElementById('oneoff-results');
      var obc = document.getElementById('btn-oneoff-clear');
      if (tq) tq.value = '';
      if (tr) tr.innerHTML = '';
      if (oq) oq.value = '';
      if (ores) ores.innerHTML = '';
      if (obc) obc.style.display = 'none';
    }
  });

  // Restore tab from URL hash on load
  var initHash = window.location.hash.replace('#', '');
  var validPages = ['dashboard','oneoff','shows','wrestling','history','stats','hiatus','settings'];
  if (initHash && validPages.indexOf(initHash) !== -1) {
    var initLink = document.querySelector('nav a[data-page="' + initHash + '"]');
    if (initLink) initLink.click();
  }

  // Dashboard buttons
  document.getElementById('btn-refresh').onclick = function() { refreshDashboard(); };
  var bsw = document.getElementById('btn-sync-watched');
  if (bsw) bsw.onclick = function() {
    msg('Syncing watched status...');
    fetch('/api/sync-watched', {method: 'POST'}).then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) setTimeout(function() { refreshDashboard(); }, 3000);
      else msg('Sync failed: ' + d.error, true);
    });
  };
  var bxrel = document.getElementById('btn-xrel-check');
  if (bxrel) bxrel.onclick = function() {
    msg('Checking xREL for new releases...');
    fetch('/api/xrel-check', {method: 'POST'}).then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) setTimeout(function() { refreshDashboard(); }, 3000);
      else msg('xREL check failed: ' + d.error, true);
    });
  };
  document.getElementById('btn-sync').onclick = function() {
    fetch('/api/sync-today', {method: 'POST'}).then(function(r) { return r.json(); }).then(function(d) {
      if (d.success) { msg('Synced! Added ' + d.added + ' show(s).'); refreshDashboard(); }
      else msg('Sync failed: ' + d.error, true);
    });
  };
  document.getElementById('btn-save-notifications').onclick = function() { saveNotifications(); };
  document.getElementById('btn-test-notification').onclick = function() {
    var result = document.getElementById('notification-test-result');
    if (result) result.textContent = 'Sending...';
    fetch('/api/test-notification', {method: 'POST'}).then(function(r) { return r.json(); }).then(function(d) {
      if (result) result.textContent = d.success ? 'Test sent! Check your Mac and Pushover.' : 'Failed: ' + d.error;
    });
  };
  document.getElementById('btn-ignore-selected').onclick = function() { ignoreSelected(); };
  var qsa = document.getElementById('queue-select-all');
  if (qsa) qsa.onclick = function() {
    var checked = this.checked;
    document.querySelectorAll('.queue-cb').forEach(function(cb) { cb.checked = checked; });
    updateIgnoreSelected();
  };
  document.getElementById('btn-clear').onclick = function() {
    fetch('/api/clear-completed', {method: 'POST'}).then(function() { msg('Cleared completed items.'); refreshDashboard(); });
  };
  document.getElementById('btn-clear-all').onclick = function() {
    if (!confirm('Clear the entire queue? This cannot be undone.')) return;
    fetch('/api/clear-all', {method: 'POST'}).then(function() { msg('Queue cleared.'); refreshDashboard(); });
  };
  document.getElementById('btn-check-now').onclick = function() { checkNowAll(); };

  // One-Off
  document.getElementById('btn-oneoff-search').onclick = function() { runOneOff(); };

  document.getElementById('oneoff-q').onkeydown = function(e) { if (e.key === 'Enter') runOneOff(); };
  document.getElementById('btn-oneoff-clear').onclick = function() {
    document.getElementById('oneoff-q').value = '';
    document.getElementById('oneoff-results').innerHTML = '';
    document.getElementById('btn-oneoff-clear').style.display = 'none';
  };

  // Schedule
  document.getElementById('btn-add-window').onclick = function() {
    globalWindows.push({start_time: '00:00', end_time: '23:59', interval_minutes: 60});
    renderWindows();
  };
  document.getElementById('btn-save-days').onclick = function() { saveActiveDays(); };
  document.getElementById('btn-save-schedule').onclick = function() {
    fetch('/api/save-schedule', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({windows: globalWindows})})
      .then(function(r) { return r.json(); }).then(function(d) {
        if (d.success) msg('Schedule saved.');
        else msg('Failed to save.', true);
      });
  };

  // Settings
  
  document.getElementById('btn-save-jd').onclick = function() { saveSettings('jd'); };
  document.getElementById('btn-save-quality').onclick = function() { saveSettings('quality'); };
  document.getElementById('btn-test-jd').onclick = function() {
    var r = document.getElementById('jd-test-result');
    r.innerHTML = '<span class="spinner"></span> Testing...';
    fetch('/api/test-jd').then(function(res) { return res.json(); }).then(function(d) {
      r.style.color = d.success ? '#4ade80' : '#f87171';
      r.textContent = d.message;
    });
  };

  // Cookie modal
  var saveCookieBtn = document.getElementById('btn-save-cookie');
  if (saveCookieBtn) {
    saveCookieBtn.onclick = function() {
      var cookie = document.getElementById('cookie-input').value.trim();
      if (!cookie) { document.getElementById('cookie-save-result').textContent = 'Please paste your cookie first.'; return; }
      var result = document.getElementById('cookie-save-result');
      result.style.color = '#5a7099';
      result.textContent = 'Saving and testing...';
      fetch('/api/save-cookie', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({cookie: cookie})})
        .then(function(r) { return r.json(); }).then(function(d) {
          if (d.success) {
            result.style.color = '#4ade80';
            result.textContent = 'Cookie saved and verified!';
            document.getElementById('cookie-warning').style.display = 'none';
            setTimeout(closeCookieModal, 2000);
          } else {
            result.style.color = '#f87171';
            result.textContent = 'Could not verify. Try again.';
          }
        });
    };
  }


  // Keyboard shortcuts (ignore when typing in inputs)
  document.addEventListener('keydown', function(e) {
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.tagName === 'SELECT') return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    switch(e.key.toLowerCase()) {
      case 's': document.getElementById('btn-sync').click(); break;
      case 'r': document.getElementById('btn-refresh').click(); break;
      case 'n': document.getElementById('btn-check-now').click(); break;
      case 'd': document.querySelector('nav a[data-page="dashboard"]').click(); break;
      case 'm': document.querySelector('nav a[data-page="shows"]').click(); break;
      case 'h': document.querySelector('nav a[data-page="history"]').click(); break;
      case 'o': document.querySelector('nav a[data-page="oneoff"]').click(); break;
    }
  });

  // Theme
  initTheme();

  // Initial load
  setTimeout(function() { try { refreshDashboard(); } catch(e) { console.warn(e); } }, 500);
  setTimeout(function() { try { loadHealth(); } catch(e) { console.warn(e); } }, 2000);
  setTimeout(function() { try { checkCookie(); } catch(e) { console.warn(e); } }, 1500);
  setInterval(function() { try { refreshDashboard(); } catch(e) { console.warn(e); } }, 30000);
  setInterval(function() { try { loadHealth(); } catch(e) { console.warn(e); } }, 120000);
  setInterval(function() { try { checkCookie(); } catch(e) { console.warn(e); } }, 300000);
});

// ============================================================
// BATCH DOWNLOAD MODULE
// ============================================================

var _batchData = null;

function batchAnalyse() {
  var raw = document.getElementById('batch-links').value.trim();
  var showName = document.getElementById('batch-show-name').value.trim();
  var group = document.getElementById('batch-group').value.trim();
  if (!raw) return;
  var preview = document.getElementById('batch-preview');
  preview.innerHTML = '<div style="color:#5a7099;font-size:13px">Analysing...</div>';

  fetch('/api/batch-analyse', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({links: raw, show_name: showName, group: group})
  })
  .then(function(r) { return r.json(); })
  .then(function(d) {
    if (!d.success) {
      preview.innerHTML = '<div style="color:#f87171;font-size:13px">Error: ' + d.error + '</div>';
      return;
    }
    _batchData = d;
    var rows = d.episodes.map(function(ep) {
      return '<tr><td style="padding:4px 8px;color:#94a3b8">E' + String(ep.episode).padStart(2,'0') + '</td>' +
             '<td style="padding:4px 8px;color:#e2e8f0;font-size:11px;font-family:monospace">' + ep.filename + '</td></tr>';
    }).join('');

    preview.innerHTML =
      '<div style="background:#0d1b2e;border:1px solid #1e2d4a;border-radius:8px;padding:14px">' +
        '<div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:12px">' +
          '<div><span style="color:#5a7099;font-size:11px">SHOW</span><div style="color:#e2e8f0;font-weight:600">' + d.show_name + '</div></div>' +
          '<div><span style="color:#5a7099;font-size:11px">SEASON</span><div style="color:#e2e8f0;font-weight:600">S' + String(d.season).padStart(2,'0') + '</div></div>' +
          '<div><span style="color:#5a7099;font-size:11px">EPISODES</span><div style="color:#e2e8f0;font-weight:600">' + d.episode_count + '</div></div>' +
          '<div><span style="color:#5a7099;font-size:11px">QUALITY</span><div style="color:#e2e8f0;font-weight:600">' + d.quality + '</div></div>' +
          '<div><span style="color:#5a7099;font-size:11px">GROUP</span><div style="color:#e2e8f0;font-weight:600">' + d.group + '</div></div>' +
        '</div>' +
        '<table style="width:100%;border-collapse:collapse;margin-bottom:12px">' + rows + '</table>' +
        '<div style="display:flex;gap:8px">' +
          '<button onclick="batchSend()" style="background:#166534;color:#4ade80;border:1px solid #166534;padding:6px 16px;border-radius:6px;font-size:13px;cursor:pointer">▶ Send to JDownloader</button>' +
        '</div>' +
        '<div style="margin-top:8px;font-size:11px;color:#5a7099">Files will be automatically moved to UserHD once all episodes finish downloading.</div>' +
      '</div>';
  })
  .catch(function(e) {
    preview.innerHTML = '<div style="color:#f87171;font-size:13px">Error: ' + e + '</div>';
  });
}

function batchSend() {
  if (!_batchData) return;
  var preview = document.getElementById('batch-preview');

  fetch('/api/batch-send', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      show_name: _batchData.show_name,
      season: _batchData.season,
      quality: _batchData.quality,
      group: _batchData.group,
      episode_count: _batchData.episode_count,
      urls: _batchData.urls
    })
  })
  .then(function(r) { return r.json(); })
  .then(function(d) {
    var msg = document.createElement('div');
    msg.style.cssText = 'font-size:13px;margin-top:10px';
    if (d.success) {
      msg.style.color = '#4ade80';
      msg.textContent = '✓ Sent ' + d.sent + '/' + d.total + ' links to JDownloader. Files will move to UserHD automatically when complete.';
    } else {
      msg.style.color = '#f87171';
      msg.textContent = '✗ Error: ' + d.error;
    }
    preview.appendChild(msg);
  });
}

function batchClear() {
  document.getElementById('batch-links').value = '';
  document.getElementById('batch-preview').innerHTML = '';
  document.getElementById('batch-show-name').value = '';
  document.getElementById('batch-group').value = '';
  _batchData = null;
}
