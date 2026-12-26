import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import remarkDirective from 'remark-directive';
import remarkGfm from 'remark-gfm';
import remarkParse from 'remark-parse';
import { unified } from 'unified';
import { bookName, bookPagesScript, lift, plain, remarkFindBookPages, remarkMarkBookPages, resolveMarks } from './book-pages.mjs';
import pages from './book-pages.json' with { type: 'json' };

const DOCS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../src/content/docs');
const parser = unified().use(remarkParse).use(remarkGfm).use(remarkDirective);
const body = (markdown) => markdown.replace(/^---\n.*?\n---\n/s, '');

const marksIn = (node) => (node.type === 'bookPage' ? [node] : (node.children ?? []).flatMap(marksIn));

test('compares lines by letters and digits only', () => {
	assert.equal(plain('### ▶ [行動](/a/b/#c)：**說明** <!-- src-heading: h4 -->'), '#行動說明');
	assert.equal(plain('| 1–2 | 甲 |'), '12甲');
});

test('looks for each mark after the previous one', () => {
	const markdown = '開頭\n\n行動\n\n行動\n\n結尾';
	assert.deepEqual(resolveMarks([[1], [2, '行動', 2], [3, '結尾']], markdown).found, [[1, 0], [2, 4], [3, 6]]);
	assert.deepEqual(resolveMarks([[1], [2, '不見了']], markdown).missing, [[2, '不見了']]);
});

test('every mark still finds its line and is drawn once', async () => {
	const missing = [];
	for (const [key, marks] of Object.entries(pages)) {
		if (key === '_books') continue;
		const value = body(await fs.readFile(path.join(DOCS, `${key}.md`), 'utf8'));
		missing.push(...resolveMarks(marks, value).missing.map((mark) => `${key}：${mark.join(' ')}`));
		const file = { path: path.join(DOCS, `${key}.md`), value, data: {} };
		const root = parser.parse(value);
		remarkFindBookPages()(root, file);
		remarkMarkBookPages()(root, file);
		const drawn = marksIn(root).map((node) => node.data.hProperties);
		assert.deepEqual(drawn.map((mark) => Number(mark.dataPage)), file.data.bookPages, key);
		const ids = drawn.map((mark) => mark.id).filter(Boolean);
		assert.equal(new Set(ids).size, ids.length, key);
		assert.equal(ids.length, new Set(file.data.bookPages).size, key);
	}
	assert.deepEqual(missing, [], '內文改過，請執行 scripts/page_marks.py --write');
});

test('a page without marks stays as it is', () => {
	const file = { path: path.join(DOCS, 'no/such/page.md'), value: '甲', data: {} };
	const root = parser.parse('甲');
	remarkFindBookPages()(root, file);
	remarkMarkBookPages()(root, file);
	assert.deepEqual(root.children.map((node) => node.type), ['paragraph']);
});

test('a page that starts with an aside is marked above its frame', () => {
	const root = parser.parse('甲\n\n:::note[標題]\n![圖](a.png)\n\n乙\n\n丙\n:::\n');
	const aside = root.children[1];
	assert.equal(lift(root, aside.children[2]), aside);
	assert.equal(lift(root, aside.children[3]), aside.children[3]);
});

test('a page that starts with a picture beside the text is marked above both', () => {
	const value = '甲\n\n<div class="book-side tall">\n\n![高塔](a.png)\n\n</div>\n\n乙';
	const root = parser.parse(value);
	const picture = root.children[2];
	assert.equal(lift(root, picture), root.children[1]);
});

test('names the book when the site holds several', () => {
	const root = parser.parse('甲');
	root.children[0].bookPage = 3;
	remarkMarkBookPages()(root, { data: { bookPages: [3], bookName: '附冊' } });
	assert.equal(root.children[0].data.hProperties.dataBook, '附冊');
});

test('puts the mark inside list items and table rows', () => {
	const root = parser.parse('- 甲\n- 乙\n\n| 欄 |\n| --- |\n| 丙 |\n| 丁 |\n');
	root.children[0].children[1].bookPage = 7;
	root.children[1].children[2].bookPage = 8;
	remarkMarkBookPages()(root, { data: { bookPages: [7, 8] } });
	const [range, list, table] = root.children;
	assert.equal(range.data.hProperties.dataPages, '7–8');
	assert.equal(list.children[1].children[0].children[0].data.hProperties.dataPage, '7');
	assert.equal(table.children[2].children[0].children[0].data.hName, 'span');
});

test('the browser script is valid and stands alone', () => {
	assert.doesNotThrow(() => new Function(bookPagesScript));
	assert.doesNotMatch(bookPagesScript, /<\/script/);
});

test('names the book by the nearest folder, so a site with several books never says only 原書', () => {
	const books = { starter: '主持人手冊', 'starter/players': '玩家手冊', core: '《核心規則》第二版' };
	assert.equal(bookName('starter/players/rules', books), '《玩家手冊》');
	assert.equal(bookName('starter/shark-tank', books), '《主持人手冊》');
	assert.equal(bookName('bilingual/core/index', books), '《核心規則》第二版');
	assert.equal(bookName('starters/rules', books), undefined);
});
