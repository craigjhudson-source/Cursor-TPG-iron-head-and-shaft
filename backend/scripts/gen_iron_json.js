const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..', '..');
const code = fs.readFileSync(
  path.join(root, 'frontend', 'src', 'data', 'ironHeadMatrix.js'),
  'utf8'
);
const start = code.indexOf('[');
const end = code.lastIndexOf('];') + 1;
const arrayStr = code.slice(start, end);
const arr = Function('return ' + arrayStr)();
if (!Array.isArray(arr)) throw new Error('Expected array');
const outPath = path.join(__dirname, '..', 'app', 'data', 'iron_head_matrix.json');
fs.writeFileSync(outPath, JSON.stringify(arr, null, 2), 'utf8');
console.log('Wrote', arr.length, 'entries to', outPath);
