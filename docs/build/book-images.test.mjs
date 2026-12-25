import assert from 'node:assert/strict';
import test from 'node:test';
import { bookImagesScript } from './book-images.mjs';

function run(images) {
	const link = () => ({ attributes: {}, children: [], setAttribute(name, value) { this.attributes[name] = value; }, append(node) { this.children.push(node); } });
	const document = { readyState: 'complete', querySelectorAll: () => images, createElement: link };
	new Function('document', bookImagesScript)(document);
}

const image = (width, inside = null) => ({
	src: '/_astro/map.webp', alt: '城鎮地圖',
	getAttribute: () => width,
	closest: () => inside,
	replaceWith(node) { this.link = node; },
});

test('large pictures open in full size', () => {
	const map = image('900');
	run([map]);
	assert.equal(map.link.href, '/_astro/map.webp');
	assert.equal(map.link.className, 'book-image');
	assert.equal(map.link.attributes['aria-label'], '放大圖片：城鎮地圖');
	assert.deepEqual(map.link.children, [map]);
});

test('icons and pictures that already are links stay as they are', () => {
	const [icon, linked] = [image('64'), image('900', {})];
	run([icon, linked]);
	assert.equal(icon.link, undefined);
	assert.equal(linked.link, undefined);
});

test('the script can stand inside a page', () => {
	assert.doesNotMatch(bookImagesScript, /<\/script/);
});
