// v-drag-scroll directive
import type { ObjectDirective } from "vue";

const DRAG_THRESHOLD = 4; // pixels before we commit to a drag

interface DragScrollElement extends HTMLElement {
  // Set when mounted, for unmounted to remove.
  _dragScroll: {
    onPointerDown: (e: PointerEvent) => void;
    onPointerMove: (e: PointerEvent) => void;
    onPointerUp: () => void;
  };
}

const dragScrollDirective: ObjectDirective<
  DragScrollElement,
  undefined,
  "onlyX" | "onlyY"
> = {
  mounted(el, binding) {
    const onlyX = binding.modifiers.onlyX;
    const onlyY = binding.modifiers.onlyY;
    let startX = 0;
    let startY = 0;
    let scrollLeft = 0;
    let scrollTop = 0;
    let pointerId: null | number = null;
    let isDragging = false;

    const onPointerDown = (e: PointerEvent) => {
      // A second finger is a pinch, not a drag.
      if (!e.isPrimary) {
        onPointerUp();
        return;
      }
      // Don't intercept clicks on interactive children
      if ((e.target as Element).closest("button, a, input, [role=button]"))
        return;
      startX = e.clientX;
      startY = e.clientY;
      scrollLeft = el.scrollLeft;
      scrollTop = el.scrollTop;
      pointerId = e.pointerId;
      isDragging = false; // not committed yet
    };

    const onPointerMove = (e: PointerEvent) => {
      if (pointerId === null) return;
      const dx = e.clientX - startX;
      const dy = e.clientY - startY;
      if (!isDragging) {
        // Only commit to drag once threshold is exceeded
        if (Math.abs(dx) < DRAG_THRESHOLD && Math.abs(dy) < DRAG_THRESHOLD)
          return;
        isDragging = true;
        el.setPointerCapture(pointerId);
        el.style.cursor = "grabbing";
      }
      if (!onlyY) el.scrollLeft = scrollLeft - dx;
      if (!onlyX) el.scrollTop = scrollTop - dy;
    };

    const onPointerUp = () => {
      if (isDragging && pointerId !== null) {
        el.releasePointerCapture(pointerId);
        el.style.cursor = "";
      }
      pointerId = null;
      isDragging = false;
    };

    el._dragScroll = { onPointerDown, onPointerMove, onPointerUp };
    el.addEventListener("pointerdown", onPointerDown);
    el.addEventListener("pointermove", onPointerMove);
    el.addEventListener("pointerup", onPointerUp);
    el.addEventListener("pointercancel", onPointerUp);
  },

  unmounted(el) {
    const { onPointerDown, onPointerMove, onPointerUp } = el._dragScroll;
    el.removeEventListener("pointerdown", onPointerDown);
    el.removeEventListener("pointermove", onPointerMove);
    el.removeEventListener("pointerup", onPointerUp);
    el.removeEventListener("pointercancel", onPointerUp);
  },
};

export default dragScrollDirective;
