// Link previews, after Astro has built the site.
//
// 1. With docs/public/og-image.(jpg|png|webp) and a known site address, every page names it as its og:image.
// 2. With SITE_PASSWORD set, each page gets a copy under dist/_preview/ that holds its title, description
//    and preview picture only. middleware.ts shows that copy to social crawlers instead of the page.
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const docs = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const IMAGES = ['og-image.jpg', 'og-image.png', 'og-image.webp'];

/** Address of the site: `site` in astro.config.mjs, or else the domain Vercel gives the project. */
export function siteOrigin(config, env) {
	const site = config.match(/^\s*site:\s*['"]([^'"]+)['"],?\s*$/m)?.[1];
	const domain = env.VERCEL_PROJECT_PRODUCTION_URL || env.VERCEL_URL;
	return site?.replace(/\/+$/, '') || (domain ? `https://${domain}` : '');
}

export function addImage(html, url) {
	if (!url || /<meta[^>]*\bproperty="og:image"/.test(html)) return html;
	return html.replace('</head>', () => `<meta property="og:image" content="${url}"></head>`);
}

/** Only the tags a link preview needs. Nothing of the body gets in. */
export function previewPage(html) {
	const head = html.slice(0, html.indexOf('</head>'));
	const tags = [
		...(head.match(/<title>[^<]*<\/title>/) ?? []),
		...(head.match(/<meta\b[^>]*\b(?:name|property)="(?:description|og:[^"]*|twitter:[^"]*)"[^>]*>/g) ?? []),
	];
	return `<!DOCTYPE html><html lang="zh-TW"><head><meta charset="utf-8"><meta name="robots" content="noindex">${tags.join('')}</head><body></body></html>\n`;
}

async function* pages(dir) {
	for (const entry of await fs.readdir(dir, { withFileTypes: true })) {
		const full = path.join(dir, entry.name);
		if (entry.isDirectory()) yield* pages(full);
		else if (entry.name === 'index.html') yield full;
	}
}

export async function buildPreviews(dist, { origin, base = '', password = false }) {
	const names = await fs.readdir(dist);
	const image = IMAGES.find((name) => names.includes(name));
	const url = origin && image ? `${origin}${base.replace(/\/+$/, '')}/${image}` : '';
	await fs.rm(path.join(dist, '_preview'), { recursive: true, force: true });
	const files = [];
	for await (const file of pages(dist)) files.push(file);
	let count = 0;
	for (const file of files) {
		const before = await fs.readFile(file, 'utf8');
		const html = addImage(before, url);
		if (html !== before) await fs.writeFile(file, html, 'utf8');
		if (!password) continue;
		const copy = path.join(dist, '_preview', path.relative(dist, file));
		await fs.mkdir(path.dirname(copy), { recursive: true });
		await fs.writeFile(copy, previewPage(html), 'utf8');
		count++;
	}
	return { image: url, count };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
	const config = await fs.readFile(path.join(docs, 'astro.config.mjs'), 'utf8');
	const base = config.match(/^\s*base:\s*['"]([^'"]+)['"],?\s*$/m)?.[1];
	const { image, count } = await buildPreviews(path.join(docs, 'dist'), {
		origin: siteOrigin(config, process.env),
		base,
		password: Boolean(process.env.SITE_PASSWORD),
	});
	console.log(`[preview] 預覽圖：${image || '無'}；密碼保護用的預覽頁：${count} 頁`);
}
