/**
 * Dismiss a modal only when the pointer both pressed and released on the backdrop.
 *
 * A normal `click` on the backdrop also fires when the user starts a drag/select
 * inside the dialog and releases outside (common ancestor is the backdrop).
 */

/**
 * @param {HTMLElement | null} backdrop
 * @param {() => void} onDismiss
 */
export function bindBackdropDismiss(backdrop, onDismiss) {
  if (!backdrop || typeof onDismiss !== "function") return;

  let pressedOnBackdrop = false;

  backdrop.addEventListener("pointerdown", (e) => {
    pressedOnBackdrop = e.target === backdrop;
  });

  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop && pressedOnBackdrop) {
      onDismiss();
    }
    pressedOnBackdrop = false;
  });
}
