import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { buildPreviews, siteOrigin } from './social-preview.mjs';

const PAGE = '<!DOCTYPE html><html><head><title>戰鬥 | 測試</title><meta name="description" content="戰鬥規則"/><meta property="og:title" content="戰鬥"/><link rel="stylesheet" href="/_astro/a.css"></head><body><p>祕密內文</p></body></html>';

async function site() {
	const dist = await fs.mkdtemp(path.join(os.tmpdir(), 'preview-'));
	await fs.mkdir(path.join(dist, 'rules/combat'), { recursive: true });
	await fs.writeFile(path.join(dist, 'rules/combat/index.html'), PAGE);
	await fs.writeFile(path.join(dist, 'og-image.jpg'), 'x');
	return dist;
}

test('a locked site gets previews with title, description and picture, and no text', async () => {
	const dist = await site();
	const options = { origin: 'https://book.example', password: true };
	await buildPreviews(dist, options);
	assert.equal((await buildPreviews(dist, options)).count, 1); // a second run does not preview the previews
	const preview = await fs.readFile(path.join(dist, '_preview/rules/combat/index.html'), 'utf8');
	for (const part of ['戰鬥 | 測試', '戰鬥規則', 'og:title', 'https://book.example/og-image.jpg']) assert.ok(preview.includes(part), part);
	assert.ok(!preview.includes('祕密內文') && !preview.includes('_astro'));
});

test('an open site gets the picture and no preview pages', async () => {
	const dist = await site();
	await buildPreviews(dist, { origin: 'https://book.example', base: '/books/x/' });
	assert.match(await fs.readFile(path.join(dist, 'rules/combat/index.html'), 'utf8'), /og:image" content="https:\/\/book\.example\/books\/x\/og-image\.jpg"/);
	await assert.rejects(fs.access(path.join(dist, '_preview')));
});

test('the address comes from the config first, then from Vercel', () => {
	const env = { VERCEL_PROJECT_PRODUCTION_URL: 'book.vercel.app' };
	assert.equal(siteOrigin("\tsite: 'https://books.example/',\n", env), 'https://books.example');
	assert.equal(siteOrigin('', env), 'https://book.vercel.app');
	assert.equal(siteOrigin('', {}), '');
});
