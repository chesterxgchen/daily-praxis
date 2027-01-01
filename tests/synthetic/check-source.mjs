import {strict as assert} from 'node:assert';
import {readFileSync,mkdtempSync,writeFileSync,mkdirSync,rmSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {resolve,join} from 'node:path';
import { tmpdir } from 'node:os';
import { DatabaseSync } from 'node:sqlite';
import { api, hooks } from './pinned.mjs';
const {isToolHookDisabledByEnv,TOOL_HOOK_EVENTS}=hooks;
const read=name=>readFileSync(name,'utf8');
const temp=mkdtempSync(join(tmpdir(),'synthetic-memory-'));
process.on('exit',()=>rmSync(temp,{recursive:true,force:true}));
const dir=join(temp,'plugin'); mkdirSync(join(dir,'scripts'),{recursive:true});
writeFileSync(join(dir,'scripts','worker-service.cjs'),"process.stdin.resume();process.stdin.on('end',()=>process.stdout.write('stub invoked'));");
const commands=JSON.parse(read('plugin/hooks/hooks.json')).hooks;
function checkHook(group,flag,active){
  const args=commands[group][0].hooks[0].args;
  const env={HOME:temp,USERPROFILE:temp,PATH:'/usr/bin:/bin',BUN_PATH:process.execPath,CLAUDE_PLUGIN_ROOT:dir,CLAUDE_MEM_DISABLE_TOOL_HOOKS:flag};
  const payload={hook_event_name:group,session_id:'fixture', ...(group.includes('Tool')?{tool_input:'TOOL_ARG_731',tool_result:'TOOL_RESULT_492'}:{prompt:'VISIBLE_721'})};
  const res=spawnSync(process.execPath,[resolve('plugin/scripts/claude-mem-launcher.cjs'),...args],{cwd:temp,env,input:JSON.stringify(payload),encoding:'utf8',timeout:8500});
  assert.equal(res.status,0,res.stderr);assert.equal(res.stderr,'');assert.equal(res.stdout,active?'stub invoked':'',group);
}
for(const event of ['PreToolUse','PostToolUse','PostToolUseFailure']){
  checkHook(event,'0',true);checkHook(event,'1',false);
}
for(const event of ['UserPromptSubmit','Stop'])checkHook(event,'1',true);
for(const e of TOOL_HOOK_EVENTS){
  assert.equal(isToolHookDisabledByEnv(e,{CLAUDE_MEM_DISABLE_TOOL_HOOKS:'1'}),true);
  assert.equal(isToolHookDisabledByEnv(e,{CLAUDE_MEM_DISABLE_TOOL_HOOKS:'true'}),false);
}
console.log('PASS launcher with stub worker: pre, post, failure + positive controls, prompt and Stop. Hook helper covered all',TOOL_HOOK_EVENTS.length,'tool events.');
assert.equal(api.isTranscriptArchiveEnabled({}),true);
assert.equal(api.isTranscriptArchiveEnabled({CLAUDE_MEM_TRANSCRIPT_ARCHIVE_ENABLED:'false'}),false);
assert.equal(api.isDeliverablesCaptureEnabled(undefined),true);
assert.equal(api.isDeliverablesCaptureEnabled('false'),false);
console.log('PASS isolated Stop helpers: archive and copy default on, both off with proposed string settings.');
const rejected='REJECT_42';const decision='DECIDE_88';
const text=t=>({type:'text',text:t});
const row=(uuid,role,...blocks)=>({uuid,sessionId:'fixture',timestamp:'2027-01-01T10:00:00Z',type:role,message:{role,content:blocks}});
const rows=[
 row('u1','user',text(decision)),
 row('a1','assistant',text('SUGGEST_52'),{type:'tool_use',input:'TOOL_ARG_731'}),
 row('t1','user',{type:'tool_result',content:'TOOL_RESULT_492'}),
 row('a2','assistant',{type:'thinking',thinking:'PRIVATE_771'},text('x'.repeat(9200)+rejected+'y'.repeat(6000))),
 row('a3','assistant',text('OPEN_71')),
 row('u2','user',text(decision)),
 row('a4','assistant',text('OTHER_TURN_221'))];
const observation=api.buildConversationObservationPrompt({promptNumber:1,userText:decision,assistantText:rows[3].message.content[1].text},{observation_concepts:[]});
assert.ok(!observation.includes(rejected)&&observation.includes('prompt_number="1"'));
console.log('PASS pinned observer prompt reproduces missing middle in a 15k-character response.');
// Fixture-only sketch for source linkage, not the real reader.
function fixtureTurns(entries) {
  const turns=[];
  for(const [i,x] of entries.entries()){
    if(x.sessionId!=='fixture'||x.isSidechain||x.isMeta||!['user','assistant'].includes(x.type)) continue;
    const blocks=x.message.content.flatMap((part,k)=>part.type==='text'?[{id:x.uuid,at:x.timestamp,speaker:x.type,block:k,line:i+1,text:part.text}]:[]);
    if(!blocks.length)continue;
    if(x.type==='user')turns.push([]);
    turns.at(-1)?.push(...blocks);
  }
  return turns;
}
const jsonl=rows.map(x=>JSON.stringify(x)).join('\n');
const turns=fixtureTurns(jsonl.split('\n').map(x=>JSON.parse(x)));
assert.equal(turns.length,2);assert.deepEqual(turns[0].map(x=>x.id),['u1','a1','a2','a3']);
assert.equal(turns.filter(t=>t[0].text===decision).length,2);
assert.ok(!/TOOL_|PRIVATE_|OTHER_TURN/.test(JSON.stringify(turns[0])));
const matches=turns[0].filter(span=>span.text.includes(rejected));assert.equal(matches.length,1);
const hit=matches[0];assert.deepEqual([hit.id,hit.speaker,hit.line,hit.block,hit.text.indexOf(rejected)],['a2','assistant',4,1,9200]);
console.log('PASS synthetic turn mapping: exact UUID, block and offset, tools excluded, duplicate prompt detected.');

// Adapt bun:sqlite's run/transaction calls to Node SQLite, keeping the real SQL,
// chunking, write and read operations and cleanup triggers.
const sqlite=new DatabaseSync(':memory:');
const db={
  run:sql=>sqlite.exec(sql), prepare:sql=>sqlite.prepare(sql),
  transaction:fn=>({immediate(){
    sqlite.exec('BEGIN IMMEDIATE');
    try {fn();sqlite.exec('COMMIT')} catch(e){sqlite.exec('ROLLBACK');throw e}
  }})
};
sqlite.exec('CREATE TABLE sdk_sessions(id INTEGER PRIMARY KEY,memory_session_id TEXT);'+
  'CREATE TABLE user_prompts(session_db_id INTEGER,prompt_number INTEGER);'+
  'CREATE TABLE session_summaries(memory_session_id TEXT,prompt_number INTEGER);');
api.createTranscriptSegmentsSchema(db);
for(const enabled of [false,true]){
  const settings={CLAUDE_MEM_TRANSCRIPT_ARCHIVE_ENABLED:'false',CLAUDE_MEM_TRANSCRIPT_SEGMENTS_ENABLED:String(enabled)};
  sqlite.exec("INSERT INTO sdk_sessions VALUES (1,'fixture')");
  for(const role of ['user','assistant']){
    const message='SYNTHETIC_'+role+'a'.repeat(2400);
    api.keepTurnTranscript(db,settings,{sessionDbId:1,promptNumber:1,role,text:message});
    assert.equal(api.getTranscriptText(db,1,1,role),enabled?message:'');
  }
  assert.equal(api.shouldObserveConversation(settings),enabled);
  assert.equal(api.getTranscriptChunks(db,1,1).length,enabled?4:0);
  sqlite.exec('DELETE FROM sdk_sessions WHERE id=1');
  assert.equal(api.getTranscriptChunks(db,1,1).length,0);
}
sqlite.close();
console.log('PASS SQLite: segments on stores both speakers and permits observer, off does neither. Session deletion clears segment rows.');
for(const cwd of ['/fixture/NVFlare','/fixture/NVFlare-copy',''])
  assert.equal(api.shouldTrackProject(cwd),true);
console.log('CONFIRMED stock filter with empty exclusions allows project, sibling and missing cwd.');
