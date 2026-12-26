import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { writeRedirects } from './redirects.mjs';

const PAGE = '<!DOCTYPE html><html><head><title>傷害 | 測試</title><meta name="description" content="傷害規則"></head><body><p>內文</p></body></html>';

async function site(...routes) {
	const dist = await fs.mkdtemp(path.join(os.tmpdir(), 'redirects-'));
	for (const route of routes) {
		await fs.mkdir(path.join(dist, route), { recursive: true });
		await fs.writeFile(path.join(dist, route, 'index.html'), PAGE);
	}
	return dist;
}

test('an old address leads to the new page under the base path and shows none of its text', async () => {
	const dist = await site('rules/damage', '_preview/rules/damage');
	const redirects = { '/combat/damage/': '/rules/damage/', '/combat/wounds/': '/rules/damage/#傷口' };
	assert.deepEqual(await writeRedirects(dist, redirects, '/books/x'), { count: 2, problems: [] });
	const moved = await fs.readFile(path.join(dist, 'combat/damage/index.html'), 'utf8');
	assert.ok(moved.includes('location.replace("/books/x/rules/damage/" + location.hash)'));
	assert.ok(moved.includes('<title>傷害 | 測試</title>') && moved.includes('noindex') && !moved.includes('內文'));
	const merged = await fs.readFile(path.join(dist, 'combat/wounds/index.html'), 'utf8');
	assert.ok(merged.includes('location.replace("/books/x/rules/damage/#%E5%82%B7%E5%8F%A3")'));
	assert.ok(merged.includes('href="/books/x/rules/damage/#%E5%82%B7%E5%8F%A3"'));
	await fs.access(path.join(dist, '_preview/combat/wounds/index.html'));
});

test('a page that exists again is kept, and a missing target is reported', async () => {
	const dist = await site('rules/damage');
	const { count, problems } = await writeRedirects(dist, { '/rules/damage/': '/rules/', '/a/': '/none/' });
	assert.equal(count, 0);
	assert.equal(problems.length, 2);
	assert.equal(await fs.readFile(path.join(dist, 'rules/damage/index.html'), 'utf8'), PAGE);
});
