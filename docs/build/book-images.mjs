// The book's pictures: a click opens the picture in full size. Layout is in src/styles/book-images.css.
// Icons and other small pictures stay plain, and so does anything already inside a link or in `.no-zoom`.

/** Runs in the browser. */
function client() {
	const SMALL = 200;
	const start = () => {
		for (const img of document.querySelectorAll('.sl-markdown-content img')) {
			if (img.closest('a, button, .no-zoom')) continue;
			if ((Number(img.getAttribute('width')) || img.naturalWidth || SMALL) < SMALL) continue;
			const link = document.createElement('a');
			link.href = img.currentSrc || img.src;
			link.target = '_blank';
			link.className = 'book-image';
			link.setAttribute('aria-label', `放大圖片：${img.alt}`);
			img.replaceWith(link);
			link.append(img);
		}
	};
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
	else start();
}

export const bookImagesScript = `(${client})();`;
