export function sourceLabel(source: string): string {
    const labels: Record<string, string> = {
        first: "首练",
        retry: "再次练习",
        review: "复习",
        practice: "练习",
        personal_practice: "个人加练",
        final_test: "小测",
        correction: "订正",
    };
    return labels[source] || source;
}
export function reportReader() {
    let latest = 0;
    return () => {
        const seq = ++latest;
        return () => seq === latest;
    };
}
