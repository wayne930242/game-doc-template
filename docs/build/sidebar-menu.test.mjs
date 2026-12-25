import assert from 'node:assert/strict';
import test from 'node:test';
import { contentId, tidyMenu } from './sidebar-menu.mjs';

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
