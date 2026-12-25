import assert from 'node:assert/strict';
import test from 'node:test';
import { bookImagesScript } from './book-images.mjs';

function run(images, history = { state: null }) {
	const link = () => ({
		attributes: {}, children: [], on: {},
		setAttribute(name, value) { this.attributes[name] = value; },
		append(node) { this.children.push(node); },
		addEventListener(name, listener) { this.on[name] = listener; },
	});
	new Function('document', 'history', bookImagesScript)({ readyState: 'complete', querySelectorAll: () => images, createElement: link }, history);
}

const image = (width, inside = null) => ({
	src: '/_astro/map.webp', alt: '城鎮地圖',
	getAttribute: () => width,
	closest: () => inside,
	replaceWith(node) { this.link = node; },
});

test('大圖可以點開，不另開分頁', () => {
	const map = image('900');
	run([map]);
	assert.equal(map.link.href, '/_astro/map.webp');
	assert.equal(map.link.target, undefined);
	assert.equal(map.link.className, 'book-image');
	assert.equal(map.link.attributes['aria-label'], '放大圖片：城鎮地圖');
	assert.deepEqual(map.link.children, [map]);
});

test('按著 Ctrl 點仍交給瀏覽器另開分頁', () => {
	const map = image('900');
	run([map]);
	let stopped = false;
	map.link.on.click({ ctrlKey: true, preventDefault: () => (stopped = true) });
	assert.equal(stopped, false);
});

test('圖片下方的斜體圖說會跟著放大', () => {
	const map = image('900');
	const em = { tagName: 'EM', textContent: '北方全圖' };
	const caption = { tagName: 'P', children: [em], firstElementChild: em, textContent: '北方全圖' };
	map.closest = (selector) => (selector === 'p' ? { nextElementSibling: caption, querySelectorAll: () => [map] } : null);
	run([map]);
	assert.equal(map.link.className, 'book-image');
});

test('小圖示與已經在連結裡的圖不處理', () => {
	const [icon, linked] = [image('64'), image('900', {})];
	run([icon, linked]);
	assert.equal(icon.link, undefined);
	assert.equal(linked.link, undefined);
});

test('圖片開著時重新整理，會清掉紀錄裡的狀態', () => {
	const history = { state: { index: 2, bookViewer: true }, replaceState(state) { this.state = state; } };
	run([], history);
	assert.deepEqual(history.state, { index: 2, bookViewer: undefined });
});

test('程式可以直接放進網頁', () => {
	assert.doesNotMatch(bookImagesScript, /<\/script/);
});
