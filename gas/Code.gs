const EVENT = ['id','title','category','host','pickup','destination','departure','capacity','lat','lng','destLat','destLng'];
const JOIN = ['eventId','nickname','joinedAt'];
const TYPES = ['校園通勤','車站接駁','返鄉共乘','假日出遊'];
function setupSheets() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  book.setSpreadsheetTimeZone('Asia/Taipei');
  PropertiesService.getScriptProperties().setProperty('BOOK_ID', book.getId());
  for (const [name, headers] of [['Events', EVENT], ['Joins', JOIN]]) {
    const s = book.getSheetByName(name) || book.insertSheet(name);
    const first = s.getRange(1,1,1,headers.length);
    const current = first.getValues()[0];
    const upgrade = name === 'Events' && current.slice(0,10).join() === headers.slice(0,10).join() && current.slice(10).every(h => h === '');
    if (s.getLastRow() && !upgrade && current.join() !== headers.join()) throw Error(name+' 欄位不同，請使用新的試算表');
    first.setValues([headers]);
    s.setFrozenRows(1);
    s.getRange(1,1,s.getMaxRows(),name === 'Events' ? 7 : 3).setNumberFormat('@');
  }
}
function reply(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
function doGet(e) {
  return reply(e.parameter.action === 'ping' ? {status:'ok'} : {status:'error'});
}
function clean(v, max) {
  if (typeof v !== 'string') throw Error('請填寫完整資料');
  const s = v.normalize('NFKC').trim();
  if (!s || s.length > max || /^[=+@'-]/.test(s) || /[\x00-\x1f]/.test(s)) throw Error('文字空白、過長或含不支援的字元');
  return s;
}
function rows(sheet, headers) {
  if (sheet.getLastRow() < 2) return [];
  return sheet.getRange(2,1,sheet.getLastRow()-1,headers.length).getValues()
    .map(r => Object.fromEntries(headers.map((h,i) => [h,r[i]])));
}
function doPost(e) {
  try {
    const p = JSON.parse(e.postData.contents);
    const props = PropertiesService.getScriptProperties();
    const token = props.getProperty('API_TOKEN');
    if (!token || p.token !== token) return reply({status:'error',message:'平台授權失敗'});
    const book = SpreadsheetApp.openById(props.getProperty('BOOK_ID'));
    const events = book.getSheetByName('Events'), joins = book.getSheetByName('Joins');
    if (p.action === 'list') {
      const members = new Map();
      for (const j of rows(joins, JOIN)) {
        if (!members.has(j.eventId)) members.set(j.eventId, []);
        members.get(j.eventId).push(j.nickname);
      }
      return reply({status:'ok',events:rows(events, EVENT).map(r => ({...r,members:members.get(r.id)||[]}))});
    }
    const lock = LockService.getScriptLock();
    if (!lock.tryLock(10000)) throw Error('系統忙碌，請稍後再試');
    try {
      if (p.action === 'create') {
        const id = clean(p.id,36);
        if (!/^[a-f0-9-]{36}$/.test(id)) throw Error('無效的行程編號');
        if (rows(events, EVENT).some(r => r.id === id)) return reply({status:'ok'});
        if (!TYPES.includes(p.category) || !Number.isInteger(p.capacity) || p.capacity < 1 || p.capacity > 8) throw Error('行程分類或座位數無效');
        if (!Number.isFinite(p.lat) || !Number.isFinite(p.lng) || Math.abs(p.lat)>90 || Math.abs(p.lng)>180) throw Error('請在地圖選擇集合點');
        if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00\+08:00$/.test(p.departure) || !(Date.parse(p.departure)>Date.now())) throw Error('請選擇未來的出發時間');
        const hasEnd = p.destLat !== undefined || p.destLng !== undefined;
        if (hasEnd && (!Number.isFinite(p.destLat) || !Number.isFinite(p.destLng) || Math.abs(p.destLat)>90 || Math.abs(p.destLng)>180)) throw Error("請在地圖選擇目的地");
        events.appendRow([id,clean(p.title,60),p.category,clean(p.host,20),clean(p.pickup,60),clean(p.destination,60),p.departure,p.capacity,p.lat,p.lng,hasEnd ? p.destLat : "",hasEnd ? p.destLng : ""]);
      } else if (p.action === 'join') {
        const trip = rows(events, EVENT).find(r => r.id === p.id);
        if (!trip || !(Date.parse(trip.departure)>Date.now())) throw Error('行程不存在或已出發');
        const nickname = clean(p.nickname,20);
        const members = rows(joins, JOIN).filter(j => j.eventId === p.id);
        if (members.some(j => j.nickname.toLowerCase() === nickname.toLowerCase())) throw Error('這個暱稱已經報名');
        if (members.length >= trip.capacity) throw Error('這班車已額滿');
        joins.appendRow([p.id,nickname,new Date().toISOString()]);
      } else throw Error('不支援的操作');
      SpreadsheetApp.flush();
      return reply({status:'ok'});
    } finally { lock.releaseLock(); }
  } catch (err) {
    const safe = /^(請|行程|這|系統忙碌|無效|文字空白|不支援)/.test(err.message);
    return reply({status:'error',message:safe ? err.message : '服務設定異常，請聯絡管理者'});
  }
}
