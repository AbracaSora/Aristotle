/** Keep reader-facing source names and page numbers in citation labels. */
export function sourceLocation(location?: string | null): string {
    return (location ?? "")
        .split(" · ")
        .map((part) => part.trim())
        .filter(
            (part) =>
                part &&
                !/^字符\s*\d+\s*[-–—]\s*\d+$/.test(part) &&
                part !== "resource 题目解析汇编；本地演示资料，待人工审核",
        )
        .join(" · ");
}
