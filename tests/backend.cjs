const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const { randomUUID } = require('node:crypto');

function fixture() {
  const data = {Events: [], Joins: []};
  const lock = {tryLock: () => true, releaseLock() {}};
  const sandbox = {
    PropertiesService: {getScriptProperties: () => ({getProperty: () => 'fixture'})},
    SpreadsheetApp: {
      openById: () => ({getSheetByName: n => ({
        getLastRow: () => data[n].length + 1,
        getRange: () => ({getValues: () => data[n]}),
        appendRow: row => data[n].push(row)
      })}),
      flush() {}
    },
    ContentService: {MimeType: {JSON: 1}, createTextOutput: s => ({setMimeType: () => JSON.parse(s)})},
    LockService: {getScriptLock: () => lock}
  };
  vm.runInNewContext(fs.readFileSync('gas/Code.gs','utf8'), sandbox);
  const post = p => sandbox.doPost({postData:{contents:JSON.stringify({token:'fixture',...p})}});
  const trip = {action:'create', id:randomUUID(), title:'下課班', category:'車站接駁', host:'海星', pickup:'校門', destination:'車站', capacity:2, lat:24, lng:120, departure:'2099-12-01T17:00:00+08:00'};
  return {post, trip, lock};
}

test('建立重試仍只有一班，拒絕重複暱稱及超收', () => {
  const {post,trip} = fixture();
  assert.equal(post(trip).status,'ok');
  assert.equal(post(trip).status,'ok');
  const join = nickname => post({action:'join',id:trip.id,nickname});
  assert.equal(join('Moon').status,'ok');
  assert.match(join(' ＭＯＯＮ ').message,/已經報名/);
  assert.equal(join('海豚').status,'ok');
  assert.match(join('小魚').message,/額滿/);
  const {events} = post({action:'list'});
  assert.equal(events.length,1);
  assert.deepEqual(events[0].members,['Moon','海豚']);
});

test('拒絕未授權、缺少選點、過期時間及無法取得鎖定', () => {
  const {post,trip,lock} = fixture();
  assert.equal(post({...trip,token:''}).status,'error');
  assert.equal(post({...trip,lat:null}).status,'error');
  assert.equal(post({...trip,departure:'2000-01-01T08:00:00+08:00'}).status,'error');
  lock.tryLock = () => false;
  assert.match(post(trip).message,/忙碌/);
  assert.equal(post({action:'list'}).events.length,0);
});
