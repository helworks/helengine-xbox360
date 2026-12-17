// Check the full evidence with the wiki tools and independently validate the redacted timeline.
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const [tools, baseDir, column = 'pause'] = process.argv.slice(2);
if (!['pause','frameStep'].includes(column)) throw Error('Unknown Xenia proof');
const wiki = name => import(pathToFileURL(path.join(tools, name)));
const { projectRunTimeline } = await wiki('proof-run.mjs');
const { validateProofArtifacts, validate } = await wiki('make-proof-timelines.mjs');
const { run, manifest, policy } = JSON.parse(fs.readFileSync(0, 'utf8'));
const timeline = projectRunTimeline(run, manifest);
const verdict = validateProofArtifacts({ manifest, timeline, column, platform: 'x360', baseDir, policy });
if (!verdict.fullApproval || verdict.errors.length) throw Error(JSON.stringify(verdict));
const player = structuredClone(timeline);
for (const key of ['runId','singleRun','timeBase','clipWindow','runTimeline','receipt','master','logs']) delete player[key];
for (const event of player.events) {
  delete event.sourceEventId;
  delete event.checkId;
}
const errors = validate(player, column, 'x360');
if (errors.length) throw Error(JSON.stringify(errors));
process.stdout.write(JSON.stringify({ timeline, player, verdict }));
