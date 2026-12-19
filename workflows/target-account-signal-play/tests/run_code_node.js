// Runs the JavaScript of one n8n Code node outside n8n, with a small stand-in for the helpers the code uses.
// Reads one JSON object from stdin: { code, mode, items, nodes, now } and prints the node's output as JSON.
//   items: the node's input items, each { json: ... }
//   nodes: what earlier nodes returned, by node name: { "<name>": [json, json, ...] }
//   now:   the time Date.now() should report, as an ISO string
const chunks = [];
process.stdin.on('data', (c) => chunks.push(c));
process.stdin.on('end', () => {
  const { code, mode, items, nodes, now } = JSON.parse(Buffer.concat(chunks).toString('utf8'));
  if (now) Date.now = () => new Date(now).getTime();
  const run = new Function('$input', '$json', '$', code);
  const ref = (index) => (name) => {
    if (!(name in nodes)) throw new Error('no data for node: ' + name);
    return {
      item: { json: nodes[name][index] },
      itemMatching: (i) => ({ json: nodes[name][i] }),
    };
  };
  let out;
  if (mode === 'runOnceForEachItem') {
    out = items.map((item, index) => run({ item }, item.json, ref(index)));
  } else {
    out = run({ all: () => items }, items[0] ? items[0].json : {}, ref(0));
  }
  process.stdout.write(JSON.stringify(out));
});
