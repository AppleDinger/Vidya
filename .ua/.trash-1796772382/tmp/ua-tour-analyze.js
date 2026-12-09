const fs = require('fs');

function main() {
  const args = process.argv.slice(2);
  if (args.length < 2) {
    console.error('Usage: node ua-tour-analyze.js <input.json> <output.json>');
    process.exit(1);
  }

  const [inputPath, outputPath] = args;
  let data;
  try {
    data = JSON.parse(fs.readFileSync(inputPath, 'utf8'));
  } catch (err) {
    console.error('Failed to read or parse input JSON:', err.message);
    process.exit(1);
  }

  const nodes = Array.isArray(data.nodes) ? data.nodes : [];
  const edges = Array.isArray(data.edges) ? data.edges : [];
  const layers = Array.isArray(data.layers) ? data.layers : [];

  const nodeMap = new Map();
  const nodeSummaryIndex = {};
  for (const n of nodes) {
    nodeMap.set(n.id, n);
    nodeSummaryIndex[n.id] = {
      name: n.name || n.id,
      type: n.type || 'unknown',
      summary: n.summary || ''
    };
  }

  // Filter edges to those connecting known nodes (excluding self-loops) for graph metrics
  const fileEdges = edges.filter(
    (e) => e.source && e.target && e.source !== e.target && nodeMap.has(e.source) && nodeMap.has(e.target)
  );

  // A. Fan-In & B. Fan-Out
  const fanInMap = new Map();
  const fanOutMap = new Map();
  for (const n of nodes) {
    fanInMap.set(n.id, new Set());
    fanOutMap.set(n.id, new Set());
  }

  for (const e of fileEdges) {
    fanInMap.get(e.target).add(e.source);
    fanOutMap.get(e.source).add(e.target);
  }

  const fanInRanking = nodes
    .map((n) => ({
      id: n.id,
      fanIn: fanInMap.get(n.id).size,
      name: n.name || n.id
    }))
    .sort((a, b) => b.fanIn - a.fanIn || a.id.localeCompare(b.id))
    .slice(0, 20);

  const fanOutRanking = nodes
    .map((n) => ({
      id: n.id,
      fanOut: fanOutMap.get(n.id).size,
      name: n.name || n.id
    }))
    .sort((a, b) => b.fanOut - a.fanOut || a.id.localeCompare(b.id))
    .slice(0, 20);

  // Thresholds for Entry Point Candidates
  const fanOutCounts = nodes.map((n) => fanOutMap.get(n.id).size).sort((a, b) => a - b);
  const fanInCounts = nodes.map((n) => fanInMap.get(n.id).size).sort((a, b) => a - b);
  const top10FanOutThreshold = fanOutCounts[Math.max(0, Math.floor(fanOutCounts.length * 0.9) - 1)] || 0;
  const bottom25FanInThreshold = fanInCounts[Math.min(fanInCounts.length - 1, Math.floor(fanInCounts.length * 0.25))] || 0;

  const entryFilenames = new Set([
    'index.ts', 'index.js', 'main.ts', 'main.js', 'app.ts', 'app.js',
    'server.ts', 'server.js', 'mod.rs', 'main.go', 'main.py', 'main.rs',
    'manage.py', 'app.py', 'wsgi.py', 'asgi.py', 'run.py', '__main__.py',
    'Application.java', 'Main.java', 'Program.cs', 'config.ru', 'index.php',
    'App.swift', 'Application.kt', 'main.cpp', 'main.c'
  ]);

  // C. Entry Point Candidates
  const entryCandidates = [];
  for (const n of nodes) {
    let score = 0;
    const fp = (n.filePath || n.name || '').replace(/\\/g, '/');
    const depth = fp.split('/').filter(Boolean).length - 1;
    const fanOut = fanOutMap.get(n.id).size;
    const fanIn = fanInMap.get(n.id).size;

    if (n.type === 'document') {
      if (fp === 'README.md') score += 5;
      else if (depth === 0 && fp.endsWith('.md')) score += 2;
    } else if (n.type === 'file') {
      if (entryFilenames.has(n.name)) score += 3;
      if (depth <= 1) score += 1;
      if (fanOut > 0 && fanOut >= top10FanOutThreshold) score += 1;
      if (fanIn <= bottom25FanInThreshold) score += 1;
    }

    if (score > 0) {
      entryCandidates.push({
        id: n.id,
        score,
        name: n.name || n.id,
        type: n.type,
        summary: n.summary || ''
      });
    }
  }

  entryCandidates.sort((a, b) => b.score - a.score || a.id.localeCompare(b.id));
  const entryPointCandidates = entryCandidates.slice(0, 5).map(({ type, ...rest }) => rest);

  // D. Dependency Chains (BFS from top code entry point)
  const topCodeEntry = entryCandidates.find((c) => c.type === 'file') || nodes.find((n) => n.type === 'file');
  const bfsAdj = new Map();
  for (const n of nodes) bfsAdj.set(n.id, []);
  for (const e of fileEdges) {
    if (e.type === 'imports' || e.type === 'calls') {
      bfsAdj.get(e.source).push(e.target);
    }
  }

  const bfsOrder = [];
  const depthMap = {};
  const byDepth = {};
  if (topCodeEntry) {
    const queue = [[topCodeEntry.id, 0]];
    const visited = new Set([topCodeEntry.id]);
    while (queue.length > 0) {
      const [curr, d] = queue.shift();
      bfsOrder.push(curr);
      depthMap[curr] = d;
      const dKey = String(d);
      if (!byDepth[dKey]) byDepth[dKey] = [];
      byDepth[dKey].push(curr);

      const neighbors = bfsAdj.get(curr) || [];
      for (const next of neighbors) {
        if (!visited.has(next)) {
          visited.add(next);
          queue.push([next, d + 1]);
        }
      }
    }
  }

  // E. Non-Code File Inventory
  const nonCodeFiles = {
    documentation: [],
    infrastructure: [],
    data: [],
    config: []
  };
  for (const n of nodes) {
    const item = { id: n.id, name: n.name || n.id, summary: n.summary || '' };
    if (n.type === 'document') nonCodeFiles.documentation.push(item);
    else if (n.type === 'service' || n.type === 'pipeline' || n.type === 'resource') nonCodeFiles.infrastructure.push(item);
    else if (n.type === 'table' || n.type === 'schema' || n.type === 'endpoint') nonCodeFiles.data.push(item);
    else if (n.type === 'config') nonCodeFiles.config.push(item);
  }

  // F. Tightly Coupled Clusters
  const edgePairTypes = new Map();
  for (const e of fileEdges) {
    if (e.type === 'imports' || e.type === 'calls') {
      const key = `${e.source}->${e.target}`;
      if (!edgePairTypes.has(key)) edgePairTypes.set(key, new Set());
      edgePairTypes.get(key).add(e.type);
    }
  }

  const bidirPairs = [];
  const seenPairs = new Set();
  for (const e of fileEdges) {
    if (e.type === 'imports' || e.type === 'calls') {
      const revKey = `${e.target}->${e.source}`;
      if (edgePairTypes.has(revKey) && edgePairTypes.get(revKey).has(e.type)) {
        const pair = [e.source, e.target].sort();
        const pairKey = pair.join('|');
        if (!seenPairs.has(pairKey)) {
          seenPairs.add(pairKey);
          bidirPairs.push(pair);
        }
      }
    }
  }

  // Build undirected adjacency for cluster expansion
  const undirAdj = new Map();
  for (const n of nodes) undirAdj.set(n.id, new Set());
  for (const e of fileEdges) {
    undirAdj.get(e.source).add(e.target);
    undirAdj.get(e.target).add(e.source);
  }

  const clusters = [];
  const usedClusterKeys = new Set();
  for (const pair of bidirPairs) {
    const clusterSet = new Set(pair);
    let added = true;
    while (added && clusterSet.size < 5) {
      added = false;
      for (const n of nodes) {
        if (clusterSet.has(n.id)) continue;
        let connCount = 0;
        for (const member of clusterSet) {
          if (undirAdj.get(n.id).has(member)) connCount++;
        }
        if (connCount >= 2) {
          clusterSet.add(n.id);
          added = true;
          if (clusterSet.size >= 5) break;
        }
      }
    }
    const sortedNodes = Array.from(clusterSet).sort();
    const cKey = sortedNodes.join('|');
    if (!usedClusterKeys.has(cKey)) {
      usedClusterKeys.add(cKey);
      let edgeCount = 0;
      for (const e of fileEdges) {
        if (clusterSet.has(e.source) && clusterSet.has(e.target)) edgeCount++;
      }
      clusters.push({ nodes: sortedNodes, edgeCount });
    }
  }
  clusters.sort((a, b) => b.edgeCount - a.edgeCount);

  const output = {
    scriptCompleted: true,
    entryPointCandidates,
    fanInRanking,
    fanOutRanking,
    bfsTraversal: {
      startNode: topCodeEntry ? topCodeEntry.id : null,
      order: bfsOrder,
      depthMap,
      byDepth
    },
    nonCodeFiles,
    clusters: clusters.slice(0, 10),
    layers: {
      count: layers.length,
      list: layers
    },
    nodeSummaryIndex,
    totalNodes: nodes.length,
    totalEdges: edges.length
  };

  fs.writeFileSync(outputPath, JSON.stringify(output, null, 2), 'utf8');
  console.log(`Analysis complete: ${nodes.length} nodes, ${edges.length} edges, ${fileEdges.length} file-level edges.`);
}

main();
