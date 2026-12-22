import MarkdownIt from "markdown-it";
import { katex } from "@mdit/plugin-katex";
import hljs from "highlight.js/lib/core";
import c from "highlight.js/lib/languages/c";
import cpp from "highlight.js/lib/languages/cpp";
import python from "highlight.js/lib/languages/python";
import java from "highlight.js/lib/languages/java";
import javascript from "highlight.js/lib/languages/javascript";
import typescript from "highlight.js/lib/languages/typescript";
import sql from "highlight.js/lib/languages/sql";
import bash from "highlight.js/lib/languages/bash";
import json from "highlight.js/lib/languages/json";

for (const [name, grammar] of Object.entries({ c, cpp, python, java, javascript, typescript, sql, bash, json })) {
    hljs.registerLanguage(name, grammar);
}

// Never load external resources or execute model-supplied HTML.
const markdown = new MarkdownIt({ html: false, breaks: true, linkify: false })
    .disable(["image", "link", "autolink"])
    .use(katex, { delimiters: "all", trust: false, maxSize: 10, maxExpand: 500, throwOnError: false });

markdown.renderer.rules.fence = (tokens, index) => {
    const { info, content } = tokens[index];
    const language = info.trim().split(/\s+/)[0].toLowerCase();
    const known = hljs.getLanguage(language);
    const code =
        known && content.length <= 20000
            ? hljs.highlight(content, { language }).value
            : markdown.utils.escapeHtml(content);
    const label = markdown.utils.escapeHtml(known?.name || language.slice(0, 30) || "代码");
    return `<div class="code-block"><div class="code-bar"><span>${label}</span><button type="button">复制代码</button></div><pre><code>${code}</code></pre></div>\n`;
};

export function renderAnswer(text: string) {
    return markdown.render(text);
}
