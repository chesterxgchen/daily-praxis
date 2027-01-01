// Exercise selected pure functions from the reviewed source without starting a memory service.
// Run from the extracted source directory. See README.md for the exact archive and checksum.
import { readFileSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const file = name => readFileSync('src/' + name + '.ts', 'utf8');
function part(name, begin, end) {
  const src = file(name), start = src.indexOf(begin), stop = src.indexOf(end, start + 1);
  if (start < 0 || stop <= start) throw Error('Unexpected source in ' + name);
  return src.slice(start, stop);
}
export const hooks = await import(pathToFileURL(resolve('src/shared/hook-constants.ts')));
// Keep only the functions under test. Replace unrelated configuration, logging and
// zod's two-value role validator so the fixture needs neither Bun nor a user profile.
const sources = [
  file('shared/observer-capture'),
  part('shared/archived-turn','interface ArchiveSettings','// Shared'),
  part('cli/deliverables-capture','export function isDeliverablesCaptureEnabled','/** The kind'),
  file('shared/text-truncation'),
  file('shared/conversation-observation-types').split('\n').slice(1).join('\n'),
  part('sdk/conversation-observer','export interface ConversationExchange','/**\n * The reply'),
  part('services/worker/conversation-observation','export function shouldObserveConversation','/** For tests'),
  file('services/worker/transcript-capture').split('export interface TranscriptCaptureSettings')[1]
    .replace(/^.*?\n\}/s,''),
  file('services/sqlite/transcript-segments').split('export const TRANSCRIPT_ROLES')[1]
    .replace(/^.*?\nexport type TranscriptRole[^\n]+/s,''),
  file('shared/expand-home'),
  part('utils/project-filter','function normalizePath','/**\n * isProjectExcluded for a path'),
  part('shared/should-track-project','const PLUGINS_DIR_NAME','/** Live broadcast'),
];
const environment = `
import {relative,isAbsolute,normalize,sep,basename} from 'node:path';
import {realpathSync} from 'node:fs';
const CLAUDE_CONFIG_DIR='/fixture/config', MARKETPLACE_ROOT='/fixture/market',
      OBSERVER_SESSIONS_DIR='/fixture/observer';
function loadFromFileOnce(){ return {CLAUDE_MEM_EXCLUDED_PROJECTS:''}; }
const logger={warn(){throw Error('Unexpected warning in isolated check')}};
const TRANSCRIPT_ROLES=['user','assistant'];
const TranscriptRoleSchema={parse(x){if(!TRANSCRIPT_ROLES.includes(x))throw Error('speaker');return x}};
function appendArchivedEvents(){throw Error('Unexpected archive write')}
`;
const code=stripTypeScriptTypes([environment,...sources].join('\n'));
export const api=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));

// A fixed synthetic exchange only. No access to a live transcript or profile.
if(process.argv[2]==='prompt'){
  const exchange=JSON.parse(readFileSync(0,'utf8'));
  process.stdout.write(api.buildConversationObservationPrompt(exchange,{observation_concepts:[]},true));
}
