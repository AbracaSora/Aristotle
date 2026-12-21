import type { CourseCall } from "../map/course";
export const purposes = ["embedding", "explanation", "practice"] as const;
export type Purpose = (typeof purposes)[number];
export interface Material {
    id: string;
    title: string;
    text: string;
    targets: string[];
    knowledge_id?: string;
    external_processing_allowed: boolean;
    embedding_allowed: boolean;
    explanation_allowed: boolean;
    practice_allowed: boolean;
    chunks: { id: string; text: string; location?: string }[];
}
export interface Catalog {
    chapters: Record<string, { name: string; points: string[] }>;
    points: Record<string, string>;
}
export interface Job {
    id: string;
    kind: string;
    status: string;
    result: unknown;
    error?: unknown;
}
export function validateImport(targets: string[], text: string, file?: File) {
    if (!targets.length) throw new Error("请手选至少一个章节或知识点。");
    if (file) {
        if (file.size > 20971520) throw new Error("PDF 不得超过 20 MiB。");
        if (!file.name.toLowerCase().endsWith(".pdf")) throw new Error("请选择 PDF 文件。");
    } else if (!text.trim() || text.length > 20000) throw new Error("正文需为 1～20,000 字符。");
}
export async function importMaterial(
    call: CourseCall,
    input: { title: string; text: string; targets: string[]; permissions: Record<Purpose, boolean>; file?: File },
) {
    validateImport(input.targets, input.text, input.file);
    if (!input.file)
        return call<Job>("/material-imports/selected", "POST", {
            source_type: "text",
            title: input.title,
            text: input.text,
            targets: input.targets,
            ...Object.fromEntries(Object.entries(input.permissions).map(([k, v]) => [k + "_allowed", v])),
        });
    const form = new FormData();
    form.append("file", input.file);
    form.append("title", input.title);
    input.targets.forEach((t) => form.append("targets", t));
    Object.entries(input.permissions).forEach(([key, value]) => form.append(key + "_allowed", String(value)));
    return call<Job>("/material-imports/pdf/selected", "POST", form);
}

const kindLabels: Record<string, string> = { import: "导入资料", live_index: "向量索引", live_explanation: "资料问答" };
const statusLabels: Record<string, string> = {
    queued: "等待处理",
    running: "处理中",
    succeeded: "完成",
    failed: "失败",
    cancelled: "已取消",
};
export function jobLabel(job: Job) {
    return [kindLabels[job.kind] ?? job.kind, statusLabels[job.status] ?? job.status].join(" · ");
}
export function jobError(job: Job) {
    const result = job.result;
    return job.error ?? (result && typeof result === "object" && "error" in result ? result.error : undefined);
}
export function citations(result: unknown): string[] {
    if (!result || typeof result !== "object") return [];
    const r = result as Record<string, unknown>;
    if (!Array.isArray(r.citations)) return [];
    const labels = new Map<string, string>();
    if (Array.isArray(r.sources))
        for (const source of r.sources) {
            if (!source?.id || !source.title) continue;
            labels.set(source.id, [source.title, source.location].filter(Boolean).join(" · "));
        }
    return r.citations.map((id) => labels.get(id) ?? String(id));
}
