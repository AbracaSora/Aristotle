import { expect, it } from "vitest";
import { renderAnswer } from "../components/markdown/answerMarkdown";

it("排版回答中的标题、列表、强调、代码和表格", () => {
    const html = renderAnswer(
        "## 要点\n\n- **栈**\n- `pop`\n\n|名称|规则|\n|---|---|\n|栈|后进先出|\n\n```js\na < b\n```",
    );
    for (const tag of ["h2", "ul", "strong", "code", "table", "pre"]) expect(html).toContain("<" + tag + ">");
    expect(html).toContain("a &lt; b");
});
it("模型内容不能生成 HTML 元素、外部图片或链接", () => {
    const html = renderAnswer(
        '<img src="https://example.org/x">\n![图](https://example.org/x) [链接](https://example.org) <https://example.org>',
    );
    expect(html).not.toMatch(/<(?:img|a)\b/);
    expect(html).toContain("&lt;img");
});

it("渲染行内与独立公式，不把代码里的公式当作数学内容", () => {
    const html = renderAnswer(String.raw`$n^2$ 和 \(x_i\)

\[\frac{1}{2}\]

$$O(n)$$`);
    expect(html.match(/class="katex"/g)).toHaveLength(4);
    expect(renderAnswer("`$x$`")).not.toContain("katex");
    expect(renderAnswer("$\\badcommand$")).toContain("badcommand");
});
it("限制公式外部资源，转义未知语言和代码内容", () => {
    const html = renderAnswer("$\\href{https://example.org}{x}$\n\n```<img>\n<script>\n```");
    expect(html).not.toMatch(/<(?:img|script|a)\b/);
    expect(html).toContain("&lt;script&gt;");
    expect(renderAnswer("```python\nprint(1)\n```")).toContain("hljs-");
});

it("翻译答疑中的小测字段，保留代码块和其他标识符", () => {
    const html = renderAnswer(
        "quiz_rule、`quiz_eligible`、qualifies_as_predecessor、mastery_status、other_quiz_rule\n\n```\nquiz_rule\n```",
    );
    expect(html).toContain("小测规则、<code>小测资格</code>、先修要求是否达标、掌握状态、other_quiz_rule");
    expect(html).toContain("<code>quiz_rule");
});
