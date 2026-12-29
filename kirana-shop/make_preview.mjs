// Puts createModel.js inside the preview page, so preview.html is one file that opens on its own.
import { readFileSync as read, writeFileSync as write } from 'node:fs';
const code = read('createModel.js', 'utf8').replace('export function createModel', 'function createModel');
write('preview.html', read('preview.src.html', 'utf8').replace('/*MODEL*/', () => code.trim()));
