/** Bring `el` into view by scrolling only its nearest scrollable parent.
 *  Unlike `scrollIntoView` this never moves the page or the iOS visual
 *  viewport, and it does nothing while the customer is typing. */
export function revealInScrollParent(el: HTMLElement | null): void {
  if (!el) return;
  const active = document.activeElement;
  if (active instanceof HTMLInputElement || active instanceof HTMLTextAreaElement) return;

  let parent = el.parentElement;
  while (parent) {
    const { overflowY } = getComputedStyle(parent);
    if (overflowY === "auto" || overflowY === "scroll") break;
    parent = parent.parentElement;
  }
  if (!parent) return;

  const box = el.getBoundingClientRect();
  const view = parent.getBoundingClientRect();
  if (box.bottom > view.bottom) {
    // Align the bottom, but never push the element's top out of view
    const delta = Math.min(box.bottom - view.bottom, Math.max(0, box.top - view.top));
    parent.scrollBy({ top: delta, behavior: "smooth" });
  }
}
