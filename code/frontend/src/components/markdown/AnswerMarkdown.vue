<script setup lang="ts">
    import "katex/dist/katex.min.css";
    import "highlight.js/styles/github.css";
    import { computed } from "vue";
    import { renderAnswer } from "./answerMarkdown";
    const props = defineProps<{ text: string }>();
    const html = computed(() => renderAnswer(props.text));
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
    async function copy(event: MouseEvent) {
        const button = event.target;
        if (!(button instanceof HTMLButtonElement)) return;
        const code = button.closest(".code-block")?.querySelector("code");
        if (!code) return;
        try {
            const text = code.textContent ?? "";
            if (navigator.clipboard) await navigator.clipboard.writeText(text);
            else copyLocal(text);
            button.textContent = "已复制";
        } catch {
            window.getSelection()?.selectAllChildren(code);
            button.textContent = "请手动复制";
        }
        window.setTimeout(() => {
            button.textContent = "复制代码";
        }, 1800);
    }
</script>
<template>
    <div class="answer-md" @click="copy" v-html="html"></div>
</template>
<style scoped>
    .answer-md {
        min-width: 0;
        max-width: 100%;
        white-space: normal;
        color: var(--ink, #183830);
        line-height: 1.85;
        font-size: 16px;
        overflow-wrap: anywhere;
    }
    .answer-md :deep(:is(p, pre, blockquote, ol, ul, h1, h2, h3, h4, h5, h6)) {
        margin: 0;
    }
    .answer-md :deep(.code-block) {
        overflow: hidden;
        background: #f5f8f6;
        border: 1px solid #d7e2db;
        border-radius: 10px;
    }
    .answer-md :deep(.code-bar) {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        padding: 4px 12px;
        background: #e4eee8;
        color: #39594f;
        font-size: 13px;
    }
    .answer-md :deep(.code-bar button) {
        color: #115945;
        background: transparent;
        border: 0;
        cursor: pointer;
        min-height: 32px;
        flex: none;
    }
    .answer-md :deep(.katex-display) {
        overflow-x: auto;
        overflow-y: hidden;
        padding-block: 4px;
        margin: 0;
    }
    .answer-md :deep(.katex) {
        font-size: 1.08em;
    }
    .answer-md :deep(> * + *) {
        margin-top: 0.85em;
    }
    .answer-md :deep(:is(h1, h2, h3, h4, h5, h6)) {
        display: block;
        font-size: 1.12em;
        line-height: 1.5;
        color: var(--ink, #183830);
        font-weight: 650;
    }
    .answer-md :deep(:is(h1, h2)) {
        font-size: 1.25em;
    }
    .answer-md :deep(:is(ol, ul)) {
        padding-left: 1.55em;
        list-style: revert;
    }
    .answer-md :deep(li + li) {
        margin-top: 0.3em;
    }
    .answer-md :deep(code) {
        font:
            0.9em/1.65 ui-monospace,
            monospace;
        padding: 0.12em 0.35em;
        background: var(--mist, #e7f3eb);
        border-radius: 4px;
    }
    .answer-md :deep(pre) {
        padding: 16px;
        white-space: pre;
        background: #f5f8f6;
        border-radius: 10px;
        overflow: auto;
    }
    .answer-md :deep(pre code) {
        background: none;
        padding: 0;
    }
    .answer-md :deep(blockquote) {
        padding-left: 16px;
        border-left: 3px solid #92b2a3;
        color: var(--quiet, #536d65);
    }
    .answer-md :deep(table) {
        display: block;
        overflow: auto;
        border-collapse: collapse;
    }
    .answer-md :deep(:is(td, th)) {
        padding: 6px 12px;
        border: 1px solid var(--edge, #cbdcd2);
        text-align: left;
    }
    .answer-md :deep(th) {
        background: var(--mist, #e7f3eb);
    }
    .answer-md :deep(hr) {
        border: 0;
        border-top: 1px solid var(--edge, #cbdcd2);
    }
</style>
