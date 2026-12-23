// HTTP on a LAN may lack Clipboard API. Copy the source, including trailing newlines.
function copyLocal(text: string) {
    function write(event: ClipboardEvent) {
        if (!event.clipboardData) return;
        event.clipboardData.setData("text/plain", text);
        event.preventDefault();
    }
    document.addEventListener("copy", write);
    try {
        if (!document.execCommand("copy")) throw new Error("copy");
    } finally {
        document.removeEventListener("copy", write);
    }
}
export async function copyText(text: string) {
    if (navigator.clipboard) {
        try {
            return await navigator.clipboard.writeText(text);
        } catch {
            // Some browsers expose the API but deny clipboard access.
        }
    }
    copyLocal(text);
}
