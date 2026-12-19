function copyWithSelection(text: string): boolean {
  const selection = document.activeElement;
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.readOnly = true;
  textarea.style.cssText = "position:fixed;left:-9999px;top:0;";
  document.body.appendChild(textarea);
  try {
    textarea.focus();
    textarea.select();
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    textarea.remove();
    if (selection && selection instanceof HTMLElement) selection.focus();
  }
}

/** Call directly from a user gesture whenever the text is already available. */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return copyWithSelection(text);
  }
}

/**
 * Start the clipboard operation during the original click. ClipboardItem can
 * resolve its text later, after the asynchronous share request finishes.
 */
export async function copyDeferredText(text: Promise<string>): Promise<boolean> {
  let pendingCopy: Promise<boolean> | undefined;
  if (typeof ClipboardItem !== "undefined" && navigator.clipboard?.write) {
    const blob = text.then((value) => new Blob([value], { type: "text/plain" }));
    // A browser may reject the item's construction before consuming the promise.
    void blob.catch(() => {});
    try {
      pendingCopy = navigator.clipboard.write([
        new ClipboardItem({ "text/plain": blob }),
      ]).then(() => true, () => false);
    } catch {
      // The selectable result remains available if this browser requires another click.
    }
  }
  const value = await text;
  if (pendingCopy && await pendingCopy) return true;
  return copyText(value);
}
