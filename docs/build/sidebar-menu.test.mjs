import assert from 'node:assert/strict';
import test from 'node:test';
import { contentId, neighbours, tidyMenu } from './sidebar-menu.mjs';

const link = (label) => ({ type: 'link', label, href: `/${label}/` });
const group = (label, ...entries) => ({ type: 'group', label, collapsed: false, entries });
const outline = (entries) => entries.map((entry) => (entry.type === 'group' ? [entry.label + (entry.collapsed ? '▸' : '▾'), outline(entry.entries)] : entry.label));

test('與群組同名的第一頁叫總覽，內層群組先收合', () => {
	const menu = [group('規則', group('戰鬥', link('戰鬥'), link('傷害')), link('休息'))];
	assert.deepEqual(outline(tidyMenu(menu)), [['規則▾', [['戰鬥▸', ['總覽', '傷害']], '休息']]]);
	assert.equal(menu[0].entries[0].entries[0].label, '戰鬥');
});

test('只有一頁的內層群組變成一條連結', () => {
	const [rules] = tidyMenu([group('規則', group('旅行', link('旅行規則')), link('休息'))]);
	assert.deepEqual(outline(rules.entries), ['旅行', '休息']);
	assert.equal(rules.entries[0].href, '/旅行規則/');
});

test('頁面很多時最上層也先收合，工具頁的連結不變', () => {
	const pages = Array.from({ length: 41 }, (_, index) => link(`第${index}頁`));
	const [rules, sheet] = tidyMenu([group('規則', ...pages), link('填寫角色卡')]);
	assert.equal(rules.collapsed, true);
	assert.equal(sheet.label, '填寫角色卡');
});

test('網站放在子路徑時，網址仍對得到內容頁', () => {
	assert.equal(contentId('/rules/combat/'), 'rules/combat');
	assert.equal(contentId('/repo/rules/combat/#p60', '/repo'), 'rules/combat');
	assert.equal(contentId('/repo/rules/%E6%88%B0%E9%AC%A5/', '/repo/'), 'rules/戰鬥');
	assert.equal(contentId('/repository/rules/', '/repo'), 'repository/rules');
});

test('上下頁照選單的順序，跨書時接到下一本的第一頁，不接到工具頁', () => {
	const current = (entry) => ({ ...entry, isCurrent: true });
	const isRule = (entry) => entry.label !== '角色卡';
	const book = group('第二冊', link('開場'), group('附錄', link('地圖')));
	const last = neighbours([group('第一冊', link('規則'), current(link('索引'))), book, link('角色卡')], isRule);
	assert.deepEqual([last.prev.label, last.next.label], ['規則', '開場']);
	const end = neighbours([group('第二冊', link('開場'), group('附錄', current(link('地圖')))), link('角色卡')], isRule);
	assert.deepEqual([end.prev.label, end.next], ['開場', undefined]);
	assert.equal(neighbours([book, current(link('角色卡'))], isRule), undefined);
});
