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

const fieldLabels = new Map([
    ["quiz_rule", "小测规则"],
    ["quiz_eligible", "小测资格"],
    ["qualifies_as_predecessor", "先修要求是否达标"],
    ["mastery_status", "掌握状态"],
]);

// Only localize displayed prose and standalone field labels. Keep code samples and chat history intact.
markdown.core.ruler.after("inline", "student-labels", ({ tokens }) => {
    for (const token of tokens) {
        for (const child of token.children ?? []) {
            if (child.type === "code_inline") child.content = fieldLabels.get(child.content) ?? child.content;
            if (child.type === "text")
                child.content = child.content.replace(/\b[a-z]+(?:_[a-z]+)+\b/g, (key) => fieldLabels.get(key) ?? key);
        }
    }
});

export function renderAnswer(text: string) {
    return markdown.render(text);
}
