// Old addresses of pages that were moved, renamed or merged, last step of the build.
//
// redirects.json, written by scripts/page_moves.py, says where each one went: { "/old/": "/new/#heading" }, without
// the base path. Every old address gets a small page that leads on to the new one. It works on any host, and a link
// to a printed page (/old/#p60) keeps its #p60. The page carries the title and description of the new one for link previews.
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { rebaseUrl } from './rebase-urls.mjs';
import { previewPage } from './social-preview.mjs';

const docs = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const fileOf = (dist, route) => path.join(dist, decodeURI(route), 'index.html');
const exists = (file) => fs.access(file).then(() => true, () => false);

/** The page at an old address. `html` is the page it leads to. */
export function redirectPage(html, target) {
	const address = encodeURI(decodeURI(target));
	const go = `<script>location.replace(${JSON.stringify(address)}${target.includes('#') ? '' : ' + location.hash'})</script>`;
	const plain = `<noscript><meta http-equiv="refresh" content="0;url=${address}"></noscript>`;
	return previewPage(html).replace('</head>', () => `${go}${plain}</head>`).replace('<body>', () => `<body><a href="${address}">這一頁已搬到新的網址</a>`);
}

export async function writeRedirects(dist, redirects, base = '') {
	const problems = [];
	let count = 0;
	for (const [from, to] of Object.entries(redirects)) {
		const [route] = to.split('#');
		const [old, page] = [fileOf(dist, from), fileOf(dist, route)];
		if (await exists(old)) problems.push(`${from}：這個網址現在有頁面，未轉址`);
		else if (!(await exists(page))) problems.push(`${from}：找不到新的頁面 ${to}`);
		else {
			await fs.mkdir(path.dirname(old), { recursive: true });
			await fs.writeFile(old, redirectPage(await fs.readFile(page, 'utf8'), rebaseUrl(to, base)), 'utf8');
			// The password page of middleware.ts shows link previews from dist/_preview/ (see social-preview.mjs).
			const [copy, preview] = [from, route].map((address) => fileOf(path.join(dist, '_preview'), address));
			if (await exists(preview)) {
				await fs.mkdir(path.dirname(copy), { recursive: true });
				await fs.copyFile(preview, copy);
			}
			count++;
		}
	}
	return { count, problems };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
	const config = await fs.readFile(path.join(docs, 'astro.config.mjs'), 'utf8');
	const base = config.match(/^\s*base:\s*['"]([^'"]+)['"],?\s*$/m)?.[1];
	const redirects = JSON.parse(await fs.readFile(path.join(docs, 'build/redirects.json'), 'utf8'));
	const { count, problems } = await writeRedirects(path.join(docs, 'dist'), redirects, base);
	for (const problem of problems) console.warn(`[redirects] ${problem}，請執行 scripts/page_moves.py`);
	console.log(`[redirects] ${count} 個舊網址轉到新的頁面`);
}
