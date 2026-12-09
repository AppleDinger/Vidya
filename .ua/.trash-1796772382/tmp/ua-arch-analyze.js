const fs = require('fs');
const path = require('path');

function main() {
  const args = process.argv.slice(2);
  if (args.length < 2) {
    console.error('Usage: node ua-arch-analyze.js <input.json> <output.json>');
    process.exit(1);
  }

  const [inputPath, outputPath] = args;
  let data;
  try {
    data = JSON.parse(fs.readFileSync(inputPath, 'utf8'));
  } catch (err) {
    console.error(`Failed to read input JSON: ${err.message}`);
    process.exit(1);
  }

  const fileNodes = data.fileNodes || [];
  const importEdges = data.importEdges || [];
  const allEdges = data.allEdges || [];

  const nodeMap = new Map();
  for (const n of fileNodes) {
    nodeMap.set(n.id, n);
  }

  // A. Directory Grouping
  const paths = fileNodes.map(n => (n.filePath || '').replace(/\\/g, '/'));
  let commonPrefix = '';
  if (paths.length > 0) {
    const splitPaths = paths.map(p => p.split('/'));
    const minLen = Math.min(...splitPaths.map(sp => sp.length));
    const commonParts = [];
    for (let i = 0; i < minLen - 1; i++) {
      const seg = splitPaths[0][i];
      if (splitPaths.every(sp => sp[i] === seg)) {
        commonParts.push(seg);
      } else {
        break;
      }
    }
    if (commonParts.length > 0) {
      commonPrefix = commonParts.join('/') + '/';
    }
  }

  const directoryGroups = {};
  const nodeToGroup = new Map();
  for (const n of fileNodes) {
    const p = (n.filePath || '').replace(/\\/g, '/');
    const rel = commonPrefix ? p.slice(commonPrefix.length) : p;
    const parts = rel.split('/');
    const group = parts.length > 1 ? parts[0] : 'root';
    if (!directoryGroups[group]) directoryGroups[group] = [];
    directoryGroups[group].push(n.id);
    nodeToGroup.set(n.id, group);
  }

  // B. Node Type Grouping
  const nodeTypeGroups = {};
  const nodeTypeCounts = {};
  for (const n of fileNodes) {
    const t = n.type || 'unknown';
    if (!nodeTypeGroups[t]) nodeTypeGroups[t] = [];
    nodeTypeGroups[t].push(n.id);
    nodeTypeCounts[t] = (nodeTypeCounts[t] || 0) + 1;
  }

  // C. Import Adjacency Matrix
  const fileFanIn = {};
  const fileFanOut = {};
  for (const n of fileNodes) {
    fileFanIn[n.id] = 0;
    fileFanOut[n.id] = 0;
  }
  const interGroupMap = new Map();
  const groupInternalEdges = {};
  const groupTotalEdges = {};
  for (const g of Object.keys(directoryGroups)) {
    groupInternalEdges[g] = 0;
    groupTotalEdges[g] = 0;
  }

  for (const e of importEdges) {
    if (fileFanOut[e.source] !== undefined) fileFanOut[e.source]++;
    if (fileFanIn[e.target] !== undefined) fileFanIn[e.target]++;
    const gFrom = nodeToGroup.get(e.source);
    const gTo = nodeToGroup.get(e.target);
    if (gFrom && gTo) {
      if (gFrom === gTo) {
        groupInternalEdges[gFrom]++;
        groupTotalEdges[gFrom]++;
      } else {
        const key = `${gFrom}|||${gTo}`;
        interGroupMap.set(key, (interGroupMap.get(key) || 0) + 1);
        groupTotalEdges[gFrom]++;
        groupTotalEdges[gTo]++;
      }
    }
  }

  // D. Cross-Category Dependency Analysis
  const crossCategoryMap = new Map();
  for (const e of allEdges) {
    const src = nodeMap.get(e.source);
    const tgt = nodeMap.get(e.target);
    if (!src || !tgt) continue;
    const fromType = src.type;
    const toType = tgt.type;
    if (fromType !== toType || e.type !== 'imports') {
      const key = `${fromType}|||${toType}|||${e.type}`;
      crossCategoryMap.set(key, (crossCategoryMap.get(key) || 0) + 1);
    }
  }
  const crossCategoryEdges = [];
  for (const [key, count] of crossCategoryMap.entries()) {
    const [fromType, toType, edgeType] = key.split('|||');
    crossCategoryEdges.push({ fromType, toType, edgeType, count });
  }

  // E. Inter-Group Import Frequency
  const interGroupImports = [];
  for (const [key, count] of interGroupMap.entries()) {
    const [from, to] = key.split('|||');
    interGroupImports.push({ from, to, count });
  }

  // F. Intra-Group Import Density
  const intraGroupDensity = {};
  for (const g of Object.keys(directoryGroups)) {
    const internal = groupInternalEdges[g];
    const total = groupTotalEdges[g];
    intraGroupDensity[g] = {
      internalEdges: internal,
      totalEdges: total,
      density: total > 0 ? Number((internal / total).toFixed(2)) : 0
    };
  }

  // G. Directory Pattern Matching
  const dirPatterns = {
    routes: 'api', api: 'api', controllers: 'api', endpoints: 'api', handlers: 'api',
    services: 'service', core: 'service', lib: 'service', domain: 'service', logic: 'service',
    models: 'data', db: 'data', data: 'data', persistence: 'data', repository: 'data', entities: 'data',
    components: 'ui', views: 'ui', pages: 'ui', ui: 'ui', layouts: 'ui', screens: 'ui',
    middleware: 'middleware', plugins: 'middleware', interceptors: 'middleware', guards: 'middleware',
    utils: 'utility', helpers: 'utility', common: 'utility', shared: 'utility', tools: 'utility',
    config: 'config', constants: 'config', env: 'config', settings: 'config',
    __tests__: 'test', test: 'test', tests: 'test', spec: 'test', specs: 'test',
    types: 'types', interfaces: 'types', schemas: 'types', contracts: 'types', dtos: 'types',
    docs: 'documentation', documentation: 'documentation', wiki: 'documentation',
    deploy: 'infrastructure', deployment: 'infrastructure', infra: 'infrastructure', infrastructure: 'infrastructure',
    '.github': 'ci-cd', '.gitlab': 'ci-cd', '.circleci': 'ci-cd'
  };
  const patternMatches = {};
  for (const g of Object.keys(directoryGroups)) {
    if (dirPatterns[g]) {
      patternMatches[g] = dirPatterns[g];
    }
  }

  // H. Deployment Topology Detection
  const infraFiles = [];
  let hasDockerfile = false, hasCompose = false, hasK8s = false, hasTerraform = false, hasCI = false;
  for (const n of fileNodes) {
    const p = (n.filePath || '').replace(/\\/g, '/');
    if (/Dockerfile/i.test(p)) { hasDockerfile = true; infraFiles.push(p); }
    else if (/docker-compose/i.test(p)) { hasCompose = true; infraFiles.push(p); }
    else if (/k8s|kubernetes|helm/i.test(p)) { hasK8s = true; infraFiles.push(p); }
    else if (/\.tf$|\.tfvars$/i.test(p)) { hasTerraform = true; infraFiles.push(p); }
    else if (/^\.github\/workflows\/|\.gitlab-ci|Jenkinsfile/i.test(p)) { hasCI = true; infraFiles.push(p); }
  }

  // I. Data Pipeline Detection
  const dataPipeline = {
    schemaFiles: [],
    migrationFiles: [],
    dataModelFiles: [],
    apiHandlerFiles: []
  };
  for (const n of fileNodes) {
    const p = (n.filePath || '').replace(/\\/g, '/');
    if (/\.(sql|graphql|gql|proto)$/i.test(p)) dataPipeline.schemaFiles.push(p);
    if (/migrations\//i.test(p)) dataPipeline.migrationFiles.push(p);
  }

  // J. Documentation Coverage
  const docGroups = new Set();
  for (const n of fileNodes) {
    if (n.type === 'document' || /\.md$/i.test(n.filePath || '')) {
      docGroups.add(nodeToGroup.get(n.id));
    }
  }
  const allGroups = Object.keys(directoryGroups);
  const undocumentedGroups = allGroups.filter(g => !docGroups.has(g));
  const docCoverage = {
    groupsWithDocs: docGroups.size,
    totalGroups: allGroups.length,
    coverageRatio: allGroups.length > 0 ? Number((docGroups.size / allGroups.length).toFixed(2)) : 0,
    undocumentedGroups
  };

  // K. Dependency Direction
  const dependencyDirection = [];
  const pairChecked = new Set();
  for (const { from, to, count } of interGroupImports) {
    const pairKey = [from, to].sort().join('|||');
    if (pairChecked.has(pairKey)) continue;
    pairChecked.add(pairKey);
    const reverse = interGroupImports.find(x => x.from === to && x.to === from);
    const revCount = reverse ? reverse.count : 0;
    if (count > revCount) {
      dependencyDirection.push({ dependent: from, dependsOn: to });
    } else if (revCount > count) {
      dependencyDirection.push({ dependent: to, dependsOn: from });
    }
  }

  const filesPerGroup = {};
  for (const [g, ids] of Object.entries(directoryGroups)) {
    filesPerGroup[g] = ids.length;
  }

  const results = {
    scriptCompleted: true,
    directoryGroups,
    nodeTypeGroups,
    crossCategoryEdges,
    interGroupImports,
    intraGroupDensity,
    patternMatches,
    deploymentTopology: {
      hasDockerfile,
      hasCompose,
      hasK8s,
      hasTerraform,
      hasCI,
      infraFiles
    },
    dataPipeline,
    docCoverage,
    dependencyDirection,
    fileStats: {
      totalFileNodes: fileNodes.length,
      filesPerGroup,
      nodeTypeCounts
    },
    fileFanIn,
    fileFanOut
  };

  fs.mkdirSync(path.dirname(outputPath), { recursive: true });
  fs.writeFileSync(outputPath, JSON.stringify(results, null, 2), 'utf8');
}

main();
